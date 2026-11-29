from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.application.recommendation_tool import (
    RecommendationRequest,
    RecommendationToolArguments,
    recommend_build,
)
from backend.app.domain.recommendation import RecommendationInfeasible, RecommendationService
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


def valid_arguments() -> dict:
    return {
        "budget_usd": "1000.00",
        "workload": "gaming",
        "minimum_storage_gb": 1000,
        "wifi_preference": "any",
        "gaming_resolution": "1440p",
    }


def test_recommend_build_returns_catalog_backed_deterministic_result() -> None:
    components = catalog()
    for component in components:
        component.id = uuid4()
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


def test_recommendation_endpoint_keeps_original_openapi_request_schema_name() -> None:
    schema = app.openapi()

    request_schema = schema["paths"]["/api/v1/builds/recommend"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert request_schema == {"$ref": "#/components/schemas/RecommendationRequest"}
    assert "RecommendationToolArguments" not in schema["components"]["schemas"]
