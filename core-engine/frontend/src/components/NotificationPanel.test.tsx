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
      currentUserId: null,
      currentUserEmail: null,
      unreadCount: 0,
      pendingCount: 0,
      lastResolvedCommand: null,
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
      pendingCount: 1,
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
      pendingCount: 1,
    });

    render(<NotificationPanel onClose={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "SLA" }));

    expect(screen.getByText("Vi phạm SLA (IT Helpdesk)")).toBeInTheDocument();
    expect(screen.queryByText("AI Task")).not.toBeInTheDocument();
  });

  it("hides approve/reject for own AI request and allows quick reject reason for approvers", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        status: "rejected",
        message: "Đã từ chối lệnh AI.",
        notification: {
          id: "notif-other",
          tenant_id: "t-1",
          category: "AI_APPROVAL",
          severity: "warning",
          title: "Phê duyệt AI: hr.employees.create",
          message: "Thêm nhân viên mới",
          action_type: "ai_command_approval",
          action_payload: {
            command_id: "cmd-other",
            issued_by_email: "manager@ictu.edu.vn",
            issued_by_name: "Manager",
            reject_reason: "Thiếu thông tin chi tiết",
          },
          action_status: "REJECTED",
          is_read: true,
          created_at: new Date().toISOString(),
        },
      }),
    });
    global.fetch = fetchMock as unknown as typeof fetch;

    useNotificationStore.setState({
      serverNotifications: [
        {
          id: "notif-own",
          tenant_id: "t-1",
          category: "AI_APPROVAL",
          severity: "warning",
          title: "Phê duyệt AI: training.enroll",
          message: "Yêu cầu tự gửi",
          action_type: "ai_command_approval",
          action_payload: {
            command_id: "cmd-own",
            issued_by_email: "director@ictu.edu.vn",
          },
          action_status: "PENDING",
          is_read: false,
          created_at: new Date().toISOString(),
        },
        {
          id: "notif-other",
          tenant_id: "t-1",
          category: "AI_APPROVAL",
          severity: "warning",
          title: "Phê duyệt AI: hr.employees.create",
          message: "Thêm nhân viên mới",
          action_type: "ai_command_approval",
          action_payload: {
            command_id: "cmd-other",
            issued_by_email: "manager@ictu.edu.vn",
            issued_by_name: "Manager",
          },
          action_status: "PENDING",
          is_read: false,
          created_at: new Date().toISOString(),
        },
        {
          id: "notif-expired",
          tenant_id: "t-1",
          category: "AI_APPROVAL",
          severity: "warning",
          title: "Phê duyệt AI: old.task",
          message: "Đã quá hạn",
          action_type: "ai_command_approval",
          action_payload: {
            command_id: "cmd-exp",
            approval_deadline: "2020-01-01T00:00:00Z",
          },
          action_status: "PENDING",
          is_read: false,
          created_at: "2020-01-01T00:00:00Z",
        },
      ],
      unreadCount: 3,
      pendingCount: 3,
    });

    render(
      <NotificationPanel
        onClose={vi.fn()}
        currentUserEmail="director@ictu.edu.vn"
      />
    );

    expect(screen.getByText(/Yêu cầu của bạn/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Huỷ yêu cầu/i })).toBeInTheDocument();
    expect(screen.getByText(/Đã hết hạn phê duyệt/i)).toBeInTheDocument();

    const rejectBtn = screen.getByRole("button", { name: /^Từ chối$/i });
    fireEvent.click(rejectBtn);

    fireEvent.click(screen.getByRole("button", { name: "Thiếu thông tin chi tiết" }));
    fireEvent.click(screen.getByRole("button", { name: /Xác nhận từ chối/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/proxy/v1/notifications/notif-other/action",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            decision: "reject",
            reason: "Thiếu thông tin chi tiết",
          }),
        })
      );
    });
  });

  it("sets pendingCount=0 and unreadCount=0 when items are only expired or self-issued", () => {
    const store = useNotificationStore.getState();
    store.setCurrentUser("user-ha", "ha@ictu.edu.vn");

    const futureDeadline = new Date(Date.now() + 3_600_000).toISOString();
    const pastDeadline = "2020-01-01T00:00:00Z";

    store.upsertServerNotification({
      id: "self-1",
      tenant_id: "t-1",
      category: "AI_APPROVAL",
      severity: "warning",
      title: "Self request",
      message: "Tự gửi",
      action_type: "ai_command_approval",
      action_payload: {
        command_id: "c1",
        issued_by_email: "ha@ictu.edu.vn",
        approval_deadline: futureDeadline,
      },
      action_status: "PENDING",
      is_read: false,
    });
    store.upsertServerNotification({
      id: "exp-1",
      tenant_id: "t-1",
      category: "AI_APPROVAL",
      severity: "warning",
      title: "Expired request",
      message: "Quá hạn",
      action_type: "ai_command_approval",
      action_payload: {
        command_id: "c2",
        issued_by_email: "other@ictu.edu.vn",
        approval_deadline: pastDeadline,
      },
      action_status: "PENDING",
      is_read: false,
    });

    expect(useNotificationStore.getState().pendingCount).toBe(0);
    expect(useNotificationStore.getState().unreadCount).toBe(0);

    // One actionable request from another user increments both counts to 1
    store.upsertServerNotification({
      id: "act-1",
      tenant_id: "t-1",
      category: "AI_APPROVAL",
      severity: "warning",
      title: "Actionable request",
      message: "Cần bạn duyệt",
      action_type: "ai_command_approval",
      action_payload: {
        command_id: "c3",
        issued_by_email: "staff@ictu.edu.vn",
        approval_deadline: futureDeadline,
      },
      action_status: "PENDING",
      is_read: false,
    });

    expect(useNotificationStore.getState().pendingCount).toBe(1);
    expect(useNotificationStore.getState().unreadCount).toBe(1);
  });
});
