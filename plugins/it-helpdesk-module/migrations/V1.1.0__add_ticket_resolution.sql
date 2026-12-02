-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration: V1.1.0__add_ticket_resolution
-- Description: Bổ sung cột resolution phục vụ rào chắn Poka-Yoke khi đóng/hoàn tất ticket (#904).

ALTER TABLE it_tickets ADD COLUMN IF NOT EXISTS resolution TEXT;
