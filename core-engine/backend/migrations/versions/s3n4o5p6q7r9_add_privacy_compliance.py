# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""add data_consents and dsar_requests tables with FORCE RLS for ND 13/2023

Revision ID: s3n4o5p6q7r9
Revises: r2m3n4o5p6q8
Create Date: 2026-12-02

Implements NĐ 13/2023 Personal Data Protection Law compliance (DX-OS Ch. 10.3):
- data_consents (consent lifecycle + 4-level data classification)
- dsar_requests (DSAR anonymization / deletion audit trail)
"""

from collections.abc import Sequence

from alembic import op

revision: str = "s3n4o5p6q7r9"
down_revision: str | None = "r2m3n4o5p6q8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS data_consents (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            subject_user_id UUID NULL,
            subject_email VARCHAR(255) NOT NULL,
            subject_name VARCHAR(255) NULL,
            purpose VARCHAR(255) NOT NULL,
            data_classification VARCHAR(32) NOT NULL DEFAULT 'CONFIDENTIAL',
            legal_basis VARCHAR(100) NOT NULL DEFAULT 'CONSENT_ND13_2023',
            policy_version VARCHAR(50) NOT NULL DEFAULT '1.0',
            status VARCHAR(32) NOT NULL DEFAULT 'GRANTED',
            granted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            withdrawn_at TIMESTAMPTZ NULL,
            withdrawn_reason TEXT NULL,
            ip_address VARCHAR(64) NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_data_consents_id ON data_consents (id);")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_data_consents_tenant_id "
        "ON data_consents (tenant_id);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_data_consents_tenant_email "
        "ON data_consents (tenant_id, subject_email);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_data_consents_tenant_status "
        "ON data_consents (tenant_id, status);"
    )

    op.execute("ALTER TABLE data_consents ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE data_consents FORCE ROW LEVEL SECURITY;")
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_data_consents ON data_consents;"
    )
    op.execute("""
        CREATE POLICY tenant_isolation_policy_data_consents ON data_consents
            FOR ALL TO PUBLIC
            USING (
                current_setting('app.current_tenant_id', true) = '__system__'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            )
            WITH CHECK (
                current_setting('app.current_tenant_id', true) = '__system__'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            );
        """)

    op.execute("""
        CREATE TABLE IF NOT EXISTS dsar_requests (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            target_user_id UUID NULL,
            subject_email_hash VARCHAR(64) NOT NULL,
            request_type VARCHAR(32) NOT NULL DEFAULT 'ANONYMIZE',
            status VARCHAR(32) NOT NULL DEFAULT 'COMPLETED',
            reason TEXT NULL,
            requested_by UUID NULL,
            affected_tables JSONB NOT NULL DEFAULT '[]'::jsonb,
            summary JSONB NOT NULL DEFAULT '{}'::jsonb,
            completed_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_dsar_requests_id ON dsar_requests (id);")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_dsar_requests_tenant_id "
        "ON dsar_requests (tenant_id);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_dsar_requests_tenant_created "
        "ON dsar_requests (tenant_id, created_at);"
    )

    op.execute("ALTER TABLE dsar_requests ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE dsar_requests FORCE ROW LEVEL SECURITY;")
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_dsar_requests ON dsar_requests;"
    )
    op.execute("""
        CREATE POLICY tenant_isolation_policy_dsar_requests ON dsar_requests
            FOR ALL TO PUBLIC
            USING (
                current_setting('app.current_tenant_id', true) = '__system__'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            )
            WITH CHECK (
                current_setting('app.current_tenant_id', true) = '__system__'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            );
        """)


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_dsar_requests ON dsar_requests;"
    )
    op.execute("DROP INDEX IF EXISTS idx_dsar_requests_tenant_created;")
    op.execute("DROP INDEX IF EXISTS ix_dsar_requests_tenant_id;")
    op.execute("DROP INDEX IF EXISTS ix_dsar_requests_id;")
    op.execute("DROP TABLE IF EXISTS dsar_requests;")

    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_data_consents ON data_consents;"
    )
    op.execute("DROP INDEX IF EXISTS idx_data_consents_tenant_status;")
    op.execute("DROP INDEX IF EXISTS idx_data_consents_tenant_email;")
    op.execute("DROP INDEX IF EXISTS ix_data_consents_tenant_id;")
    op.execute("DROP INDEX IF EXISTS ix_data_consents_id;")
    op.execute("DROP TABLE IF EXISTS data_consents;")
