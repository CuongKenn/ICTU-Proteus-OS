-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration: V1.1.0__add_poka_yoke_fields
-- Description: Bổ sung minutes_summary, cancel_reason cho meeting_bookings và
--   completion_note cho meeting_action_items phục vụ Poka-Yoke state machine.

ALTER TABLE IF EXISTS meeting_bookings
    ADD COLUMN IF NOT EXISTS minutes_summary TEXT;
ALTER TABLE IF EXISTS meeting_bookings
    ADD COLUMN IF NOT EXISTS cancel_reason TEXT;
ALTER TABLE IF EXISTS meeting_action_items
    ADD COLUMN IF NOT EXISTS completion_note TEXT;
