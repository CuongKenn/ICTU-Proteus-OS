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

interface NotificationState {
  toasts: ToastMessage[];
  notifications: NotificationItem[];
  serverNotifications: ServerNotification[];
  isLoadingServer: boolean;
  streamConnected: boolean;
  actingIds: Record<string, boolean>;
  unreadCount: number;
  addToast: (type: ToastType, message: any, duration?: number, title?: string) => void;
  removeToast: (id: string) => void;
  markAllAsRead: () => void;
  clearNotifications: () => void;
  setStreamConnected: (connected: boolean) => void;
  fetchServerNotifications: () => Promise<void>;
  upsertServerNotification: (item: ServerNotification) => void;
  markServerRead: (id: string) => Promise<void>;
  markAllServerRead: () => Promise<void>;
  actOnNotification: (
    id: string,
    decision: "approve" | "reject",
    reason?: string
  ) => Promise<boolean>;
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

export const useNotificationStore = create<NotificationState>((set, get) => ({
  toasts: [],
  notifications: [],
  serverNotifications: [],
  isLoadingServer: false,
  streamConnected: false,
  actingIds: {},
  unreadCount: 0,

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
    set({ notifications: [], serverNotifications: [], unreadCount: 0 }),

  setStreamConnected: (connected) => set({ streamConnected: connected }),

  fetchServerNotifications: async () => {
    if (typeof fetch !== "function") return;
    set({ isLoadingServer: true });
    try {
      const res = await fetch("/api/proxy/v1/notifications?limit=50", {
        credentials: "include",
      });
      if (!res || !res.ok) return;
      const data = await res.json();
      const items: ServerNotification[] = Array.isArray(data?.items) ? data.items : [];
      set((state) => ({
        serverNotifications: items,
        unreadCount: computeTotalUnread(state.notifications, items),
      }));
    } catch {
      // Best-effort network fetch
    } finally {
      set({ isLoadingServer: false });
    }
  },

  upsertServerNotification: (item) => {
    if (!item?.id) return;
    set((state) => {
      const exists = state.serverNotifications.some((n) => n.id === item.id);
      const nextServer = exists
        ? state.serverNotifications.map((n) => (n.id === item.id ? item : n))
        : [item, ...state.serverNotifications].slice(0, 100);
      return {
        serverNotifications: nextServer,
        unreadCount: computeTotalUnread(state.notifications, nextServer),
      };
    });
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
}));
