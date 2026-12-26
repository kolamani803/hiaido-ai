import sys
import time
import unittest
from pathlib import Path
from secrets import token_hex
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "security-common" / "src"))

from enterprise_ai_ops.api.auth import JwtBearerVerifier  # noqa: E402
from enterprise_ai_ops.api.config import Environment, Settings  # noqa: E402
from enterprise_ai_ops.api.main import create_app  # noqa: E402
from enterprise_ai_ops.api.repository import (  # noqa: E402
    InMemoryMembershipRepository,
)
from enterprise_ai_ops_security.identity import (  # noqa: E402
    Principal,
    Role,
    TenantMembership,
)

TENANT_A = "00000000-0000-4000-8000-00000000000a"
TENANT_B = "00000000-0000-4000-8000-00000000000b"
ISSUER = "unit-test-issuer"
AUDIENCE = "unit-test-api"
SIGNING_KEY = token_hex(32)


def _settings() -> Settings:
    return Settings(
        environment=Environment.TEST,
        database_url="postgresql+asyncpg://unused:unused@127.0.0.1/unused",
        jwt_secret_key=SIGNING_KEY,
        jwt_local_issuer=ISSUER,
        jwt_local_audience=AUDIENCE,
        tenant_context_key=SIGNING_KEY,
    )


def _token(
    *,
    subject: str = "actor-1",
    roles: list[str] | None = None,
    omitted_claims: frozenset[str] = frozenset(),
    expires_at: int | None = None,
) -> str:
    claims: dict[str, object] = {
        "iss": ISSUER,
        "sub": subject,
        "aud": AUDIENCE,
        "exp": expires_at if expires_at is not None else int(time.time()) + 300,
    }
    for claim in omitted_claims:
        del claims[claim]
    if roles is not None:
        claims["roles"] = roles
    return jwt.encode(claims, SIGNING_KEY, algorithm="HS256")


def _repository(principal: Principal) -> InMemoryMembershipRepository:
    return InMemoryMembershipRepository({(principal.issuer, principal.subject): principal})


class AuthenticationConfigurationTests(unittest.TestCase):
    def test_development_and_test_require_external_secret(self) -> None:
        with self.assertRaises(ValidationError):
            Settings(
                _env_file=None,
                environment=Environment.TEST,
                database_url="postgresql+asyncpg://unused:unused@127.0.0.1/unused",
            )

    def test_production_requires_oidc_configuration(self) -> None:
        with self.assertRaises(ValidationError):
            Settings(
                environment=Environment.PRODUCTION,
                database_url="postgresql+asyncpg://unused:unused@127.0.0.1/unused",
            )

    def test_production_does_not_accept_local_secret_as_oidc(self) -> None:
        with self.assertRaises(ValidationError):
            Settings(
                environment=Environment.PRODUCTION,
                database_url="postgresql+asyncpg://unused:unused@127.0.0.1/unused",
                jwt_secret_key=SIGNING_KEY,
            )

    def test_production_decode_requires_security_claims(self) -> None:
        settings = Settings(
            environment=Environment.PRODUCTION,
            database_url="postgresql+asyncpg://unused:unused@127.0.0.1/unused",
            oidc_issuer=ISSUER,
            oidc_audience=AUDIENCE,
            oidc_jwks_uri="https://issuer.invalid/.well-known/jwks.json",
            tenant_context_key=SIGNING_KEY,
        )
        with (
            patch("enterprise_ai_ops.api.auth.PyJWKClient") as jwk_client_type,
            patch("enterprise_ai_ops.api.auth.jwt.decode") as decode,
        ):
            jwk_client_type.return_value.get_signing_key_from_jwt.return_value.key = "public-key"
            decode.return_value = {
                "iss": ISSUER,
                "sub": "actor-1",
                "aud": AUDIENCE,
                "exp": int(time.time()) + 300,
            }

            JwtBearerVerifier(settings).verify("Bearer encoded-token")

        self.assertEqual(
            decode.call_args.kwargs["options"]["require"],
            ["exp", "iss", "aud", "sub"],
        )


