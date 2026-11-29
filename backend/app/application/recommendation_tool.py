"""Provider-neutral application wrapper for deterministic build recommendations."""

from decimal import Decimal
from enum import Enum
import logging
from decimal import InvalidOperation, ROUND_HALF_UP
from typing import Literal, Mapping, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator
from sqlalchemy.orm import Session

from ..domain.compatibility import CompatibilityStatus
from ..domain.recommendation import (
    BuildRecommendation,
    RecommendationInfeasible,
    RecommendationPreferences,
    RecommendationService,
)
from ..models.component import Component, ComponentCategory
from ..repositories.components import ComponentRepository

logger = logging.getLogger(__name__)
MONEY_QUANTUM = Decimal("0.01")


class Workload(str, Enum):
    GAMING = "gaming"
    DEVELOPMENT = "development"
    CONTENT_CREATION = "content_creation"
    PRODUCTIVITY = "productivity"
    GENERAL = "general"


class WifiPreference(str, Enum):
    ANY = "any"
    PREFERRED = "preferred"
    REQUIRED = "required"


class GamingResolution(str, Enum):
    P1080 = "1080p"
    P1440 = "1440p"
    K4 = "4k"


class _RecommendationArgumentsBase(BaseModel):
    """Shared recommendation fields and validation for API and tool boundaries."""

    budget_usd: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    workload: Workload
    minimum_storage_gb: int = Field(default=1000, ge=1, le=100000)
    wifi_preference: WifiPreference = WifiPreference.ANY
    gaming_resolution: GamingResolution | None = None

    @model_validator(mode="after")
    def validate_resolution(self) -> Self:
        if self.workload is Workload.GAMING and self.gaming_resolution is None:
            raise ValueError("gaming_resolution is required for the gaming workload")
        return self


class RecommendationRequest(_RecommendationArgumentsBase):
    """Existing endpoint request contract; unknown fields remain ignored."""

    model_config = ConfigDict(extra="ignore", title="RecommendationRequest")


class RecommendationToolArguments(_RecommendationArgumentsBase):
    """Strict tool input using the same constraints as the recommendation API."""

    model_config = ConfigDict(extra="forbid")
    minimum_storage_gb: StrictInt = Field(default=1000, ge=1, le=100000)

    @field_validator("budget_usd", mode="before")
    @classmethod
    def reject_boolean_budget(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("budget_usd must be a monetary value, not a boolean")
        return value


class ToolComponent(BaseModel):
    id: UUID
    category: ComponentCategory
    manufacturer: str
    model_name: str
    specifications: dict
    price: str | None
    currency: str
    source_name: str | None
    source_id: str | None


class ToolRule(BaseModel):
    rule: str
    status: Literal["compatible", "incompatible", "unknown", "incomplete"]
    explanation: str
    component_ids: list[UUID]
    missing_specifications: list[str]
    details: dict[str, object]


class ToolCompatibility(BaseModel):
    status: Literal["compatible", "incompatible", "unknown", "incomplete"]
    component_ids: list[UUID]
    rules: list[ToolRule]
    explanations: list[str]
    missing_specifications: list[str]


class RecommendationToolResult(BaseModel):
    """Stable structured output suitable for an agent/tool boundary."""

    status: Literal["compatible", "invalid", "infeasible", "error"]
    error_code: str | None = None
    message: str | None = None
    budget_usd: str | None = None
    estimated_total_price_usd: str | None = None
    workload: str | None = None
    minimum_storage_gb: int | None = None
    selected_components: list[ToolComponent] = Field(default_factory=list)
    compatibility: ToolCompatibility | None = None
    score: float | None = None
    scoring_summary: dict[str, object] | None = None
    explanations: dict[str, str] = Field(default_factory=dict)


def _component_response(component: Component) -> ToolComponent:
    return ToolComponent(
        id=component.id,
        category=component.category,
        manufacturer=component.manufacturer,
        model_name=component.model_name,
        specifications=component.specifications,
        price=str(component.price) if component.price is not None else None,
        currency=component.currency,
        source_name=component.source_name,
        source_id=component.source_id,
    )


def _compatibility_response(recommendation: BuildRecommendation) -> ToolCompatibility:
    compatibility = recommendation.compatibility
    return ToolCompatibility(
        status=compatibility.status.value,
        component_ids=compatibility.component_ids,
        rules=[
            ToolRule(
                rule=rule.rule,
                status=rule.status.value,
                explanation=rule.explanation,
                component_ids=rule.component_ids,
                missing_specifications=rule.missing_specifications,
                details=rule.details,
            )
            for rule in compatibility.rules
        ],
        explanations=compatibility.explanations,
        missing_specifications=compatibility.missing_specifications,
    )


def _invalid(error_code: str, message: str) -> RecommendationToolResult:
    return RecommendationToolResult(status="invalid", error_code=error_code, message=message)


def _unavailable() -> RecommendationToolResult:
    return RecommendationToolResult(
        status="error",
        error_code="recommendation_unavailable",
        message="The recommendation could not be produced.",
    )


def _quantize_money(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value)).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None


