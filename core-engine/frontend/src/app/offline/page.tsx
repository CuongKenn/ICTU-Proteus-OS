// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, ShieldCheck, Wifi, WifiOff, ArrowLeft } from "lucide-react";

export default function OfflinePage() {
  const [isOnline, setIsOnline] = useState<boolean>(false);

  useEffect(() => {
    setIsOnline(typeof navigator !== "undefined" ? navigator.onLine : false);
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  const handleRetry = () => {
    if (typeof window !== "undefined") {
      window.location.reload();
    }
  };

  return (
    <div className="min-h-[100dvh] bg-paper text-ink flex items-center justify-center p-4 sm:p-6">
      <div className="w-full max-w-md rounded-2xl bg-paper-white border border-line shadow-elevated p-6 sm:p-8 text-center">
        <div className="mx-auto w-14 h-14 rounded-2xl border border-line bg-paper-subtle flex items-center justify-center mb-5">
          {isOnline ? (
            <Wifi className="w-7 h-7 text-emerald" />
          ) : (
            <WifiOff className="w-7 h-7 text-amber" />
          )}
        </div>

        <p className="text-xs font-semibold uppercase tracking-wider text-accent mb-1">
          Proteus OS · PWA
        </p>
        <h1 className="text-xl font-heading font-bold text-ink">
          {isOnline ? "Kết nối mạng đã trở lại" : "Bạn đang ngoại tuyến"}
        </h1>
        <p className="text-sm text-muted mt-2.5 leading-relaxed">
          {isOnline
            ? "Thiết bị đã có kết nối trở lại. Bạn có thể tải lại trang để tiếp tục làm việc."
            : "Không thể kết nối tới máy chủ Proteus OS. Vui lòng kiểm tra Wi-Fi hoặc dữ liệu di động."}
        </p>

        <div className="mt-5 rounded-xl border border-line bg-paper p-3.5 text-left flex items-start gap-2.5">
          <ShieldCheck className="w-4 h-4 text-accent shrink-0 mt-0.5" />
          <p className="text-xs text-muted leading-relaxed">
            Vì chính sách cô lập dữ liệu Multi-Tenant RLS &amp; tuân thủ Nghị định
            13/2023/NĐ-CP, dữ liệu nghiệp vụ thời gian thực không được lưu đệm ngoại
            tuyến trên thiết bị.
          </p>
        </div>

        <div className="mt-6 flex flex-col sm:flex-row gap-2.5">
          <button
            type="button"
            onClick={handleRetry}
            className="flex-1 inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold text-white transition-colors cursor-pointer"
            style={{ background: "var(--accent-solid)" }}
          >
            <RefreshCw className="w-4 h-4" />
            Thử kết nối lại
          </button>
          <Link
            href="/launchpad"
            className="flex-1 inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium border border-line text-ink hover:bg-paper-subtle transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
            Về Launchpad
          </Link>
        </div>
      </div>
    </div>
  );
}
