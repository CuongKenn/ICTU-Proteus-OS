// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from "vitest";
import {
  buildDeterministicBlueprint,
  rebuildArtifactsFromUiSchema,
  sanitizeSqlIdentifier,
  slugifyPluginCode,
} from "./studioBlueprint";

describe("studioBlueprint", () => {
  it("generates domain-aware multi-tab clinic blueprint without forbidden identifiers", () => {
    const bp = buildDeterministicBlueprint(
      "Quản lý Phòng Khám",
      "Quản lý hồ sơ bệnh nhân, lịch khám bác sĩ và đơn thuốc."
    );
    expect(bp.codeName).toBe("quan-ly-phong-kham-module");
    expect(bp.uiSchema.tabs.length).toBe(3);
    expect(bp.workflows.length).toBe(8);
    expect(bp.manifestYaml).toContain('name: "quan-ly-phong-kham-module"');
    expect(bp.manifestYaml).toContain("workflows/status_update.json");
    expect(bp.manifestYaml).toContain("process:");
    expect(bp.manifestYaml).toContain("required_fields:");
    expect(bp.manifestYaml).toContain("sla:");
    expect(bp.seedSql).toContain("CREATE TABLE IF NOT EXISTS");
    expect(bp.seedSql).toContain("INSERT INTO");
  });

  it("avoids official protected plugin names and forbidden lo_ SQL pattern", () => {
    expect(slugifyPluginCode("HR")).toBe("studio-hr-module");
    expect(sanitizeSqlIdentifier("location_name")).not.toContain("lo_");
  });

  it("synchronizes manifest, SQL, and +2 n8n workflows when adding a tab", () => {
    const bp = buildDeterministicBlueprint("Quản lý Kho", "Quản lý tồn kho");
    expect(bp.workflows.length).toBe(6);
    const nextUi = {
      ...bp.uiSchema,
      tabs: [
        ...bp.uiSchema.tabs,
        {
          id: "audit",
          label: "Kiểm kê kho",
          table: "quan_audit",
          singular: "Phiếu kiểm kê",
          status_field: "status",
          statuses: bp.uiSchema.tabs[0].statuses,
          columns: [
            { key: "name", label: "Tên phiếu", type: "text" as const, required: true },
            { key: "status", label: "Trạng thái", type: "select" as const, required: true },
          ],
        },
      ],
    };
    const rebuilt = rebuildArtifactsFromUiSchema(bp.codeName, nextUi, undefined, true);
    expect(rebuilt.workflows.length).toBe(8);
    expect(rebuilt.manifestYaml).toContain("quan_audit");
    expect(rebuilt.manifestYaml).toContain("workflows/audit_read.json");
    expect(rebuilt.manifestYaml).toContain("reviewed: true");
    expect(rebuilt.seedSql).toContain("CREATE TABLE IF NOT EXISTS quan_audit");
  });

  it("normalizes DD/MM/YYYY seed dates to YYYY-MM-DD and converts invalid dates to NULL", () => {
    const bp = buildDeterministicBlueprint("Quản lý Sự kiện", "Quản lý sự kiện doanh nghiệp");
    const tab = bp.uiSchema.tabs[0];
    const nextUi = {
      ...bp.uiSchema,
      tabs: [
        {
          ...tab,
          columns: [
            { key: "name", label: "Tên", type: "text" as const, required: true },
            { key: "event_date", label: "Ngày tổ chức", type: "date" as const, required: false },
            { key: "status", label: "Trạng thái", type: "select" as const, required: true },
          ],
        },
      ],
    };
    const rebuilt = rebuildArtifactsFromUiSchema(bp.codeName, nextUi, {
      [tab.table]: [
        { name: "Hội thảo A", event_date: "08/12/2026", status: "ACTIVE" },
        { name: "Hội thảo B", event_date: "Chưa xác định", status: "PENDING" },
        { name: "Hội thảo C", event_date: "2026-02-31", status: "PENDING" },
      ],
    });
    expect(rebuilt.seedSql).toContain("'2026-12-08'");
    expect(rebuilt.seedSql).not.toContain("'08/12/2026'");
    expect(rebuilt.seedSql).not.toContain("'Chưa xác định'");
    expect(rebuilt.seedSql).not.toContain("'2026-02-31'");
    expect(rebuilt.seedSql).toContain("NULL");
  });
});
