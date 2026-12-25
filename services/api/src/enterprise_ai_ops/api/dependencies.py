from collections.abc import AsyncGenerator
from typing import cast
from uuid import UUID

from enterprise_ai_ops_security.identity import Principal, RequestIdentity
from enterprise_ai_ops_security.tenant_context import TenantContextProof
from fastapi import Header, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from enterprise_ai_ops.api.auth import TokenVerifier
from enterprise_ai_ops.api.config import Settings
from enterprise_ai_ops.api.errors import (
    AuthenticationError,
    InvalidRequestError,
    PolicyDeniedError,
)
from enterprise_ai_ops.api.repository import MembershipRepository


def _select_membership(principal: Principal, requested_tenant_id: str | None) -> RequestIdentity:
    if requested_tenant_id is not None:
        try:
            normalized_tenant_id = str(UUID(requested_tenant_id))
        except ValueError as exc:
            raise InvalidRequestError("X-Tenant-Id must be a UUID.") from exc
        try:
            tenant = principal.require_tenant(normalized_tenant_id)
        except PermissionError as exc:
            raise PolicyDeniedError() from exc
        return RequestIdentity(principal=principal, tenant=tenant)

    if not principal.memberships:
        raise PolicyDeniedError()
    if len(principal.memberships) != 1:
        raise InvalidRequestError("X-Tenant-Id is required when the actor has multiple tenants.")
    return RequestIdentity(principal=principal, tenant=next(iter(principal.memberships.values())))


def _record_request_identity(request: Request, identity: RequestIdentity) -> None:
    request.state.request_context.principal_issuer = identity.principal.issuer
    request.state.request_context.principal_subject = identity.principal.subject
    request.state.request_context.tenant_id = identity.tenant_id


async def get_request_identity(
    request: Request,
    authorization: str | None = Header(default=None),
    x_tenant_id: str | None = Header(default=None),
) -> AsyncGenerator[RequestIdentity, None]:
    verifier = cast(TokenVerifier, request.app.state.token_verifier)
    verified = verifier.verify(authorization)
    unit_repository = cast(
        MembershipRepository | None, request.app.state.unit_membership_repository
    )
    if unit_repository is not None:
        try:
            principal = await unit_repository.resolve_principal(verified.issuer, verified.subject)
        except KeyError as exc:
            raise PolicyDeniedError() from exc
        identity = _select_membership(principal, x_tenant_id)
        _record_request_identity(request, identity)
        yield identity
        return

    session_factory = cast(
        async_sessionmaker[AsyncSession] | None,
        request.app.state.database_session_factory,
    )
    if session_factory is None:
        raise AuthenticationError("Identity verification is unavailable.")

    session = session_factory()
    transaction = await session.begin()
    try:
        from enterprise_ai_ops.api.postgres_repository import PostgresMembershipRepository

        repository = PostgresMembershipRepository(session)
        try:
            principal = await repository.resolve_principal(verified.issuer, verified.subject)
        except LookupError as exc:
            raise PolicyDeniedError() from exc
        identity = _select_membership(principal, x_tenant_id)
        settings = cast(Settings, request.app.state.settings)
        proof = TenantContextProof.create(
            identity.tenant_id,
            settings.tenant_context_key.get_secret_value(),
        )
        await session.execute(
            text("SELECT set_config('app.tenant_context', :proof, true)"),
            {"proof": proof.serialize()},
        )
        request.state.database_session = session
        request.state.database_transaction = transaction
        _record_request_identity(request, identity)
        yield identity
    finally:
        if transaction.is_active:
            await transaction.rollback()
        await session.close()
