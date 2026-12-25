from dataclasses import dataclass
from typing import Any, Protocol

import jwt
from jwt import InvalidTokenError, PyJWKClient, PyJWKClientError

from enterprise_ai_ops.api.config import Settings
from enterprise_ai_ops.api.errors import AuthenticationError


@dataclass(frozen=True, slots=True)
class VerifiedToken:
    issuer: str
    subject: str


class TokenVerifier(Protocol):
    def verify(self, authorization: str | None) -> VerifiedToken: ...


class JwtBearerVerifier:
    required_claims = ("exp", "iss", "aud", "sub")

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._jwk_client = (
            PyJWKClient(settings.oidc_jwks_uri, cache_keys=True) if settings.oidc_jwks_uri else None
        )

    def verify(self, authorization: str | None) -> VerifiedToken:
        if authorization is None:
            raise AuthenticationError()
        scheme, separator, encoded = authorization.partition(" ")
        if not separator or scheme.lower() != "bearer" or not encoded.strip():
            raise AuthenticationError()

        try:
            claims = self._decode(encoded.strip())
        except (InvalidTokenError, PyJWKClientError) as exc:
            raise AuthenticationError() from exc

        issuer = claims.get("iss")
        subject = claims.get("sub")
        if not isinstance(issuer, str) or not issuer or not isinstance(subject, str) or not subject:
            raise AuthenticationError()
        return VerifiedToken(issuer=issuer, subject=subject)

    def _decode(self, encoded: str) -> dict[str, Any]:
        if self._settings.is_local_authentication:
            secret = self._settings.jwt_secret_key
            if secret is None:
                raise AuthenticationError()
            return jwt.decode(
                encoded,
                secret.get_secret_value(),
                algorithms=["HS256"],
                audience=self._settings.jwt_local_audience,
                issuer=self._settings.jwt_local_issuer,
                options={"require": list(self.required_claims)},
            )

        if self._jwk_client is None:
            raise AuthenticationError()
        signing_key = self._jwk_client.get_signing_key_from_jwt(encoded)
        return jwt.decode(
            encoded,
            signing_key.key,
            algorithms=["RS256", "RS384", "RS512", "ES256", "ES384", "ES512"],
            audience=self._settings.oidc_audience,
            issuer=self._settings.oidc_issuer,
            options={"require": list(self.required_claims)},
        )


def create_token_verifier(settings: Settings) -> TokenVerifier:
    return JwtBearerVerifier(settings)
