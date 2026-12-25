"""Add connector discovery lifecycle and capability manifests.

Revision ID: 20261225_0004
Revises: 20261225_0003
Create Date: 2026-12-26 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0004"
down_revision: str | None = "20261225_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "connector",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("environment", sa.String(length=100), nullable=False),
        sa.Column("simulation", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("transport", sa.String(length=50), nullable=False),
        sa.Column("adapter_key", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("credential_ref", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_connector_id_tenant"),
        sa.UniqueConstraint("tenant_id", "environment", "name", name="uq_connector_tenant_name"),
        sa.CheckConstraint("transport IN ('in_process')", name="ck_connector_transport"),
        sa.CheckConstraint("status IN ('active', 'disabled', 'error')", name="ck_connector_status"),
        sa.CheckConstraint(
            "simulation = false OR transport = 'in_process'",
            name="ck_connector_simulation_transport",
        ),
    )
    op.create_index("ix_connector_tenant", "connector", ["tenant_id"], unique=False)
    op.create_table(
        "execution_target",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("connector_id", sa.Uuid(), nullable=False),
        sa.Column("target_key", sa.String(length=200), nullable=False),
        sa.Column("display_name", sa.String(length=300), nullable=False),
        sa.Column(
            "selector_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "discovered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["connector_id", "tenant_id"],
            ["connector.id", "connector.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connector_id", "target_key", name="uq_target_connector_key"),
    )
    op.create_index(
        "ix_execution_target_tenant_connector",
        "execution_target",
        ["tenant_id", "connector_id"],
        unique=False,
    )
    op.create_table(
        "capability_manifest",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("connector_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column(
            "source_document",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["connector_id", "tenant_id"],
            ["connector.id", "connector.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("connector_id", "version", name="uq_manifest_connector_version"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_manifest_id_tenant"),
        sa.CheckConstraint("version > 0", name="ck_manifest_version"),
        sa.CheckConstraint("char_length(fingerprint) = 64", name="ck_manifest_fingerprint"),
    )
    op.create_index(
        "ix_manifest_tenant_connector",
        "capability_manifest",
        ["tenant_id", "connector_id", "version"],
        unique=False,
    )
    op.create_table(
        "discovery_run",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("connector_id", sa.Uuid(), nullable=False),
        sa.Column("manifest_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=True),
        sa.Column("manifest_version", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["connector_id", "tenant_id"],
            ["connector.id", "connector.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["manifest_id", "tenant_id"],
            ["capability_manifest.id", "capability_manifest.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('running', 'succeeded', 'failed')", name="ck_discovery_status"
        ),
        sa.CheckConstraint(
            "status = 'running' OR completed_at IS NOT NULL",
            name="ck_discovery_completed",
        ),
    )
    op.create_index(
        "ix_discovery_run_tenant_connector",
        "discovery_run",
        ["tenant_id", "connector_id"],
        unique=False,
    )
    op.create_table(
        "capability",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("connector_id", sa.Uuid(), nullable=False),
        sa.Column("manifest_id", sa.Uuid(), nullable=False),
        sa.Column("original_server", sa.Text(), nullable=False),
        sa.Column("original_tool", sa.Text(), nullable=False),
        sa.Column("semantic_class", sa.String(length=200), nullable=False),
        sa.Column("domain", sa.String(length=200), nullable=False),
        sa.Column("operation", sa.String(length=32), nullable=False),
        sa.Column("risk", sa.String(length=32), nullable=False),
        sa.Column("input_schema", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output_schema", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "target_selector_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "source_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=False),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["connector_id", "tenant_id"],
            ["connector.id", "connector.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["manifest_id", "tenant_id"],
            ["capability_manifest.id", "capability_manifest.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "manifest_id",
            "original_server",
            "original_tool",
            name="uq_capability_manifest_tool",
        ),
        sa.CheckConstraint("operation IN ('read', 'write')", name="ck_capability_operation"),
        sa.CheckConstraint("risk IN ('low', 'medium', 'high')", name="ck_capability_risk"),
        sa.CheckConstraint(
            "verification_status IN ('pending', 'approved', 'rejected')",
            name="ck_capability_verification",
        ),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_capability_confidence"),
        sa.CheckConstraint(
            "enabled = false OR (operation = 'read' AND verification_status = 'approved')",
            name="ck_capability_enablement",
        ),
    )
    op.create_index(
        "ix_capability_tenant_connector",
        "capability",
        ["tenant_id", "connector_id"],
        unique=False,
    )

    tables = (
        "connector",
        "execution_target",
        "capability_manifest",
        "discovery_run",
        "capability",
    )
    for table in tables:
        op.execute(
            f"""
            ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
            CREATE POLICY {table}_tenant_isolation
                ON {table}
                FOR ALL
                TO enterprise_ai_ops_runtime
                USING (app_validate_tenant_context(tenant_id))
                WITH CHECK (app_validate_tenant_context(tenant_id));
            GRANT SELECT, INSERT, UPDATE, DELETE ON {table}
                TO enterprise_ai_ops_runtime;
            """
        )


def downgrade() -> None:
    op.drop_index("ix_capability_tenant_connector", table_name="capability")
    op.drop_table("capability")
    op.drop_index("ix_discovery_run_tenant_connector", table_name="discovery_run")
    op.drop_table("discovery_run")
    op.drop_index("ix_manifest_tenant_connector", table_name="capability_manifest")
    op.drop_table("capability_manifest")
    op.drop_index("ix_execution_target_tenant_connector", table_name="execution_target")
    op.drop_table("execution_target")
    op.drop_index("ix_connector_tenant", table_name="connector")
    op.drop_table("connector")
