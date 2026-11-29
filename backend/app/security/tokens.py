"""Supabase asymmetric JWT verification boundary."""

from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError, PyJWKClientError

from ..config import Settings


class TokenVerificationError(ValueError):
    """Raised when an access token cannot be trusted."""


class SupabaseTokenVerifier:
    """Verify Supabase access tokens using the project's published JWKS."""

    def __init__(self, settings: Settings, jwk_client: PyJWKClient | None = None) -> None:
        self.issuer = settings.supabase_issuer
        self.audience = settings.supabase_jwt_audience
        self.jwk_client = jwk_client or PyJWKClient(
            settings.supabase_jwks_url,
            cache_keys=True,
            cache_jwk_set=True,
        )

    def verify(self, token: str) -> dict[str, Any]:
        """Validate signature, issuer, audience, expiry, and subject."""
        try:
            signing_key = self.jwk_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except (InvalidTokenError, PyJWKClientError, ValueError) as error:
            raise TokenVerificationError("Invalid or expired access token.") from error
        if not isinstance(claims.get("sub"), str) or not claims["sub"]:
            raise TokenVerificationError("Invalid or expired access token.")
        return claims


@lru_cache(maxsize=8)
def _get_verifier(supabase_url: str, audience: str) -> SupabaseTokenVerifier:
    settings = Settings(
        app_name="SPECS API",
        api_v1_prefix="/api/v1",
        frontend_origins=[],
        database_url=None,
        supabase_url=supabase_url,
        supabase_jwt_audience=audience,
    )
    return SupabaseTokenVerifier(settings)


def verify_supabase_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify a token with a cached verifier for the configured Supabase project."""
    if not settings.supabase_url:
        raise TokenVerificationError("Token verification is not configured.")
    return _get_verifier(settings.supabase_url, settings.supabase_jwt_audience).verify(token)
