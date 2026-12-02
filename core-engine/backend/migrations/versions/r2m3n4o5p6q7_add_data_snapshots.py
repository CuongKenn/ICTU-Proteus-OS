# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""add data_snapshots append-only table with RLS

Revision ID: r2m3n4o5p6q7
Revises: q1l2m3n4o5p6
Create Date: 2026-12-02

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "r2m3n4o5p6q7"
down_revision: str | None = "q1l2m3n4o5p6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("path", sa.String(length=512), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column(
            "tables",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "row_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "size_bytes",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_data_snapshots_id", "data_snapshots", ["id"], unique=False)
    op.create_index(
        "ix_data_snapshots_tenant_id", "data_snapshots", ["tenant_id"], unique=False
    )
    op.create_index(
        "idx_data_snapshots_tenant_created",
        "data_snapshots",
        ["tenant_id", "created_at"],
        unique=False,
    )

    op.execute("ALTER TABLE data_snapshots ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE data_snapshots FORCE ROW LEVEL SECURITY;")
    op.execute("""
        CREATE POLICY tenant_isolation_policy_data_snapshots_select
            ON data_snapshots
            FOR SELECT TO PUBLIC
            USING (
                current_setting('app.current_tenant_id', true) = '__system__'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            );
        """)
    op.execute("""
        CREATE POLICY tenant_isolation_policy_data_snapshots_insert
            ON data_snapshots
            FOR INSERT TO PUBLIC
            WITH CHECK (
                current_setting('app.current_tenant_id', true) = '__system__'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            );
        """)

    # Append-only guard: cấm UPDATE/DELETE bản ghi snapshot để đảm bảo truy vết pháp lý
    op.execute("""
        CREATE OR REPLACE FUNCTION fn_prevent_data_snapshot_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'data_snapshots is append-only: % is forbidden', TG_OP;
        END;
        $$ LANGUAGE plpgsql;
        """)
    op.execute("""
        CREATE TRIGGER trg_prevent_data_snapshot_mutation
        BEFORE UPDATE OR DELETE ON data_snapshots
        FOR EACH ROW
        EXECUTE FUNCTION fn_prevent_data_snapshot_mutation();
        """)


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_prevent_data_snapshot_mutation ON data_snapshots;"
    )
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_data_snapshot_mutation();")
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_data_snapshots_insert ON data_snapshots;"
    )
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_data_snapshots_select ON data_snapshots;"
    )
    op.drop_index("idx_data_snapshots_tenant_created", table_name="data_snapshots")
    op.drop_index("ix_data_snapshots_tenant_id", table_name="data_snapshots")
    op.drop_index("ix_data_snapshots_id", table_name="data_snapshots")
    op.drop_table("data_snapshots")
