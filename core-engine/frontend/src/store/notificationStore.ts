// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { create } from "zustand";
import { extractErrorMessage } from "@/lib/api";

export type ToastType = "success" | "error" | "warning" | "info";

export interface ToastMessage {
  id: string;
  type: ToastType;
  message: string;
  title?: string;
  duration?: number;
}

export interface NotificationItem extends ToastMessage {
  createdAt: Date;
  isRead: boolean;
}

export interface ServerNotification {
  id: string;
  tenant_id: string;
  user_id?: string | null;
  target_role?: string | null;
  category: string;
  severity: string;
  title: string;
  message: string;
  action_type?: string | null;
  action_payload?: Record<string, unknown>;
  action_status: string;
  is_read: boolean;
  read_at?: string | null;
  acted_by?: string | null;
  acted_at?: string | null;
  created_at?: string | null;
}

export interface ResolvedAICommandEvent {
  commandId: string;
  status: string;
  message?: string;
  reason?: string;
  actedBy?: string;
  at: number;
}

interface NotificationState {
  toasts: ToastMessage[];
  notifications: NotificationItem[];
  serverNotifications: ServerNotification[];
  isLoadingServer: boolean;
  streamConnected: boolean;
  actingIds: Record<string, boolean>;
  unreadCount: number;
  pendingCount: number;
  lastResolvedCommand: ResolvedAICommandEvent | null;
  addToast: (type: ToastType, message: any, duration?: number, title?: string) => void;
  removeToast: (id: string) => void;
  markAllAsRead: () => void;
  clearNotifications: () => void;
  setStreamConnected: (connected: boolean) => void;
  fetchServerNotifications: () => Promise<void>;
  upsertServerNotification: (
    item: ServerNotification,
    opts?: { notifyToast?: boolean }
  ) => void;
  markServerRead: (id: string) => Promise<void>;
  markAllServerRead: () => Promise<void>;
  actOnNotification: (
    id: string,
    decision: "approve" | "reject",
    reason?: string
  ) => Promise<boolean>;
  cancelAiCommand: (notificationId: string, commandId: string) => Promise<boolean>;
}

function computeTotalUnread(
  local: NotificationItem[],
  server: ServerNotification[]
): number {
  return (
    local.filter((n) => !n.isRead).length +
    server.filter((n) => !n.is_read).length
  );
}

function computePendingCount(server: ServerNotification[]): number {
  return server.filter((n) => n.action_status === "PENDING").length;
}

function extractResolvedEvent(
  item: ServerNotification
): ResolvedAICommandEvent | null {
  const payload = item.action_payload || {};
  const cmdId =
    typeof payload.command_id === "string" ? payload.command_id.trim() : "";
  if (!cmdId) return null;

  const st = String(item.action_status || "").toUpperCase();
  const isResult = item.category === "AI_RESULT";
  const isResolvedApproval =
    item.category === "AI_APPROVAL" &&
    (st === "APPROVED" || st === "REJECTED" || st === "EXPIRED");

  if (!isResult && !isResolvedApproval) return null;

  return {
    commandId: cmdId,
    status: st,
    message:
      typeof payload.result_message === "string"
        ? payload.result_message
        : item.message,
    reason:
      typeof payload.reject_reason === "string" ? payload.reject_reason : undefined,
    actedBy:
      typeof payload.acted_by_name === "string" ? payload.acted_by_name : undefined,
    at: Date.now(),
  };
}

