"""Add deterministic investigations, approvals, and simulation workflows.

Revision ID: 20261226_0006
Revises: 20261225_0005
Create Date: 2026-12-26 06:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261226_0006"
down_revision: str | None = "20261225_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _jsonb() -> postgresql.JSONB:
    return postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_graph_resource_id_tenant_connector",
        "graph_resource",
        ["id", "tenant_id", "connector_id"],
    )
    op.create_table(
        "investigation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("connector_id", sa.Uuid(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("agent_definition_id", sa.Uuid(), nullable=False),
        sa.Column("requester_issuer", sa.Text(), nullable=False),
        sa.Column("requester_subject", sa.Text(), nullable=False),
        sa.Column("query", sa.Text(), nullable=True),
        sa.Column("scenario_key", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="running", nullable=False),
        sa.Column("plan", _jsonb(), nullable=False),
        sa.Column("evidence_refs", _jsonb(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("findings", _jsonb(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("confidence", sa.Numeric(4, 3), server_default="0", nullable=False),
        sa.Column("confidence_reason", sa.Text(), nullable=True),
        sa.Column(
            "checks",
            _jsonb(),
            server_default=sa.text(
                '\'{"checked": [], "unavailable": [], "conflicts": []}\'::jsonb'
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at",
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
            ["resource_id", "tenant_id", "connector_id"],
            ["graph_resource.id", "graph_resource.tenant_id", "graph_resource.connector_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["agent_id", "tenant_id"],
            ["agent.id", "agent.tenant_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["agent_definition_id", "tenant_id"],
            ["agent_definition.id", "agent_definition.tenant_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_investigation_id_tenant"),
        sa.UniqueConstraint(
            "id",
            "tenant_id",
            "connector_id",
            "resource_id",
            "agent_id",
            "agent_definition_id",
            name="uq_investigation_action_context",
        ),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'failed')",
            name="ck_investigation_status",
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_investigation_confidence",
        ),
        sa.CheckConstraint(
            "status = 'running' OR completed_at IS NOT NULL",
            name="ck_investigation_completed",
        ),
    )
    op.create_index(
        "ix_investigation_tenant_created",
        "investigation",
        ["tenant_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "investigation_task",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("task_type", sa.String(length=100), nullable=False),
        sa.Column("domain", sa.String(length=200), nullable=False),
        sa.Column("capability_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("evidence_refs", _jsonb(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("evidence", _jsonb(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["investigation_id", "tenant_id"],
            ["investigation.id", "investigation.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["capability_id", "tenant_id"],
            ["capability.id", "capability.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_investigation_task_id_tenant"),
        sa.CheckConstraint(
            "status IN ('completed', 'unavailable', 'failed')",
            name="ck_investigation_task_status",
        ),
    )
    op.create_index(
        "ix_investigation_task_investigation",
        "investigation_task",
        ["tenant_id", "investigation_id"],
        unique=False,
    )

    op.create_table(
        "remediation_proposal",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("agent_definition_id", sa.Uuid(), nullable=False),
        sa.Column("connector_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("target_key", sa.String(length=200), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("capability_id", sa.Uuid(), nullable=False),
        sa.Column("requester_issuer", sa.Text(), nullable=False),
        sa.Column("requester_subject", sa.Text(), nullable=False),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("parameters", _jsonb(), nullable=False),
        sa.Column("expected", _jsonb(), nullable=False),
        sa.Column("preconditions", _jsonb(), nullable=False),
        sa.Column("postconditions", _jsonb(), nullable=False),
        sa.Column("risk", sa.String(length=32), nullable=False),
        sa.Column("environment", sa.String(length=100), nullable=False),
        sa.Column("simulation", sa.Boolean(), nullable=False),
        sa.Column("policy_version", sa.String(length=200), nullable=False),
        sa.Column("proposal_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            [
                "investigation_id",
                "tenant_id",
                "connector_id",
                "resource_id",
                "agent_id",
                "agent_definition_id",
            ],
            [
                "investigation.id",
                "investigation.tenant_id",
                "investigation.connector_id",
                "investigation.resource_id",
                "investigation.agent_id",
                "investigation.agent_definition_id",
            ],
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
            ["capability_id", "tenant_id"],
            ["capability.id", "capability.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_remediation_proposal_id_tenant"),
        sa.UniqueConstraint("proposal_hash", name="uq_remediation_proposal_hash"),
        sa.CheckConstraint(
            "status IN ('proposed', 'approval_waiting', 'approved', 'cancelled')",
            name="ck_remediation_proposal_status",
        ),
        sa.CheckConstraint("risk IN ('low', 'medium', 'high')", name="ck_proposal_risk"),
        sa.CheckConstraint("simulation = true", name="ck_proposal_simulation_only"),
        sa.CheckConstraint("char_length(proposal_hash) = 64", name="ck_proposal_hash"),
    )
    op.create_index(
        "ix_remediation_proposal_tenant",
        "remediation_proposal",
        ["tenant_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "approval_request",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("proposal_id", sa.Uuid(), nullable=False),
        sa.Column("requester_issuer", sa.Text(), nullable=False),
        sa.Column("requester_subject", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("approval", _jsonb(), nullable=False),
        sa.Column("approval_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_by_issuer", sa.Text(), nullable=True),
        sa.Column("decided_by_subject", sa.Text(), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id", "tenant_id"],
            ["remediation_proposal.id", "remediation_proposal.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_approval_request_id_tenant"),
        sa.UniqueConstraint("proposal_id", name="uq_approval_request_proposal"),
        sa.UniqueConstraint("approval_hash", name="uq_approval_request_hash"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'cancelled')",
            name="ck_approval_status",
        ),
        sa.CheckConstraint("char_length(approval_hash) = 64", name="ck_approval_hash"),
        sa.CheckConstraint(
            "status = 'pending' OR decided_at IS NOT NULL",
            name="ck_approval_decided",
        ),
    )
    op.create_index(
        "ix_approval_request_tenant_status_expiry",
        "approval_request",
        ["tenant_id", "status", "expires_at"],
        unique=False,
    )

    op.create_table(
        "workflow_run",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("proposal_id", sa.Uuid(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("state_history", _jsonb(), nullable=False),
        sa.Column("before_metrics", _jsonb(), nullable=True),
        sa.Column("after_metrics", _jsonb(), nullable=True),
        sa.Column("execution_receipt", _jsonb(), nullable=True),
        sa.Column("verification", _jsonb(), nullable=True),
        sa.Column("failure", _jsonb(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["proposal_id", "tenant_id"],
            ["remediation_proposal.id", "remediation_proposal.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["approval_id", "tenant_id"],
            ["approval_request.id", "approval_request.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_workflow_run_id_tenant"),
        sa.UniqueConstraint("proposal_id", name="uq_workflow_run_proposal"),
        sa.UniqueConstraint("approval_id", name="uq_workflow_run_approval"),
        sa.UniqueConstraint("idempotency_key", name="uq_workflow_run_idempotency"),
        sa.CheckConstraint(
            "status IN ("
            "'proposed', 'approval_waiting', 'approved', 'executing', "
            "'verified', 'failed', 'cancelled')",
            name="ck_workflow_run_status",
        ),
        sa.CheckConstraint(
            "status NOT IN ('verified', 'failed', 'cancelled') OR completed_at IS NOT NULL",
            name="ck_workflow_completed",
        ),
    )
    op.create_index(
        "ix_workflow_run_tenant_status",
        "workflow_run",
        ["tenant_id", "status", "started_at"],
        unique=False,
    )

    for table in (
        "investigation",
        "investigation_task",
        "remediation_proposal",
        "approval_request",
        "workflow_run",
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
    op.drop_table("workflow_run")
    op.drop_table("approval_request")
    op.drop_table("remediation_proposal")
    op.drop_table("investigation_task")
    op.drop_table("investigation")
    op.drop_constraint(
        "uq_graph_resource_id_tenant_connector",
        "graph_resource",
        type_="unique",
    )
