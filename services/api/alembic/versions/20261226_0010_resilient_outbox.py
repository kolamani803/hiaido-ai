"""Add durable tenant-scoped outbox delivery state.

Revision ID: 20261226_0010
Revises: 20261226_0009
Create Date: 2026-12-26 12:50:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261226_0010"
down_revision: str | None = "20261226_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_jsonb = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "audit_outbox",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("audit_event_id", sa.Uuid(), nullable=False),
        sa.Column("aggregate_type", sa.String(length=100), nullable=False),
        sa.Column("aggregate_id", sa.String(length=200), nullable=True),
        sa.Column("event_type", sa.String(length=200), nullable=False),
        sa.Column("payload", _jsonb, nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("delivery_receipt", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("audit_event_id", name="uq_audit_outbox_event"),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'delivered', 'retry', 'dead_letter')",
            name="ck_audit_outbox_status",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_audit_outbox_attempts"),
        sa.CheckConstraint(
            "max_attempts >= 1 AND max_attempts <= 10",
            name="ck_audit_outbox_max_attempts",
        ),
        sa.CheckConstraint(
            "status != 'delivered' OR (delivered_at IS NOT NULL AND delivery_receipt IS NOT NULL)",
            name="ck_audit_outbox_delivery",
        ),
    )
    op.create_index(
        "ix_audit_outbox_pending",
        "audit_outbox",
        ["tenant_id", "status", "available_at"],
        unique=False,
    )
    op.execute(
        """
        ALTER TABLE audit_outbox ENABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_outbox FORCE ROW LEVEL SECURITY;
        CREATE POLICY audit_outbox_tenant_isolation
            ON audit_outbox
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (app_validate_tenant_context(tenant_id))
            WITH CHECK (app_validate_tenant_context(tenant_id));
        GRANT SELECT, INSERT, UPDATE, DELETE ON audit_outbox
            TO enterprise_ai_ops_runtime;
        """
    )


def downgrade() -> None:
    op.drop_table("audit_outbox")