class AuthenticationRouteTests(unittest.TestCase):
    def client_for(
        self, memberships: tuple[TenantMembership, ...], *, subject: str = "actor-1"
    ) -> TestClient:
        principal = Principal(
            issuer=ISSUER,
            subject=subject,
            memberships={membership.tenant_id: membership for membership in memberships},
        )
        return TestClient(
            create_app(
                _settings(),
                unit_membership_repository=_repository(principal),
                ready_check=self._ready,
            )
        )

    async def _ready(self) -> None:
        return None

    def test_single_membership_is_selected_without_header(self) -> None:
        membership = TenantMembership(TENANT_A, frozenset({Role.VIEWER}))
        response = self.client_for((membership,)).get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {_token()}"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["selected_tenant_id"], TENANT_A)
        self.assertEqual(response.json()["roles"], [Role.VIEWER.value])

    def test_multiple_memberships_require_explicit_authorized_selection(self) -> None:
        client = self.client_for(
            (
                TenantMembership(TENANT_A, frozenset({Role.VIEWER})),
                TenantMembership(TENANT_B, frozenset({Role.OPERATOR})),
            )
        )
        authorization = {"Authorization": f"Bearer {_token()}"}

        ambiguous = client.get("/api/v1/auth/me", headers=authorization)
        selected = client.get(
            "/api/v1/auth/me",
            headers={**authorization, "X-Tenant-Id": TENANT_B},
        )

        self.assertEqual(ambiguous.status_code, 400)
        self.assertEqual(selected.status_code, 200)
        self.assertEqual(selected.json()["selected_tenant_id"], TENANT_B)

    def test_request_header_cannot_establish_membership(self) -> None:
        client = self.client_for((TenantMembership(TENANT_A, frozenset({Role.VIEWER})),))
        response = client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": f"Bearer {_token()}",
                "X-Tenant-Id": TENANT_B,
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "policy_denied")

    def test_token_role_claims_do_not_grant_database_roles(self) -> None:
        client = self.client_for((TenantMembership(TENANT_A, frozenset({Role.VIEWER})),))
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": (f"Bearer {_token(roles=['tenant_admin', 'approver'])}")},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["roles"], [Role.VIEWER.value])

    def test_invalid_token_is_rfc9457_problem(self) -> None:
        response = self.client_for((TenantMembership(TENANT_A, frozenset({Role.VIEWER})),)).get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not-a-jwt"},
        )

        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.headers["content-type"].startswith("application/problem+json"))
        self.assertEqual(response.json()["code"], "unauthenticated")
        self.assertEqual(response.json()["status"], 401)
        self.assertIn("correlationId", response.json())

    def test_required_jwt_claims_are_enforced(self) -> None:
        client = self.client_for((TenantMembership(TENANT_A, frozenset({Role.VIEWER})),))

        for claim in ("exp", "iss", "aud", "sub"):
            with self.subTest(claim=claim):
                response = client.get(
                    "/api/v1/auth/me",
                    headers={
                        "Authorization": (f"Bearer {_token(omitted_claims=frozenset({claim}))}")
                    },
                )
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json()["code"], "unauthenticated")

    def test_expired_jwt_is_rejected(self) -> None:
        response = self.client_for((TenantMembership(TENANT_A, frozenset({Role.VIEWER})),)).get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {_token(expires_at=int(time.time()) - 1)}"},
        )

        self.assertEqual(response.status_code, 401)

    def test_health_endpoints_are_unauthenticated(self) -> None:
        client = self.client_for((TenantMembership(TENANT_A, frozenset({Role.VIEWER})),))

        self.assertEqual(client.get("/health/live").json(), {"status": "ok"})
        self.assertEqual(client.get("/health/ready").json(), {"status": "ready"})

    def test_public_demo_session_is_available_only_in_preview(self) -> None:
        preview_settings = _settings().model_copy(update={"environment": Environment.PREVIEW})
        preview = TestClient(
            create_app(
                preview_settings,
                unit_membership_repository=InMemoryMembershipRepository({}),
                ready_check=self._ready,
            )
        )

        response = preview.get("/api/v1/demo/session")

        self.assertEqual(response.status_code, 200)
        session = response.json()
        self.assertTrue(session["simulation_only"])
        self.assertEqual(session["tenant_id"], "c68f110a-94da-5bef-a0a4-93640e1820ff")
        requester = jwt.decode(
            session["requester_token"],
            SIGNING_KEY,
            algorithms=["HS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
        )
        approver = jwt.decode(
            session["approver_token"],
            SIGNING_KEY,
            algorithms=["HS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
        )
        self.assertEqual(requester["sub"], "demo-operator")
        self.assertEqual(approver["sub"], "demo-approver")
        self.assertNotEqual(session["requester_token"], session["approver_token"])

        non_preview = self.client_for((TenantMembership(TENANT_A, frozenset({Role.VIEWER})),))
        self.assertEqual(non_preview.get("/api/v1/demo/session").status_code, 404)


if __name__ == "__main__":
    unittest.main()
