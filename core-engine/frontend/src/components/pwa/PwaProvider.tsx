// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import { useEffect } from "react";
import { useSession } from "next-auth/react";
import {
  type BeforeInstallPromptEvent,
  isIosDevice,
  isPushSupported,
  isPwaStandalone,
  registerServiceWorker,
} from "@/lib/pwa";
import { usePwaStore } from "@/store/pwaStore";

export function PwaProvider() {
  const { status } = useSession();
  const setEnvironmentFlags = usePwaStore((s) => s.setEnvironmentFlags);
  const setDeferredPrompt = usePwaStore((s) => s.setDeferredPrompt);
  const setSwRegistration = usePwaStore((s) => s.setSwRegistration);
  const setUpdateAvailable = usePwaStore((s) => s.setUpdateAvailable);
  const setOnline = usePwaStore((s) => s.setOnline);
  const refreshPushStatus = usePwaStore((s) => s.refreshPushStatus);

  useEffect(() => {
    if (typeof window === "undefined") return;

    setEnvironmentFlags({
      isInstalled: isPwaStandalone(),
      isIos: isIosDevice(),
      isOnline: typeof navigator !== "undefined" ? navigator.onLine : true,
      pushSupported: isPushSupported(),
      pushPermission:
        typeof Notification !== "undefined" ? Notification.permission : "unsupported",
    });

    const handleBeforeInstallPrompt = (event: Event) => {
      event.preventDefault();
      setDeferredPrompt(event as BeforeInstallPromptEvent);
    };

    const handleAppInstalled = () => {
      setDeferredPrompt(null);
      setEnvironmentFlags({ isInstalled: true });
    };

    const handleOnline = () => setOnline(true);
    const handleOffline = () => setOnline(false);

    window.addEventListener("beforeinstallprompt", handleBeforeInstallPrompt);
    window.addEventListener("appinstalled", handleAppInstalled);
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    let refreshing = false;
    const handleControllerChange = () => {
      if (refreshing) return;
      refreshing = true;
      window.location.reload();
    };

    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.addEventListener(
        "controllerchange",
        handleControllerChange
      );
    }

    let cancelled = false;
    void (async () => {
      const reg = await registerServiceWorker();
      if (cancelled || !reg) return;
      setSwRegistration(reg);

      if (reg.waiting && navigator.serviceWorker.controller) {
        setUpdateAvailable(true);
      }

      reg.addEventListener("updatefound", () => {
        const installing = reg.installing;
        if (!installing) return;
        installing.addEventListener("statechange", () => {
          if (
            installing.state === "installed" &&
            navigator.serviceWorker.controller
          ) {
            setUpdateAvailable(true);
          }
        });
      });
    })();

    return () => {
      cancelled = true;
      window.removeEventListener(
        "beforeinstallprompt",
        handleBeforeInstallPrompt
      );
      window.removeEventListener("appinstalled", handleAppInstalled);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
      if ("serviceWorker" in navigator) {
        navigator.serviceWorker.removeEventListener(
          "controllerchange",
          handleControllerChange
        );
      }
    };
  }, [
    setDeferredPrompt,
    setEnvironmentFlags,
    setOnline,
    setSwRegistration,
    setUpdateAvailable,
  ]);

  useEffect(() => {
    if (status === "authenticated") {
      void refreshPushStatus();
    }
  }, [status, refreshPushStatus]);

  return null;
}
