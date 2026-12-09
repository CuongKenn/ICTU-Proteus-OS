// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import { create } from "zustand";
import api, { extractErrorMessage } from "@/lib/api";
import {
  clearPwaCaches,
  type BeforeInstallPromptEvent,
  urlBase64ToUint8Array,
} from "@/lib/pwa";
import { useNotificationStore } from "@/store/notificationStore";

export interface PushSubscriptionItem {
  id: string;
  tenant_id: string;
  user_id: string;
  endpoint_host: string;
  endpoint_preview: string;
  device_label: string | null;
  user_agent: string | null;
  is_active: boolean;
  failure_count: number;
  last_pushed_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

function detectDeviceLabel(): string {
  if (typeof navigator === "undefined") return "Web Browser";
  const ua = navigator.userAgent || "";
  let browser = "Browser";
  if (/Edg\//.test(ua)) browser = "Edge";
  else if (/Chrome\//.test(ua) && !/Chromium/.test(ua)) browser = "Chrome";
  else if (/Firefox\//.test(ua)) browser = "Firefox";
  else if (/Safari\//.test(ua) && !/Chrome\//.test(ua)) browser = "Safari";

  let os = "Desktop";
  if (/Android/.test(ua)) os = "Android";
  else if (/iPhone|iPad|iPod/.test(ua)) os = "iOS";
  else if (/Windows/.test(ua)) os = "Windows";
  else if (/Mac OS X/.test(ua)) os = "macOS";
  else if (/Linux/.test(ua)) os = "Linux";

  return `${browser} · ${os}`;
}

function arrayBufferToBase64Url(buf: ArrayBuffer | null): string {
  if (!buf) return "";
  const bytes = new Uint8Array(buf);
  let binary = "";
  for (let i = 0; i < bytes.byteLength; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return window
    .btoa(binary)
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/g, "");
}

interface PwaState {
  deferredPrompt: BeforeInstallPromptEvent | null;
  canInstall: boolean;
  isInstalled: boolean;
  isIos: boolean;
  isOnline: boolean;
  swReady: boolean;
  updateAvailable: boolean;
  swRegistration: ServiceWorkerRegistration | null;
  pushSupported: boolean;
  pushPermission: NotificationPermission | "unsupported";
  pushConfigured: boolean;
  pushEnabled: boolean;
  pushLoading: boolean;
  vapidPublicKey: string | null;
  subscriptions: PushSubscriptionItem[];

  setEnvironmentFlags: (flags: {
    isInstalled?: boolean;
    isIos?: boolean;
    isOnline?: boolean;
    pushSupported?: boolean;
    pushPermission?: NotificationPermission | "unsupported";
  }) => void;
  setDeferredPrompt: (evt: BeforeInstallPromptEvent | null) => void;
  setSwRegistration: (reg: ServiceWorkerRegistration | null) => void;
  setUpdateAvailable: (available: boolean) => void;
  setOnline: (online: boolean) => void;

  promptInstall: () => Promise<"accepted" | "dismissed" | "unavailable">;
  applySwUpdate: () => void;
  refreshPushStatus: () => Promise<void>;
  enablePush: () => Promise<boolean>;
  disablePush: () => Promise<boolean>;
  removeSubscriptionById: (id: string) => Promise<void>;
  sendTestPush: () => Promise<boolean>;
  cleanupOnLogout: () => Promise<void>;
}

export const usePwaStore = create<PwaState>((set, get) => ({
  deferredPrompt: null,
  canInstall: false,
  isInstalled: false,
  isIos: false,
  isOnline: true,
  swReady: false,
  updateAvailable: false,
  swRegistration: null,
  pushSupported: false,
  pushPermission: "unsupported",
  pushConfigured: false,
  pushEnabled: false,
  pushLoading: false,
  vapidPublicKey: null,
  subscriptions: [],

  setEnvironmentFlags: (flags) => set((state) => ({ ...state, ...flags })),

  setDeferredPrompt: (evt) =>
    set({
      deferredPrompt: evt,
      canInstall: Boolean(evt),
    }),

  setSwRegistration: (reg) =>
    set({
      swRegistration: reg,
      swReady: Boolean(reg),
    }),

  setUpdateAvailable: (available) => set({ updateAvailable: available }),

  setOnline: (online) => set({ isOnline: online }),

  promptInstall: async () => {
    const promptEvt = get().deferredPrompt;
    if (!promptEvt) return "unavailable";
    try {
      await promptEvt.prompt();
      const choice = await promptEvt.userChoice;
      if (choice.outcome === "accepted") {
        set({ deferredPrompt: null, canInstall: false, isInstalled: true });
      } else {
        set({ deferredPrompt: null, canInstall: false });
      }
      return choice.outcome;
    } catch {
      return "unavailable";
    }
  },

  applySwUpdate: () => {
    const reg = get().swRegistration;
    if (reg?.waiting) {
      reg.waiting.postMessage({ type: "SKIP_WAITING" });
    }
    set({ updateAvailable: false });
  },

  refreshPushStatus: async () => {
    const { pushSupported } = get();
    const permission: NotificationPermission | "unsupported" =
      typeof Notification !== "undefined" ? Notification.permission : "unsupported";

    try {
      const [cfgRes, subsRes] = await Promise.all([
        api.get("/v1/notifications/push/config"),
        api.get("/v1/notifications/push/subscriptions"),
      ]);
      const configured = Boolean(cfgRes.data?.configured);
      const vapidPublicKey =
        typeof cfgRes.data?.vapid_public_key === "string"
          ? cfgRes.data.vapid_public_key
          : null;
      const items: PushSubscriptionItem[] = Array.isArray(subsRes.data?.items)
        ? subsRes.data.items
        : [];

      let browserSubscribed = false;
      if (pushSupported && typeof navigator !== "undefined" && "serviceWorker" in navigator) {
        const reg = get().swRegistration || (await navigator.serviceWorker.getRegistration());
        const activeSub = reg ? await reg.pushManager.getSubscription() : null;
        browserSubscribed = Boolean(activeSub && items.length > 0);
      }

      set({
        pushPermission: permission,
        pushConfigured: configured,
        vapidPublicKey,
        subscriptions: items,
        pushEnabled: browserSubscribed,
      });
    } catch {
      set({ pushPermission: permission });
    }
  },

  enablePush: async () => {
    const addToast = useNotificationStore.getState().addToast;
    if (!get().pushSupported) {
      addToast(
        "warning",
        "Trình duyệt hiện tại không hỗ trợ Web Push.",
        undefined,
        "PWA"
      );
      return false;
    }

    set({ pushLoading: true });
    try {
      let vapidPublicKey = get().vapidPublicKey;
      let pushConfigured = get().pushConfigured;
      if (!vapidPublicKey) {
        const cfgRes = await api.get("/v1/notifications/push/config");
        pushConfigured = Boolean(cfgRes.data?.configured);
        vapidPublicKey =
          typeof cfgRes.data?.vapid_public_key === "string"
            ? cfgRes.data.vapid_public_key
            : null;
        set({ pushConfigured, vapidPublicKey });
      }

      if (!pushConfigured || !vapidPublicKey) {
        addToast(
          "warning",
          "Máy chủ chưa cấu hình VAPID key cho Web Push.",
          undefined,
          "Chưa cấu hình"
        );
        return false;
      }

      const permission = await Notification.requestPermission();
      set({ pushPermission: permission });
      if (permission !== "granted") {
        addToast(
          "warning",
          "Bạn đã từ chối quyền thông báo trên trình duyệt.",
          undefined,
          "Quyền thông báo"
        );
        return false;
      }

      const reg =
        get().swRegistration ||
        (await navigator.serviceWorker.ready);
      if (!reg) {
        addToast("error", "Service Worker chưa sẵn sàng.", undefined, "PWA");
        return false;
      }

      let sub = await reg.pushManager.getSubscription();
      if (!sub) {
        const appServerKey = urlBase64ToUint8Array(vapidPublicKey);
        sub = await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: appServerKey.buffer as ArrayBuffer,
        });
      }

      const jsonSub = sub.toJSON();
      const p256dh =
        jsonSub.keys?.p256dh || arrayBufferToBase64Url(sub.getKey("p256dh"));
      const auth =
        jsonSub.keys?.auth || arrayBufferToBase64Url(sub.getKey("auth"));

      await api.post("/v1/notifications/push/subscribe", {
        endpoint: sub.endpoint,
        keys: { p256dh, auth },
        device_label: detectDeviceLabel(),
      });

      await get().refreshPushStatus();
      set({ pushEnabled: true });
      addToast(
        "success",
        "Đã bật thông báo đẩy cho thiết bị này.",
        undefined,
        "Web Push"
      );
      return true;
    } catch (err) {
      addToast(
        "error",
        extractErrorMessage(err, "Không thể đăng ký thông báo đẩy."),
        undefined,
        "Lỗi Web Push"
      );
      return false;
    } finally {
      set({ pushLoading: false });
    }
  },

  disablePush: async () => {
    const addToast = useNotificationStore.getState().addToast;
    set({ pushLoading: true });
    try {
      const reg =
        get().swRegistration ||
        (typeof navigator !== "undefined" && "serviceWorker" in navigator
          ? await navigator.serviceWorker.getRegistration()
          : null);
      const sub = reg ? await reg.pushManager.getSubscription() : null;
      if (sub) {
        try {
          await api.post("/v1/notifications/push/unsubscribe", {
            endpoint: sub.endpoint,
          });
        } catch {
          // Proceed with local browser unsubscribe
        }
        await sub.unsubscribe();
      }
      await get().refreshPushStatus();
      set({ pushEnabled: false });
      addToast(
        "info",
        "Đã tắt thông báo đẩy trên thiết bị này.",
        undefined,
        "Web Push"
      );
      return true;
    } catch (err) {
      addToast(
        "error",
        extractErrorMessage(err, "Không thể tắt thông báo đẩy."),
        undefined,
        "Lỗi Web Push"
      );
      return false;
    } finally {
      set({ pushLoading: false });
    }
  },

  removeSubscriptionById: async (id: string) => {
    const addToast = useNotificationStore.getState().addToast;
    try {
      await api.post("/v1/notifications/push/unsubscribe", {
        subscription_id: id,
      });
      await get().refreshPushStatus();
      addToast("info", "Đã hủy đăng ký thiết bị.", undefined, "Web Push");
    } catch (err) {
      addToast(
        "error",
        extractErrorMessage(err, "Không thể hủy đăng ký thiết bị."),
        undefined,
        "Lỗi Web Push"
      );
    }
  },

  sendTestPush: async () => {
    const addToast = useNotificationStore.getState().addToast;
    set({ pushLoading: true });
    try {
      const res = await api.post("/v1/notifications/push/test");
      const sent = Number(res.data?.sent ?? 0);
      if (sent > 0) {
        addToast(
          "success",
          `Đã gửi thông báo thử tới ${sent} thiết bị.`,
          undefined,
          "Web Push"
        );
        return true;
      }
      addToast(
        "warning",
        "Không gửi được tới thiết bị nào (có thể subscription đã hết hạn).",
        undefined,
        "Web Push"
      );
      await get().refreshPushStatus();
      return false;
    } catch (err) {
      addToast(
        "error",
        extractErrorMessage(err, "Gửi thông báo thử thất bại."),
        undefined,
        "Lỗi Web Push"
      );
      return false;
    } finally {
      set({ pushLoading: false });
    }
  },

  cleanupOnLogout: async () => {
    try {
      const reg =
        get().swRegistration ||
        (typeof navigator !== "undefined" && "serviceWorker" in navigator
          ? await navigator.serviceWorker.getRegistration()
          : null);
      const sub = reg?.pushManager
        ? await reg.pushManager.getSubscription()
        : null;
      if (sub) {
        try {
          await api.post("/v1/notifications/push/unsubscribe", {
            endpoint: sub.endpoint,
          });
        } catch {
          // Best-effort server unsubscribe before token is cleared
        }
        try {
          await sub.unsubscribe();
        } catch {
          // Best-effort browser unsubscribe
        }
      }
    } catch {
      // Logout must never be blocked by Push cleanup
    }
    await clearPwaCaches();
    set({
      pushEnabled: false,
      subscriptions: [],
    });
  },
}));
