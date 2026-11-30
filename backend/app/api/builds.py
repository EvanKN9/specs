"""Deterministic build recommendation API."""

from decimal import Decimal
from enum import Enum
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlalchemy.orm import Session

from .dependencies import CurrentUser, require_current_user
from ..db.session import get_session
from ..domain.compatibility import CompatibilityStatus
from ..domain.recommendation import (
    RecommendationInfeasible,
    RecommendationPreferences,
    RecommendationService,
)
from ..models.build import Build
from ..models.component import Component, ComponentCategory
from ..repositories.builds import BuildRepository
from ..repositories.components import ComponentRepository
from ..repositories.users import UserRepository
from .compatibility import CompatibilityCheckResponse, _rule_response
from .components import ComponentResponse, _to_response

router = APIRouter(prefix="/builds", tags=["builds"])
repository = ComponentRepository()
build_repository = BuildRepository()
user_repository = UserRepository()
service = RecommendationService()
MAX_SAVED_BUILDS_PER_USER = 100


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


class RecommendationRequest(BaseModel):
    budget_usd: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    workload: Workload
    minimum_storage_gb: int = Field(default=1000, ge=1, le=100000)
    wifi_preference: WifiPreference = WifiPreference.ANY
    gaming_resolution: GamingResolution | None = None

    @model_validator(mode="after")
    def validate_resolution(self) -> "RecommendationRequest":
        if self.workload is Workload.GAMING and self.gaming_resolution is None:
            raise ValueError("gaming_resolution is required for the gaming workload")
        return self


class RecommendationResponse(BaseModel):
    status: Literal["compatible"]
    budget_usd: str
    estimated_total_price_usd: str
    workload: Workload
    minimum_storage_gb: int
    selected_components: list[ComponentResponse]
    compatibility: CompatibilityCheckResponse
    score: float
    scoring_summary: dict[str, object]
    explanations: dict[str, str]


class BuildWriteRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    workload: Workload | None = None
    budget: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    components: dict[ComponentCategory, UUID] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class BuildUpdateRequest(BuildWriteRequest):
    revision: int = Field(ge=1)


class BuildResponse(BaseModel):
    id: UUID
    name: str
    workload: Workload | None
    budget: str | None
    revision: int
    components: dict[ComponentCategory, ComponentResponse]
    created_at: str
    updated_at: str


class ImportBuildEntry(BuildWriteRequest):
    client_id: str = Field(min_length=1, max_length=200)

    @field_validator("client_id")
    @classmethod
    def normalize_client_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("client_id must not be blank")
        return value


class ImportBuildRequest(BaseModel):
    builds: list[Any] = Field(max_length=50)


class ImportSkippedBuild(BaseModel):
    index: int
    name: str | None
    reason: str


class ImportBuildResponse(BaseModel):
    imported: list[BuildResponse]
    skipped: list[ImportSkippedBuild]


def _to_build_response(build: Build) -> BuildResponse:
    return BuildResponse(
        id=build.id,
        name=build.name,
        workload=Workload(build.workload) if build.workload else None,
        budget=str(build.budget) if build.budget is not None else None,
        revision=build.revision,
        components={ComponentCategory(item.category): _to_response(item.component) for item in build.items},
        created_at=build.created_at.isoformat(),
        updated_at=build.updated_at.isoformat(),
    )


def _validated_components(
    session: Session, requested: dict[ComponentCategory, UUID]
) -> dict[ComponentCategory, Component]:
    if not requested:
        return {}
    components = repository.get_by_ids(session, list(requested.values()))
    components_by_id = {component.id: component for component in components}
    validated: dict[ComponentCategory, Component] = {}
    for category, component_id in requested.items():
        component = components_by_id.get(component_id)
        if component is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Component not found.")
        if component.category is not category:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Component does not belong to the {category.value} category.",
            )
        validated[category] = component
    return validated


def _ensure_user(session: Session, current_user: CurrentUser) -> None:
    user_repository.upsert_current_user(session, current_user)


@router.post("/recommend", response_model=RecommendationResponse)
def recommend_build(
    request: RecommendationRequest,
    session: Session = Depends(get_session),
) -> RecommendationResponse:
    preferences = RecommendationPreferences(
        budget_usd=request.budget_usd,
        workload=request.workload.value,
        minimum_storage_gb=request.minimum_storage_gb,
        wifi_preference=request.wifi_preference.value,
        gaming_resolution=request.gaming_resolution.value if request.gaming_resolution else None,
    )
    try:
        recommendation = service.recommend(repository.list_all(session), preferences)
    except RecommendationInfeasible as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "infeasible_recommendation", "message": str(exc)},
        ) from exc

    if recommendation.compatibility.status is not CompatibilityStatus.COMPATIBLE:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal recommendation validation failed.",
        )
    compatibility = recommendation.compatibility
    return RecommendationResponse(
        status="compatible",
        budget_usd=str(request.budget_usd),
        estimated_total_price_usd=str(recommendation.total_price),
        workload=request.workload,
        minimum_storage_gb=request.minimum_storage_gb,
        selected_components=[_to_response(component) for component in recommendation.components],
        compatibility=CompatibilityCheckResponse(
            status=compatibility.status.value,
            component_ids=compatibility.component_ids,
            rules=[_rule_response(rule) for rule in compatibility.rules],
            explanations=compatibility.explanations,
            missing_specifications=compatibility.missing_specifications,
        ),
        score=recommendation.score,
        scoring_summary=recommendation.scoring_summary,
        explanations=recommendation.explanations,
    )


