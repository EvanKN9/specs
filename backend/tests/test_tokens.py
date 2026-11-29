from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from jwt import PyJWKClient
from jwt.algorithms import RSAAlgorithm

from backend.app.api import dependencies
from backend.app.api.dependencies import CurrentUser, require_current_user
from backend.app.config import Settings
from backend.app.security.tokens import SupabaseTokenVerifier, TokenVerificationError


PROJECT_URL = "https://project-ref.supabase.co"
ISSUER = f"{PROJECT_URL}/auth/v1"
AUDIENCE = "authenticated"


@pytest.fixture
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        app_name="Test API",
        api_v1_prefix="/api/v1",
        frontend_origins=[],
        database_url="sqlite+pysqlite:///:memory:",
        supabase_url=PROJECT_URL,
        supabase_jwt_audience=AUDIENCE,
    )


def mint_token(private_key, **overrides: object) -> str:
    claims: dict[str, object] = {
        "sub": str(uuid4()),
        "email": "user@example.test",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "test-key"})


class StaticJwkClient:
    def __init__(self, public_key) -> None:
        self.public_key = public_key
        self.calls = 0

    def get_signing_key_from_jwt(self, token: str):
        self.calls += 1
        return SimpleNamespace(key=self.public_key)


def test_verifier_accepts_a_valid_rsa_token_without_network(signing_key, settings: Settings) -> None:
    key_client = StaticJwkClient(signing_key.public_key())

    claims = SupabaseTokenVerifier(settings, key_client).verify(mint_token(signing_key))

    assert claims["iss"] == ISSUER
    assert key_client.calls == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        {"iss": "https://other-project.supabase.co/auth/v1"},
        {"aud": "other-audience"},
        {"sub": ""},
    ],
)
def test_verifier_rejects_invalid_claims(signing_key, settings: Settings, overrides: dict[str, object]) -> None:
    verifier = SupabaseTokenVerifier(settings, StaticJwkClient(signing_key.public_key()))

    with pytest.raises(TokenVerificationError):
        verifier.verify(mint_token(signing_key, **overrides))


def test_verifier_rejects_a_bad_signature(signing_key, settings: Settings) -> None:
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = SupabaseTokenVerifier(settings, StaticJwkClient(signing_key.public_key()))

    with pytest.raises(TokenVerificationError):
        verifier.verify(mint_token(other_key))


def test_pyjwk_client_refetches_for_an_unknown_kid_without_network(monkeypatch, signing_key) -> None:
    token = mint_token(signing_key)
    expected_jwk = json.loads(RSAAlgorithm.to_jwk(signing_key.public_key()))
    expected_jwk.update({"kid": "test-key", "use": "sig", "alg": "RS256"})
    old_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    stale_jwk = json.loads(RSAAlgorithm.to_jwk(old_key.public_key()))
    stale_jwk.update({"kid": "stale-key", "use": "sig", "alg": "RS256"})
    responses = iter([{"keys": [stale_jwk]}, {"keys": [expected_jwk]}])
    client = PyJWKClient(f"{PROJECT_URL}/auth/v1/.well-known/jwks.json", cache_keys=True, cache_jwk_set=True)
    fetch_calls = 0

    def fetch_data():
        nonlocal fetch_calls
        fetch_calls += 1
        return next(responses)

    monkeypatch.setattr(client, "fetch_data", fetch_data)

    signing_jwk = client.get_signing_key_from_jwt(token)

    assert signing_jwk.key_id == "test-key"
    assert fetch_calls == 2


def test_protected_dependency_returns_only_current_user(monkeypatch) -> None:
    user_id = uuid4()
    test_app = FastAPI()

    @test_app.get("/protected")
    def protected(user: CurrentUser = Depends(require_current_user)) -> dict[str, str | None]:
        return {"id": str(user.id), "email": user.email}

    monkeypatch.setattr(
        dependencies,
        "verify_supabase_token",
        lambda token, settings: {"sub": str(user_id), "email": "user@example.test", "ignored": "claim"},
    )

    response = TestClient(test_app).get("/protected", headers={"Authorization": "Bearer test-token"})

    assert response.status_code == 200
    assert response.json() == {"id": str(user_id), "email": "user@example.test"}


@pytest.mark.parametrize("authorization", [None, "Basic test-token", "Bearer "])
def test_protected_dependency_returns_401_for_missing_or_invalid_authorization(authorization: str | None) -> None:
    test_app = FastAPI()

    @test_app.get("/protected")
    def protected(user: CurrentUser = Depends(require_current_user)) -> dict[str, str]:
        return {"id": str(user.id)}

    headers = {"Authorization": authorization} if authorization is not None else {}
    response = TestClient(test_app).get("/protected", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
