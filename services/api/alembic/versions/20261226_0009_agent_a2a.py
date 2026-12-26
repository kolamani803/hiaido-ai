"""Add bounded A2A cards, evaluations, delegations, and suspensions.

Revision ID: 20261226_0009
Revises: 20261226_0008
Create Date: 2026-12-26 07:20:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261226_0009"
down_revision: str | None = "20261226_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_jsonb = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_execution_target_id_tenant",
        "execution_target",
        ["id", "tenant_id"],
    )
    op.create_table(
        "a2a_card",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("definition_id", sa.Uuid(), nullable=False),
        sa.Column("definition_version", sa.Integer(), nullable=False),
        sa.Column("card", _jsonb, nullable=False),
        sa.Column("card_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("published_by", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["agent_id", "tenant_id"],
            ["agent.id", "agent.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["definition_id", "tenant_id"],
            ["agent_definition.id", "agent_definition.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_a2a_card_id_tenant"),
        sa.CheckConstraint("definition_version > 0", name="ck_a2a_card_definition_version"),
        sa.CheckConstraint("char_length(card_hash) = 64", name="ck_a2a_card_hash"),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'rejected', 'suspended', 'superseded')",
            name="ck_a2a_card_status",
        ),
        sa.CheckConstraint("expires_at > published_at", name="ck_a2a_card_expiry"),
    )
    op.create_index(
        "ix_a2a_card_tenant_agent_status",
        "a2a_card",
        ["tenant_id", "agent_id", "status"],
        unique=False,
    )
    op.create_table(
        "agent_evaluation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("definition_id", sa.Uuid(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("checks", _jsonb, nullable=False),
        sa.Column("threshold", sa.Numeric(4, 3), nullable=False),
        sa.Column("evaluated_by", sa.Text(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["card_id", "tenant_id"],
            ["a2a_card.id", "a2a_card.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_agent_evaluation_id_tenant"),
        sa.CheckConstraint(
            "threshold >= 0 AND threshold <= 1",
            name="ck_agent_evaluation_threshold",
        ),
    )
    op.create_index(
        "ix_agent_evaluation_card",
        "agent_evaluation",
        ["tenant_id", "card_id", "evaluated_at"],
        unique=False,
    )
    op.create_table(
        "agent_delegation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("definition_id", sa.Uuid(), nullable=False),
        sa.Column("requester_issuer", sa.Text(), nullable=False),
        sa.Column("requester_subject", sa.Text(), nullable=False),
        sa.Column("capability_id", sa.Uuid(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("request", _jsonb, nullable=False),
        sa.Column("result", _jsonb, nullable=True),
        sa.Column("failure", _jsonb, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["card_id", "tenant_id"],
            ["a2a_card.id", "a2a_card.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["capability_id", "tenant_id"],
            ["capability.id", "capability.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_id", "tenant_id"],
            ["execution_target.id", "execution_target.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_agent_delegation_id_tenant"),
        sa.UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_agent_delegation_idempotency",
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'failed')",
            name="ck_agent_delegation_status",
        ),
        sa.CheckConstraint(
            "(status = 'completed' AND result IS NOT NULL AND failure IS NULL "
            "AND completed_at IS NOT NULL) OR "
            "(status = 'failed' AND failure IS NOT NULL AND completed_at IS NOT NULL)",
            name="ck_agent_delegation_outcome",
        ),
        sa.CheckConstraint("expires_at > created_at", name="ck_agent_delegation_expiry"),
    )
    op.create_index(
        "ix_agent_delegation_card",
        "agent_delegation",
        ["tenant_id", "card_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "agent_suspension",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("suspended_by_issuer", sa.Text(), nullable=False),
        sa.Column("suspended_by_subject", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "suspended_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["agent_id", "tenant_id"],
            ["agent.id", "agent.tenant_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_suspension_agent",
        "agent_suspension",
        ["tenant_id", "agent_id", "suspended_at"],
        unique=False,
    )

    for table in ("a2a_card", "agent_evaluation", "agent_delegation", "agent_suspension"):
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
    op.drop_table("agent_suspension")
    op.drop_table("agent_delegation")
    op.drop_table("agent_evaluation")
    op.drop_table("a2a_card")
    op.drop_constraint(
        "uq_execution_target_id_tenant",
        "execution_target",
        type_="unique",
    )
