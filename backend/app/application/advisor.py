"""Stateless Gemini adapter for the SPECS deterministic build advisor."""

from collections.abc import Callable, Mapping
import logging
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from ..config import Settings
from .recommendation_tool import (
    RecommendationToolArguments,
    RecommendationToolResult,
    recommend_build,
)

try:
    from google import genai
    from google.genai import types
except ImportError:  # pragma: no cover - declared dependency is required at runtime
    genai = None
    types = None


logger = logging.getLogger(__name__)
TOOL_NAME = "recommend_build"
MAX_EXPLANATION_LENGTH = 1200
GEMINI_RETRY_ATTEMPTS = 3
GEMINI_RETRY_INITIAL_DELAY_SECONDS = 0.5
GEMINI_RETRY_MAX_DELAY_SECONDS = 4.0
GEMINI_RETRY_STATUS_CODES = [503, 504]


class AdvisorRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


class AdvisorResponse(BaseModel):
    status: Literal["compatible", "invalid", "infeasible", "unavailable"]
    message: str
    recommendation: RecommendationToolResult | None = None
    explanation: str | None = None
    explanation_source: Literal["deterministic", "gemini"] | None = None


ClientFactory = Callable[[str, int], Any]
RecommendationRunner = Callable[[RecommendationToolArguments, Session], RecommendationToolResult]


def _default_client_factory(api_key: str, timeout_ms: int) -> Any:
    if genai is None or types is None:  # pragma: no cover - dependency installation issue
        raise RuntimeError("google-genai is not installed")
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=timeout_ms,
            retry_options=types.HttpRetryOptions(
                attempts=GEMINI_RETRY_ATTEMPTS,
                initial_delay=GEMINI_RETRY_INITIAL_DELAY_SECONDS,
                max_delay=GEMINI_RETRY_MAX_DELAY_SECONDS,
                http_status_codes=GEMINI_RETRY_STATUS_CODES,
            ),
        ),
    )


def _fallback_explanation(result: RecommendationToolResult) -> str:
    if result.estimated_total_price_usd and result.budget_usd:
        return (
            f"The deterministic SPECS catalog selected a compatible build estimated at "
            f"${result.estimated_total_price_usd} within the ${result.budget_usd} budget."
        )
    return "The deterministic SPECS catalog produced a compatible recommendation."


class GeminiAdvisorService:
    """Perform one Gemini tool-call turn and one explanation-only turn."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client_factory: ClientFactory | None = None,
        recommendation_runner: RecommendationRunner | None = None,
    ) -> None:
        self.settings = settings or Settings.from_environment()
        self.client_factory = client_factory or _default_client_factory
        self.recommendation_runner = recommendation_runner or (
            lambda arguments, session: recommend_build(arguments, session=session)
        )

    def advise(self, prompt: str, session: Session) -> AdvisorResponse:
        if not self.settings.gemini_api_key or not self.settings.gemini_model:
            return AdvisorResponse(
                status="unavailable",
                message="The advisor is temporarily unavailable.",
            )

        try:
            client = self.client_factory(
                self.settings.gemini_api_key,
                int(self.settings.gemini_timeout_seconds * 1000),
            )
            response = client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=self._function_call_config(),
            )
        except Exception as exc:
            logger.warning(
                "Gemini advisor request failed: type=%s code=%s",
                type(exc).__name__,
                getattr(exc, "code", None),
            )
            return AdvisorResponse(
                status="unavailable",
                message="The advisor is temporarily unavailable.",
            )

        function_calls = getattr(response, "function_calls", None) or []
        if len(function_calls) != 1 or getattr(function_calls[0], "name", None) != TOOL_NAME:
            return AdvisorResponse(
                status="invalid",
                message="I could not extract a valid build request from that prompt.",
            )

        try:
            arguments = RecommendationToolArguments.model_validate(function_calls[0].args or {})
        except ValidationError:
            return AdvisorResponse(
                status="invalid",
                message="I could not extract valid build requirements from that prompt.",
            )

        try:
            recommendation = self.recommendation_runner(arguments, session)
        except Exception as exc:
            logger.warning(
                "Deterministic recommendation tool failed: type=%s",
                type(exc).__name__,
            )
            return AdvisorResponse(
                status="unavailable",
                message="The advisor is temporarily unavailable.",
            )

        if recommendation.status == "infeasible":
            return AdvisorResponse(
                status="infeasible",
                message=recommendation.message or "No feasible catalog-backed build was found.",
                recommendation=recommendation,
            )
        if recommendation.status != "compatible":
            return AdvisorResponse(
                status="unavailable" if recommendation.status == "error" else "invalid",
                message=(
                    "The advisor is temporarily unavailable."
                    if recommendation.status == "error"
                    else "The requested build could not be validated."
                ),
            )

        if not self.settings.gemini_explanations_enabled:
            explanation = _fallback_explanation(recommendation)
            explanation_source = "deterministic"
        else:
            explanation, explanation_source = self._explain(prompt, response, recommendation, client)
        return AdvisorResponse(
            status="compatible",
            message="A compatible catalog-backed build was found.",
            recommendation=recommendation,
            explanation=explanation,
            explanation_source=explanation_source,
        )

    @staticmethod
    def _function_call_config() -> Any:
        if types is None:  # pragma: no cover - dependency installation issue
            raise RuntimeError("google-genai is not installed")
        declaration = types.FunctionDeclaration(
            name=TOOL_NAME,
            description="Turn natural-language PC requirements into validated SPECS build constraints.",
            parameters_json_schema=RecommendationToolArguments.model_json_schema(),
        )
        return types.GenerateContentConfig(
            system_instruction=(
                "You are the SPECS build advisor. Interpret the user's requirements and call "
                "recommend_build exactly once. Do not invent component IDs, prices, or compatibility claims."
            ),
            tools=[types.Tool(function_declarations=[declaration])],
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode="ANY",
                    allowed_function_names=[TOOL_NAME],
                )
            ),
            temperature=0,
            max_output_tokens=512,
        )

    def _explain(
        self,
        prompt: str,
        first_response: Any,
        recommendation: RecommendationToolResult,
        client: Any,
    ) -> tuple[str, Literal["deterministic", "gemini"]]:
        fallback = _fallback_explanation(recommendation)
        try:
            candidates = getattr(first_response, "candidates", None) or []
            model_content = candidates[0].content if candidates else None
            if model_content is None or types is None:
                return fallback, "deterministic"
            function_response = types.Part.from_function_response(
                name=TOOL_NAME,
                response={"result": recommendation.model_dump(mode="json")},
            )
            response = client.models.generate_content(
                model=self.settings.gemini_model,
                contents=[
                    prompt,
                    model_content,
                    types.Content(role="tool", parts=[function_response]),
                ],
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "Summarize only the deterministic tool result in two concise sentences. "
                        "Do not add components, prices, benchmarks, or compatibility claims not present in it."
                    ),
                    temperature=0.2,
                    max_output_tokens=256,
                ),
            )
            text = (getattr(response, "text", None) or "").strip()
            if not text:
                return fallback, "deterministic"
            return text[:MAX_EXPLANATION_LENGTH], "gemini"
        except Exception as exc:
            logger.warning(
                "Gemini advisor explanation failed; using deterministic fallback: type=%s code=%s",
                type(exc).__name__,
                getattr(exc, "code", None),
            )
            return fallback, "deterministic"
