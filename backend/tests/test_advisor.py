from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.application.advisor import (
    AdvisorRequest,
    AdvisorResponse,
    GeminiAdvisorService,
)
import backend.app.application.advisor as advisor_module
from backend.app.application.recommendation_tool import RecommendationToolResult
from backend.app.api import advisor as advisor_api
from backend.app.config import Settings
from backend.app.db.session import get_session
from backend.app.main import app


class FakeModels:
    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.responses.pop(0)


class FakeClient:
    def __init__(self, models):
        self.models = models


def settings(api_key="test-key", explanations=False):
    return Settings(
        app_name="SPECS API",
        api_v1_prefix="/api/v1",
        frontend_origins=[],
        database_url="sqlite+pysqlite:///:memory:",
        gemini_api_key=api_key,
        gemini_model="gemini-test",
        gemini_timeout_seconds=1,
        gemini_explanations_enabled=explanations,
    )


def compatible_result() -> RecommendationToolResult:
    return RecommendationToolResult(
        status="compatible",
        budget_usd="1000.00",
        estimated_total_price_usd="900.00",
        workload="gaming",
        minimum_storage_gb=1000,
    )


def function_call_response(arguments=None):
    return SimpleNamespace(
        function_calls=[
            SimpleNamespace(name="recommend_build", args=arguments or {
                "budget_usd": "1000.00",
                "workload": "gaming",
                "gaming_resolution": "1440p",
            })
        ],
        candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=[]))],
    )


def test_advisor_defaults_to_deterministic_explanation_with_one_gemini_call() -> None:
    models = FakeModels([
        function_call_response(),
    ])
    seen = {}

    def runner(arguments, session):
        seen["arguments"] = arguments
        return compatible_result()

    service = GeminiAdvisorService(
        settings=settings(),
        client_factory=lambda api_key, timeout_ms: FakeClient(models),
        recommendation_runner=runner,
    )

    result = service.advise("Build me a gaming PC for 1440p under $1000.", object())

    assert result.status == "compatible"
    assert result.recommendation == compatible_result()
    assert result.explanation == "The deterministic SPECS catalog selected a compatible build estimated at $900.00 within the $1000.00 budget."
    assert result.explanation_source == "deterministic"
    assert seen["arguments"].workload.value == "gaming"
    assert len(models.calls) == 1
    assert models.calls[0]["model"] == "gemini-test"
    assert "recommend_build" in str(models.calls[0]["config"])


def test_default_client_factory_configures_bounded_provider_retries(monkeypatch) -> None:
    captured = {}

    class FakeHttpOptions:
        def __init__(self, **kwargs):
            captured["http_options"] = kwargs

    class FakeRetryOptions:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class FakeGenai:
        @staticmethod
        def Client(**kwargs):
            captured["client"] = kwargs
            return object()

    monkeypatch.setattr(advisor_module, "genai", FakeGenai)
    monkeypatch.setattr(
        advisor_module,
        "types",
        SimpleNamespace(HttpOptions=FakeHttpOptions, HttpRetryOptions=FakeRetryOptions),
    )

    advisor_module._default_client_factory("<REDACTED>", 20_000)

    options = captured["http_options"]
    retry_options = options["retry_options"]
    assert options["timeout"] == 20_000
    assert retry_options.attempts == 3
    assert retry_options.http_status_codes == [503, 504]
    assert retry_options.initial_delay == 0.5
    assert retry_options.max_delay == 4.0


def test_advisor_can_opt_in_to_gemini_explanation() -> None:
    models = FakeModels([
        function_call_response(),
        SimpleNamespace(text="This build balances 1440p gaming performance and budget."),
    ])
    service = GeminiAdvisorService(
        settings=settings(explanations=True),
        client_factory=lambda api_key, timeout_ms: FakeClient(models),
        recommendation_runner=lambda arguments, session: compatible_result(),
    )

    result = service.advise("Build me a gaming PC for 1440p under $1000.", object())

    assert result.status == "compatible"
    assert result.explanation == "This build balances 1440p gaming performance and budget."
    assert result.explanation_source == "gemini"
    assert len(models.calls) == 2


def test_advisor_rejects_invalid_tool_arguments_without_follow_up_generation() -> None:
    models = FakeModels([function_call_response({"budget_usd": True, "workload": "gaming"})])
    service = GeminiAdvisorService(
        settings=settings(),
        client_factory=lambda api_key, timeout_ms: FakeClient(models),
        recommendation_runner=lambda arguments, session: compatible_result(),
    )

    result = service.advise("gaming PC", object())

    assert result.status == "invalid"
    assert result.recommendation is None
    assert len(models.calls) == 1


def test_advisor_returns_infeasible_tool_result_without_model_claims() -> None:
    models = FakeModels([function_call_response()])
    infeasible = RecommendationToolResult(
        status="infeasible",
        error_code="infeasible_recommendation",
        message="Budget is too low.",
    )
    service = GeminiAdvisorService(
        settings=settings(),
        client_factory=lambda api_key, timeout_ms: FakeClient(models),
        recommendation_runner=lambda arguments, session: infeasible,
    )

    result = service.advise("gaming PC", object())

    assert result.status == "infeasible"
    assert result.message == "Budget is too low."
    assert len(models.calls) == 1


@pytest.mark.parametrize("failure", [RuntimeError("provider failed"), TimeoutError("timed out")])
def test_advisor_hides_provider_failures(failure) -> None:
    models = FakeModels(error=failure)
    called = False

    def runner(arguments, session):
        nonlocal called
        called = True
        return compatible_result()

    service = GeminiAdvisorService(
        settings=settings(),
        client_factory=lambda api_key, timeout_ms: FakeClient(models),
        recommendation_runner=runner,
    )

    result = service.advise("gaming PC", object())

    assert result.status == "unavailable"
    assert result.message == "The advisor is temporarily unavailable."
    assert "provider failed" not in result.model_dump_json()
    assert not called


def test_advisor_handles_missing_credentials_without_client_call() -> None:
    called = False

    def factory(api_key, timeout_ms):
        nonlocal called
        called = True
        return FakeClient(FakeModels())

    service = GeminiAdvisorService(
        settings=settings(api_key=None),
        client_factory=factory,
        recommendation_runner=lambda arguments, session: compatible_result(),
    )

    result = service.advise("gaming PC", object())

    assert result.status == "unavailable"
    assert not called


def test_advisor_request_is_minimal_and_validated() -> None:
    assert AdvisorRequest(prompt="gaming PC").prompt == "gaming PC"
    with pytest.raises(ValueError):
        AdvisorRequest(prompt="")

    response = AdvisorResponse(status="unavailable", message="The advisor is temporarily unavailable.")
    assert response.recommendation is None


def test_advisor_endpoint_exposes_validated_contract(monkeypatch) -> None:
    class FakeAdvisor:
        def advise(self, prompt, session):
            return AdvisorResponse(status="unavailable", message="The advisor is temporarily unavailable.")

    def override_session():
        yield object()

    monkeypatch.setattr(advisor_api, "advisor_service", FakeAdvisor())
    app.dependency_overrides[get_session] = override_session
    try:
        client = TestClient(app)
        unavailable = client.post("/api/v1/advisor", json={"prompt": "gaming PC"})
        assert unavailable.status_code == 200
        assert unavailable.json() == {
            "status": "unavailable",
            "message": "The advisor is temporarily unavailable.",
            "recommendation": None,
            "explanation": None,
            "explanation_source": None,
        }
        assert client.post("/api/v1/advisor", json={"prompt": ""}).status_code == 422
    finally:
        app.dependency_overrides.clear()