def _validate_recommendation(
    recommendation: BuildRecommendation,
    catalog: list[Component],
    budget_usd: Decimal,
) -> tuple[list[Component], str | None]:
    catalog_by_id = {component.id: component for component in catalog if component.id is not None}
    selected = recommendation.components
    selected_ids = [component.id for component in selected]
    if any(component_id is None or component_id not in catalog_by_id for component_id in selected_ids):
        return [], "Recommendation contained a component that is not present in the catalog."
    if len(selected_ids) != len(set(selected_ids)):
        return [], "Recommendation contained duplicate component selections."

    canonical_selected = [catalog_by_id[component_id] for component_id in selected_ids]
    expected_categories = set(ComponentCategory)
    categories = [component.category for component in canonical_selected]
    if (
        len(categories) != len(expected_categories)
        or len(set(categories)) != len(expected_categories)
        or set(categories) != expected_categories
    ):
        return [], "Recommendation did not contain exactly one valid selection for each component category."
    if any(
        selected_component.category != catalog_component.category
        for selected_component, catalog_component in zip(selected, canonical_selected)
    ):
        return [], "Recommendation component categories did not match the catalog."

    evidence_ids = recommendation.compatibility.component_ids
    rule_component_ids = [
        component_id
        for rule in recommendation.compatibility.rules
        for component_id in rule.component_ids
    ]
    selected_id_set = set(selected_ids)
    if (
        any(component_id not in selected_id_set for component_id in evidence_ids)
        or any(component_id not in selected_id_set for component_id in rule_component_ids)
    ):
        return [], "Compatibility evidence referenced a component outside the selected build."

    selected_prices = [_quantize_money(component.price) for component in canonical_selected]
    reported_total = _quantize_money(recommendation.total_price)
    if reported_total is None or any(price is None for price in selected_prices):
        return [], "Recommendation contained a missing or invalid component price."
    expected_total = sum(selected_prices, Decimal("0.00"))
    if reported_total != expected_total:
        return [], "Recommendation total did not match the selected catalog component prices."
    budget = _quantize_money(budget_usd)
    if budget is None or reported_total > budget:
        return [], "Recommendation total exceeded the validated budget."
    return canonical_selected, None


def recommend_build(
    arguments: RecommendationToolArguments | Mapping[str, object],
    *,
    session: Session,
    repository: ComponentRepository | None = None,
    service: RecommendationService | None = None,
) -> RecommendationToolResult:
    """Validate arguments, delegate to domain services, and return structured output."""

    try:
        request = (
            arguments
            if isinstance(arguments, RecommendationToolArguments)
            else RecommendationToolArguments.model_validate(arguments)
        )
    except ValueError as exc:
        return _invalid("invalid_arguments", str(exc))

    repository = repository or ComponentRepository()
    service = service or RecommendationService()
    try:
        catalog = repository.list_all(session)
    except Exception:
        logger.exception("Failed to load the component catalog for a recommendation")
        return _unavailable()
    preferences = RecommendationPreferences(
        budget_usd=request.budget_usd,
        workload=request.workload.value,
        minimum_storage_gb=request.minimum_storage_gb,
        wifi_preference=request.wifi_preference.value,
        gaming_resolution=request.gaming_resolution.value if request.gaming_resolution else None,
    )

    try:
        recommendation = service.recommend(catalog, preferences)
    except RecommendationInfeasible as exc:
        return RecommendationToolResult(
            status="infeasible",
            error_code="infeasible_recommendation",
            message=str(exc),
            budget_usd=str(request.budget_usd),
            workload=request.workload.value,
            minimum_storage_gb=request.minimum_storage_gb,
        )
    except Exception:
        logger.exception("Recommendation service failed unexpectedly")
        return _unavailable()

    try:
        if recommendation.compatibility.status is not CompatibilityStatus.COMPATIBLE:
            return _invalid(
                "compatibility_integrity_error",
                "Recommendation did not contain compatible deterministic evidence.",
            )
        selected, integrity_error = _validate_recommendation(recommendation, catalog, request.budget_usd)
        if integrity_error:
            return _invalid("recommendation_integrity_error", integrity_error)

        return RecommendationToolResult(
            status="compatible",
            budget_usd=str(request.budget_usd),
            estimated_total_price_usd=str(_quantize_money(recommendation.total_price)),
            workload=request.workload.value,
            minimum_storage_gb=request.minimum_storage_gb,
            selected_components=[_component_response(component) for component in selected],
            compatibility=_compatibility_response(recommendation),
            score=recommendation.score,
            scoring_summary=recommendation.scoring_summary,
            explanations=recommendation.explanations,
        )
    except Exception:
        logger.exception("Recommendation result failed integrity validation")
        return _unavailable()
