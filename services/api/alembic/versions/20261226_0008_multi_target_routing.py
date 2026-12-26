"""Persist multi-target onboarding and authentication revisions.

Revision ID: 20261226_0008
Revises: 20261226_0007
Create Date: 2026-12-26 00:30:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261226_0008"
down_revision: str | None = "20261226_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "execution_target",
        sa.Column(
            "onboarding_status",
            sa.String(length=32),
            server_default="discovered",
            nullable=False,
        ),
    )
    op.add_column("execution_target", sa.Column("credential_ref", sa.Text(), nullable=True))
    op.add_column(
        "execution_target",
        sa.Column("auth_revision", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("execution_target", sa.Column("onboarded_at", sa.DateTime(timezone=True)))
    op.add_column("execution_target", sa.Column("onboarded_by", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_execution_target_onboarding_status",
        "execution_target",
        "onboarding_status IN ('discovered', 'ready', 'disabled')",
    )
    op.create_check_constraint(
        "ck_execution_target_auth_revision",
        "execution_target",
        "auth_revision >= 0",
    )
    op.create_index(
        "ix_execution_target_tenant_status",
        "execution_target",
        ["tenant_id", "onboarding_status"],
        unique=False,
    )
    op.add_column(
        "remediation_proposal",
        sa.Column(
            "target_auth_revision",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_remediation_proposal_target_auth_revision",
        "remediation_proposal",
        "target_auth_revision >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_remediation_proposal_target_auth_revision",
        "remediation_proposal",
        type_="check",
    )
    op.drop_column("remediation_proposal", "target_auth_revision")
    op.drop_index("ix_execution_target_tenant_status", table_name="execution_target")
    op.drop_constraint(
        "ck_execution_target_auth_revision",
        "execution_target",
        type_="check",
    )
    op.drop_constraint(
        "ck_execution_target_onboarding_status",
        "execution_target",
        type_="check",
    )
    op.drop_column("execution_target", "onboarded_by")
    op.drop_column("execution_target", "onboarded_at")
    op.drop_column("execution_target", "auth_revision")
    op.drop_column("execution_target", "credential_ref")
    op.drop_column("execution_target", "onboarding_status")
