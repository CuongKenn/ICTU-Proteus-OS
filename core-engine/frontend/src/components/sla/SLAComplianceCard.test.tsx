// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { SLAComplianceCard } from "./SLAComplianceCard";

const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
}));

describe("SLAComplianceCard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    mockPush.mockReset();
  });

  it("renders prioritized plugins, actionable alerts, KPI strip, and collapsed idle plugins", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        tenant_id: "t-1",
        overall_compliance_pct: 80.0,
        last_scanned_at: "2026-12-08T10:30:00+00:00",
        totals: {
          tracked: 10,
          on_track: 5,
          warning: 2,
          breached: 1,
          resolved: 1,
          resolved_late: 1,
        },
        by_plugin: [
          {
            plugin_code: "hr-module",
            display_name: "Quản lý Nhân sự",
            business_hours_only: true,
            rules_count: 2,
            on_track: 0,
            warning: 0,
            breached: 0,
            resolved: 0,
            resolved_late: 0,
            total: 0,
            compliance_pct: null,
          },
          {
            plugin_code: "it-helpdesk-module",
            display_name: "IT Helpdesk",
            business_hours_only: false,
            rules_count: 4,
            on_track: 5,
            warning: 2,
            breached: 1,
            resolved: 1,
            resolved_late: 1,
            total: 10,
            compliance_pct: 80.0,
          },
        ],
        recent_alerts: [
          {
            id: "a-warn",
            plugin_code: "it-helpdesk-module",
            plugin_display_name: "IT Helpdesk",
            table_name: "it_tickets",
            record_id: "rec-warn-1234",
            record_label: "Lỗi máy in tầng 3",
            priority: "P2",
            status: "WARNING",
            elapsed_hours: 6.5,
            resolve_hours: 8,
            pct: 81,
            due_at: "2026-12-08T12:00:00+00:00",
          },
          {
            id: "a-breach",
            plugin_code: "it-helpdesk-module",
            plugin_display_name: "IT Helpdesk",
            table_name: "it_tickets",
            record_id: "rec-breach-1234",
            record_label: "Sập switch phòng máy chủ",
            priority: "P1",
            status: "BREACHED",
            elapsed_hours: 5.5,
            resolve_hours: 4,
            pct: 138,
            due_at: "2026-12-08T09:00:00+00:00",
          },
        ],
      }),
    }) as unknown as typeof fetch;

    render(<SLAComplianceCard isAdmin />);

    await waitFor(() => {
      expect(screen.getByText(/80\.0% Đúng hạn/i)).toBeInTheDocument();
    });
    expect(screen.queryByText(/9\/9/i)).not.toBeInTheDocument();
    expect(screen.getByText("2 phân hệ")).toBeInTheDocument();
    expect(screen.getByText("Cần xử lý ngay (2)")).toBeInTheDocument();
    expect(screen.getByText("Sập switch phòng máy chủ")).toBeInTheDocument();
    expect(screen.getByText("Lỗi máy in tầng 3")).toBeInTheDocument();

    // Idle plugin collapsed behind toggle
    expect(screen.queryByText("Quản lý Nhân sự")).not.toBeInTheDocument();
    const idleToggle = screen.getByRole("button", {
      name: /1 phân hệ chưa có hồ sơ mở/i,
    });
    fireEvent.click(idleToggle);
    expect(screen.getByText("Quản lý Nhân sự")).toBeInTheDocument();

    // Action button navigates directly to plugin
    const actionButtons = screen.getAllByRole("button", { name: /xử lý/i });
    fireEvent.click(actionButtons[0]);
    expect(mockPush).toHaveBeenCalledWith("/plugins/it-helpdesk-module");
  });

  it("shows neutral no-data state instead of fake 100% when tracked is 0", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        tenant_id: "t-1",
        overall_compliance_pct: null,
        last_scanned_at: null,
        totals: {
          tracked: 0,
          on_track: 0,
          warning: 0,
          breached: 0,
          resolved: 0,
          resolved_late: 0,
        },
        by_plugin: [
          {
            plugin_code: "asset-module",
            display_name: "Quản lý Tài sản",
            business_hours_only: true,
            rules_count: 4,
            on_track: 0,
            warning: 0,
            breached: 0,
            resolved: 0,
            resolved_late: 0,
            total: 0,
            compliance_pct: null,
          },
          {
            plugin_code: "crm-module",
            display_name: "CRM",
            business_hours_only: false,
            rules_count: 3,
            on_track: 0,
            warning: 0,
            breached: 0,
            resolved: 0,
            resolved_late: 0,
            total: 0,
            compliance_pct: null,
          },
        ],
        recent_alerts: [],
      }),
    }) as unknown as typeof fetch;

    render(<SLAComplianceCard isAdmin />);

    await waitFor(() => {
      expect(screen.getByText("Chưa có dữ liệu")).toBeInTheDocument();
    });
    expect(screen.getByText("2 phân hệ")).toBeInTheDocument();
    expect(screen.queryByText(/100(\.0)?% Đúng hạn/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Quét lần cuối: Chưa quét/i)).toBeInTheDocument();
  });

  it("displays scan summary banner when clicking Quét SLA", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          tenant_id: "t-1",
          overall_compliance_pct: null,
          last_scanned_at: null,
          totals: {
            tracked: 0,
            on_track: 0,
            warning: 0,
            breached: 0,
            resolved: 0,
            resolved_late: 0,
          },
          by_plugin: [
            {
              plugin_code: "it-helpdesk-module",
              display_name: "IT Helpdesk",
              business_hours_only: false,
              rules_count: 4,
              on_track: 0,
              warning: 0,
              breached: 0,
              resolved: 0,
              resolved_late: 0,
              total: 0,
              compliance_pct: null,
            },
          ],
          recent_alerts: [],
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          scan: {
            plugins_scanned: 2,
            checked: 5,
            on_track: 3,
            warnings: 1,
            breached: 1,
            resolved: 0,
            resolved_late: 0,
            pruned: 0,
            alerts_sent: 2,
            scanned_at: "2026-12-08T11:00:00+00:00",
          },
          compliance: {
            tenant_id: "t-1",
            overall_compliance_pct: 80.0,
            last_scanned_at: "2026-12-08T11:00:00+00:00",
            totals: {
              tracked: 5,
              on_track: 3,
              warning: 1,
              breached: 1,
              resolved: 0,
              resolved_late: 0,
            },
            by_plugin: [
              {
                plugin_code: "it-helpdesk-module",
                display_name: "IT Helpdesk",
                business_hours_only: false,
                rules_count: 4,
                on_track: 3,
                warning: 1,
                breached: 1,
                resolved: 0,
                resolved_late: 0,
                total: 5,
                compliance_pct: 80.0,
              },
            ],
            recent_alerts: [],
          },
        }),
      });
    global.fetch = fetchMock as unknown as typeof fetch;

    render(<SLAComplianceCard isAdmin />);

    const scanBtn = await screen.findByRole("button", { name: /quét sla/i });
    fireEvent.click(scanBtn);

    await waitFor(() => {
      const status = screen.getByRole("status");
      expect(status).toHaveTextContent(/Đã quét 2 phân hệ/i);
      expect(status).toHaveTextContent(/5 hồ sơ mở/i);
      expect(status).toHaveTextContent(/1 cảnh báo/i);
      expect(status).toHaveTextContent(/1 vi phạm/i);
    });
    expect(screen.getByText(/80\.0% Đúng hạn/i)).toBeInTheDocument();
  });
});
