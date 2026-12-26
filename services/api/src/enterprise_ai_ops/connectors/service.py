from collections.abc import Mapping
from uuid import UUID

from enterprise_ai_ops.connectors.adapters import (
    ConnectorAdapter,
    validate_connector_create,
)
from enterprise_ai_ops.connectors.contracts import (
    CapabilityRecord,
    ConnectorCreate,
    ConnectorRecord,
    ConnectorStatus,
    DiscoveryRunRecord,
    ExecutionTargetRecord,
    Operation,
    ReviewRequest,
    TargetOnboardingRequest,
    VerificationStatus,
)
from enterprise_ai_ops.connectors.discovery import (
    canonical_discovery,
    canonical_fingerprint,
    next_manifest_version,
    normalize_discovery,
)
from enterprise_ai_ops.connectors.repository import ConnectorRepository


class ConnectorConflictError(ValueError):
    pass


class ConnectorNotFoundError(LookupError):
    pass


class ConnectorService:
    def __init__(
        self,
        repository: ConnectorRepository,
        adapters: Mapping[str, ConnectorAdapter],
    ) -> None:
        self._repository = repository
        self._adapters = adapters

    async def create(self, request: ConnectorCreate) -> ConnectorRecord:
        validate_connector_create(request, self._adapters)
        return await self._repository.create_connector(request)

    async def discover(self, connector_id: UUID) -> DiscoveryRunRecord:
        connector = await self._repository.lock_connector(connector_id)
        if connector is None:
            raise ConnectorNotFoundError("connector was not found")
        if connector.status is not ConnectorStatus.ACTIVE:
            raise ConnectorConflictError("connector is disabled")
        adapter = self._adapters.get(connector.adapter_key)
        if adapter is None:
            raise ConnectorConflictError("connector adapter is not registered")

        run = await self._repository.start_discovery(connector_id)
        try:
            discovered = await adapter.discover(connector)
            target_keys = [target.key for target in discovered.targets]
            if len(target_keys) > 100:
                raise ValueError("discovery exceeds the 100-target fan-out limit")
            if len(target_keys) != len(set(target_keys)):
                raise ValueError("discovery returned duplicate target keys")
            capabilities = normalize_discovery(discovered)
            fingerprint = canonical_fingerprint(discovered)
            source_document = canonical_discovery(discovered)
        except (PermissionError, ValueError, TypeError) as exc:
            return await self._repository.fail_discovery(run.id, str(exc))

        previous = await self._repository.latest_manifest(connector_id)
        version = next_manifest_version(
            previous.version if previous is not None else None,
            previous.fingerprint if previous is not None else None,
            fingerprint,
        )
        if previous is not None and previous.fingerprint == fingerprint:
            return await self._repository.complete_discovery(
                run.id,
                previous.id,
                fingerprint,
                version,
            )

        manifest = await self._repository.create_manifest(
            connector_id,
            version,
            fingerprint,
            source_document,
        )
        await self._repository.replace_targets(connector_id, discovered.targets)
        await self._repository.insert_capabilities(
            connector_id,
            manifest.id,
            capabilities,
        )
        return await self._repository.complete_discovery(
            run.id,
            manifest.id,
            fingerprint,
            version,
        )

    async def targets(self, connector_id: UUID) -> list[ExecutionTargetRecord]:
        connector = await self._repository.get_connector(connector_id)
        if connector is None:
            raise ConnectorNotFoundError("connector was not found")
        return await self._repository.list_targets(connector_id)

    async def list_connectors(self) -> list[ConnectorRecord]:
        return await self._repository.list_connectors()

    async def onboard_target(
        self,
        connector_id: UUID,
        target_id: UUID,
        request: TargetOnboardingRequest,
        reviewed_by: str,
    ) -> ExecutionTargetRecord:
        connector = await self._repository.get_connector(connector_id)
        if connector is None:
            raise ConnectorNotFoundError("connector was not found")
        target = await self._repository.get_target(connector_id, target_id, lock=True)
        if target is None:
            raise ConnectorNotFoundError("target was not found")
        if (
            connector.simulation
            and request.credential_ref is not None
            and not (request.credential_ref.startswith("secret-manager://simulation/"))
        ):
            raise ConnectorConflictError(
                "simulation targets require a secret-manager://simulation/ credential reference"
            )
        onboarded = await self._repository.onboard_target(
            connector_id,
            target_id,
            request,
            reviewed_by,
        )
        if onboarded is None:
            raise ConnectorNotFoundError("target was not found")
        return onboarded

    async def capabilities(self, connector_id: UUID | None) -> list[CapabilityRecord]:
        return await self._repository.list_capabilities(connector_id)

    async def review(
        self,
        capability_id: UUID,
        request: ReviewRequest,
        reviewed_by: str,
    ) -> CapabilityRecord:
        current = await self._repository.get_current_capability(capability_id)
        if current is None:
            raise ConnectorNotFoundError("current capability was not found")
        verification = (
            VerificationStatus.APPROVED if request.approved else VerificationStatus.REJECTED
        )
        enabled = request.approved and current.operation is Operation.READ
        reviewed = await self._repository.review_capability(
            capability_id,
            verification_status=verification,
            enabled=enabled,
            semantic_class=request.semantic_class or current.semantic_class,
            domain=request.domain or current.domain,
            reviewed_by=reviewed_by,
        )
        if reviewed is None:
            raise ConnectorNotFoundError("current capability was not found")
        return reviewed
