// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React from "react";
import { RefreshCw, WifiOff } from "lucide-react";
import { usePwaStore } from "@/store/pwaStore";

export function PwaStatusBanners() {
  const isOnline = usePwaStore((s) => s.isOnline);
  const updateAvailable = usePwaStore((s) => s.updateAvailable);
  const applySwUpdate = usePwaStore((s) => s.applySwUpdate);

  if (isOnline && !updateAvailable) {
    return null;
  }

  return (
    <div className="shrink-0 z-30">
      {!isOnline && (
        <div
          role="status"
          className="px-4 py-2 text-xs font-medium flex items-center justify-center gap-2 border-b"
          style={{
            background: "var(--amber-fill)",
            color: "var(--amber)",
            borderColor: "var(--line)",
          }}
        >
          <WifiOff className="w-3.5 h-3.5 shrink-0" />
          <span>
            Mất kết nối mạng — Một số dữ liệu trực tiếp tạm thời không thể cập nhật.
          </span>
        </div>
      )}

      {updateAvailable && (
        <div
          role="status"
          className="px-4 py-2 text-xs font-medium flex items-center justify-between gap-3 border-b"
          style={{
            background: "var(--accent-soft)",
            color: "var(--accent)",
            borderColor: "var(--line)",
          }}
        >
          <span>Phiên bản Proteus OS mới đã sẵn sàng.</span>
          <button
            type="button"
            onClick={applySwUpdate}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold text-white cursor-pointer shrink-0"
            style={{ background: "var(--accent-solid)" }}
          >
            <RefreshCw className="w-3 h-3" />
            Cập nhật ngay
          </button>
        </div>
      )}
    </div>
  );
}
