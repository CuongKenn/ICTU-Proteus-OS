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
    mockPush.mockReset();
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
      bellUnreadCount: 0,
      pendingCount: 0,
      lastResolvedCommand: null,
    });
  });

  it("hides approvals, AI_RESULT, and SLA alerts from the bell and removes the SLA tab", () => {
    const store = useNotificationStore.getState();
    store.setCurrentUser("user-dir", "director@ictu.edu.vn");

    store.upsertServerNotification({
      id: "notif-ai-approval",
      tenant_id: "t-1",
      category: "AI_APPROVAL",
      severity: "warning",
      title: "Phê duyệt AI: core.users.invite",
      message: "Mời nhân sự mới",
      action_type: "ai_command_approval",
      action_payload: {
        command_id: "cmd-1",
        issued_by_email: "staff@ictu.edu.vn",
      },
      action_status: "PENDING",
      is_read: false,
    });
    store.upsertServerNotification({
      id: "notif-plugin-approval",
      tenant_id: "t-1",
      category: "PLUGIN_APPROVAL",
      severity: "warning",
      title: "Phê duyệt bản ghi nghỉ phép",
      message: "Đơn nghỉ phép cần duyệt",
      action_type: "plugin_approval",
      action_status: "PENDING",
      is_read: false,
    });
    store.upsertServerNotification({
      id: "notif-ai-result",
      tenant_id: "t-1",
      category: "AI_RESULT",
      severity: "info",
      title: "Đã phê duyệt: training.wf_record_update",
      message: "Hà Lưu đã phê duyệt và thực thi yêu cầu.",
      action_type: "ai_command_result",
      action_status: "APPROVED",
      is_read: false,
    });
    store.upsertServerNotification({
      id: "notif-sla-breach",
      tenant_id: "t-1",
      category: "SLA_BREACH",
      severity: "error",
      title: "Vi phạm SLA (IT Helpdesk)",
      message: "Ticket P1 quá hạn 4h",
      action_status: "NONE",
      is_read: false,
    });
    store.upsertServerNotification({
      id: "notif-sla-warn",
      tenant_id: "t-1",
      category: "SLA_WARNING",
      severity: "warning",
      title: "Sắp đến hạn SLA",
      message: "Còn 1 giờ",
      action_status: "NONE",
      is_read: false,
    });
    store.upsertServerNotification({
      id: "notif-chat",
      tenant_id: "t-1",
      category: "CHAT_MENTION",
      severity: "info",
      title: "Minh Trần đã nhắc đến bạn trong #Chung",
      message: "Nhờ @director xem giúp báo cáo nhé",
      action_type: "open_chat",
      action_payload: {
        href: "/chat?path=/tenant-acme/pl/post1",
        channel_name: "Chung",
      },
      action_status: "NONE",
      is_read: false,
    });
    store.upsertServerNotification({
      id: "notif-sys",
      tenant_id: "t-1",
      category: "SYSTEM",
      severity: "info",
      title: "Bảo trì hệ thống",
      message: "Cập nhật phiên bản mới hoàn tất",
      action_status: "NONE",
      is_read: false,
    });

    expect(useNotificationStore.getState().pendingCount).toBe(2);
    expect(useNotificationStore.getState().bellUnreadCount).toBe(2);

    render(<NotificationPanel onClose={vi.fn()} currentUserEmail="director@ictu.edu.vn" />);

    expect(screen.getByText("Minh Trần đã nhắc đến bạn trong #Chung")).toBeInTheDocument();
    expect(screen.getByText("Bảo trì hệ thống")).toBeInTheDocument();
    expect(screen.queryByText("Phê duyệt AI: core.users.invite")).not.toBeInTheDocument();
    expect(screen.queryByText("Phê duyệt bản ghi nghỉ phép")).not.toBeInTheDocument();
    expect(screen.queryByText("Đã phê duyệt: training.wf_record_update")).not.toBeInTheDocument();
    expect(screen.queryByText("Vi phạm SLA (IT Helpdesk)")).not.toBeInTheDocument();
    expect(screen.queryByText("Sắp đến hạn SLA")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "SLA" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /phê duyệt/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /từ chối/i })).not.toBeInTheDocument();
  });

  it("filters Mattermost mentions and navigates to /chat while marking notification read", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
    global.fetch = fetchMock as unknown as typeof fetch;
    const onClose = vi.fn();

    useNotificationStore.getState().upsertServerNotification({
      id: "notif-mention",
      tenant_id: "t-1",
      category: "CHAT_MENTION",
      severity: "info",
      title: "Alice đã nhắc mọi người trong #Thông báo",
      message: "@channel Họp giao ban lúc 14:00",
      action_type: "open_chat",
      action_payload: {
        href: "/chat?path=/tenant-acme/pl/post99",
        channel_name: "Thông báo",
      },
      action_status: "NONE",
      is_read: false,
    });
    useNotificationStore.getState().upsertServerNotification({
      id: "notif-sys-2",
      tenant_id: "t-1",
      category: "SYSTEM",
      severity: "info",
      title: "Cập nhật hệ thống",
      message: "Hoàn tất đồng bộ dữ liệu",
      action_status: "NONE",
      is_read: false,
    });

    render(<NotificationPanel onClose={onClose} />);

    fireEvent.click(screen.getByRole("button", { name: /^Mattermost/i }));
    expect(screen.getByText("Alice đã nhắc mọi người trong #Thông báo")).toBeInTheDocument();
    expect(screen.queryByText("Cập nhật hệ thống")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Mở Mattermost/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/proxy/v1/notifications/notif-mention/read",
        expect.objectContaining({ method: "PATCH" })
      );
    });
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(mockPush).toHaveBeenCalledWith("/chat?path=/tenant-acme/pl/post99");
  });

  it("does not double-count SSE CHAT_MENTION toasts and marks only bell notifications read", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ marked_count: 1 }) });
    global.fetch = fetchMock as unknown as typeof fetch;

    const store = useNotificationStore.getState();
    store.setCurrentUser("user-ha", "ha@ictu.edu.vn");

    store.upsertServerNotification(
      {
        id: "notif-approval",
        tenant_id: "t-1",
        category: "AI_APPROVAL",
        severity: "warning",
        title: "Approval item",
        message: "Cần duyệt",
        action_type: "ai_command_approval",
        action_payload: {
          command_id: "cmd-a1",
          issued_by_email: "other@ictu.edu.vn",
          approval_deadline: new Date(Date.now() + 3_600_000).toISOString(),
        },
        action_status: "PENDING",
        is_read: false,
      },
      { notifyToast: false }
    );
    store.upsertServerNotification(
      {
        id: "notif-sla",
        tenant_id: "t-1",
        category: "SLA_BREACH",
        severity: "error",
        title: "SLA Alert",
        message: "Quá hạn SLA",
        action_status: "NONE",
        is_read: false,
      },
      { notifyToast: false }
    );

    store.upsertServerNotification(
      {
        id: "notif-mm-sse",
        tenant_id: "t-1",
        category: "CHAT_MENTION",
        severity: "info",
        title: "Lan đã nhắc đến bạn",
        message: "@ha ơi xem giúp mình",
        action_type: "open_chat",
        action_payload: { href: "/chat" },
        action_status: "NONE",
        is_read: false,
      },
      { notifyToast: true }
    );

    expect(useNotificationStore.getState().toasts).toHaveLength(1);
    expect(useNotificationStore.getState().notifications).toHaveLength(0);
    expect(useNotificationStore.getState().bellUnreadCount).toBe(1);
    expect(useNotificationStore.getState().unreadCount).toBe(3);

    render(<NotificationPanel onClose={vi.fn()} currentUserEmail="ha@ictu.edu.vn" />);
    fireEvent.click(screen.getByRole("button", { name: "Đánh dấu tất cả đã đọc" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/proxy/v1/notifications/read-all?bell_only=true",
        expect.objectContaining({ method: "POST" })
      );
    });

    const after = useNotificationStore.getState();
    expect(after.bellUnreadCount).toBe(0);
    expect(after.pendingCount).toBe(1);
    expect(after.serverNotifications.find((n) => n.id === "notif-approval")?.is_read).toBe(false);
    expect(after.serverNotifications.find((n) => n.id === "notif-sla")?.is_read).toBe(false);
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
    expect(useNotificationStore.getState().bellUnreadCount).toBe(0);

    // One actionable request from another user increments pendingCount & unreadCount, NOT bellUnreadCount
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
    expect(useNotificationStore.getState().bellUnreadCount).toBe(0);
  });
});
