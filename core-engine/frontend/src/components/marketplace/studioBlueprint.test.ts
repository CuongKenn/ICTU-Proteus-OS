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
});
