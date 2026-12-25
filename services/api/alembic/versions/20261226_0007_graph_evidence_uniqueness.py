"""Enforce graph evidence uniqueness despite nullable subject keys.

Revision ID: 20261226_0007
Revises: 20261226_0006
Create Date: 2026-12-26 06:30:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261226_0007"
down_revision: str | None = "20261226_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_graph_evidence_reference",
        "graph_evidence",
        type_="unique",
    )
    op.create_index(
        "uq_graph_evidence_resource_reference",
        "graph_evidence",
        ["tenant_id", "subject_type", "source_reference", "resource_id"],
        unique=True,
        postgresql_where=sa.text("subject_type = 'resource'"),
    )
    op.create_index(
        "uq_graph_evidence_relationship_reference",
        "graph_evidence",
        ["tenant_id", "subject_type", "source_reference", "relationship_id"],
        unique=True,
        postgresql_where=sa.text("subject_type = 'relationship'"),
    )


def downgrade() -> None:
    op.drop_index("uq_graph_evidence_relationship_reference", table_name="graph_evidence")
    op.drop_index("uq_graph_evidence_resource_reference", table_name="graph_evidence")
    op.create_unique_constraint(
        "uq_graph_evidence_reference",
        "graph_evidence",
        [
            "tenant_id",
            "subject_type",
            "source_reference",
            "resource_id",
            "relationship_id",
        ],
    )
