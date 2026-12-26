import json
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_ai_ops.connectors.contracts import (
    AdapterTarget,
    CapabilityManifestRecord,
    CapabilityRecord,
    ConnectorCreate,
    ConnectorRecord,
    DiscoveryRunRecord,
    ExecutionTargetRecord,
    JsonObject,
    NormalizedCapability,
    TargetOnboardingRequest,
    VerificationStatus,
)


class ConnectorRepository(Protocol):
    async def create_connector(self, request: ConnectorCreate) -> ConnectorRecord: ...

    async def get_connector(self, connector_id: UUID) -> ConnectorRecord | None: ...

    async def list_connectors(self) -> list[ConnectorRecord]: ...

    async def lock_connector(self, connector_id: UUID) -> ConnectorRecord | None: ...

    async def start_discovery(self, connector_id: UUID) -> DiscoveryRunRecord: ...

    async def latest_manifest(self, connector_id: UUID) -> CapabilityManifestRecord | None: ...

    async def create_manifest(
        self,
        connector_id: UUID,
        version: int,
        fingerprint: str,
        source_document: JsonObject,
    ) -> CapabilityManifestRecord: ...

    async def replace_targets(
        self,
        connector_id: UUID,
        targets: Sequence[AdapterTarget],
    ) -> None: ...

    async def insert_capabilities(
        self,
        connector_id: UUID,
        manifest_id: UUID,
        capabilities: Sequence[NormalizedCapability],
    ) -> None: ...

    async def complete_discovery(
        self,
        run_id: UUID,
        manifest_id: UUID,
        fingerprint: str,
        manifest_version: int,
    ) -> DiscoveryRunRecord: ...

    async def fail_discovery(self, run_id: UUID, error: str) -> DiscoveryRunRecord: ...

    async def list_targets(self, connector_id: UUID) -> list[ExecutionTargetRecord]: ...

    async def get_target(
        self,
        connector_id: UUID,
        target_id: UUID,
        *,
        lock: bool = False,
    ) -> ExecutionTargetRecord | None: ...

    async def onboard_target(
        self,
        connector_id: UUID,
        target_id: UUID,
        request: TargetOnboardingRequest,
        reviewed_by: str,
    ) -> ExecutionTargetRecord | None: ...

    async def list_capabilities(self, connector_id: UUID | None) -> list[CapabilityRecord]: ...

    async def get_current_capability(self, capability_id: UUID) -> CapabilityRecord | None: ...

    async def review_capability(
        self,
        capability_id: UUID,
        *,
        verification_status: VerificationStatus,
        enabled: bool,
        semantic_class: str,
        domain: str,
        reviewed_by: str,
    ) -> CapabilityRecord | None: ...


