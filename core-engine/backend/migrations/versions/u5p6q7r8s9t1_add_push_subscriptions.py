# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""add push_subscriptions table with FORCE RLS for PWA Web Push

Revision ID: u5p6q7r8s9t1
Revises: t4o5p6q7r8s0
Create Date: 2026-12-10

Implements tenant-isolated Web Push subscription storage for HITL & SLA alerts:
- push_subscriptions (ENABLE + FORCE ROW LEVEL SECURITY, tenant_isolation_policy_push_subscriptions)
"""

from collections.abc import Sequence

from alembic import op

revision: str = "u5p6q7r8s9t1"
down_revision: str | None = "t4o5p6q7r8s0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS push_subscriptions (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL,
            endpoint TEXT NOT NULL,
            p256dh VARCHAR(255) NOT NULL,
            auth VARCHAR(255) NOT NULL,
            user_agent VARCHAR(512) NULL,
            device_label VARCHAR(120) NULL,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            last_pushed_at TIMESTAMPTZ NULL,
            failure_count INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_push_subscriptions_tenant_user_endpoint
                UNIQUE (tenant_id, user_id, endpoint)
        );
        """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_push_subscriptions_id "
        "ON push_subscriptions (id);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_push_subscriptions_tenant_id "
        "ON push_subscriptions (tenant_id);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_push_subscriptions_tenant_active "
        "ON push_subscriptions (tenant_id, is_active);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_push_subscriptions_tenant_user "
        "ON push_subscriptions (tenant_id, user_id);"
    )

    op.execute("ALTER TABLE push_subscriptions ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE push_subscriptions FORCE ROW LEVEL SECURITY;")
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_push_subscriptions "
        "ON push_subscriptions;"
    )
    op.execute("""
        CREATE POLICY tenant_isolation_policy_push_subscriptions ON push_subscriptions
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
        "DROP POLICY IF EXISTS tenant_isolation_policy_push_subscriptions "
        "ON push_subscriptions;"
    )
    op.execute("DROP INDEX IF EXISTS idx_push_subscriptions_tenant_user;")
    op.execute("DROP INDEX IF EXISTS idx_push_subscriptions_tenant_active;")
    op.execute("DROP INDEX IF EXISTS ix_push_subscriptions_tenant_id;")
    op.execute("DROP INDEX IF EXISTS ix_push_subscriptions_id;")
    op.execute("DROP TABLE IF EXISTS push_subscriptions;")
