-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration: V1.1.0__add_poka_yoke_fields
-- Description: Bổ sung acceptance_report_url, cancel_reason cho project_projects và
--   completion_summary cho project_tasks phục vụ Poka-Yoke state machine.

ALTER TABLE IF EXISTS project_projects
    ADD COLUMN IF NOT EXISTS acceptance_report_url VARCHAR(1024);
ALTER TABLE IF EXISTS project_projects
    ADD COLUMN IF NOT EXISTS cancel_reason TEXT;
ALTER TABLE IF EXISTS project_tasks
    ADD COLUMN IF NOT EXISTS completion_summary TEXT;
