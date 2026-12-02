-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Seed DDL & Sample Data cho template-module (chạy trong schema tenant_<uuid>).

CREATE TABLE IF NOT EXISTS template_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(255) NOT NULL,
    description TEXT,
    status VARCHAR(50) NOT NULL DEFAULT 'OPEN',
    priority VARCHAR(20) NOT NULL DEFAULT 'NORMAL',
    owner_id UUID,
    resolution TEXT,
    sla_deadline TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO template_items (id, title, description, status, priority) VALUES
    ('11111111-0000-0000-0000-000000000001', 'Bản ghi mẫu đầu tiên', 'Dữ liệu khởi tạo từ plugin template', 'OPEN', 'NORMAL')
ON CONFLICT (id) DO NOTHING;