def _json(value: JsonObject | object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class PostgresConnectorRepository:
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        self._session = session
        self._tenant_id = tenant_id

    async def create_connector(self, request: ConnectorCreate) -> ConnectorRecord:
        result = await self._session.execute(
            text(
                """
                INSERT INTO connector (
                    id, tenant_id, name, environment, simulation, transport,
                    adapter_key, status, credential_ref
                )
                VALUES (
                    :id, :tenant_id, :name, :environment, :simulation, :transport,
                    :adapter_key, 'active', :credential_ref
                )
                RETURNING *
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": self._tenant_id,
                "name": request.name,
                "environment": request.environment,
                "simulation": request.simulation,
                "transport": request.transport.value,
                "adapter_key": request.adapter_key,
                "credential_ref": request.credential_ref,
            },
        )
        return ConnectorRecord.model_validate(dict(result.mappings().one()))

    async def get_connector(self, connector_id: UUID) -> ConnectorRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM connector
                WHERE tenant_id = :tenant_id AND id = :connector_id
                """
            ),
            {"tenant_id": self._tenant_id, "connector_id": connector_id},
        )
        row = result.mappings().one_or_none()
        return ConnectorRecord.model_validate(dict(row)) if row is not None else None

    async def list_connectors(self) -> list[ConnectorRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM connector
                WHERE tenant_id = :tenant_id
                ORDER BY environment, name
                """
            ),
            {"tenant_id": self._tenant_id},
        )
        return [ConnectorRecord.model_validate(dict(row)) for row in result.mappings()]

    async def lock_connector(self, connector_id: UUID) -> ConnectorRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM connector
                WHERE tenant_id = :tenant_id AND id = :connector_id
                FOR UPDATE
                """
            ),
            {"tenant_id": self._tenant_id, "connector_id": connector_id},
        )
        row = result.mappings().one_or_none()
        return ConnectorRecord.model_validate(dict(row)) if row is not None else None

    async def start_discovery(self, connector_id: UUID) -> DiscoveryRunRecord:
        result = await self._session.execute(
            text(
                """
                INSERT INTO discovery_run (id, tenant_id, connector_id, status)
                VALUES (:id, :tenant_id, :connector_id, 'running')
                RETURNING *
                """
            ),
            {"id": uuid4(), "tenant_id": self._tenant_id, "connector_id": connector_id},
        )
        return DiscoveryRunRecord.model_validate(dict(result.mappings().one()))

    async def latest_manifest(self, connector_id: UUID) -> CapabilityManifestRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT * FROM capability_manifest
                WHERE tenant_id = :tenant_id AND connector_id = :connector_id
                ORDER BY version DESC
                LIMIT 1
                """
            ),
            {"tenant_id": self._tenant_id, "connector_id": connector_id},
        )
        row = result.mappings().one_or_none()
        return CapabilityManifestRecord.model_validate(dict(row)) if row is not None else None

    async def create_manifest(
        self,
        connector_id: UUID,
        version: int,
        fingerprint: str,
        source_document: JsonObject,
    ) -> CapabilityManifestRecord:
        result = await self._session.execute(
            text(
                """
                INSERT INTO capability_manifest (
                    id, tenant_id, connector_id, version, fingerprint, source_document
                )
                VALUES (
                    :id, :tenant_id, :connector_id, :version, :fingerprint,
                    CAST(:source_document AS jsonb)
                )
                RETURNING *
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": self._tenant_id,
                "connector_id": connector_id,
                "version": version,
                "fingerprint": fingerprint,
                "source_document": _json(source_document),
            },
        )
        return CapabilityManifestRecord.model_validate(dict(result.mappings().one()))

    async def replace_targets(
        self,
        connector_id: UUID,
        targets: Sequence[AdapterTarget],
    ) -> None:
        target_keys = [target.key for target in targets]
        await self._session.execute(
            text(
                """
                DELETE FROM execution_target
                WHERE tenant_id = :tenant_id
                  AND connector_id = :connector_id
                  AND target_key <> ALL(CAST(:target_keys AS varchar[]))
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "connector_id": connector_id,
                "target_keys": target_keys,
            },
        )
        for target in targets:
            await self._session.execute(
                text(
                    """
                    INSERT INTO execution_target (
                        id, tenant_id, connector_id, target_key, display_name,
                        selector_metadata, metadata, discovered_at
                    )
                    VALUES (
                        :id, :tenant_id, :connector_id, :target_key, :display_name,
                        CAST(:selector_metadata AS jsonb), CAST(:metadata AS jsonb),
                        CURRENT_TIMESTAMP
                    )
                    ON CONFLICT (connector_id, target_key) DO UPDATE SET
                        display_name = EXCLUDED.display_name,
                        selector_metadata = EXCLUDED.selector_metadata,
                        metadata = EXCLUDED.metadata,
                        discovered_at = CURRENT_TIMESTAMP
                    """
                ),
                {
                    "id": uuid4(),
                    "tenant_id": self._tenant_id,
                    "connector_id": connector_id,
                    "target_key": target.key,
                    "display_name": target.display_name,
                    "selector_metadata": _json(target.selector_metadata),
                    "metadata": _json(target.metadata),
                },
            )

    async def insert_capabilities(
        self,
        connector_id: UUID,
        manifest_id: UUID,
        capabilities: Sequence[NormalizedCapability],
    ) -> None:
        for capability in capabilities:
            await self._session.execute(
                text(
                    """
                    INSERT INTO capability (
                        id, tenant_id, connector_id, manifest_id, original_server,
                        original_tool, semantic_class, domain, operation, risk,
                        input_schema, output_schema, target_selector_metadata,
                        source_metadata, confidence, verification_status, enabled
                    )
                    VALUES (
                        :id, :tenant_id, :connector_id, :manifest_id, :original_server,
                        :original_tool, :semantic_class, :domain, :operation, :risk,
                        CAST(:input_schema AS jsonb), CAST(:output_schema AS jsonb),
                        CAST(:target_selector_metadata AS jsonb),
                        CAST(:source_metadata AS jsonb), :confidence, 'pending', false
                    )
                    """
                ),
                {
                    "id": uuid4(),
                    "tenant_id": self._tenant_id,
                    "connector_id": connector_id,
                    "manifest_id": manifest_id,
                    "original_server": capability.original_server,
                    "original_tool": capability.original_tool,
                    "semantic_class": capability.semantic_class,
                    "domain": capability.domain,
                    "operation": capability.operation.value,
                    "risk": capability.risk.value,
                    "input_schema": _json(capability.input_schema),
                    "output_schema": (
                        _json(capability.output_schema)
                        if capability.output_schema is not None
                        else None
                    ),
                    "target_selector_metadata": _json(capability.target_selector_metadata),
                    "source_metadata": _json(capability.source_metadata),
                    "confidence": capability.confidence,
                },
            )

    async def complete_discovery(
        self,
        run_id: UUID,
        manifest_id: UUID,
        fingerprint: str,
        manifest_version: int,
    ) -> DiscoveryRunRecord:
        result = await self._session.execute(
            text(
                """
                UPDATE discovery_run
                SET manifest_id = :manifest_id,
                    status = 'succeeded',
                    fingerprint = :fingerprint,
                    manifest_version = :manifest_version,
                    completed_at = CURRENT_TIMESTAMP
                WHERE tenant_id = :tenant_id AND id = :run_id
                RETURNING *
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "run_id": run_id,
                "manifest_id": manifest_id,
                "fingerprint": fingerprint,
                "manifest_version": manifest_version,
            },
        )
        return DiscoveryRunRecord.model_validate(dict(result.mappings().one()))

    async def fail_discovery(self, run_id: UUID, error: str) -> DiscoveryRunRecord:
        result = await self._session.execute(
            text(
                """
                UPDATE discovery_run
                SET status = 'failed',
                    error = :error,
                    completed_at = CURRENT_TIMESTAMP
                WHERE tenant_id = :tenant_id AND id = :run_id
                RETURNING *
                """
            ),
            {"tenant_id": self._tenant_id, "run_id": run_id, "error": error},
        )
        return DiscoveryRunRecord.model_validate(dict(result.mappings().one()))

    async def list_targets(self, connector_id: UUID) -> list[ExecutionTargetRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT target.*
                FROM execution_target AS target
                JOIN connector ON connector.id = target.connector_id
                WHERE connector.tenant_id = :tenant_id
                  AND target.tenant_id = :tenant_id
                  AND connector.id = :connector_id
                ORDER BY target.target_key
                """
            ),
            {"tenant_id": self._tenant_id, "connector_id": connector_id},
        )
        return [ExecutionTargetRecord.model_validate(dict(row)) for row in result.mappings()]

    async def get_target(
        self,
        connector_id: UUID,
        target_id: UUID,
        *,
        lock: bool = False,
    ) -> ExecutionTargetRecord | None:
        query = (
            """
            SELECT * FROM execution_target
            WHERE tenant_id = :tenant_id
              AND connector_id = :connector_id
              AND id = :target_id
            FOR UPDATE
            """
            if lock
            else """
            SELECT * FROM execution_target
            WHERE tenant_id = :tenant_id
              AND connector_id = :connector_id
              AND id = :target_id
            """
        )
        result = await self._session.execute(
            text(query),
            {
                "tenant_id": self._tenant_id,
                "connector_id": connector_id,
                "target_id": target_id,
            },
        )
        row = result.mappings().one_or_none()
        return ExecutionTargetRecord.model_validate(dict(row)) if row is not None else None

    async def onboard_target(
        self,
        connector_id: UUID,
        target_id: UUID,
        request: TargetOnboardingRequest,
        reviewed_by: str,
    ) -> ExecutionTargetRecord | None:
        result = await self._session.execute(
            text(
                """
                UPDATE execution_target
                SET onboarding_status = :status,
                    credential_ref = :credential_ref,
                    auth_revision = auth_revision + 1,
                    onboarded_at = CURRENT_TIMESTAMP,
                    onboarded_by = :reviewed_by
                WHERE tenant_id = :tenant_id
                  AND connector_id = :connector_id
                  AND id = :target_id
                RETURNING *
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "connector_id": connector_id,
                "target_id": target_id,
                "status": "ready" if request.approved else "disabled",
                "credential_ref": request.credential_ref,
                "reviewed_by": reviewed_by,
            },
        )
        row = result.mappings().one_or_none()
        return ExecutionTargetRecord.model_validate(dict(row)) if row is not None else None

    async def list_capabilities(self, connector_id: UUID | None) -> list[CapabilityRecord]:
        result = await self._session.execute(
            text(
                """
                SELECT capability.*, manifest.version AS manifest_version
                FROM capability
                JOIN capability_manifest AS manifest ON manifest.id = capability.manifest_id
                JOIN connector ON connector.id = capability.connector_id
                WHERE capability.tenant_id = :tenant_id
                  AND connector.tenant_id = :tenant_id
                  AND (
                      CAST(:connector_id AS uuid) IS NULL
                      OR connector.id = CAST(:connector_id AS uuid)
                  )
                  AND manifest.version = (
                      SELECT MAX(current.version)
                      FROM capability_manifest AS current
                      WHERE current.tenant_id = :tenant_id
                        AND current.connector_id = connector.id
                  )
                ORDER BY capability.original_server, capability.original_tool
                """
            ),
            {"tenant_id": self._tenant_id, "connector_id": connector_id},
        )
        return [CapabilityRecord.model_validate(dict(row)) for row in result.mappings()]

    async def get_current_capability(self, capability_id: UUID) -> CapabilityRecord | None:
        result = await self._session.execute(
            text(
                """
                SELECT capability.*, manifest.version AS manifest_version
                FROM capability
                JOIN capability_manifest AS manifest ON manifest.id = capability.manifest_id
                WHERE capability.tenant_id = :tenant_id
                  AND capability.id = :capability_id
                  AND manifest.version = (
                      SELECT MAX(current.version)
                      FROM capability_manifest AS current
                      WHERE current.tenant_id = :tenant_id
                        AND current.connector_id = capability.connector_id
                  )
                """
            ),
            {"tenant_id": self._tenant_id, "capability_id": capability_id},
        )
        row = result.mappings().one_or_none()
        return CapabilityRecord.model_validate(dict(row)) if row is not None else None

    async def review_capability(
        self,
        capability_id: UUID,
        *,
        verification_status: VerificationStatus,
        enabled: bool,
        semantic_class: str,
        domain: str,
        reviewed_by: str,
    ) -> CapabilityRecord | None:
        result = await self._session.execute(
            text(
                """
                WITH current_manifest AS (
                    SELECT id, version
                    FROM capability_manifest
                    WHERE tenant_id = :tenant_id
                      AND connector_id = (
                          SELECT connector_id
                          FROM capability
                          WHERE tenant_id = :tenant_id AND id = :capability_id
                      )
                    ORDER BY version DESC
                    LIMIT 1
                )
                UPDATE capability
                SET verification_status = :verification_status,
                    enabled = :enabled,
                    semantic_class = :semantic_class,
                    domain = :domain,
                    reviewed_at = CURRENT_TIMESTAMP,
                    reviewed_by = :reviewed_by,
                    updated_at = CURRENT_TIMESTAMP
                WHERE capability.tenant_id = :tenant_id
                  AND capability.id = :capability_id
                  AND capability.manifest_id IN (SELECT id FROM current_manifest)
                RETURNING capability.*,
                    (SELECT version FROM current_manifest) AS manifest_version
                """
            ),
            {
                "tenant_id": self._tenant_id,
                "capability_id": capability_id,
                "verification_status": verification_status.value,
                "enabled": enabled,
                "semantic_class": semantic_class,
                "domain": domain,
                "reviewed_by": reviewed_by,
            },
        )
        row = result.mappings().one_or_none()
        return CapabilityRecord.model_validate(dict(row)) if row is not None else None
