// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import fs from "node:fs";
import path from "node:path";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import manifest from "@/app/manifest";
import { sanitizeNotificationUrl, urlBase64ToUint8Array } from "@/lib/pwa";
import api from "@/lib/api";
import { PwaStatusBanners } from "@/components/pwa/PwaStatusBanners";
import { PwaSettingsSection } from "@/components/pwa/PwaSettingsSection";
import OfflinePage from "@/app/offline/page";
import { usePwaStore } from "@/store/pwaStore";
import { config as middlewareConfig } from "@/middleware";

vi.mock("@/lib/api", () => ({
  __esModule: true,
  default: {
    get: vi.fn().mockResolvedValue({ data: { configured: true, vapid_public_key: "BTestKey", items: [] } }),
    post: vi.fn().mockResolvedValue({ data: { sent: 1 } }),
  },
  extractErrorMessage: (err: unknown, fallback = "Lỗi") =>
    err instanceof Error ? err.message : fallback,
}));

vi.mock("next/link", () => ({
  __esModule: true,
  default: ({
    href,
    children,
    ...props
  }: {
    href: string;
    children: React.ReactNode;
    [key: string]: unknown;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const FRONTEND_ROOT = path.resolve(__dirname, "../..");

describe("PWA Manifest, Middleware & Service Worker Contracts", () => {
  it("exposes valid manifest metadata and every referenced icon exists on disk", () => {
    const data = manifest();
    expect(data.name).toContain("Proteus OS");
    expect(data.short_name).toBe("Proteus OS");
    expect(data.display).toBe("standalone");
    expect(data.start_url).toBe("/launchpad?source=pwa");
    expect(data.icons?.length).toBeGreaterThanOrEqual(4);
    expect(data.icons?.some((icon) => icon.purpose === "maskable")).toBe(true);
    expect(data.shortcuts?.length).toBeGreaterThanOrEqual(4);

    for (const icon of data.icons || []) {
      const rel = icon.src.replace(/^\/+/, "");
      const absPath = path.join(FRONTEND_ROOT, "public", rel);
      expect(fs.existsSync(absPath)).toBe(true);
    }

    expect(
      fs.existsSync(path.join(FRONTEND_ROOT, "public/icons/apple-touch-icon.png"))
    ).toBe(true);
    expect(
      fs.existsSync(path.join(FRONTEND_ROOT, "public/icons/badge-72x72.png"))
    ).toBe(true);
    expect(
      fs.existsSync(path.join(FRONTEND_ROOT, "public/favicon.ico"))
    ).toBe(true);
  });

  it("middleware matcher excludes PWA public assets while protecting authenticated routes", () => {
    const pattern = middlewareConfig.matcher[0];
    // Convert Next.js matcher `/((?!...).*)` to standard RegExp
    const regex = new RegExp(`^${pattern}$`);

    expect(regex.test("/manifest.webmanifest")).toBe(false);
    expect(regex.test("/sw.js")).toBe(false);
    expect(regex.test("/offline")).toBe(false);
    expect(regex.test("/icons/icon-192x192.png")).toBe(false);
    expect(regex.test("/images/proteus_logo.png")).toBe(false);
    expect(regex.test("/favicon.ico")).toBe(false);

    // Authenticated pages MUST still match middleware
    expect(regex.test("/launchpad")).toBe(true);
    expect(regex.test("/approvals")).toBe(true);
    expect(regex.test("/settings")).toBe(true);
  });

  it("public/sw.js is valid JavaScript and enforces Multi-Tenant RLS no-API/no-HTML caching", () => {
    const swPath = path.join(FRONTEND_ROOT, "public/sw.js");
    const swSource = fs.readFileSync(swPath, "utf-8");

    // Verify syntactically valid JS
    expect(() => new Function(swSource)).not.toThrow();

    // Verify security boundaries
    expect(swSource).toContain('"/api/"');
    expect(swSource).toContain('"/plugins-mfe/"');
    expect(swSource).toContain("text/event-stream");
    expect(swSource).toContain('request.mode === "navigate"');
    expect(swSource).toContain("SKIP_WAITING");
    expect(swSource).toContain("CLEAR_CACHES");
    expect(swSource).toContain('addEventListener("push"');
    expect(swSource).toContain('addEventListener("notificationclick"');
  });
});

describe("PWA Helpers", () => {
  it("converts base64url VAPID public key to Uint8Array", () => {
    // 65-byte uncompressed P-256 key prefix 0x04
    const sample = "BKlPBNR2xoJRujzWFFmFAZ59xhv3Yi_CxdHndAJ3DdF4TTkuuHiJSMBvDXymxfDqRexwgWv4mY1p09o7m9YS0vA";
    const arr = urlBase64ToUint8Array(sample);
    expect(arr).toBeInstanceOf(Uint8Array);
    expect(arr.length).toBe(65);
    expect(arr[0]).toBe(0x04);
  });

  it("sanitizes notification URLs against open redirects and XSS schemes", () => {
    expect(sanitizeNotificationUrl("/approvals?id=1")).toBe("/approvals?id=1");
    expect(sanitizeNotificationUrl("https://evil.example/steal")).toBe("/launchpad");
    expect(sanitizeNotificationUrl("//evil.example/steal")).toBe("/launchpad");
    expect(sanitizeNotificationUrl("javascript:alert(1)")).toBe("/launchpad");
    expect(sanitizeNotificationUrl(null, "/approvals")).toBe("/approvals");
  });
});

describe("PWA UI Components", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePwaStore.setState({
      deferredPrompt: null,
      canInstall: false,
      isInstalled: false,
      isIos: false,
      isOnline: true,
      swReady: true,
      updateAvailable: false,
      swRegistration: null,
      pushSupported: true,
      pushPermission: "default",
      pushConfigured: true,
      pushEnabled: false,
      pushLoading: false,
      vapidPublicKey: "BTestKey",
      subscriptions: [],
    });
  });

  it("renders offline and SW update banners when triggered", () => {
    usePwaStore.setState({ isOnline: false, updateAvailable: true });
    const applySpy = vi.fn();
    usePwaStore.setState({ applySwUpdate: applySpy });

    render(<PwaStatusBanners />);
    expect(screen.getByText(/Mất kết nối mạng/i)).toBeInTheDocument();
    const updateBtn = screen.getByRole("button", { name: /Cập nhật ngay/i });
    fireEvent.click(updateBtn);
    expect(applySpy).toHaveBeenCalledTimes(1);
  });

  it("renders PwaSettingsSection with install prompt, iOS guide, and push controls", () => {
    const promptSpy = vi.fn().mockResolvedValue("accepted");
    const enableSpy = vi.fn().mockResolvedValue(true);
    usePwaStore.setState({
      canInstall: true,
      isIos: true,
      isInstalled: false,
      pushSupported: true,
      pushConfigured: true,
      pushEnabled: false,
      promptInstall: promptSpy,
      enablePush: enableSpy,
      refreshPushStatus: vi.fn().mockResolvedValue(undefined),
    });

    render(<PwaSettingsSection />);
    expect(screen.getByText(/Hướng dẫn cài trên iPhone/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Cài đặt ứng dụng/i }));
    expect(promptSpy).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /Bật thông báo đẩy/i }));
    expect(enableSpy).toHaveBeenCalledTimes(1);
  });

  it("renders OfflinePage offline and transitions when online event fires", () => {
    const onLineSpy = vi.spyOn(window.navigator, "onLine", "get");
    onLineSpy.mockReturnValue(false);

    render(<OfflinePage />);
    expect(screen.getByText(/Bạn đang ngoại tuyến/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Thử kết nối lại/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Về Launchpad/i })).toHaveAttribute(
      "href",
      "/launchpad"
    );

    onLineSpy.mockReturnValue(true);
    fireEvent(window, new Event("online"));
    expect(screen.getByText(/Kết nối mạng đã trở lại/i)).toBeInTheDocument();
    onLineSpy.mockRestore();
  });

  it("cleanupOnLogout best-effort unsubscribes push and clears SW caches", async () => {
    const unsubscribeMock = vi.fn().mockResolvedValue(true);
    const postMessageMock = vi.fn();
    const fakeReg = {
      active: { postMessage: postMessageMock },
      pushManager: {
        getSubscription: vi.fn().mockResolvedValue({
          endpoint: "https://fcm.googleapis.com/fcm/send/logout-device",
          unsubscribe: unsubscribeMock,
        }),
      },
    } as unknown as ServiceWorkerRegistration;

    Object.defineProperty(window.navigator, "serviceWorker", {
      configurable: true,
      value: {
        getRegistration: vi.fn().mockResolvedValue(fakeReg),
        controller: null,
      },
    });

    usePwaStore.setState({
      swRegistration: fakeReg,
      pushEnabled: true,
      subscriptions: [
        {
          id: "sub-1",
          tenant_id: "t1",
          user_id: "u1",
          endpoint_host: "fcm.googleapis.com",
          endpoint_preview: "https://fcm.googleapis.com/…device",
          device_label: "Chrome · Windows",
          user_agent: null,
          is_active: true,
          failure_count: 0,
          last_pushed_at: null,
          created_at: null,
          updated_at: null,
        },
      ],
    });

    await usePwaStore.getState().cleanupOnLogout();

    expect(api.post).toHaveBeenCalledWith("/v1/notifications/push/unsubscribe", {
      endpoint: "https://fcm.googleapis.com/fcm/send/logout-device",
    });
    expect(unsubscribeMock).toHaveBeenCalledTimes(1);
    expect(postMessageMock).toHaveBeenCalledWith({ type: "CLEAR_CACHES" });
    expect(usePwaStore.getState().pushEnabled).toBe(false);
    expect(usePwaStore.getState().subscriptions).toEqual([]);
  });
});