@router.get("", response_model=list[BuildResponse])
def list_saved_builds(
    session: Session = Depends(get_session),
    current_user: CurrentUser = Depends(require_current_user),
) -> list[BuildResponse]:
    _ensure_user(session, current_user)
    session.commit()
    return [_to_build_response(build) for build in build_repository.list_for_owner(session, current_user.id)]


@router.post("", response_model=BuildResponse, status_code=status.HTTP_201_CREATED)
def create_saved_build(
    request: BuildWriteRequest,
    session: Session = Depends(get_session),
    current_user: CurrentUser = Depends(require_current_user),
) -> BuildResponse:
    _ensure_user(session, current_user)
    if build_repository.count_for_owner(session, current_user.id) >= MAX_SAVED_BUILDS_PER_USER:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Saved build limit reached.")
    components = _validated_components(session, request.components)
    build = build_repository.create(
        session,
        owner_id=current_user.id,
        name=request.name,
        workload=request.workload.value if request.workload else None,
        budget=request.budget,
        components=components,
    )
    session.commit()
    return _to_build_response(build)


@router.post("/import", response_model=ImportBuildResponse)
def import_saved_builds(
    request: ImportBuildRequest,
    session: Session = Depends(get_session),
    current_user: CurrentUser = Depends(require_current_user),
) -> ImportBuildResponse:
    _ensure_user(session, current_user)
    imported: list[BuildResponse] = []
    skipped: list[ImportSkippedBuild] = []
    build_count = build_repository.count_for_owner(session, current_user.id)

    for index, raw_entry in enumerate(request.builds):
        name = raw_entry.get("name") if isinstance(raw_entry, dict) and isinstance(raw_entry.get("name"), str) else None
        try:
            entry = ImportBuildEntry.model_validate(raw_entry)
            if build_repository.get_for_import(session, current_user.id, entry.client_id) is not None:
                skipped.append(ImportSkippedBuild(index=index, name=entry.name, reason="already imported"))
                continue
            if build_count >= MAX_SAVED_BUILDS_PER_USER:
                skipped.append(ImportSkippedBuild(index=index, name=entry.name, reason="saved build limit reached"))
                continue
            components = _validated_components(session, entry.components)
        except (ValidationError, HTTPException) as error:
            if isinstance(error, ValidationError):
                reason = error.errors()[0]["msg"]
            else:
                reason = str(error.detail)
            skipped.append(ImportSkippedBuild(index=index, name=name, reason=reason))
            continue

        build = build_repository.create(
            session,
            owner_id=current_user.id,
            name=entry.name,
            workload=entry.workload.value if entry.workload else None,
            budget=entry.budget,
            components=components,
            source_client_id=entry.client_id,
        )
        imported.append(_to_build_response(build))
        build_count += 1

    session.commit()
    return ImportBuildResponse(imported=imported, skipped=skipped)


@router.get("/{build_id}", response_model=BuildResponse)
def get_saved_build(
    build_id: UUID,
    session: Session = Depends(get_session),
    current_user: CurrentUser = Depends(require_current_user),
) -> BuildResponse:
    _ensure_user(session, current_user)
    build = build_repository.get_for_owner(session, build_id, current_user.id)
    if build is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved build not found.")
    session.commit()
    return _to_build_response(build)


@router.put("/{build_id}", response_model=BuildResponse)
def update_saved_build(
    build_id: UUID,
    request: BuildUpdateRequest,
    session: Session = Depends(get_session),
    current_user: CurrentUser = Depends(require_current_user),
) -> BuildResponse:
    _ensure_user(session, current_user)
    build = build_repository.get_for_owner(session, build_id, current_user.id)
    if build is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved build not found.")
    if request.revision != build.revision:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Saved build was updated elsewhere.")
    components = _validated_components(session, request.components)
    build.name = request.name
    build.workload = request.workload.value if request.workload else None
    build.budget = request.budget
    build.revision += 1
    build_repository.replace_components(build, components)
    session.commit()
    return _to_build_response(build)


@router.delete("/{build_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_build(
    build_id: UUID,
    session: Session = Depends(get_session),
    current_user: CurrentUser = Depends(require_current_user),
) -> Response:
    _ensure_user(session, current_user)
    build = build_repository.get_for_owner(session, build_id, current_user.id)
    if build is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved build not found.")
    build_repository.delete(session, build)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
