// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  Bell,
  Bot,
  Check,
  CheckCircle2,
  ExternalLink,
  RefreshCw,
  ShieldAlert,
  X,
  XCircle,
} from "lucide-react";
import {
  useNotificationStore,
  type ServerNotification,
} from "@/store/notificationStore";

interface NotificationPanelProps {
  onClose: () => void;
}

type FilterTab = "all" | "pending" | "sla";

function getCategoryMeta(category: string): {
  label: string;
  badgeStyle: React.CSSProperties;
} {
  switch (category) {
    case "AI_APPROVAL":
      return {
        label: "Duyệt AI",
        badgeStyle: {
          background: "var(--accent-soft)",
          color: "var(--accent)",
        },
      };
    case "PLUGIN_APPROVAL":
      return {
        label: "Phê duyệt",
        badgeStyle: {
          background: "rgba(245, 158, 11, 0.14)",
          color: "var(--amber)",
        },
      };
    case "SLA_BREACH":
      return {
        label: "Vi phạm SLA",
        badgeStyle: {
          background: "rgba(239, 68, 68, 0.14)",
          color: "var(--rose)",
        },
      };
    case "SLA_WARNING":
      return {
        label: "Cảnh báo SLA",
        badgeStyle: {
          background: "rgba(245, 158, 11, 0.14)",
          color: "var(--amber)",
        },
      };
    default:
      return {
        label: "Hệ thống",
        badgeStyle: {
          background: "var(--paper-subtle)",
          color: "var(--muted)",
        },
      };
  }
}

