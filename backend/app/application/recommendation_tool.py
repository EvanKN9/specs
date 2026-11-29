"""Provider-neutral application wrapper for deterministic build recommendations."""

from decimal import Decimal
from enum import Enum
from typing import Literal, Mapping, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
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

    status: Literal["compatible", "invalid", "infeasible"]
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
    catalog = repository.list_all(session)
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

    catalog_ids = {component.id for component in catalog}
    selected_ids = [component.id for component in recommendation.components]
    evidence_ids = recommendation.compatibility.component_ids
    rule_component_ids = [component_id for rule in recommendation.compatibility.rules for component_id in rule.component_ids]
    if any(component_id is None or component_id not in catalog_ids for component_id in selected_ids):
        return _invalid(
            "catalog_integrity_error",
            "Recommendation contained a component that is not present in the catalog.",
        )
    if (
        recommendation.compatibility.status is not CompatibilityStatus.COMPATIBLE
        or evidence_ids != selected_ids
        or any(component_id not in catalog_ids for component_id in rule_component_ids)
    ):
        return _invalid(
            "compatibility_integrity_error",
            "Recommendation did not contain compatible deterministic evidence.",
        )

    return RecommendationToolResult(
        status="compatible",
        budget_usd=str(request.budget_usd),
        estimated_total_price_usd=str(recommendation.total_price),
        workload=request.workload.value,
        minimum_storage_gb=request.minimum_storage_gb,
        selected_components=[_component_response(component) for component in recommendation.components],
        compatibility=_compatibility_response(recommendation),
        score=recommendation.score,
        scoring_summary=recommendation.scoring_summary,
        explanations=recommendation.explanations,
    )
