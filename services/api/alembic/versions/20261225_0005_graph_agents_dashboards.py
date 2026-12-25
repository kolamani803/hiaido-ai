"""Add governed graph, logical agents, and declarative dashboards.

Revision ID: 20261225_0005
Revises: 20261225_0004
Create Date: 2026-12-26 01:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0005"
down_revision: str | None = "20261225_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _jsonb() -> postgresql.JSONB:
    return postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_execution_target_id_tenant_connector",
        "execution_target",
        ["id", "tenant_id", "connector_id"],
    )
    op.create_unique_constraint(
        "uq_capability_id_tenant",
        "capability",
        ["id", "tenant_id"],
    )

    op.create_table(
        "graph_resource",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("connector_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("resource_key", sa.Text(), nullable=False),
        sa.Column("display_name", sa.String(length=500), nullable=False),
        sa.Column("resource_class", sa.String(length=100), nullable=False),
        sa.Column("attributes", _jsonb(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("provenance", _jsonb(), nullable=False),
        sa.Column("source_record", _jsonb(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["connector_id", "tenant_id"],
            ["connector.id", "connector.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_id", "tenant_id", "connector_id"],
            ["execution_target.id", "execution_target.tenant_id", "execution_target.connector_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id",
            "tenant_id",
            "connector_id",
            "target_id",
            name="uq_graph_resource_identity",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "connector_id",
            "target_id",
            "resource_key",
            name="uq_graph_resource_qualified_key",
        ),
        sa.CheckConstraint(
            "resource_class IN ("
            "'compute.target', 'workload', 'business_service', 'storage', 'dependency')",
            name="ck_graph_resource_class",
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_graph_resource_confidence",
        ),
        sa.CheckConstraint(
            "observed_at <= ingested_at + interval '5 minutes'",
            name="ck_graph_resource_observation",
        ),
    )
    op.create_index(
        "ix_graph_resource_scope",
        "graph_resource",
        ["tenant_id", "connector_id", "target_id"],
        unique=False,
    )
    op.create_table(
        "graph_relationship",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("connector_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("source_resource_id", sa.Uuid(), nullable=False),
        sa.Column("destination_resource_id", sa.Uuid(), nullable=False),
        sa.Column("relation_type", sa.String(length=100), nullable=False),
        sa.Column("relation_status", sa.String(length=32), nullable=False),
        sa.Column("provenance", _jsonb(), nullable=False),
        sa.Column("source_record", _jsonb(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["connector_id", "tenant_id"],
            ["connector.id", "connector.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_id", "tenant_id", "connector_id"],
            ["execution_target.id", "execution_target.tenant_id", "execution_target.connector_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_resource_id", "tenant_id", "connector_id", "target_id"],
            [
                "graph_resource.id",
                "graph_resource.tenant_id",
                "graph_resource.connector_id",
                "graph_resource.target_id",
            ],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["destination_resource_id", "tenant_id", "connector_id", "target_id"],
            [
                "graph_resource.id",
                "graph_resource.tenant_id",
                "graph_resource.connector_id",
                "graph_resource.target_id",
            ],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id",
            "tenant_id",
            "connector_id",
            "target_id",
            name="uq_graph_relationship_identity",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "connector_id",
            "target_id",
            "source_resource_id",
            "destination_resource_id",
            "relation_type",
            name="uq_graph_relationship_qualified",
        ),
        sa.CheckConstraint(
            "relation_type IN ('depends_on', 'runs_on', 'mounts', 'monitors', 'affects')",
            name="ck_graph_relationship_type",
        ),
        sa.CheckConstraint(
            "relation_status IN ('confirmed', 'inferred', 'unknown')",
            name="ck_graph_relationship_status",
        ),
        sa.CheckConstraint(
            "source_resource_id <> destination_resource_id",
            name="ck_graph_relationship_not_self",
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_graph_relationship_confidence",
        ),
    )
    op.create_index(
        "ix_graph_relationship_source",
        "graph_relationship",
        ["tenant_id", "source_resource_id"],
        unique=False,
    )
    op.create_index(
        "ix_graph_relationship_destination",
        "graph_relationship",
        ["tenant_id", "destination_resource_id"],
        unique=False,
    )
    op.create_table(
        "graph_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("connector_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=True),
        sa.Column("relationship_id", sa.Uuid(), nullable=True),
        sa.Column("subject_type", sa.String(length=32), nullable=False),
        sa.Column("source_reference", sa.Text(), nullable=False),
        sa.Column("provenance", _jsonb(), nullable=False),
        sa.Column("source_record", _jsonb(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["connector_id", "tenant_id"],
            ["connector.id", "connector.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_id", "tenant_id", "connector_id"],
            ["execution_target.id", "execution_target.tenant_id", "execution_target.connector_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["resource_id", "tenant_id", "connector_id", "target_id"],
            [
                "graph_resource.id",
                "graph_resource.tenant_id",
                "graph_resource.connector_id",
                "graph_resource.target_id",
            ],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["relationship_id", "tenant_id", "connector_id", "target_id"],
            [
                "graph_relationship.id",
                "graph_relationship.tenant_id",
                "graph_relationship.connector_id",
                "graph_relationship.target_id",
            ],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "subject_type IN ('resource', 'relationship')",
            name="ck_graph_evidence_subject_type",
        ),
        sa.CheckConstraint(
            "(subject_type = 'resource' AND resource_id IS NOT NULL "
            "AND relationship_id IS NULL) OR "
            "(subject_type = 'relationship' AND relationship_id IS NOT NULL "
            "AND resource_id IS NULL)",
            name="ck_graph_evidence_subject",
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_graph_evidence_confidence",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "subject_type",
            "source_reference",
            "resource_id",
            "relationship_id",
            name="uq_graph_evidence_reference",
        ),
    )
    op.create_index(
        "ix_graph_evidence_resource",
        "graph_evidence",
        ["tenant_id", "resource_id"],
        unique=False,
    )
    op.create_index(
        "ix_graph_evidence_relationship",
        "graph_evidence",
        ["tenant_id", "relationship_id"],
        unique=False,
    )

    op.create_table(
        "agent",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("scope", _jsonb(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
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
        sa.UniqueConstraint("id", "tenant_id", name="uq_agent_id_tenant"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_agent_tenant_name"),
    )
    op.create_index("ix_agent_tenant_active", "agent", ["tenant_id", "active"], unique=False)
    op.create_table(
        "agent_definition",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("definition", _jsonb(), nullable=False),
        sa.Column("definition_hash", sa.String(length=64), nullable=False),
        sa.Column("simulation", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["agent_id", "tenant_id"],
            ["agent.id", "agent.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_agent_definition_id_tenant"),
        sa.UniqueConstraint("agent_id", "version", name="uq_agent_definition_version"),
        sa.CheckConstraint("version > 0", name="ck_agent_definition_version"),
        sa.CheckConstraint(
            "char_length(definition_hash) = 64",
            name="ck_agent_definition_hash",
        ),
    )
    op.create_index(
        "ix_agent_definition_tenant_agent",
        "agent_definition",
        ["tenant_id", "agent_id", "version"],
        unique=False,
    )
    op.create_table(
        "agent_capability",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("definition_id", sa.Uuid(), nullable=False),
        sa.Column("capability_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["definition_id", "tenant_id"],
            ["agent_definition.id", "agent_definition.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["capability_id", "tenant_id"],
            ["capability.id", "capability.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "definition_id",
            "capability_id",
            name="uq_agent_capability_definition",
        ),
    )
    op.create_index(
        "ix_agent_capability_tenant_definition",
        "agent_capability",
        ["tenant_id", "definition_id"],
        unique=False,
    )

    op.create_table(
        "dashboard",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("simulation", sa.Boolean(), server_default=sa.text("true"), nullable=False),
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
        sa.UniqueConstraint("id", "tenant_id", name="uq_dashboard_id_tenant"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_dashboard_tenant_name"),
    )
    op.create_index("ix_dashboard_tenant", "dashboard", ["tenant_id"], unique=False)
    op.create_table(
        "dashboard_version",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("schema", _jsonb(), nullable=False),
        sa.Column("provenance", _jsonb(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["dashboard_id", "tenant_id"],
            ["dashboard.id", "dashboard.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dashboard_id", "version", name="uq_dashboard_version"),
        sa.CheckConstraint("version > 0", name="ck_dashboard_version"),
    )
    op.create_index(
        "ix_dashboard_version_tenant_dashboard",
        "dashboard_version",
        ["tenant_id", "dashboard_id", "version"],
        unique=False,
    )

    for table in (
        "graph_resource",
        "graph_relationship",
        "graph_evidence",
        "agent",
        "agent_definition",
        "agent_capability",
        "dashboard",
        "dashboard_version",
    ):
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
    op.drop_table("dashboard_version")
    op.drop_table("dashboard")
    op.drop_table("agent_capability")
    op.drop_table("agent_definition")
    op.drop_table("agent")
    op.drop_table("graph_evidence")
    op.drop_table("graph_relationship")
    op.drop_table("graph_resource")
    op.drop_constraint("uq_capability_id_tenant", "capability", type_="unique")
    op.drop_constraint(
        "uq_execution_target_id_tenant_connector",
        "execution_target",
        type_="unique",
    )