export function NotificationPanel({ onClose }: NotificationPanelProps) {
  const router = useRouter();
  const {
    notifications,
    serverNotifications,
    isLoadingServer,
    streamConnected,
    actingIds,
    unreadCount,
    markAllAsRead,
    markServerRead,
    fetchServerNotifications,
    actOnNotification,
  } = useNotificationStore();

  const [tab, setTab] = useState<FilterTab>("all");
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  const pendingCount = useMemo(
    () => serverNotifications.filter((n) => n.action_status === "PENDING").length,
    [serverNotifications]
  );

  const filteredServer = useMemo(() => {
    if (tab === "pending") {
      return serverNotifications.filter((n) => n.action_status === "PENDING");
    }
    if (tab === "sla") {
      return serverNotifications.filter(
        (n) => n.category === "SLA_WARNING" || n.category === "SLA_BREACH"
      );
    }
    return serverNotifications;
  }, [serverNotifications, tab]);

  const showLocal = tab === "all" && notifications.length > 0;
  const hasAny = filteredServer.length > 0 || showLocal;

  const handleOpenLink = (item: ServerNotification) => {
    const href = item.action_payload?.href;
    if (!item.is_read) {
      void markServerRead(item.id);
    }
    if (typeof href === "string" && href.startsWith("/")) {
      onClose();
      router.push(href);
    }
  };

  const handleRejectSubmit = async (id: string) => {
    const ok = await actOnNotification(id, "reject", rejectReason);
    if (ok) {
      setRejectingId(null);
      setRejectReason("");
    }
  };

  return (
    <div className="w-[360px] sm:w-[400px] rounded-xl bg-paper-white border border-line-hi shadow-elevated animate-scale-in origin-top-right overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-line">
        <div className="flex items-center gap-2">
          <Bell className="w-4 h-4 text-accent" />
          <span className="text-sm font-semibold text-ink">
            Trung tâm Thông báo &amp; Duyệt
          </span>
          {unreadCount > 0 && (
            <span
              className="px-1.5 py-0.5 rounded-full text-[11px] font-semibold text-white tabular-nums"
              style={{ background: "var(--accent-solid)" }}
            >
              {unreadCount}
            </span>
          )}
          <span
            className="w-2 h-2 rounded-full"
            title={streamConnected ? "SSE Realtime đang kết nối" : "Đang đồng bộ định kỳ"}
            style={{
              background: streamConnected ? "var(--emerald)" : "var(--dim)",
            }}
          />
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => void fetchServerNotifications()}
            className="icon-btn p-1.5"
            title="Làm mới"
            aria-label="Làm mới thông báo"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoadingServer ? "animate-spin" : ""}`} />
          </button>
          {unreadCount > 0 && (
            <button
              type="button"
              onClick={markAllAsRead}
              className="icon-btn p-1.5"
              title="Đánh dấu tất cả đã đọc"
              aria-label="Đánh dấu tất cả đã đọc"
            >
              <Check className="w-4 h-4" />
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            className="icon-btn p-1.5"
            aria-label="Đóng bảng thông báo"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-1 px-3 py-2 border-b border-line bg-paper-subtle/60 text-xs">
        <button
          type="button"
          onClick={() => setTab("all")}
          className={`px-2.5 py-1 rounded-md font-medium transition-colors cursor-pointer ${
            tab === "all"
              ? "bg-paper-white text-ink shadow-sm border border-line"
              : "text-muted hover:text-ink"
          }`}
        >
          Tất cả
        </button>
        <button
          type="button"
          onClick={() => setTab("pending")}
          className={`px-2.5 py-1 rounded-md font-medium transition-colors inline-flex items-center gap-1.5 cursor-pointer ${
            tab === "pending"
              ? "bg-paper-white text-ink shadow-sm border border-line"
              : "text-muted hover:text-ink"
          }`}
        >
          <span>Cần duyệt</span>
          {pendingCount > 0 && (
            <span
              className="px-1.5 py-0.2 rounded-full text-[10px] font-semibold text-white tabular-nums"
              style={{ background: "var(--amber)" }}
            >
              {pendingCount}
            </span>
          )}
        </button>
        <button
          type="button"
          onClick={() => setTab("sla")}
          className={`px-2.5 py-1 rounded-md font-medium transition-colors cursor-pointer ${
            tab === "sla"
              ? "bg-paper-white text-ink shadow-sm border border-line"
              : "text-muted hover:text-ink"
          }`}
        >
          SLA
        </button>
      </div>

      {/* List */}
      <div className="max-h-[400px] overflow-y-auto divide-y divide-line">
        {!hasAny ? (
          <div className="py-10 px-4 text-center text-dim">
            <Bell className="w-7 h-7 mx-auto mb-2.5 opacity-40" />
            <p className="text-sm font-medium text-muted">
              {tab === "pending"
                ? "Không có yêu cầu nào đang chờ duyệt"
                : tab === "sla"
                ? "Chưa có cảnh báo SLA nào"
                : "Không có thông báo mới"}
            </p>
            <p className="text-xs text-dim mt-1">
              Thông báo hệ thống, SLA và yêu cầu phê duyệt sẽ xuất hiện tại đây.
            </p>
          </div>
        ) : (
          <>
            {filteredServer.map((n) => {
              const cat = getCategoryMeta(n.category);
              const isPendingAction = n.action_status === "PENDING";
              const isActing = Boolean(actingIds[n.id]);
              const isLink =
                n.action_type === "link" &&
                typeof n.action_payload?.href === "string";

              return (
                <div
                  key={n.id}
                  onClick={() => {
                    if (!n.is_read && !isPendingAction) {
                      void markServerRead(n.id);
                    }
                  }}
                  className="px-4 py-3 transition-colors hover:bg-paper-subtle/70"
                  style={{
                    background: n.is_read ? "transparent" : "var(--accent-soft)",
                  }}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span
                      className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold"
                      style={cat.badgeStyle}
                    >
                      {n.category === "AI_APPROVAL" ? (
                        <Bot className="w-3 h-3" />
                      ) : n.category === "SLA_BREACH" ? (
                        <ShieldAlert className="w-3 h-3" />
                      ) : n.category === "SLA_WARNING" ? (
                        <AlertTriangle className="w-3 h-3" />
                      ) : null}
                      {cat.label}
                    </span>
                    <span className="text-[11px] text-dim tabular-nums">
                      {n.created_at
                        ? new Date(n.created_at).toLocaleString("vi-VN", {
                            hour: "2-digit",
                            minute: "2-digit",
                            day: "2-digit",
                            month: "2-digit",
                          })
                        : ""}
                    </span>
                  </div>

                  <p className="text-[13px] font-semibold text-ink leading-snug">
                    {n.title}
                  </p>
                  <p className="text-[12.5px] text-muted leading-relaxed mt-0.5">
                    {n.message}
                  </p>

                  {/* HITL Approve / Reject Buttons */}
                  {isPendingAction && (
                    <div className="mt-2.5 space-y-2">
                      {rejectingId === n.id ? (
                        <div className="space-y-1.5">
                          <input
                            type="text"
                            value={rejectReason}
                            onChange={(e) => setRejectReason(e.target.value)}
                            placeholder="Nhập lý do từ chối (tùy chọn)..."
                            className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-line bg-paper text-ink focus:outline-none focus:border-accent"
                          />
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              disabled={isActing}
                              onClick={() => void handleRejectSubmit(n.id)}
                              className="px-2.5 py-1 rounded-md text-xs font-medium text-white cursor-pointer disabled:opacity-50"
                              style={{ background: "var(--rose)" }}
                            >
                              {isActing ? "Đang xử lý..." : "Xác nhận từ chối"}
                            </button>
                            <button
                              type="button"
                              disabled={isActing}
                              onClick={() => {
                                setRejectingId(null);
                                setRejectReason("");
                              }}
                              className="px-2 py-1 rounded-md text-xs text-muted hover:text-ink cursor-pointer"
                            >
                              Hủy
                            </button>
                          </div>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            disabled={isActing}
                            onClick={(e) => {
                              e.stopPropagation();
                              void actOnNotification(n.id, "approve");
                            }}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold text-white cursor-pointer disabled:opacity-50"
                            style={{ background: "var(--emerald)" }}
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            {isActing ? "Đang duyệt..." : "Phê duyệt"}
                          </button>
                          <button
                            type="button"
                            disabled={isActing}
                            onClick={(e) => {
                              e.stopPropagation();
                              setRejectingId(n.id);
                            }}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold border cursor-pointer disabled:opacity-50"
                            style={{
                              borderColor: "var(--rose)",
                              color: "var(--rose)",
                            }}
                          >
                            <XCircle className="w-3.5 h-3.5" />
                            Từ chối
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {n.action_status === "APPROVED" && (
                    <div
                      className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-semibold"
                      style={{ color: "var(--emerald)" }}
                    >
                      <CheckCircle2 className="w-3 h-3" />
                      Đã phê duyệt
                    </div>
                  )}
                  {n.action_status === "REJECTED" && (
                    <div
                      className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-semibold"
                      style={{ color: "var(--rose)" }}
                    >
                      <XCircle className="w-3 h-3" />
                      Đã từ chối
                    </div>
                  )}

                  {isLink && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleOpenLink(n);
                      }}
                      className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline cursor-pointer"
                    >
                      Mở phân hệ xử lý
                      <ExternalLink className="w-3 h-3" />
                    </button>
                  )}
                </div>
              );
            })}

            {showLocal &&
              notifications.slice(0, 10).map((n) => (
                <div
                  key={n.id}
                  className="px-4 py-3 transition-colors hover:bg-paper-subtle/70"
                  style={{
                    background: n.isRead ? "transparent" : "var(--accent-soft)",
                  }}
                >
                  <p
                    className={`text-[13px] leading-relaxed ${
                      n.isRead ? "text-muted" : "text-ink font-medium"
                    }`}
                  >
                    {n.message}
                  </p>
                  <span className="text-[11px] text-dim mt-1 block tabular-nums">
                    {new Date(n.createdAt).toLocaleTimeString("vi-VN", {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </div>
              ))}
          </>
        )}
      </div>
    </div>
  );
}
