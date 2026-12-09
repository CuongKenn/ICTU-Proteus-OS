// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  AtSign,
  Bell,
  Bot,
  Check,
  ExternalLink,
  Hash,
  RefreshCw,
  ShieldAlert,
  X,
} from "lucide-react";
import {
  useNotificationStore,
  type ServerNotification,
} from "@/store/notificationStore";
import {
  formatRelativeTimeVi,
  isApprovalNotification,
  isBellUnread,
} from "@/lib/notificationUtils";

interface NotificationPanelProps {
  onClose: () => void;
  currentUserId?: string | null;
  currentUserEmail?: string | null;
}

type FilterTab = "all" | "chat" | "sla";

function getCategoryMeta(category: string): {
  label: string;
  badgeStyle: React.CSSProperties;
} {
  switch (category) {
    case "CHAT_MENTION":
      return {
        label: "Mattermost",
        badgeStyle: {
          background: "var(--accent-soft)",
          color: "var(--accent)",
        },
      };
    case "AI_RESULT":
      return {
        label: "Kết quả AI",
        badgeStyle: {
          background: "rgba(16, 185, 129, 0.12)",
          color: "var(--emerald)",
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

function getRailColor(n: ServerNotification): string {
  if (n.category === "CHAT_MENTION") return "var(--accent)";
  if (n.category === "SLA_BREACH") return "var(--rose)";
  if (n.category === "SLA_WARNING") return "var(--amber)";
  if (n.category === "AI_RESULT") return "var(--emerald)";
  return "var(--line-hi)";
}

export function NotificationPanel({
  onClose,
  currentUserId,
  currentUserEmail,
}: NotificationPanelProps) {
  const router = useRouter();
  const {
    notifications,
    serverNotifications,
    isLoadingServer,
    streamConnected,
    bellUnreadCount,
    markAllBellAsRead,
    markServerRead,
    fetchServerNotifications,
  } = useNotificationStore();

  const [tab, setTab] = useState<FilterTab>("all");

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const bellServer = useMemo(
    () => serverNotifications.filter((n) => !isApprovalNotification(n)),
    [serverNotifications]
  );

  const chatUnreadCount = useMemo(
    () =>
      bellServer.filter(
        (n) =>
          n.category === "CHAT_MENTION" &&
          isBellUnread(n, currentUserId, currentUserEmail)
      ).length,
    [bellServer, currentUserId, currentUserEmail]
  );

  const filteredServer = useMemo(() => {
    if (tab === "chat") {
      return bellServer.filter((n) => n.category === "CHAT_MENTION");
    }
    if (tab === "sla") {
      return bellServer.filter(
        (n) => n.category === "SLA_WARNING" || n.category === "SLA_BREACH"
      );
    }
    return bellServer;
  }, [bellServer, tab]);

  const showLocal = tab === "all" && notifications.length > 0;
  const hasAny = filteredServer.length > 0 || showLocal;

  const resolveItemHref = (item: ServerNotification): string | null => {
    const rawHref = item.action_payload?.href;
    if (typeof rawHref === "string" && rawHref.startsWith("/")) {
      return rawHref;
    }
    if (item.category === "CHAT_MENTION") {
      return "/chat";
    }
    return null;
  };

  const handleOpenLink = (item: ServerNotification) => {
    const href = resolveItemHref(item);
    if (!item.is_read) {
      void markServerRead(item.id);
    }
    if (href) {
      onClose();
      router.push(href);
    }
  };

  return (
    <div
      role="dialog"
      aria-label="Thông báo"
      className="w-[calc(100vw-24px)] sm:w-[420px] max-h-[min(640px,calc(100vh-84px))] flex flex-col rounded-2xl bg-paper-white border border-line-hi shadow-elevated animate-scale-in origin-top-right overflow-hidden"
    >
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-line shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <div
            className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0"
            style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
          >
            <Bell className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="text-sm font-semibold text-ink truncate">
                Thông báo
              </span>
              {bellUnreadCount > 0 && (
                <span
                  className="px-1.5 py-0.2 rounded-full text-[10px] font-semibold text-white tabular-nums"
                  style={{ background: "var(--accent-solid)" }}
                >
                  {bellUnreadCount}
                </span>
              )}
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-dim">
              <span
                className="w-1.5 h-1.5 rounded-full"
                style={{
                  background: streamConnected ? "var(--emerald)" : "var(--amber)",
                }}
              />
              <span>
                {streamConnected ? "Đồng bộ thời gian thực" : "Đồng bộ định kỳ"}
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={() => void fetchServerNotifications()}
            className="icon-btn p-1.5"
            title="Làm mới"
            aria-label="Làm mới thông báo"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoadingServer ? "animate-spin" : ""}`} />
          </button>
          {bellUnreadCount > 0 && (
            <button
              type="button"
              onClick={markAllBellAsRead}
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
      <div className="flex items-center gap-1 px-3 py-2 border-b border-line bg-paper-subtle/60 text-xs shrink-0">
        <button
          type="button"
          onClick={() => setTab("all")}
          className={`px-2.5 py-1 rounded-lg font-medium transition-colors cursor-pointer ${
            tab === "all"
              ? "bg-paper-white text-ink shadow-sm border border-line"
              : "text-muted hover:text-ink"
          }`}
        >
          Tất cả
        </button>
        <button
          type="button"
          onClick={() => setTab("chat")}
          className={`px-2.5 py-1 rounded-lg font-medium transition-colors inline-flex items-center gap-1.5 cursor-pointer ${
            tab === "chat"
              ? "bg-paper-white text-ink shadow-sm border border-line"
              : "text-muted hover:text-ink"
          }`}
        >
          <span>Mattermost</span>
          {chatUnreadCount > 0 && (
            <span
              className="px-1.5 py-0.2 rounded-full text-[10px] font-semibold text-white tabular-nums"
              style={{ background: "var(--accent-solid)" }}
            >
              {chatUnreadCount}
            </span>
          )}
        </button>
        <button
          type="button"
          onClick={() => setTab("sla")}
          className={`px-2.5 py-1 rounded-lg font-medium transition-colors cursor-pointer ${
            tab === "sla"
              ? "bg-paper-white text-ink shadow-sm border border-line"
              : "text-muted hover:text-ink"
          }`}
        >
          SLA
        </button>
      </div>

      {/* List */}
      <div className="flex-1 overflow-y-auto divide-y divide-line">
        {!hasAny ? (
          <div className="py-12 px-5 text-center text-dim">
            <Bell className="w-8 h-8 mx-auto mb-2.5 opacity-35" />
            <p className="text-sm font-medium text-muted">
              {tab === "chat"
                ? "Chưa có lượt nhắc nào từ Mattermost"
                : tab === "sla"
                ? "Chưa có cảnh báo SLA nào"
                : "Không có thông báo mới"}
            </p>
            <p className="text-xs text-dim mt-1">
              Lượt nhắc @tag từ Mattermost, cảnh báo SLA và thông báo hệ thống sẽ hiển thị tại đây.
            </p>
          </div>
        ) : (
          <>
            {filteredServer.map((n) => {
              const cat = getCategoryMeta(n.category);
              const payload = n.action_payload || {};
              const href = resolveItemHref(n);
              const channelName =
                typeof payload.channel_name === "string" && payload.channel_name.trim()
                  ? payload.channel_name.trim()
                  : null;

              return (
                <div
                  key={n.id}
                  onClick={() => {
                    if (!n.is_read) {
                      void markServerRead(n.id);
                    }
                    if (href) {
                      onClose();
                      router.push(href);
                    }
                  }}
                  className={`relative pl-4 pr-3.5 py-3 transition-colors hover:bg-paper-subtle/60 ${
                    href ? "cursor-pointer" : ""
                  }`}
                  style={{
                    background: n.is_read ? "transparent" : "rgba(37, 99, 235, 0.035)",
                  }}
                >
                  {/* Status rail */}
                  <span
                    aria-hidden="true"
                    className="absolute left-0 top-2.5 bottom-2.5 w-[3px] rounded-r-full"
                    style={{ background: getRailColor(n) }}
                  />

                  {/* Top metadata */}
                  <div className="flex items-center justify-between gap-2 mb-1.5 flex-wrap">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      {!n.is_read && (
                        <span
                          className="w-1.5 h-1.5 rounded-full shrink-0"
                          style={{ background: "var(--accent)" }}
                        />
                      )}
                      <span
                        className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold"
                        style={cat.badgeStyle}
                      >
                        {n.category === "CHAT_MENTION" ? (
                          <AtSign className="w-3 h-3" />
                        ) : n.category === "AI_RESULT" ? (
                          <Bot className="w-3 h-3" />
                        ) : n.category === "SLA_BREACH" ? (
                          <ShieldAlert className="w-3 h-3" />
                        ) : n.category === "SLA_WARNING" ? (
                          <AlertTriangle className="w-3 h-3" />
                        ) : null}
                        {cat.label}
                      </span>
                      {channelName && (
                        <span className="inline-flex items-center gap-0.5 text-[10.5px] font-medium text-dim truncate max-w-[140px]">
                          <Hash className="w-2.5 h-2.5 shrink-0" />
                          {channelName}
                        </span>
                      )}
                    </div>
                    <span className="text-[11px] text-dim tabular-nums">
                      {formatRelativeTimeVi(n.created_at)}
                    </span>
                  </div>

                  {/* Title & Message */}
                  <p className="text-[13px] font-semibold text-ink leading-snug">
                    {n.title}
                  </p>
                  <p className="text-[12.5px] text-muted leading-relaxed mt-0.5 line-clamp-3">
                    {n.message}
                  </p>

                  {href && (
                    <div className="mt-2">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleOpenLink(n);
                        }}
                        className="inline-flex items-center gap-1 text-[11.5px] font-medium text-accent hover:underline cursor-pointer"
                      >
                        {n.category === "CHAT_MENTION"
                          ? "Mở Mattermost"
                          : "Mở phân hệ xử lý"}
                        <ExternalLink className="w-3 h-3" />
                      </button>
                    </div>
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
                    background: n.isRead ? "transparent" : "rgba(37, 99, 235, 0.035)",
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
