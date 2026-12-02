-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration: V1.1.0__add_expense_voucher_fields
-- Description: Bo sung voucher_code, vendor_name va rejection_reason cho finance_expense_requests phuc vu Poka-Yoke.

ALTER TABLE IF EXISTS finance_expense_requests
    ADD COLUMN IF NOT EXISTS voucher_code VARCHAR(100);
ALTER TABLE IF EXISTS finance_expense_requests
    ADD COLUMN IF NOT EXISTS vendor_name VARCHAR(255);
ALTER TABLE IF EXISTS finance_expense_requests
    ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
