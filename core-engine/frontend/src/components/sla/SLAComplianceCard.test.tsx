// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { SLAComplianceCard } from "./SLAComplianceCard";

const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
}));

describe("SLAComplianceCard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders SLA compliance breakdown across plugins", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        tenant_id: "t-1",
        overall_compliance_pct: 85.0,
        totals: {
          tracked: 10,
          on_track: 6,
          warning: 1,
          breached: 1,
          resolved: 2,
        },
        by_plugin: [
          {
            plugin_code: "it-helpdesk-module",
            display_name: "IT Helpdesk",
            business_hours_only: false,
            rules_count: 4,
            on_track: 6,
            warning: 1,
            breached: 1,
            resolved: 2,
            total: 10,
            compliance_pct: 90.0,
          },
        ],
      }),
    }) as unknown as typeof fetch;

    render(<SLAComplianceCard isAdmin />);

    await waitFor(() => {
      expect(screen.getByText(/85\.0% Đúng hạn/i)).toBeInTheDocument();
    });
    expect(screen.getByText("IT Helpdesk")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /quét sla/i })).toBeInTheDocument();
  });
});
