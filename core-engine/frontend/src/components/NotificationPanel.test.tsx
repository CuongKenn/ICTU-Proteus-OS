// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { NotificationPanel } from "./NotificationPanel";
import { useNotificationStore } from "@/store/notificationStore";

const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
}));

describe("NotificationPanel", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useNotificationStore.setState({
      toasts: [],
      notifications: [],
      serverNotifications: [],
      isLoadingServer: false,
      streamConnected: true,
      actingIds: {},
      unreadCount: 0,
    });
  });

  it("renders pending HITL approval notifications and triggers approve action", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        status: "approved",
        message: "Đã phê duyệt và thực thi lệnh AI.",
        notification: {
          id: "notif-1",
          tenant_id: "t-1",
          category: "AI_APPROVAL",
          severity: "warning",
          title: "Phê duyệt AI: core.users.invite",
          message: "Mời nhân sự mới",
          action_type: "ai_command_approval",
          action_status: "APPROVED",
          is_read: true,
          created_at: new Date().toISOString(),
        },
      }),
    });
    global.fetch = fetchMock as unknown as typeof fetch;

    useNotificationStore.setState({
      serverNotifications: [
        {
          id: "notif-1",
          tenant_id: "t-1",
          category: "AI_APPROVAL",
          severity: "warning",
          title: "Phê duyệt AI: core.users.invite",
          message: "Mời nhân sự mới",
          action_type: "ai_command_approval",
          action_status: "PENDING",
          is_read: false,
          created_at: new Date().toISOString(),
        },
      ],
      unreadCount: 1,
    });

    render(<NotificationPanel onClose={vi.fn()} />);

    expect(screen.getByText("Phê duyệt AI: core.users.invite")).toBeInTheDocument();
    const approveBtn = screen.getByRole("button", { name: /phê duyệt/i });
    fireEvent.click(approveBtn);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/proxy/v1/notifications/notif-1/action",
        expect.objectContaining({ method: "POST" })
      );
    });

    await waitFor(() => {
      expect(screen.getByText("Đã phê duyệt")).toBeInTheDocument();
    });
  });

  it("filters SLA alerts when SLA tab is clicked", () => {
    useNotificationStore.setState({
      serverNotifications: [
        {
          id: "notif-ai",
          tenant_id: "t-1",
          category: "AI_APPROVAL",
          severity: "warning",
          title: "AI Task",
          message: "Chờ duyệt",
          action_status: "PENDING",
          is_read: false,
        },
        {
          id: "notif-sla",
          tenant_id: "t-1",
          category: "SLA_BREACH",
          severity: "error",
          title: "Vi phạm SLA (IT Helpdesk)",
          message: "Ticket P1 quá hạn 4h",
          action_status: "NONE",
          is_read: false,
        },
      ],
      unreadCount: 2,
    });

    render(<NotificationPanel onClose={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "SLA" }));

    expect(screen.getByText("Vi phạm SLA (IT Helpdesk)")).toBeInTheDocument();
    expect(screen.queryByText("AI Task")).not.toBeInTheDocument();
  });
});
