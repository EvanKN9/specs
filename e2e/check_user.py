"""Read only the current test user's row, without printing identity or configuration."""

import json
import sys
from uuid import UUID
from urllib.parse import urlsplit

from sqlalchemy import create_engine, text

from backend.app.config import Settings


def main() -> None:
    engine = None
    try:
        user_id = str(UUID(json.load(sys.stdin)["user_id"]))
        settings = Settings.from_environment()
        engine = create_engine(settings.database_url, echo=False)
        with engine.connect() as connection:
            exists = connection.execute(
                text("SELECT EXISTS (SELECT 1 FROM users WHERE id = :user_id)"),
                {"user_id": user_id},
            ).scalar_one()
        project_url = settings.supabase_url or ""
        print(json.dumps({
            "userRowExists": bool(exists),
            "backendProjectHost": urlsplit(project_url).hostname,
            "audience": settings.supabase_jwt_audience,
            "issuerDerivedCorrectly": settings.supabase_issuer == f"{project_url}/auth/v1",
            "jwksDerivedCorrectly": settings.supabase_jwks_url == f"{project_url}/auth/v1/.well-known/jwks.json",
        }))
    except Exception:
        print(json.dumps({"error": "Read-only test-user row check failed."}))
        sys.exit(1)
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
