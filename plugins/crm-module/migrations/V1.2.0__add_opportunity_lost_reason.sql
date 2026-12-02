-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration: V1.2.0__add_opportunity_lost_reason
-- Description: Bo sung cot lost_reason cho crm_opportunities phuc vu Poka-Yoke state machine.

ALTER TABLE IF EXISTS crm_opportunities
    ADD COLUMN IF NOT EXISTS lost_reason TEXT;
