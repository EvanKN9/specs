from decimal import Decimal
from dataclasses import replace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.application.recommendation_tool import (
    RecommendationRequest,
    RecommendationToolArguments,
    recommend_build,
)
from backend.app.domain.recommendation import (
    RecommendationInfeasible,
    RecommendationPreferences,
    RecommendationService,
)
from backend.app.main import app
from backend.tests.test_recommendation import catalog


class FakeRepository:
    def __init__(self, components):
        self.components = components

    def list_all(self, session):
        return self.components


class FakeInfeasibleService:
    def recommend(self, components, preferences):
        raise RecommendationInfeasible("No complete compatible configuration fits the request.")


class FakeResultService:
    def __init__(self, result):
        self.result = result

    def recommend(self, components, preferences):
        return self.result


class FailingRepository:
    def list_all(self, session):
        raise RuntimeError("database password=should-not-leak")


class FailingService:
    def recommend(self, components, preferences):
        raise RuntimeError("internal service details=should-not-leak")


def valid_arguments() -> dict:
    return {
        "budget_usd": "1000.00",
        "workload": "gaming",
        "minimum_storage_gb": 1000,
        "wifi_preference": "any",
        "gaming_resolution": "1440p",
    }


def recommendation_fixture():
    components = catalog()
    for component in components:
        component.id = uuid4()
    recommendation = RecommendationService().recommend(
        components,
        # Keep this fixture independent from the tool's validation path.
        preferences=RecommendationPreferences(Decimal("1000.00"), "gaming", 1000, "any", "1440p"),
    )
    return components, recommendation


def test_recommend_build_returns_catalog_backed_deterministic_result() -> None:
    components, _ = recommendation_fixture()
    repository = FakeRepository(components)

    first = recommend_build(valid_arguments(), session=object(), repository=repository, service=RecommendationService())
    second = recommend_build(valid_arguments(), session=object(), repository=repository, service=RecommendationService())

    assert first.status == "compatible"
    assert first.model_dump() == second.model_dump()
    assert {component.id for component in first.selected_components} <= {component.id for component in components}
    assert first.compatibility is not None
    assert first.compatibility.status == "compatible"
    assert first.compatibility.rules
    assert Decimal(first.estimated_total_price_usd) <= Decimal("1000.00")


def test_recommend_build_returns_structured_invalid_arguments() -> None:
    result = recommend_build(
        {**valid_arguments(), "unexpected": True},
        session=object(),
        repository=FakeRepository(catalog()),
        service=RecommendationService(),
    )

    assert result.status == "invalid"
    assert result.error_code == "invalid_arguments"
    assert result.selected_components == []


def test_recommend_build_returns_structured_infeasibility() -> None:
    result = recommend_build(
        valid_arguments(),
        session=object(),
        repository=FakeRepository(catalog()),
        service=FakeInfeasibleService(),
    )

    assert result.status == "infeasible"
    assert result.error_code == "infeasible_recommendation"
    assert result.compatibility is None


def test_recommendation_tool_arguments_reuse_request_constraints() -> None:
    try:
        RecommendationToolArguments.model_validate(
            {"budget_usd": 0, "workload": "gaming", "gaming_resolution": "1440p"}
        )
        assert False, "expected budget validation failure"
    except ValueError as exc:
        assert "greater than 0" in str(exc)

    try:
        RecommendationToolArguments.model_validate({"budget_usd": 1000, "workload": "gaming"})
        assert False, "expected gaming resolution validation failure"
    except ValueError as exc:
        assert "gaming_resolution" in str(exc)


def test_endpoint_request_ignores_extra_fields_but_tool_arguments_reject_them() -> None:
    endpoint_request = RecommendationRequest.model_validate({**valid_arguments(), "unexpected": True})

    assert endpoint_request.budget_usd == Decimal("1000.00")
    with pytest.raises(ValidationError):
        RecommendationToolArguments.model_validate({**valid_arguments(), "unexpected": True})


def test_tool_rejects_boolean_numeric_arguments() -> None:
    with pytest.raises(ValidationError):
        RecommendationToolArguments.model_validate({**valid_arguments(), "budget_usd": True})
    with pytest.raises(ValidationError):
        RecommendationToolArguments.model_validate({**valid_arguments(), "minimum_storage_gb": True})


def test_tool_rejects_mismatched_recommendation_total() -> None:
    components, recommendation = recommendation_fixture()
    result = recommend_build(
        valid_arguments(),
        session=object(),
        repository=FakeRepository(components),
        service=FakeResultService(replace(recommendation, total_price=Decimal("999.99"))),
    )

    assert result.status == "invalid"
    assert result.error_code == "recommendation_integrity_error"


def test_tool_rejects_compatibility_evidence_for_unrelated_component() -> None:
    components, recommendation = recommendation_fixture()
    compatibility = replace(recommendation.compatibility, component_ids=[uuid4()])
    result = recommend_build(
        valid_arguments(),
        session=object(),
        repository=FakeRepository(components),
        service=FakeResultService(replace(recommendation, compatibility=compatibility)),
    )

    assert result.status == "invalid"
    assert result.error_code == "recommendation_integrity_error"


def test_tool_rejects_duplicate_category_selection() -> None:
    components, recommendation = recommendation_fixture()
    cpu = next(component for component in recommendation.components if component.category.value == "cpu")
    gpu = next(component for component in recommendation.components if component.category.value == "gpu")
    duplicate_selection = [cpu if component is gpu else component for component in recommendation.components]
    result = recommend_build(
        valid_arguments(),
        session=object(),
        repository=FakeRepository(components),
        service=FakeResultService(replace(recommendation, components=duplicate_selection)),
    )

    assert result.status == "invalid"
    assert result.error_code == "recommendation_integrity_error"


def test_tool_returns_generic_error_for_unexpected_repository_failure() -> None:
    result = recommend_build(valid_arguments(), session=object(), repository=FailingRepository())

    assert result.status == "error"
    assert result.error_code == "recommendation_unavailable"
    assert result.message == "The recommendation could not be produced."
    assert "password" not in result.model_dump_json()


def test_tool_returns_generic_error_for_unexpected_service_failure() -> None:
    components, _ = recommendation_fixture()
    result = recommend_build(
        valid_arguments(),
        session=object(),
        repository=FakeRepository(components),
        service=FailingService(),
    )

    assert result.status == "error"
    assert result.error_code == "recommendation_unavailable"
    assert "details" not in result.model_dump_json()


def test_recommendation_endpoint_keeps_original_openapi_request_schema_name() -> None:
    schema = app.openapi()

    request_schema = schema["paths"]["/api/v1/builds/recommend"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert request_schema == {"$ref": "#/components/schemas/RecommendationRequest"}
    assert "RecommendationToolArguments" not in schema["components"]["schemas"]
