// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowUpRight,
  Bell,
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  X,
  XCircle,
} from "lucide-react";
import {
  useNotificationStore,
  type ServerNotification,
} from "@/store/notificationStore";
import {
  QUICK_REJECT_REASONS,
  extractPayloadEntries,
  formatRelativeTimeVi,
  getDeadlineInfo,
  humanizeActionName,
  isActionableApproval,
  isNotificationExpired,
  isOwnApprovalRequest,
} from "@/lib/notificationUtils";

interface NotificationPanelProps {
  onClose: () => void;
  currentUserId?: string | null;
  currentUserEmail?: string | null;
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
    case "AI_RESULT":
      return {
        label: "Kết quả AI",
        badgeStyle: {
          background: "rgba(16, 185, 129, 0.12)",
          color: "var(--emerald)",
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

function getRailColor(n: ServerNotification, expired: boolean): string {
  if (expired) return "var(--dim)";
  if (n.action_status === "PENDING") return "var(--amber)";
  if (n.action_status === "APPROVED") return "var(--emerald)";
  if (n.action_status === "REJECTED" || n.category === "SLA_BREACH") {
    return "var(--rose)";
  }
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
    actingIds,
    unreadCount,
    markAllAsRead,
    markServerRead,
    fetchServerNotifications,
    actOnNotification,
    cancelAiCommand,
  } = useNotificationStore();

  const [tab, setTab] = useState<FilterTab>("all");
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const pendingCount = useMemo(
    () =>
      serverNotifications.filter((n) =>
        isActionableApproval(n, currentUserId, currentUserEmail)
      ).length,
    [serverNotifications, currentUserId, currentUserEmail]
  );

  const filteredServer = useMemo(() => {
    if (tab === "pending") {
      return serverNotifications.filter((n) =>
        isActionableApproval(n, currentUserId, currentUserEmail)
      );
    }
    if (tab === "sla") {
      return serverNotifications.filter(
        (n) => n.category === "SLA_WARNING" || n.category === "SLA_BREACH"
      );
    }
    return serverNotifications;
  }, [serverNotifications, tab, currentUserId, currentUserEmail]);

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

  const handleOpenCenter = () => {
    onClose();
    router.push("/approvals");
  };

  const handleRejectSubmit = async (id: string) => {
    const ok = await actOnNotification(id, "reject", rejectReason);
    if (ok) {
      setRejectingId(null);
      setRejectReason("");
    }
  };

  return (
    <div
      role="dialog"
      aria-label="Thông báo và phê duyệt"
      className="w-[calc(100vw-24px)] sm:w-[440px] max-h-[min(680px,calc(100vh-84px))] flex flex-col rounded-2xl bg-paper-white border border-line-hi shadow-elevated animate-scale-in origin-top-right overflow-hidden"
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
                Thông báo &amp; Phê duyệt
              </span>
              {unreadCount > 0 && (
                <span
                  className="px-1.5 py-0.2 rounded-full text-[10px] font-semibold text-white tabular-nums"
                  style={{ background: "var(--accent-solid)" }}
                >
                  {unreadCount}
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
            onClick={handleOpenCenter}
            className="icon-btn p-1.5"
            title="Mở không gian xử lý tập trung"
            aria-label="Mở không gian xử lý tập trung"
          >
            <ArrowUpRight className="w-4 h-4" />
          </button>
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
          onClick={() => setTab("pending")}
          className={`px-2.5 py-1 rounded-lg font-medium transition-colors inline-flex items-center gap-1.5 cursor-pointer ${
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
              {tab === "pending"
                ? "Không có yêu cầu nào đang chờ duyệt"
                : tab === "sla"
                ? "Chưa có cảnh báo SLA nào"
                : "Không có thông báo mới"}
            </p>
            <p className="text-xs text-dim mt-1">
              Mọi đề xuất AI, phê duyệt HITL và cảnh báo hệ thống sẽ cập nhật tức thì tại đây.
            </p>
          </div>
        ) : (
          <>
            {filteredServer.map((n) => {
              const cat = getCategoryMeta(n.category);
              const expired = isNotificationExpired(n);
              const isPendingAction = n.action_status === "PENDING" && !expired;
              const isActing = Boolean(actingIds[n.id]);
              const isOwn = isOwnApprovalRequest(n, currentUserId, currentUserEmail);
              const payload = n.action_payload || {};
              const href = typeof payload.href === "string" && payload.href.startsWith("/") ? payload.href : null;
              const issuerName =
                typeof payload.issued_by_name === "string" && payload.issued_by_name
                  ? payload.issued_by_name
                  : null;
              const actedByName =
                typeof payload.acted_by_name === "string" && payload.acted_by_name
                  ? payload.acted_by_name
                  : null;
              const rejectNote =
                typeof payload.reject_reason === "string" && payload.reject_reason
                  ? payload.reject_reason
                  : null;
              const actionName =
                typeof payload.action === "string" ? payload.action : null;
              const effect =
                typeof payload.effect === "string" ? payload.effect : null;
              const z3Status =
                typeof payload.z3_status === "string" ? payload.z3_status : null;
              const deadline = isPendingAction
                ? getDeadlineInfo(payload.approval_deadline)
                : null;
              const paramEntries = extractPayloadEntries(payload);
              const isExpanded = Boolean(expandedIds[n.id]);
              const { moduleLabel } = humanizeActionName(actionName);
              const cmdId =
                typeof payload.command_id === "string" ? payload.command_id : "";

              return (
                <div
                  key={n.id}
                  onClick={() => {
                    if (!n.is_read && !isPendingAction) {
                      void markServerRead(n.id);
                    }
                  }}
                  className="relative pl-4 pr-3.5 py-3 transition-colors hover:bg-paper-subtle/60"
                  style={{
                    background: n.is_read ? "transparent" : "rgba(37, 99, 235, 0.035)",
                  }}
                >
                  {/* Status rail */}
                  <span
                    aria-hidden="true"
                    className="absolute left-0 top-2.5 bottom-2.5 w-[3px] rounded-r-full"
                    style={{ background: getRailColor(n, expired) }}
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
                        {n.category === "AI_APPROVAL" || n.category === "AI_RESULT" ? (
                          <Bot className="w-3 h-3" />
                        ) : n.category === "SLA_BREACH" ? (
                          <ShieldAlert className="w-3 h-3" />
                        ) : n.category === "SLA_WARNING" ? (
                          <AlertTriangle className="w-3 h-3" />
                        ) : null}
                        {cat.label}
                      </span>
                      {effect === "critical" && (
                        <span
                          className="px-1.5 py-0.5 rounded text-[10px] font-semibold"
                          style={{
                            background: "rgba(239, 68, 68, 0.12)",
                            color: "var(--rose)",
                          }}
                        >
                          Critical · 2 cấp
                        </span>
                      )}
                      {actionName && (
                        <span className="text-[10.5px] font-medium text-dim truncate max-w-[140px]">
                          {moduleLabel}
                        </span>
                      )}
                    </div>
                    <span className="text-[11px] text-dim tabular-nums">
                      {formatRelativeTimeVi(n.created_at)}
                    </span>
                  </div>

                  {/* Title & context chips */}
                  <p className="text-[13px] font-semibold text-ink leading-snug">
                    {n.title}
                  </p>
                  <p className="text-[12.5px] text-muted leading-relaxed mt-0.5">
                    {n.message}
                  </p>

                  {(issuerName || z3Status || deadline) && (
                    <div className="flex items-center gap-2 flex-wrap mt-2 text-[11px] text-dim">
                      {issuerName && (
                        <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-paper-subtle text-ink-soft">
                          <UserCheck className="w-3 h-3 text-dim" />
                          {issuerName}
                        </span>
                      )}
                      {z3Status === "SAT" && (
                        <span
                          className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded font-medium"
                          style={{
                            background: "rgba(16, 185, 129, 0.1)",
                            color: "var(--emerald)",
                          }}
                        >
                          <ShieldCheck className="w-3 h-3" />
                          Z3 SAT
                        </span>
                      )}
                      {deadline && (
                        <span
                          className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded tabular-nums font-medium"
                          style={{
                            background: deadline.urgent
                              ? "rgba(245, 158, 11, 0.14)"
                              : "var(--paper-subtle)",
                            color: deadline.urgent ? "var(--amber)" : "var(--muted)",
                          }}
                        >
                          <Clock className="w-3 h-3" />
                          {deadline.label}
                        </span>
                      )}
                    </div>
                  )}

                  {/* Expandable parameter summary */}
                  {paramEntries.length > 0 && (
                    <div className="mt-2">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setExpandedIds((prev) => ({ ...prev, [n.id]: !prev[n.id] }));
                        }}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-accent hover:underline cursor-pointer"
                      >
                        {isExpanded ? (
                          <>
                            <ChevronUp className="w-3 h-3" />
                            Ẩn tham số
                          </>
                        ) : (
                          <>
                            <ChevronDown className="w-3 h-3" />
                            Chi tiết tham số ({paramEntries.length})
                          </>
                        )}
                      </button>
                      {isExpanded && (
                        <div className="mt-1.5 rounded-lg border border-line bg-paper-subtle/70 p-2 space-y-1">
                          {paramEntries.map((entry) => (
                            <div
                              key={entry.key}
                              className="flex items-start justify-between gap-2 text-[11px]"
                            >
                              <span className="text-dim capitalize shrink-0">
                                {entry.key}:
                              </span>
                              <span className="text-ink font-medium text-right break-all">
                                {entry.value}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Action Area */}
                  {expired && n.action_status === "PENDING" ? (
                    <div className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-dim">
                      <Clock className="w-3 h-3" />
                      Đã hết hạn phê duyệt
                    </div>
                  ) : isPendingAction && isOwn ? (
                    <div className="mt-2.5 flex items-center justify-between gap-2 rounded-lg border border-line bg-paper-subtle/60 px-2.5 py-1.5">
                      <span className="text-[11px] font-medium text-muted">
                        Yêu cầu của bạn — đang chờ duyệt
                      </span>
                      {cmdId && (
                        <button
                          type="button"
                          disabled={isActing}
                          onClick={(e) => {
                            e.stopPropagation();
                            void cancelAiCommand(n.id, cmdId);
                          }}
                          className="text-[11px] font-semibold px-2 py-0.5 rounded border border-line-hi text-muted hover:text-error hover:border-error/40 cursor-pointer disabled:opacity-50"
                        >
                          {isActing ? "Đang huỷ..." : "Huỷ yêu cầu"}
                        </button>
                      )}
                    </div>
                  ) : isPendingAction ? (
                    <div className="mt-2.5 space-y-2">
                      {rejectingId === n.id ? (
                        <div
                          className="space-y-2 rounded-lg border border-line bg-paper-subtle/60 p-2.5"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <div className="flex flex-wrap gap-1">
                            {QUICK_REJECT_REASONS.map((preset) => (
                              <button
                                key={preset}
                                type="button"
                                onClick={() => setRejectReason(preset)}
                                className={`px-2 py-0.5 rounded text-[10.5px] border transition-colors cursor-pointer ${
                                  rejectReason === preset
                                    ? "border-accent bg-accent-soft text-accent font-medium"
                                    : "border-line bg-paper-white text-muted hover:text-ink"
                                }`}
                              >
                                {preset}
                              </button>
                            ))}
                          </div>
                          <input
                            type="text"
                            value={rejectReason}
                            onChange={(e) => setRejectReason(e.target.value)}
                            placeholder="Nhập lý do từ chối (tùy chọn)..."
                            className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-line bg-paper-white text-ink focus:outline-none focus:border-accent"
                          />
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              disabled={isActing}
                              onClick={() => void handleRejectSubmit(n.id)}
                              className="px-2.5 py-1 rounded-md text-xs font-semibold text-white cursor-pointer disabled:opacity-50"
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
                              Quay lại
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
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold text-white cursor-pointer disabled:opacity-50 transition-opacity hover:opacity-90"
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
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold border cursor-pointer disabled:opacity-50 hover:bg-paper-subtle"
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
                  ) : null}

                  {/* Completed status stamp */}
                  {n.action_status === "APPROVED" && (
                    <div
                      className="mt-2 inline-flex items-center gap-1.5 text-[11px] font-semibold flex-wrap"
                      style={{ color: "var(--emerald)" }}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Đã phê duyệt</span>
                      {actedByName && (
                        <span className="font-normal text-dim">bởi {actedByName}</span>
                      )}
                    </div>
                  )}
                  {n.action_status === "REJECTED" && (
                    <div className="mt-2 space-y-1">
                      <div
                        className="inline-flex items-center gap-1.5 text-[11px] font-semibold flex-wrap"
                        style={{ color: "var(--rose)" }}
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        <span>Đã từ chối</span>
                        {actedByName && (
                          <span className="font-normal text-dim">bởi {actedByName}</span>
                        )}
                      </div>
                      {rejectNote && (
                        <p className="text-[11px] text-muted bg-paper-subtle/70 border border-line rounded-md px-2 py-1">
                          Lý do: {rejectNote}
                        </p>
                      )}
                    </div>
                  )}
                  {(n.action_status === "EXPIRED" || n.action_status === "TIMEOUT") && (
                    <div className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-dim">
                      <Clock className="w-3 h-3" />
                      Đã hết hạn
                    </div>
                  )}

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
                        Mở phân hệ xử lý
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

      {/* Footer link to dedicated Approvals workspace */}
      <div className="px-3.5 py-2.5 border-t border-line bg-paper-subtle/70 flex items-center justify-between shrink-0">
        <span className="text-[11px] text-dim tabular-nums">
          {pendingCount > 0 ? `${pendingCount} yêu cầu chờ duyệt` : "Đã xử lý gọn"}
        </span>
        <button
          type="button"
          onClick={handleOpenCenter}
          className="inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline cursor-pointer"
        >
          Xem không gian xử lý
          <ArrowUpRight className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
}
