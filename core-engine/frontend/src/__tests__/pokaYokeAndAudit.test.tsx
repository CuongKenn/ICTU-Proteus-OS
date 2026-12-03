// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import {
  evaluateTransitionForm,
  getTransitionRequiredFields,
  getValidTargetStates,
  type ProcessEntitySpec,
} from "@/lib/pokaYoke";
import { PokaYokeGuideBar } from "@/components/plugins/PokaYokeGuideBar";
import { AuditLogsTab } from "@/components/settings/AuditLogsTab";
import api from "@/lib/api";

vi.mock("@/lib/api", () => ({
  __esModule: true,
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
  extractErrorMessage: (err: unknown, fallback = "Lỗi") =>
    err instanceof Error ? err.message : fallback,
}));

const PROJECT_ENTITY: ProcessEntitySpec = {
  table: "project_projects",
  status_field: "status",
  initial_state: "PLANNING",
  states: ["PLANNING", "ACTIVE", "ON_HOLD", "COMPLETED", "CANCELLED"],
  transitions: [
    { from: "PLANNING", to: "ACTIVE", required_fields: ["manager_id", "start_date", "end_date"] },
    { from: "ACTIVE", to: "ON_HOLD" },
    {
      from: "ACTIVE",
      to: "COMPLETED",
      required_fields: ["manager_id", "acceptance_report_url"],
      guard: {
        required_fields: ["manager_id", "acceptance_report_url"],
        allowed_roles: ["project_manager"],
        no_open_children: [
          { table: "project_tasks", foreign_key: "project_id", status_field: "status", closed_states: ["DONE"] },
        ],
        error_message: "Thiếu nghiệm thu hoặc còn task chưa DONE",
      },
    },
    { from: "*", to: "CANCELLED", required_fields: ["cancel_reason"] },
  ],
};

describe("pokaYoke helper & UI components", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("lọc đúng trạng thái đích hợp lệ và đánh giá form Poka-Yoke", () => {
    expect(getValidTargetStates(PROJECT_ENTITY, "PLANNING")).toEqual(["ACTIVE", "CANCELLED"]);
    expect(getValidTargetStates(PROJECT_ENTITY, "ACTIVE")).toEqual([
      "ON_HOLD",
      "COMPLETED",
      "CANCELLED",
    ]);

    const trComplete = PROJECT_ENTITY.transitions[2];
    expect(getTransitionRequiredFields(trComplete)).toEqual([
      "manager_id",
      "acceptance_report_url",
    ]);

    const blocked = evaluateTransitionForm(
      PROJECT_ENTITY,
      "ACTIVE",
      "COMPLETED",
      { manager_id: "u1", acceptance_report_url: "" },
      { project_tasks: 3 }
    );
    expect(blocked.valid).toBe(false);
    expect(blocked.missingFields).toEqual(["acceptance_report_url"]);
    expect(blocked.openChildrenViolations[0].openCount).toBe(3);

    const passed = evaluateTransitionForm(
      PROJECT_ENTITY,
      "ACTIVE",
      "COMPLETED",
      { manager_id: "u1", acceptance_report_url: "https://wiki.local/bbnt.pdf" },
      { project_tasks: 0 }
    );
    expect(passed.valid).toBe(true);
  });

  it("render PokaYokeGuideBar và mở rộng xem trường bắt buộc (*)", async () => {
    vi.mocked(api.get).mockResolvedValueOnce({
      data: {
        plugin: "project-module",
        version: "1.1.0",
        process: { entities: [PROJECT_ENTITY] },
        sla: {
          business_hours_only: true,
          rules: [
            { table: "project_tasks", priority: "URGENT", response_hours: 2, resolve_hours: 8 },
          ],
        },
      },
    } as never);

    render(<PokaYokeGuideBar pluginCode="project-module" />);

    await waitFor(() => expect(screen.getByText("Poka-Yoke Active")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Xem quy tắc/ }));

    expect(screen.getByText("manager_id*")).toBeInTheDocument();
  });

  it("AuditLogsTab tải nhật ký, lọc OFFBOARD và xuất báo cáo SHA-256", async () => {
    vi.mocked(api.get).mockImplementation(async (url: string) => {
      if (url === "/v1/audit-logs") {
        return {
          data: {
            total: 1,
            items: [
              {
                id: "1",
                tenant_id: "t1",
                user_id: "u1",
                actor_type: "admin",
                action: "USER_ONE_CLICK_OFFBOARD",
                resource_type: "user",
                resource_id: "u2",
                payload: { reason: "Leave" },
                result: { keycloak: "revoked" },
                status: "success",
                ip_address: "127.0.0.1",
                created_at: "2026-12-03T08:00:00Z",
              },
            ],
          },
        } as never;
      }
      if (url === "/v1/audit-logs/export") {
        return {
          data: {
            filename: "audit.json",
            format: "json",
            record_count: 1,
            sha256: "b".repeat(64),
            generated_at: "2026-12-03T08:01:00Z",
            content: "{}",
          },
        } as never;
      }
      return { data: {} } as never;
    });

    render(<AuditLogsTab />);
    await waitFor(() =>
      expect(screen.getByText("USER_ONE_CLICK_OFFBOARD")).toBeInTheDocument()
    );

    fireEvent.click(screen.getByRole("button", { name: "OFFBOARD" }));
    await waitFor(() =>
      expect(vi.mocked(api.get)).toHaveBeenCalledWith(
        "/v1/audit-logs",
        expect.objectContaining({ params: expect.objectContaining({ action: "OFFBOARD" }) })
      )
    );

    fireEvent.click(screen.getByRole("button", { name: "Xuất JSON (SHA-256)" }));
    await waitFor(() =>
      expect(screen.getByTestId("audit-export-checksum")).toBeInTheDocument()
    );
    expect(screen.getByText("b".repeat(64))).toBeInTheDocument();
  });
});
