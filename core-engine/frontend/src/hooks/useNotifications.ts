// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import { useEffect } from "react";
import {
  useNotificationStore,
  type ServerNotification,
} from "@/store/notificationStore";

export function useNotifications(enabled: boolean): void {
  const fetchServerNotifications = useNotificationStore(
    (s) => s.fetchServerNotifications
  );
  const upsertServerNotification = useNotificationStore(
    (s) => s.upsertServerNotification
  );
  const setStreamConnected = useNotificationStore((s) => s.setStreamConnected);

  useEffect(() => {
    if (!enabled) return;

    void fetchServerNotifications();

    let es: EventSource | null = null;
    let pollTimer: ReturnType<typeof setInterval> | null = null;

    const startPollingFallback = () => {
      if (pollTimer !== null) return;
      pollTimer = setInterval(() => {
        void fetchServerNotifications();
      }, 30_000);
    };

    if (typeof EventSource !== "undefined") {
      try {
        es = new EventSource("/api/notifications/stream");
        es.onopen = () => {
          setStreamConnected(true);
        };
        es.addEventListener("connected", () => {
          setStreamConnected(true);
        });
        es.addEventListener("notification", (evt) => {
          try {
            const parsed = JSON.parse((evt as MessageEvent).data) as ServerNotification;
            upsertServerNotification(parsed);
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
      if (es) es.close();
      if (pollTimer !== null) clearInterval(pollTimer);
    };
  }, [
    enabled,
    fetchServerNotifications,
    upsertServerNotification,
    setStreamConnected,
  ]);
}
