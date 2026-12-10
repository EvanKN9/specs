from copy import deepcopy
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.base import Base
from backend.app.models.component import Component, ComponentCategory
from backend.scripts.import_components import (
    DEMO_PRICING_PATH,
    SUPPLEMENTAL_DATASET_PATH,
    apply_demo_pricing,
    import_dataset,
    import_supplemental_dataset,
    load_json,
    validate_database_target,
)


def _dataset() -> dict:
    return {
        "_meta": {
            "version": "test",
            "license": "CC BY 4.0",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "attribution_required": "Test attribution",
        },
        "cpu": [
            {
                "id": "cpu-example",
                "vendor": "Example",
                "model": "Example CPU",
                "socket": "AM5",
                "source": "https://example.test/cpu",
                "last_verified": "2026-11-01",
            }
        ],
        "gpu": [],
        "motherboard": [],
        "ram": [],
        "storage": [],
        "psu": [],
        "case": [],
    }


def _catalog_sized_dataset() -> dict:
    """A complete 126-row source fixture without making tests depend on HTTP."""
    dataset = _dataset()
    dataset["cpu"] = []
    categories = ("cpu", "gpu", "motherboard", "ram", "storage", "psu", "case")
    for index in range(126):
        category = categories[index % len(categories)]
        dataset[category].append(
            {
                "id": f"{category}-{index}",
                "vendor": f"Vendor {index}",
                "model": f"Model {index}",
                "source": f"https://example.test/{category}/{index}",
                "last_verified": "2026-11-01",
            }
        )
    return dataset


def test_import_is_idempotent_and_preserves_source_metadata() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        first = import_dataset(_dataset(), session)
        second = import_dataset(_dataset(), session)

        rows = session.query(Component).all()

    assert first["created"] == 1
    assert first["updated"] == 0
    assert second["created"] == 0
    assert second["updated"] == 1
    assert len(rows) == 1
    assert rows[0].category is ComponentCategory.CPU
    assert rows[0].source_id == "cpu-example"
    assert rows[0].source_license == "CC BY 4.0"
    assert rows[0].price is None
    engine.dispose()


def test_supplemental_coolers_and_demo_prices_are_repeatable() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    cooler_fixture = load_json(SUPPLEMENTAL_DATASET_PATH)
    pricing_fixture = load_json(DEMO_PRICING_PATH)

    with Session(engine) as session:
        import_dataset(_dataset(), session)
        first_coolers = import_supplemental_dataset(cooler_fixture, session)
        first_pricing = apply_demo_pricing(pricing_fixture, session)
        second_coolers = import_supplemental_dataset(cooler_fixture, session)
        second_pricing = apply_demo_pricing(pricing_fixture, session)
        rows = session.scalars(select(Component)).all()

    coolers = [row for row in rows if row.category is ComponentCategory.CPU_COOLER]
    assert first_coolers == {"created": 6, "updated": 0, "total": 6}
    assert second_coolers == {"created": 0, "updated": 6, "total": 6}
    assert first_pricing["priced"] == second_pricing["priced"] == 7
    assert first_pricing["unpriced"] == second_pricing["unpriced"] == []
    assert len(coolers) == 6
    assert all(row.price_is_illustrative for row in rows)
    assert all(row.price_source == pricing_fixture["price_source"] for row in rows)
    assert all(row.specifications["height_mm"] > 0 for row in coolers)
    assert all(row.specifications["socket_support"] for row in coolers)
    engine.dispose()


def test_full_catalog_import_uses_132_unique_stable_ids_across_fresh_databases() -> None:
    dataset = _catalog_sized_dataset()
    coolers = load_json(SUPPLEMENTAL_DATASET_PATH)
    imported_ids: list[set] = []

    for _ in range(2):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            import_dataset(dataset, session)
            import_supplemental_dataset(coolers, session)
            rows = session.scalars(select(Component)).all()
            imported_ids.append({row.id for row in rows})
        engine.dispose()

    assert len(imported_ids[0]) == 132
    assert imported_ids[0] == imported_ids[1]


def test_rerun_updates_an_existing_random_id_without_creating_a_duplicate() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    random_id = uuid4()
    with Session(engine) as session:
        existing = Component(
            id=random_id,
            category=ComponentCategory.CPU,
            manufacturer="Old vendor",
            model_name="Old model",
            specifications={},
            source_name="TechFuelHQ PC Builder Parts Dataset",
            source_id="cpu-example",
        )
        session.add(existing)
        session.commit()

        summary = import_dataset(_dataset(), session)
        rows = session.scalars(select(Component)).all()

    assert summary["created"] == 0
    assert summary["updated"] == 1
    assert len(rows) == 1
    assert rows[0].id == random_id
    assert rows[0].manufacturer == "Example"
    engine.dispose()


def test_import_fails_loudly_for_missing_or_duplicate_source_keys() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    missing_id = _dataset()
    missing_id["cpu"][0]["id"] = ""
    duplicate_id = deepcopy(_dataset())
    duplicate_id["cpu"].append(deepcopy(duplicate_id["cpu"][0]))

    with Session(engine) as session:
        with pytest.raises(ValueError, match="Missing stable import key"):
            import_dataset(missing_id, session)
        with pytest.raises(ValueError, match="Duplicate stable import key"):
            import_dataset(duplicate_id, session)
    engine.dispose()


def test_import_target_allows_only_local_or_supabase_session_pooler() -> None:
    validate_database_target("postgresql+psycopg://user:password@localhost:5432/specs_dev")
    validate_database_target(
        "postgresql+psycopg://user:password@localhost:5432/specs_integration_dev"
    )
    validate_database_target(
        "postgresql+psycopg://user:password@aws-0-us-west-2.pooler.supabase.com:5432/postgres"
    )

    with pytest.raises(RuntimeError, match="Session pooler"):
        validate_database_target("postgresql+psycopg://user:password@localhost:5432/postgres")
    with pytest.raises(RuntimeError, match="Session pooler"):
        validate_database_target(
            "postgresql+psycopg://user:password@aws-0-us-west-2.pooler.supabase.com:6543/postgres"
        )
