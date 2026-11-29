"""Test-wide database isolation.

Set the URL before importing application modules so backend/.env can never
select a real database during pytest.  API requests additionally receive an
isolated SQLite session for every test.
"""

import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.db.base import Base
from backend.app.db.session import get_engine, get_session, get_session_factory
from backend.app.main import app


@pytest.fixture(autouse=True)
def isolate_api_database():
    """Route every FastAPI database dependency to a fresh in-memory SQLite DB."""
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    def override_session():
        with Session(engine) as session:
            yield session

    previous_overrides = dict(app.dependency_overrides)
    app.dependency_overrides[get_session] = override_session
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        engine.dispose()
        get_engine.cache_clear()
        get_session_factory.cache_clear()
