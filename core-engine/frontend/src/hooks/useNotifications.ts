// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import { useEffect } from "react";
import {
  useNotificationStore,
  type ServerNotification,
} from "@/store/notificationStore";

export function useNotifications(
  enabled: boolean,
  currentUserId?: string | null,
  currentUserEmail?: string | null
): void {
  const fetchServerNotifications = useNotificationStore(
    (s) => s.fetchServerNotifications
  );
  const upsertServerNotification = useNotificationStore(
    (s) => s.upsertServerNotification
  );
  const setStreamConnected = useNotificationStore((s) => s.setStreamConnected);
  const setCurrentUser = useNotificationStore((s) => s.setCurrentUser);

  useEffect(() => {
    setCurrentUser(currentUserId ?? null, currentUserEmail ?? null);
  }, [currentUserId, currentUserEmail, setCurrentUser]);

  useEffect(() => {
    if (!enabled) return;

    void fetchServerNotifications();

    let es: EventSource | null = null;
    let pollTimer: ReturnType<typeof setInterval> | null = null;
    let lastFocusFetch = 0;

    const stopPollingFallback = () => {
      if (pollTimer !== null) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    };

    const startPollingFallback = () => {
      if (pollTimer !== null) return;
      pollTimer = setInterval(() => {
        void fetchServerNotifications();
      }, 12_000);
    };

    const syncOnFocus = () => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        return;
      }
      const now = Date.now();
      if (now - lastFocusFetch < 4_000) return;
      lastFocusFetch = now;
      void fetchServerNotifications();
    };

    if (typeof window !== "undefined") {
      window.addEventListener("focus", syncOnFocus);
      document.addEventListener("visibilitychange", syncOnFocus);
    }

    if (typeof EventSource !== "undefined") {
      try {
        es = new EventSource("/api/notifications/stream");
        es.onopen = () => {
          setStreamConnected(true);
          stopPollingFallback();
        };
        es.addEventListener("connected", () => {
          setStreamConnected(true);
          stopPollingFallback();
        });
        es.addEventListener("notification", (evt) => {
          try {
            const parsed = JSON.parse((evt as MessageEvent).data) as ServerNotification;
            upsertServerNotification(parsed, { notifyToast: true });
          } catch {
            // ignore malformed SSE event
          }
        });
        es.onerror = () => {
          setStreamConnected(false);
          startPollingFallback();
        };
      } catch {
        setStreamConnected(false);
        startPollingFallback();
      }
    } else {
      startPollingFallback();
    }

    return () => {
      setStreamConnected(false);
      stopPollingFallback();
      if (es) es.close();
      if (typeof window !== "undefined") {
        window.removeEventListener("focus", syncOnFocus);
        document.removeEventListener("visibilitychange", syncOnFocus);
      }
    };
  }, [
    enabled,
    fetchServerNotifications,
    upsertServerNotification,
    setStreamConnected,
  ]);
}
