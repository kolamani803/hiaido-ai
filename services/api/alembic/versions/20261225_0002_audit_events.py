"""Add append-only hash-chained audit events.

Revision ID: 20261225_0002
Revises: 20261225_0001
Create Date: 2026-12-25 23:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0002"
down_revision: str | None = "20261225_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_event",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column(
            "sequence",
            sa.BigInteger(),
            sa.Identity(),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("actor_issuer", sa.Text(), nullable=False),
        sa.Column("actor_subject", sa.Text(), nullable=False),
        sa.Column("action", sa.String(length=200), nullable=False),
        sa.Column("resource_type", sa.String(length=200), nullable=False),
        sa.Column("resource_id", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("previous_hash", sa.String(length=64), nullable=True),
        sa.Column("event_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "sequence", name="uq_audit_event_tenant_sequence"),
        sa.CheckConstraint(
            "outcome IN ('allowed', 'denied', 'succeeded', 'failed')",
            name="ck_audit_event_outcome",
        ),
        sa.CheckConstraint(
            "char_length(event_hash) = 64 "
            "AND (previous_hash IS NULL OR char_length(previous_hash) = 64)",
            name="ck_audit_event_hash_length",
        ),
    )
    op.create_index(
        "ix_audit_event_tenant_sequence",
        "audit_event",
        ["tenant_id", "sequence"],
        unique=False,
    )
    op.execute(
        """
        ALTER TABLE audit_event ENABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_event FORCE ROW LEVEL SECURITY;
        CREATE POLICY audit_event_tenant_isolation
            ON audit_event
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (tenant_id::text = current_setting('app.current_tenant', true))
            WITH CHECK (tenant_id::text = current_setting('app.current_tenant', true));
        GRANT SELECT, INSERT ON audit_event TO enterprise_ai_ops_runtime;
        GRANT USAGE ON SEQUENCE audit_event_sequence_seq TO enterprise_ai_ops_runtime;
        REVOKE UPDATE, DELETE, TRUNCATE ON audit_event FROM enterprise_ai_ops_runtime;
        """
    )


def downgrade() -> None:
    op.drop_index("ix_audit_event_tenant_sequence", table_name="audit_event")
    op.drop_table("audit_event")
