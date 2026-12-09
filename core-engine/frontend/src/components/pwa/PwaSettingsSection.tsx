// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect } from "react";
import {
  Bell,
  BellOff,
  CheckCircle2,
  Download,
  RefreshCw,
  Send,
  ShieldCheck,
  Smartphone,
  Trash2,
} from "lucide-react";
import { usePwaStore } from "@/store/pwaStore";

export const PwaSettingsSection: React.FC = () => {
  const {
    canInstall,
    isInstalled,
    isIos,
    swReady,
    updateAvailable,
    pushSupported,
    pushPermission,
    pushConfigured,
    pushEnabled,
    pushLoading,
    subscriptions,
    promptInstall,
    applySwUpdate,
    refreshPushStatus,
    enablePush,
    disablePush,
    removeSubscriptionById,
    sendTestPush,
  } = usePwaStore();

  useEffect(() => {
    void refreshPushStatus();
  }, [refreshPushStatus]);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="pb-5 border-b border-line">
        <h2 className="text-lg font-heading font-semibold text-ink">
          Ứng dụng PWA &amp; Thông báo đẩy
        </h2>
        <p className="text-sm text-muted mt-1">
          Cài đặt Proteus OS lên màn hình chính như ứng dụng độc lập và nhận cảnh báo
          phê duyệt AI (HITL) / SLA theo thời gian thực.
        </p>
      </div>

      {/* Card 1: Installability & Multi-Tenant Cache Policy */}
      <div className="rounded-xl border border-line bg-paper p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <div
              className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
              style={{
                background: "var(--accent-soft)",
                color: "var(--accent)",
              }}
            >
              <Smartphone className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-ink">
                Trạng thái Cài đặt Ứng dụng (PWA)
              </h3>
              <p className="text-xs text-muted mt-0.5">
                {isInstalled
                  ? "Bạn đang chạy Proteus OS ở chế độ ứng dụng độc lập (Standalone)."
                  : canInstall
                  ? "Thiết bị hỗ trợ cài đặt Proteus OS trực tiếp thành ứng dụng."
                  : "Sử dụng menu trình duyệt hoặc nút Cài đặt khi đủ điều kiện HTTPS."}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {isInstalled ? (
              <span
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold"
                style={{
                  background: "var(--emerald-fill)",
                  color: "var(--emerald)",
                }}
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                Đã cài đặt
              </span>
            ) : canInstall ? (
              <button
                type="button"
                onClick={() => void promptInstall()}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold text-white cursor-pointer"
                style={{ background: "var(--accent-solid)" }}
              >
                <Download className="w-3.5 h-3.5" />
                Cài đặt ứng dụng
              </button>
            ) : null}

            {updateAvailable && (
              <button
                type="button"
                onClick={applySwUpdate}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold border border-line bg-paper-white text-ink hover:bg-paper-subtle cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Cập nhật bản mới
              </button>
            )}
          </div>
        </div>

        {isIos && !isInstalled && (
          <div className="rounded-lg border border-line bg-paper-white p-3 text-xs text-muted">
            <strong className="text-ink">Hướng dẫn cài trên iPhone / iPad (Safari):</strong>{" "}
            Nhấn nút <strong>Chia sẻ (Share)</strong> ở thanh công cụ Safari → chọn{" "}
            <strong>Thêm vào MH chính (Add to Home Screen)</strong>.
          </div>
        )}

        <div className="flex items-start gap-2.5 rounded-lg border border-line bg-paper-white p-3 text-xs text-muted">
          <ShieldCheck className="w-4 h-4 text-emerald shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold text-ink">
              Service Worker: {swReady ? "Đang hoạt động" : "Chưa kích hoạt"}
            </span>
            <p className="mt-0.5">
              Chỉ lưu đệm tài nguyên tĩnh &amp; trang ngoại tuyến. Toàn bộ API, luồng SSE
              và HTML có xác thực đi thẳng mạng để bảo vệ cô lập Multi-Tenant RLS.
            </p>
          </div>
        </div>
      </div>

      {/* Card 2: Web Push Notifications */}
      <div className="rounded-xl border border-line bg-paper p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <div
              className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
              style={{
                background: pushEnabled ? "var(--emerald-fill)" : "var(--paper-subtle)",
                color: pushEnabled ? "var(--emerald)" : "var(--muted)",
              }}
            >
              {pushEnabled ? (
                <Bell className="w-5 h-5" />
              ) : (
                <BellOff className="w-5 h-5" />
              )}
            </div>
            <div>
              <h3 className="text-sm font-semibold text-ink">
                Thông báo đẩy Web Push (HITL &amp; SLA)
              </h3>
              <p className="text-xs text-muted mt-0.5">
                Nhận thông báo phê duyệt AI và cảnh báo SLA ngay cả khi đóng tab trình
                duyệt.
              </p>
              <div className="flex flex-wrap items-center gap-2 mt-2 text-[11px]">
                <span className="px-2 py-0.5 rounded bg-paper-white border border-line text-muted">
                  Trình duyệt:{" "}
                  <strong className="text-ink">
                    {pushSupported ? "Hỗ trợ" : "Không hỗ trợ"}
                  </strong>
                </span>
                <span className="px-2 py-0.5 rounded bg-paper-white border border-line text-muted">
                  Quyền:{" "}
                  <strong className="text-ink">{pushPermission}</strong>
                </span>
                <span className="px-2 py-0.5 rounded bg-paper-white border border-line text-muted">
                  VAPID Server:{" "}
                  <strong className="text-ink">
                    {pushConfigured ? "Đã cấu hình" : "Chưa cấu hình"}
                  </strong>
                </span>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {pushEnabled ? (
              <>
                <button
                  type="button"
                  disabled={pushLoading}
                  onClick={() => void sendTestPush()}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold border border-line bg-paper-white text-ink hover:bg-paper-subtle disabled:opacity-50 cursor-pointer"
                >
                  <Send className="w-3.5 h-3.5" />
                  Gửi thông báo thử
                </button>
                <button
                  type="button"
                  disabled={pushLoading}
                  onClick={() => void disablePush()}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold text-white disabled:opacity-50 cursor-pointer"
                  style={{ background: "var(--rose)" }}
                >
                  <BellOff className="w-3.5 h-3.5" />
                  Tắt trên thiết bị này
                </button>
              </>
            ) : (
              <button
                type="button"
                disabled={pushLoading || !pushSupported || !pushConfigured}
                onClick={() => void enablePush()}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold text-white disabled:opacity-50 cursor-pointer"
                style={{ background: "var(--accent-solid)" }}
              >
                <Bell className="w-3.5 h-3.5" />
                Bật thông báo đẩy
              </button>
            )}
          </div>
        </div>

        {/* Subscribed devices list */}
        <div className="pt-3 border-t border-line space-y-2">
          <div className="text-xs font-semibold text-ink">
            Thiết bị đã đăng ký ({subscriptions.length})
          </div>
          {subscriptions.length === 0 ? (
            <p className="text-xs text-muted">
              Chưa có thiết bị nào đăng ký nhận thông báo đẩy cho tài khoản này.
            </p>
          ) : (
            <div className="space-y-2">
              {subscriptions.map((sub) => (
                <div
                  key={sub.id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-line bg-paper-white px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-ink truncate">
                      {sub.device_label || sub.endpoint_host}
                    </div>
                    <div className="text-[11px] text-dim truncate">
                      {sub.endpoint_preview}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void removeSubscriptionById(sub.id)}
                    className="icon-btn p-1.5 text-rose hover:bg-rose/10"
                    title="Gỡ thiết bị"
                    aria-label={`Gỡ thiết bị ${sub.device_label || sub.endpoint_host}`}
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
