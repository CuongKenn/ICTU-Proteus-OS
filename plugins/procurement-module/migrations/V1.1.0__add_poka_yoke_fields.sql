-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration: V1.1.0__add_poka_yoke_fields
-- Description: Bo sung vendor_id, voucher_code va rejection_reason cho PO phuc vu Poka-Yoke.

ALTER TABLE IF EXISTS procurement_purchase_orders
    ADD COLUMN IF NOT EXISTS vendor_id UUID REFERENCES procurement_vendors(id);
ALTER TABLE IF EXISTS procurement_purchase_orders
    ADD COLUMN IF NOT EXISTS voucher_code VARCHAR(100);
ALTER TABLE IF EXISTS procurement_purchase_orders
    ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