export const useNotificationStore = create<NotificationState>((set, get) => ({
  toasts: [],
  notifications: [],
  serverNotifications: [],
  isLoadingServer: false,
  streamConnected: false,
  actingIds: {},
  unreadCount: 0,
  pendingCount: 0,
  lastResolvedCommand: null,

  addToast: (type, message, duration = 5000, title) => {
    const id =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : Math.random().toString(36).substring(2, 15);

    const safeMessage =
      typeof message === "string" ? message : extractErrorMessage(message);

    set((state) => {
      const newNotif: NotificationItem = {
        id,
        type,
        message: safeMessage,
        title,
        createdAt: new Date(),
        isRead: false,
      };
      const updatedNotifications = [newNotif, ...state.notifications].slice(0, 50);
      return {
        toasts: [...state.toasts, { id, type, message: safeMessage, title, duration }],
        notifications: updatedNotifications,
        unreadCount: computeTotalUnread(updatedNotifications, state.serverNotifications),
      };
    });

    setTimeout(() => {
      set((state) => ({
        toasts: state.toasts.filter((t) => t.id !== id),
      }));
    }, duration);
  },

  removeToast: (id) =>
    set((state) => ({
      toasts: state.toasts.filter((t) => t.id !== id),
    })),

  markAllAsRead: () => {
    set((state) => {
      const updatedLocal = state.notifications.map((n) => ({ ...n, isRead: true }));
      const updatedServer = state.serverNotifications.map((n) => ({
        ...n,
        is_read: true,
      }));
      return {
        notifications: updatedLocal,
        serverNotifications: updatedServer,
        unreadCount: 0,
      };
    });
    void get().markAllServerRead();
  },

  clearNotifications: () =>
    set({
      notifications: [],
      serverNotifications: [],
      unreadCount: 0,
      pendingCount: 0,
      lastResolvedCommand: null,
    }),

  setStreamConnected: (connected) => set({ streamConnected: connected }),

  fetchServerNotifications: async () => {
    if (typeof fetch !== "function") return;
    set({ isLoadingServer: true });
    try {
      const res = await fetch("/api/proxy/v1/notifications?limit=100", {
        credentials: "include",
      });
      if (!res || !res.ok) return;
      const data = await res.json();
      const items: ServerNotification[] = Array.isArray(data?.items) ? data.items : [];
      set((state) => ({
        serverNotifications: items,
        unreadCount: computeTotalUnread(state.notifications, items),
        pendingCount:
          typeof data?.pending_count === "number"
            ? data.pending_count
            : computePendingCount(items),
      }));
    } catch {
      // Best-effort network fetch
    } finally {
      set({ isLoadingServer: false });
    }
  },

  upsertServerNotification: (item, opts) => {
    if (!item?.id) return;
    const prev = get().serverNotifications.find((n) => n.id === item.id);
    const resolvedEvt = extractResolvedEvent(item);

    set((state) => {
      const exists = state.serverNotifications.some((n) => n.id === item.id);
      const nextServer = exists
        ? state.serverNotifications.map((n) => (n.id === item.id ? item : n))
        : [item, ...state.serverNotifications].slice(0, 100);
      return {
        serverNotifications: nextServer,
        unreadCount: computeTotalUnread(state.notifications, nextServer),
        pendingCount: computePendingCount(nextServer),
        lastResolvedCommand: resolvedEvt ?? state.lastResolvedCommand,
      };
    });

    if (opts?.notifyToast && !prev) {
      if (item.action_status === "PENDING") {
        get().addToast("warning", item.message || item.title, 6000, item.title);
      } else if (item.category === "AI_RESULT") {
        const tType: ToastType =
          item.action_status === "APPROVED"
            ? "success"
            : item.action_status === "REJECTED"
            ? "error"
            : "info";
        get().addToast(tType, item.message || item.title, 6000, item.title);
      }
    }
  },

  markServerRead: async (id) => {
    set((state) => {
      const nextServer = state.serverNotifications.map((n) =>
        n.id === id ? { ...n, is_read: true } : n
      );
      return {
        serverNotifications: nextServer,
        unreadCount: computeTotalUnread(state.notifications, nextServer),
      };
    });
    if (typeof fetch !== "function") return;
    try {
      await fetch(`/api/proxy/v1/notifications/${id}/read`, {
        method: "PATCH",
        credentials: "include",
      });
    } catch {
      // ignore
    }
  },

  markAllServerRead: async () => {
    if (typeof fetch !== "function") return;
    try {
      await fetch("/api/proxy/v1/notifications/read-all", {
        method: "POST",
        credentials: "include",
      });
    } catch {
      // ignore
    }
  },

  actOnNotification: async (id, decision, reason) => {
    set((state) => ({
      actingIds: { ...state.actingIds, [id]: true },
    }));
    try {
      const res = await fetch(`/api/proxy/v1/notifications/${id}/action`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          decision,
          reason: reason?.trim() || undefined,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        get().addToast(
          "error",
          data?.detail || data?.message || "Không thể xử lý yêu cầu phê duyệt."
        );
        if (res.status === 409) {
          void get().fetchServerNotifications();
        }
        return false;
      }
      if (data?.notification) {
        get().upsertServerNotification(data.notification);
      } else {
        await get().fetchServerNotifications();
      }
      get().addToast(
        decision === "approve" ? "success" : "info",
        data?.message ||
          (decision === "approve" ? "Đã phê duyệt thành công." : "Đã từ chối yêu cầu.")
      );
      return true;
    } catch (err) {
      get().addToast("error", extractErrorMessage(err));
      return false;
    } finally {
      set((state) => {
        const next = { ...state.actingIds };
        delete next[id];
        return { actingIds: next };
      });
    }
  },

  cancelAiCommand: async (notificationId, commandId) => {
    set((state) => ({
      actingIds: { ...state.actingIds, [notificationId]: true },
    }));
    try {
      const res = await fetch(`/api/proxy/v1/ai/commands/${commandId}/cancel`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data?.cancelled === false) {
        get().addToast(
          "error",
          data?.reason || data?.detail || "Không thể huỷ yêu cầu AI."
        );
        void get().fetchServerNotifications();
        return false;
      }
      set((state) => {
        const nextServer = state.serverNotifications.map((n) =>
          n.id === notificationId
            ? { ...n, action_status: "REJECTED", is_read: true }
            : n
        );
        return {
          serverNotifications: nextServer,
          unreadCount: computeTotalUnread(state.notifications, nextServer),
          pendingCount: computePendingCount(nextServer),
        };
      });
      get().addToast("info", "Đã huỷ yêu cầu AI.");
      return true;
    } catch (err) {
      get().addToast("error", extractErrorMessage(err));
      return false;
    } finally {
      set((state) => {
        const next = { ...state.actingIds };
        delete next[notificationId];
        return { actingIds: next };
      });
    }
  },
}));
