# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""add notifications and sla_events tables with FORCE RLS

Revision ID: t4o5p6q7r8s0
Revises: s3n4o5p6q7r9
Create Date: 2026-12-04

Implements Persistent HITL Notification Center (#937) and Generic SLA Watchdog (#938):
- notifications (tenant-isolated with user_id / target_role and HITL action status)
- sla_events (tenant-isolated SLA tracking & warning/breach dedup across 9/9 plugins)
"""

from collections.abc import Sequence

from alembic import op

revision: str = "t4o5p6q7r8s0"
down_revision: str | None = "s3n4o5p6q7r9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NULL,
            target_role VARCHAR(100) NULL,
            category VARCHAR(32) NOT NULL DEFAULT 'SYSTEM',
            severity VARCHAR(16) NOT NULL DEFAULT 'info',
            title VARCHAR(255) NOT NULL,
            message TEXT NOT NULL,
            action_type VARCHAR(64) NULL,
            action_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            action_status VARCHAR(32) NOT NULL DEFAULT 'NONE',
            dedup_key VARCHAR(255) NULL,
            is_read BOOLEAN NOT NULL DEFAULT FALSE,
            read_at TIMESTAMPTZ NULL,
            acted_by UUID NULL,
            acted_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_notifications_id ON notifications (id);")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_notifications_tenant_id "
        "ON notifications (tenant_id);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_notifications_tenant_created "
        "ON notifications (tenant_id, created_at DESC);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_notifications_tenant_user_read "
        "ON notifications (tenant_id, user_id, is_read);"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_notifications_tenant_dedup "
        "ON notifications (tenant_id, dedup_key) WHERE dedup_key IS NOT NULL;"
    )

    op.execute("ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE notifications FORCE ROW LEVEL SECURITY;")
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_notifications ON notifications;"
    )
    op.execute("""
        CREATE POLICY tenant_isolation_policy_notifications ON notifications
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
        CREATE TABLE IF NOT EXISTS sla_events (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            plugin_code VARCHAR(100) NOT NULL,
            table_name VARCHAR(100) NOT NULL,
            record_id VARCHAR(128) NOT NULL,
            priority VARCHAR(32) NULL,
            status VARCHAR(32) NOT NULL,
            resolve_hours DOUBLE PRECISION NOT NULL,
            elapsed_hours DOUBLE PRECISION NOT NULL DEFAULT 0,
            warning_threshold_pct INTEGER NOT NULL DEFAULT 80,
            escalate_to_role VARCHAR(100) NULL,
            due_at TIMESTAMPTZ NULL,
            notified_warning_at TIMESTAMPTZ NULL,
            notified_breach_at TIMESTAMPTZ NULL,
            resolved_at TIMESTAMPTZ NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_sla_events_tenant_record
                UNIQUE (tenant_id, plugin_code, table_name, record_id)
        );
        """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_sla_events_id ON sla_events (id);")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_sla_events_tenant_id ON sla_events (tenant_id);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_sla_events_tenant_plugin_status "
        "ON sla_events (tenant_id, plugin_code, status);"
    )

    op.execute("ALTER TABLE sla_events ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE sla_events FORCE ROW LEVEL SECURITY;")
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_sla_events ON sla_events;"
    )
    op.execute("""
        CREATE POLICY tenant_isolation_policy_sla_events ON sla_events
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
        "DROP POLICY IF EXISTS tenant_isolation_policy_sla_events ON sla_events;"
    )
    op.execute("DROP INDEX IF EXISTS idx_sla_events_tenant_plugin_status;")
    op.execute("DROP INDEX IF EXISTS ix_sla_events_tenant_id;")
    op.execute("DROP INDEX IF EXISTS ix_sla_events_id;")
    op.execute("DROP TABLE IF EXISTS sla_events;")

    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_notifications ON notifications;"
    )
    op.execute("DROP INDEX IF EXISTS uq_notifications_tenant_dedup;")
    op.execute("DROP INDEX IF EXISTS idx_notifications_tenant_user_read;")
    op.execute("DROP INDEX IF EXISTS idx_notifications_tenant_created;")
    op.execute("DROP INDEX IF EXISTS ix_notifications_tenant_id;")
    op.execute("DROP INDEX IF EXISTS ix_notifications_id;")
    op.execute("DROP TABLE IF EXISTS notifications;")
