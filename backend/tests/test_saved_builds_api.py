from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies import CurrentUser, require_current_user
from backend.app.db.base import Base
from backend.app.db.session import get_session
from backend.app.main import app
from backend.app.models.build import Build
from backend.app.models.component import Component, ComponentCategory
from backend.app.models.user import User


@pytest.fixture
def saved_build_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    component_ids = {"cpu": uuid4(), "gpu": uuid4()}
    with Session(engine) as session:
        session.add_all(
            [
                Component(
                    id=component_ids["cpu"],
                    category=ComponentCategory.CPU,
                    manufacturer="Fixture",
                    model_name="CPU",
                    specifications={},
                    source_name="saved-build-test",
                    source_id="cpu",
                ),
                Component(
                    id=component_ids["gpu"],
                    category=ComponentCategory.GPU,
                    manufacturer="Fixture",
                    model_name="GPU",
                    specifications={},
                    source_name="saved-build-test",
                    source_id="gpu",
                ),
            ]
        )
        session.commit()

    user = CurrentUser(id=uuid4(), email="first@example.test")

    def override_session():
        with Session(engine) as session:
            yield session

    def override_user() -> CurrentUser:
        return user

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[require_current_user] = override_user
    try:
        yield TestClient(app), engine, component_ids, lambda new_user: app.dependency_overrides.__setitem__(
            require_current_user, lambda: new_user
        )
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _create(client: TestClient, component_ids: dict[str, UUID], name: str = "My build") -> dict:
    response = client.post(
        "/api/v1/builds",
        json={"name": name, "components": {"cpu": str(component_ids["cpu"])}},
    )
    assert response.status_code == 201
    return response.json()


def test_create_list_and_get_saved_build(saved_build_client) -> None:
    client, _, component_ids, _ = saved_build_client

    created = _create(client, component_ids)
    listed = client.get("/api/v1/builds")
    fetched = client.get(f"/api/v1/builds/{created['id']}")

    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["components"]["cpu"]["id"] == str(component_ids["cpu"])
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "My build"


def test_saved_builds_are_isolated_by_owner(saved_build_client) -> None:
    client, _, component_ids, set_user = saved_build_client
    created = _create(client, component_ids)

    set_user(CurrentUser(id=uuid4(), email="second@example.test"))

    assert client.get("/api/v1/builds").json() == []
    assert client.get(f"/api/v1/builds/{created['id']}").status_code == 404
    assert client.delete(f"/api/v1/builds/{created['id']}").status_code == 404


def test_update_requires_current_revision_and_delete_hard_deletes(saved_build_client) -> None:
    client, _, component_ids, _ = saved_build_client
    created = _create(client, component_ids)

    updated = client.put(
        f"/api/v1/builds/{created['id']}",
        json={
            "name": "Updated build",
            "revision": created["revision"],
            "components": {"gpu": str(component_ids["gpu"])},
        },
    )
    stale = client.put(
        f"/api/v1/builds/{created['id']}",
        json={"name": "Stale build", "revision": created["revision"], "components": {}},
    )
    deleted = client.delete(f"/api/v1/builds/{created['id']}")

    assert updated.status_code == 200
    assert updated.json()["revision"] == 2
    assert set(updated.json()["components"]) == {"gpu"}
    assert stale.status_code == 409
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/builds/{created['id']}").status_code == 404


def test_saved_build_rejects_missing_or_wrong_category_components(saved_build_client) -> None:
    client, _, component_ids, _ = saved_build_client

    missing = client.post(
        "/api/v1/builds",
        json={"name": "Missing", "components": {"cpu": str(uuid4())}},
    )
    wrong_category = client.post(
        "/api/v1/builds",
        json={"name": "Wrong", "components": {"cpu": str(component_ids["gpu"])}},
    )

    assert missing.status_code == 422
    assert wrong_category.status_code == 422


def test_import_is_partial_and_idempotent(saved_build_client) -> None:
    client, _, component_ids, _ = saved_build_client
    payload = {
        "builds": [
            {"client_id": "device-build-1", "name": "Import me", "components": {"cpu": str(component_ids["cpu"])}},
            {"client_id": "device-build-2", "name": "Bad component", "components": {"gpu": str(uuid4())}},
        ]
    }

    first = client.post("/api/v1/builds/import", json=payload)
    second = client.post("/api/v1/builds/import", json=payload)

    assert first.status_code == 200
    assert len(first.json()["imported"]) == 1
    assert first.json()["skipped"][0]["index"] == 1
    assert second.status_code == 200
    assert second.json()["skipped"][0]["reason"] == "already imported"


def test_import_rejects_more_than_fifty_builds(saved_build_client) -> None:
    client, _, component_ids, _ = saved_build_client
    payload = {
        "builds": [
            {
                "client_id": f"device-build-{index}",
                "name": f"Build {index}",
                "components": {"cpu": str(component_ids["cpu"])},
            }
            for index in range(51)
        ]
    }

    response = client.post("/api/v1/builds/import", json=payload)

    assert response.status_code == 422


def test_saved_build_cap_is_enforced(saved_build_client) -> None:
    client, engine, component_ids, _ = saved_build_client
    # The list request lazily created the current user. Retrieve that owner directly
    # so the cap can be seeded without making 100 API calls.
    assert client.get("/api/v1/builds").status_code == 200
    with Session(engine) as session:
        owner = session.query(User).one()
        session.add_all([Build(owner_id=owner.id, name=f"Build {index}") for index in range(100)])
        session.commit()

    response = client.post(
        "/api/v1/builds",
        json={"name": "Over limit", "components": {"cpu": str(component_ids["cpu"])}},
    )

    assert response.status_code == 409


def test_logged_out_saved_build_request_returns_401() -> None:
    response = TestClient(app).get("/api/v1/builds")

    assert response.status_code == 401
