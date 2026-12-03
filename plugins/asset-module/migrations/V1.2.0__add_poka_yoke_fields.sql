-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration: V1.2.0__add_poka_yoke_fields
-- Description: Bổ sung biên bản kiểm kê (inventory_report_ref) và lý do từ chối
--   (rejection_reason) cho asset_disposal_requests & asset_requests phục vụ Poka-Yoke.

ALTER TABLE IF EXISTS asset_disposal_requests
    ADD COLUMN IF NOT EXISTS inventory_report_ref VARCHAR(255);
ALTER TABLE IF EXISTS asset_disposal_requests
    ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
ALTER TABLE IF EXISTS asset_requests
    ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
