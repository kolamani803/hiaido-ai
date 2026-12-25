"""Require signed tenant context proofs for RLS.

Revision ID: 20261225_0003
Revises: 20261225_0002
Create Date: 2026-12-25 23:30:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261225_0003"
down_revision: str | None = "20261225_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute(
        """
        CREATE TABLE app_context_secret (
            id smallint PRIMARY KEY CHECK (id = 1),
            hmac_key bytea NOT NULL
        );
        REVOKE ALL ON app_context_secret FROM PUBLIC, enterprise_ai_ops_runtime;
        """
    )
    op.execute(
        """
        CREATE FUNCTION app_validate_tenant_context(expected_tenant uuid)
        RETURNS boolean
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            proof text := current_setting('app.tenant_context', true);
            proof_tenant text;
            proof_expiry text;
            proof_signature text;
            secret bytea;
        BEGIN
            proof_tenant := split_part(proof, ':', 1);
            proof_expiry := split_part(proof, ':', 2);
            proof_signature := split_part(proof, ':', 3);
            IF proof_tenant = '' OR proof_expiry = '' OR proof_signature = '' THEN
                RETURN false;
            END IF;
            IF proof_tenant <> expected_tenant::text THEN
                RETURN false;
            END IF;
            BEGIN
                IF proof_expiry::bigint <= extract(epoch FROM clock_timestamp())::bigint THEN
                    RETURN false;
                END IF;
            EXCEPTION WHEN invalid_text_representation THEN
                RETURN false;
            END;
            SELECT hmac_key INTO secret FROM public.app_context_secret WHERE id = 1;
            IF secret IS NULL THEN
                RETURN false;
            END IF;
            RETURN proof_signature = encode(
                hmac(convert_to(proof_tenant || ':' || proof_expiry, 'UTF8'), secret, 'sha256'),
                'hex'
            );
        END
        $$
        """
    )
    op.execute(
        """
        REVOKE ALL ON FUNCTION app_validate_tenant_context(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION app_validate_tenant_context(uuid)
            TO enterprise_ai_ops_runtime;

        DROP POLICY tenant_membership_tenant_isolation ON tenant_membership;
        CREATE POLICY tenant_membership_tenant_isolation
            ON tenant_membership
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (app_validate_tenant_context(tenant_id))
            WITH CHECK (app_validate_tenant_context(tenant_id));

        DROP POLICY project_tenant_isolation ON project;
        CREATE POLICY project_tenant_isolation
            ON project
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (app_validate_tenant_context(tenant_id))
            WITH CHECK (app_validate_tenant_context(tenant_id));

        DROP POLICY audit_event_tenant_isolation ON audit_event;
        CREATE POLICY audit_event_tenant_isolation
            ON audit_event
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (app_validate_tenant_context(tenant_id))
            WITH CHECK (app_validate_tenant_context(tenant_id));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY tenant_membership_tenant_isolation ON tenant_membership;
        CREATE POLICY tenant_membership_tenant_isolation
            ON tenant_membership
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (tenant_id::text = current_setting('app.current_tenant', true))
            WITH CHECK (tenant_id::text = current_setting('app.current_tenant', true));

        DROP POLICY project_tenant_isolation ON project;
        CREATE POLICY project_tenant_isolation
            ON project
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (tenant_id::text = current_setting('app.current_tenant', true))
            WITH CHECK (tenant_id::text = current_setting('app.current_tenant', true));

        DROP POLICY audit_event_tenant_isolation ON audit_event;
        CREATE POLICY audit_event_tenant_isolation
            ON audit_event
            FOR ALL
            TO enterprise_ai_ops_runtime
            USING (tenant_id::text = current_setting('app.current_tenant', true))
            WITH CHECK (tenant_id::text = current_setting('app.current_tenant', true));
        """
    )
    op.execute("DROP FUNCTION app_validate_tenant_context(uuid)")
    op.drop_table("app_context_secret")
