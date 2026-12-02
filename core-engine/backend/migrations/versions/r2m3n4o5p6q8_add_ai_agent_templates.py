# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""add ai_agent_templates table with RLS and default templates seed

Revision ID: r2m3n4o5p6q8
Revises: r2m3n4o5p6q7
Create Date: 2026-12-02

Closes:
- #905 (T4.1): ai_agent_templates model + migration + FORCE RLS
- #908 (T4.4): Idempotent seed of default CSKH / Pháp chế / Phân tích templates
"""

from collections.abc import Sequence

from alembic import op

revision: str = "r2m3n4o5p6q8"
down_revision: str | None = "r2m3n4o5p6q7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS ai_agent_templates (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            slug VARCHAR(100) NOT NULL,
            name VARCHAR(200) NOT NULL,
            description TEXT NULL,
            system_prompt TEXT NOT NULL,
            collection_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            allowed_actions JSONB NOT NULL DEFAULT '[]'::jsonb,
            is_default BOOLEAN NOT NULL DEFAULT FALSE,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_by UUID NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_ai_agent_templates_tenant_slug UNIQUE (tenant_id, slug)
        );
        """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_agent_templates_id "
        "ON ai_agent_templates (id);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_agent_templates_tenant_id "
        "ON ai_agent_templates (tenant_id);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_ai_agent_templates_tenant_active "
        "ON ai_agent_templates (tenant_id, is_active);"
    )

    op.execute("ALTER TABLE ai_agent_templates ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE ai_agent_templates FORCE ROW LEVEL SECURITY;")
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_ai_agent_templates "
        "ON ai_agent_templates;"
    )
    op.execute("""
        CREATE POLICY tenant_isolation_policy_ai_agent_templates ON ai_agent_templates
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

    # Seed 3 default templates idempotently for existing tenants (#908)
    op.execute("""
        DO $$
        DECLARE
            prev_tenant TEXT;
        BEGIN
            prev_tenant := current_setting('app.current_tenant_id', true);
            PERFORM set_config('app.current_tenant_id', '__system__', true);

            INSERT INTO ai_agent_templates (
                id, tenant_id, slug, name, description, system_prompt,
                collection_ids, allowed_actions, is_default, is_active
            )
            SELECT
                (
                    substr(md5(t.id::text || ':' || tpl.slug), 1, 8) || '-' ||
                    substr(md5(t.id::text || ':' || tpl.slug), 9, 4) || '-' ||
                    '4' || substr(md5(t.id::text || ':' || tpl.slug), 14, 3) || '-' ||
                    '8' || substr(md5(t.id::text || ':' || tpl.slug), 18, 3) || '-' ||
                    substr(md5(t.id::text || ':' || tpl.slug), 21, 12)
                )::uuid,
                t.id,
                tpl.slug,
                tpl.name,
                tpl.description,
                tpl.system_prompt,
                tpl.collection_ids::jsonb,
                tpl.allowed_actions::jsonb,
                tpl.is_default,
                TRUE
            FROM tenants t
            CROSS JOIN (
                VALUES
                    (
                        'cskh',
                        'Trợ lý CSKH & Support',
                        'Hỗ trợ khách hàng, tra cứu hợp đồng/ticket và gợi ý phản hồi chuẩn lịch sự.',
                        'Bạn là Trợ lý CSKH của doanh nghiệp. Trả lời lịch sự, rõ ràng bằng tiếng Việt, ưu tiên tra cứu kho tri thức CSKH và ticket trước khi trả lời. Không tự ý thực hiện thao tác thay đổi dữ liệu nhạy cảm nếu không được phép.',
                        '[]',
                        '["core.chat.reply", "core.knowledge.search", "crm.customers.list", "it.tickets.list"]'::text,
                        TRUE
                    ),
                    (
                        'phap-che',
                        'Trợ lý Pháp chế & Tuân thủ',
                        'Tra cứu quy định nội bộ, điều khoản hợp đồng và đối chiếu nguồn chính xác.',
                        'Bạn là Trợ lý Pháp chế & Tuân thủ. Mọi nhận định phải bám sát trích dẫn từ kho tri thức nội bộ và văn bản quy phạm. Tuyệt đối không suy diễn hoặc bịa điều khoản khi không có nguồn.',
                        '[]',
                        '["core.chat.reply", "core.knowledge.search"]'::text,
                        FALSE
                    ),
                    (
                        'phan-tich',
                        'Trợ lý Phân tích Vận hành',
                        'Tổng hợp số liệu vận hành, chỉ số độ chín số và danh sách plugin/nhân sự.',
                        'Bạn là Trợ lý Phân tích Vận hành. Tập trung tổng hợp dữ liệu khách quan theo cấu trúc ngắn gọn, nêu rõ số liệu và đề xuất bước hành động tiếp theo cho quản lý.',
                        '[]',
                        '["core.chat.reply", "core.knowledge.search", "core.plugins.list", "core.users.list"]'::text,
                        FALSE
                    )
            ) AS tpl(slug, name, description, system_prompt, collection_ids, allowed_actions, is_default)
            ON CONFLICT (tenant_id, slug) DO NOTHING;

            PERFORM set_config('app.current_tenant_id', COALESCE(prev_tenant, ''), true);
        END $$;
        """)


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy_ai_agent_templates "
        "ON ai_agent_templates;"
    )
    op.execute("DROP INDEX IF EXISTS idx_ai_agent_templates_tenant_active;")
    op.execute("DROP INDEX IF EXISTS ix_ai_agent_templates_tenant_id;")
    op.execute("DROP INDEX IF EXISTS ix_ai_agent_templates_id;")
    op.execute("DROP TABLE IF EXISTS ai_agent_templates;")
