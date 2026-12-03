-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration: V1.1.0__add_poka_yoke_fields
-- Description: Bổ sung rejection_reason cho document_outgoing và processing_note
--   cho document_incoming phục vụ Poka-Yoke state machine.

ALTER TABLE IF EXISTS document_outgoing
    ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
ALTER TABLE IF EXISTS document_incoming
    ADD COLUMN IF NOT EXISTS processing_note TEXT;
