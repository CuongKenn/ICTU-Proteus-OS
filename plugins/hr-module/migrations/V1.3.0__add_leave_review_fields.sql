-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration: V1.3.0__add_leave_review_fields
-- Description: Bo sung approved_by va reviewer_note cho hr_leave_requests phuc vu Poka-Yoke.

ALTER TABLE IF EXISTS hr_leave_requests
    ADD COLUMN IF NOT EXISTS approved_by UUID;
ALTER TABLE IF EXISTS hr_leave_requests
    ADD COLUMN IF NOT EXISTS reviewer_note TEXT;
