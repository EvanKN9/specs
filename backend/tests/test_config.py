import pytest

from backend.app.config import Settings, normalize_database_url
from backend.app.db.session import get_database_url


@pytest.mark.parametrize(
    ("raw_url", "expected_url"),
    [
        ("postgresql://user:password@example.test:5432/specs", "postgresql+psycopg://user:password@example.test:5432/specs"),
        ("postgres://user:password@example.test:5432/specs", "postgresql+psycopg://user:password@example.test:5432/specs"),
        ("postgresql+psycopg://user:password@example.test:5432/specs", "postgresql+psycopg://user:password@example.test:5432/specs"),
        ("sqlite+pysqlite:///:memory:", "sqlite+pysqlite:///:memory:"),
    ],
)
def test_normalize_database_url_uses_psycopg3_for_postgres_urls(raw_url: str, expected_url: str) -> None:
    assert normalize_database_url(raw_url) == expected_url


def test_settings_and_database_session_use_the_same_normalized_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://user:password@example.test:5432/specs")

    settings = Settings.from_environment()

    assert settings.database_url == "postgresql+psycopg://user:password@example.test:5432/specs"
    assert get_database_url(settings) == settings.database_url
