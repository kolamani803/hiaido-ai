"""Initial tenant schema with forced RLS.

Revision ID: 20261225_0001
Revises:
Create Date: 2026-12-25 22:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_roles WHERE rolname = 'enterprise_ai_ops_runtime'
            ) THEN
                CREATE ROLE enterprise_ai_ops_runtime
                    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_roles WHERE rolname = 'enterprise_ai_ops_identity'
            ) THEN
                CREATE ROLE enterprise_ai_ops_identity
                    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
            END IF;
        END
        $$
        """
    )
    op.execute(
        """
        ALTER ROLE enterprise_ai_ops_runtime
            NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
        """
    )
    op.execute(
        """
        ALTER ROLE enterprise_ai_ops_identity
            NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
        """
    )

    op.create_table(
        "tenant",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("simulation", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_tenant_name"),
    )
    op.create_table(
        "actor",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("issuer", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("issuer", "subject", name="uq_actor_issuer_subject"),
    )
    op.create_table(
        "tenant_membership",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("roles", postgresql.ARRAY(sa.String(length=32)), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["actor.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "actor_id", name="uq_tenant_membership_actor"),
        sa.CheckConstraint(
            "cardinality(roles) > 0 "
            "AND roles <@ ARRAY['tenant_admin', 'operator', 'approver', 'viewer']::varchar[]",
            name="ck_tenant_membership_roles_not_empty",
        ),
    )
    op.create_index(
        "ix_tenant_membership_actor_id", "tenant_membership", ["actor_id"], unique=False
    )
    op.create_table(
        "project",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_project_tenant_name"),
    )
    op.create_index("ix_project_tenant_id", "project", ["tenant_id"], unique=False)

    op.execute(
        """
        CREATE FUNCTION app_resolve_principal(
            principal_issuer text,
            principal_subject text
        )
        RETURNS TABLE(issuer text, subject text, tenant_id uuid, roles varchar(32)[])
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT a.issuer, a.subject, m.tenant_id, m.roles
            FROM public.actor AS a
            LEFT JOIN public.tenant_membership AS m ON m.actor_id = a.id
            WHERE a.issuer = principal_issuer AND a.subject = principal_subject
        $$
        """
    )
    op.execute(
        """
        REVOKE ALL ON FUNCTION app_resolve_principal(text, text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION app_resolve_principal(text, text)
            TO enterprise_ai_ops_runtime
        """
    )

    op.execute(
        """
        ALTER TABLE tenant_membership ENABLE ROW LEVEL SECURITY;
        ALTER TABLE tenant_membership FORCE ROW LEVEL SECURITY;
        CREATE POLICY tenant_membership_tenant_isolation
            ON tenant_membership
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (tenant_id::text = current_setting('app.current_tenant', true))
            WITH CHECK (tenant_id::text = current_setting('app.current_tenant', true));
        CREATE POLICY tenant_membership_identity_resolver
            ON tenant_membership
            FOR SELECT
            TO enterprise_ai_ops_identity
            USING (true);
        """
    )
    op.execute(
        """
        ALTER TABLE project ENABLE ROW LEVEL SECURITY;
        ALTER TABLE project FORCE ROW LEVEL SECURITY;
        CREATE POLICY project_tenant_isolation
            ON project
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (tenant_id::text = current_setting('app.current_tenant', true))
            WITH CHECK (tenant_id::text = current_setting('app.current_tenant', true));
        """
    )
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE, DELETE
            ON tenant_membership, project TO enterprise_ai_ops_runtime;
        GRANT USAGE ON SCHEMA public
            TO enterprise_ai_ops_runtime, enterprise_ai_ops_identity;
        GRANT SELECT ON actor, tenant_membership TO enterprise_ai_ops_identity;
        ALTER FUNCTION app_resolve_principal(text, text)
            OWNER TO enterprise_ai_ops_identity;
        """
    )
    op.execute(
        """
        REVOKE ALL ON actor FROM enterprise_ai_ops_runtime;
        REVOKE ALL ON tenant FROM enterprise_ai_ops_runtime;
        REVOKE ALL ON FUNCTION app_resolve_principal(text, text)
            FROM enterprise_ai_ops_identity;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP FUNCTION app_resolve_principal(text, text)
        """
    )
    op.drop_index("ix_project_tenant_id", table_name="project")
    op.drop_table("project")
    op.drop_index("ix_tenant_membership_actor_id", table_name="tenant_membership")
    op.drop_table("tenant_membership")
    op.drop_table("actor")
    op.drop_table("tenant")
