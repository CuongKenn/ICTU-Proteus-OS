// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useSession } from "next-auth/react";
import {
  AlertTriangle,
  Bot,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  ExternalLink,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  UserCheck,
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
  isOwnPendingRequest,
} from "@/lib/notificationUtils";

type StatusFilter = "ALL" | "PENDING" | "MY_PENDING" | "APPROVED" | "REJECTED" | "SLA";

function StatusBadge({ n }: { n: ServerNotification }) {
  const expired = isNotificationExpired(n);
  if (expired && (n.action_status === "PENDING" || n.action_status === "EXPIRED" || n.action_status === "TIMEOUT")) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-paper-subtle text-dim border border-line">
        <Clock className="w-3 h-3" />
        Hết hạn
      </span>
    );
  }
  if (n.action_status === "PENDING") {
    return (
      <span
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold"
        style={{ background: "rgba(245, 158, 11, 0.14)", color: "var(--amber)" }}
      >
        <Clock className="w-3 h-3" />
        Chờ duyệt
      </span>
    );
  }
  if (n.action_status === "APPROVED") {
    return (
      <span
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold"
        style={{ background: "rgba(16, 185, 129, 0.12)", color: "var(--emerald)" }}
      >
        <CheckCircle2 className="w-3 h-3" />
        Đã duyệt
      </span>
    );
  }
  if (n.action_status === "REJECTED") {
    return (
      <span
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold"
        style={{ background: "rgba(239, 68, 68, 0.12)", color: "var(--rose)" }}
      >
        <XCircle className="w-3 h-3" />
        Đã từ chối
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-paper-subtle text-muted">
      {n.category}
    </span>
  );
}

export function ApprovalsCenterClient({
  onNavigateHref,
}: {
  onNavigateHref?: (href: string) => void;
} = {}) {
  const router = useRouter();
  const { data: session } = useSession();
  const currentUserEmail = session?.user?.email ?? null;
  const currentUserId =
    (session?.user as { id?: string } | undefined)?.id ?? null;

  const {
    serverNotifications,
    isLoadingServer,
    streamConnected,
    actingIds,
    unreadCount,
    fetchServerNotifications,
    markServerRead,
    markAllAsRead,
    actOnNotification,
    cancelAiCommand,
  } = useNotificationStore();

  const [filter, setFilter] = useState<StatusFilter>("PENDING");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [rejectOpenId, setRejectOpenId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  const stats = useMemo(() => {
    let actionablePending = 0;
    let myPending = 0;
    let approved = 0;
    let rejected = 0;
    let expired = 0;
    for (const item of serverNotifications) {
      if (isNotificationExpired(item)) {
        expired += 1;
      } else if (isActionableApproval(item, currentUserId, currentUserEmail)) {
        actionablePending += 1;
      } else if (isOwnPendingRequest(item, currentUserId, currentUserEmail)) {
        myPending += 1;
      } else if (item.action_status === "APPROVED") {
        approved += 1;
      } else if (item.action_status === "REJECTED") {
        rejected += 1;
      }
    }
    return { actionablePending, myPending, approved, rejected, expired };
  }, [serverNotifications, currentUserId, currentUserEmail]);

  const filteredItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    return serverNotifications.filter((n) => {
      if (n.category === "CHAT_MENTION") {
        return false;
      }
      if (filter === "PENDING" && !isActionableApproval(n, currentUserId, currentUserEmail)) {
        return false;
      }
      if (filter === "MY_PENDING" && !isOwnPendingRequest(n, currentUserId, currentUserEmail)) {
        return false;
      }
      if (filter === "APPROVED" && n.action_status !== "APPROVED") return false;
      if (filter === "REJECTED" && n.action_status !== "REJECTED") return false;
      if (
        filter === "SLA" &&
        n.category !== "SLA_WARNING" &&
        n.category !== "SLA_BREACH"
      ) {
        return false;
      }
      if (!q) return true;
      const hay = [
        n.title,
        n.message,
        n.category,
        String(n.action_payload?.issued_by_name || ""),
        String(n.action_payload?.action || ""),
        String(n.action_payload?.raw_input || ""),
      ]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [serverNotifications, filter, search, currentUserId, currentUserEmail]);

  const selectedItem = useMemo(() => {
    if (selectedId) {
      const exact = filteredItems.find((i) => i.id === selectedId);
      if (exact) return exact;
    }
    return filteredItems[0] ?? null;
  }, [filteredItems, selectedId]);

  const handleSelect = (item: ServerNotification) => {
    setSelectedId(item.id);
    setRejectOpenId(null);
    setRejectReason("");
    if (!item.is_read) {
      void markServerRead(item.id);
    }
  };

  const handleReject = async (id: string) => {
    const ok = await actOnNotification(id, "reject", rejectReason);
    if (ok) {
      setRejectOpenId(null);
      setRejectReason("");
    }
  };

  const selectedExpired = selectedItem ? isNotificationExpired(selectedItem) : false;
  const selectedPending =
    Boolean(selectedItem) &&
    selectedItem?.action_status === "PENDING" &&
    !selectedExpired;
  const selectedOwn = selectedItem
    ? isOwnApprovalRequest(selectedItem, currentUserId, currentUserEmail)
    : false;
  const selectedActing = selectedItem ? Boolean(actingIds[selectedItem.id]) : false;
  const selectedPayload = selectedItem?.action_payload || {};
  const selectedParams = extractPayloadEntries(selectedPayload);
  const selectedDeadline = selectedPending
    ? getDeadlineInfo(selectedPayload.approval_deadline)
    : null;
  const selectedActionStr =
    typeof selectedPayload.action === "string" ? selectedPayload.action : null;
  const selectedModule = humanizeActionName(selectedActionStr);
  const selectedHref =
    typeof selectedPayload.href === "string" &&
    selectedPayload.href.startsWith("/")
      ? selectedPayload.href
      : null;
  const round1Approved =
    selectedItem?.action_status === "PENDING" &&
    selectedPayload.approval_round === 1;
  const round1ApproverName =
    typeof selectedPayload.first_approver_name === "string"
      ? selectedPayload.first_approver_name
      : null;
  const alreadyApprovedRound1ByMe = Boolean(
    round1Approved &&
      currentUserId &&
      selectedItem?.acted_by &&
      String(selectedItem.acted_by) === String(currentUserId)
  );

  return (
    <div className="p-4 md:p-6 max-w-7xl mx-auto space-y-5">
      {/* Executive Approvals Header Card */}
      <div className="card relative overflow-hidden p-5 md:p-6">
        <div
          className="absolute inset-x-0 top-0 h-1"
          style={{
            background:
              "linear-gradient(90deg, #f59e0b 0%, #2563eb 55%, #10b981 100%)",
          }}
        />
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div
              className="w-12 h-12 rounded-2xl flex items-center justify-center text-white shrink-0 shadow-md"
              style={{
                background: "linear-gradient(135deg, #f59e0b 0%, #d97706 100%)",
              }}
            >
              <ClipboardCheck className="w-6 h-6" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-heading text-xl md:text-2xl font-bold text-ink tracking-tight">
                  Trung tâm Phê duyệt &amp; Thông báo
                </h1>
                <span
                  className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border border-line bg-paper-subtle text-ink-soft"
                  title="Trạng thái kết nối SSE"
                >
                  <span
                    className="w-1.5 h-1.5 rounded-full"
                    style={{
                      background: streamConnected
                        ? "var(--emerald)"
                        : "var(--amber)",
                    }}
                  />
                  {streamConnected ? "SSE Realtime" : "Đồng bộ định kỳ"}
                </span>
                <span className="hidden sm:inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-accent-soft text-accent border border-accent/20">
                  <ShieldCheck className="w-3 h-3" />
                  HITL 2-Round Gate
                </span>
              </div>
              <p className="text-sm text-muted mt-1">
                Kiểm soát đề xuất ghi dữ liệu từ Proteus AI (Z3 SAT), quy trình phê duyệt 2 cấp và cảnh báo SLA thời gian thực.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => router.push("/ai")}
              className="btn-ghost btn-sm"
            >
              <Bot className="w-3.5 h-3.5 text-accent" />
              Mở Proteus AI
            </button>
            {unreadCount > 0 && (
              <button
                type="button"
                onClick={markAllAsRead}
                className="btn-ghost btn-sm"
              >
                <Check className="w-3.5 h-3.5" />
                Đánh dấu đã đọc ({unreadCount})
              </button>
            )}
            <button
              type="button"
              onClick={() => void fetchServerNotifications()}
              className="btn-ghost btn-sm"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${isLoadingServer ? "animate-spin" : ""}`}
              />
              Làm mới
            </button>
          </div>
        </div>
      </div>

      {/* Interactive Semantic KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <button
          type="button"
          onClick={() => setFilter("PENDING")}
          className="card-interactive p-4 flex-row items-center justify-between text-left cursor-pointer border-amber-500/25"
        >
          <div>
            <div className="text-xs font-medium text-muted">Cần tôi duyệt</div>
            <div
              className="text-2xl font-heading font-bold tabular-nums mt-1"
              style={{
                color: stats.actionablePending > 0 ? "var(--amber)" : "var(--ink)",
              }}
            >
              {stats.actionablePending}
            </div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-amber-500/15 flex items-center justify-center shrink-0">
            <Clock className="w-5 h-5" style={{ color: "var(--amber)" }} />
          </div>
        </button>

        <button
          type="button"
          onClick={() => setFilter("MY_PENDING")}
          className="card-interactive p-4 flex-row items-center justify-between text-left cursor-pointer"
        >
          <div>
            <div className="text-xs font-medium text-muted">Đề xuất của tôi</div>
            <div
              className="text-2xl font-heading font-bold tabular-nums mt-1"
              style={{
                color: stats.myPending > 0 ? "var(--accent)" : "var(--dim)",
              }}
            >
              {stats.myPending}
            </div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-accent-soft flex items-center justify-center shrink-0">
            <UserCheck className="w-5 h-5 text-accent" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => setFilter("APPROVED")}
          className="card-interactive p-4 flex-row items-center justify-between text-left cursor-pointer border-emerald-500/20"
        >
          <div>
            <div className="text-xs font-medium text-muted">Đã phê duyệt</div>
            <div
              className="text-2xl font-heading font-bold tabular-nums mt-1"
              style={{ color: "var(--emerald)" }}
            >
              {stats.approved}
            </div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-emerald-500/15 flex items-center justify-center shrink-0">
            <CheckCircle2
              className="w-5 h-5"
              style={{ color: "var(--emerald)" }}
            />
          </div>
        </button>

        <button
          type="button"
          onClick={() => setFilter("REJECTED")}
          className="card-interactive p-4 flex-row items-center justify-between text-left cursor-pointer border-rose-500/20"
        >
          <div>
            <div className="text-xs font-medium text-muted">
              Từ chối / Quá hạn
            </div>
            <div
              className="text-2xl font-heading font-bold tabular-nums mt-1"
              style={{
                color:
                  stats.rejected + stats.expired > 0
                    ? "var(--rose)"
                    : "var(--dim)",
              }}
            >
              {stats.rejected + stats.expired}
            </div>
          </div>
          <div className="w-10 h-10 rounded-xl bg-rose-500/15 flex items-center justify-center shrink-0">
            <XCircle className="w-5 h-5" style={{ color: "var(--rose)" }} />
          </div>
        </button>
      </div>

      {/* Filter & Search Toolbar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="flex items-center gap-1.5 flex-wrap">
          {(
            [
              { key: "PENDING", label: `Cần tôi duyệt (${stats.actionablePending})` },
              { key: "MY_PENDING", label: `Đề xuất của tôi (${stats.myPending})` },
              { key: "ALL", label: `Tất cả (${serverNotifications.length})` },
              { key: "APPROVED", label: `Đã duyệt (${stats.approved})` },
              { key: "REJECTED", label: `Từ chối (${stats.rejected})` },
              { key: "SLA", label: "Cảnh báo SLA" },
            ] as { key: StatusFilter; label: string }[]
          ).map((chip) => (
            <button
              key={chip.key}
              type="button"
              onClick={() => setFilter(chip.key)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
                filter === chip.key
                  ? "bg-accent text-white border-accent shadow-sm"
                  : "bg-paper-white text-ink-soft border-line hover:text-ink hover:border-line-hi"
              }`}
            >
              {chip.label}
            </button>
          ))}
        </div>

        <div className="relative w-full md:w-72">
          <Search className="w-4 h-4 text-dim absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Tìm theo người gửi, lệnh AI, nội dung..."
            className="w-full pl-9 pr-3 py-1.5 text-sm rounded-xl border border-line bg-paper-white text-ink focus:outline-none focus:border-accent"
          />
        </div>
      </div>

      {/* Master-Detail Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left Queue */}
        <div className="lg:col-span-5 rounded-2xl border border-line bg-paper-white overflow-hidden">
          {filteredItems.length === 0 ? (
            <div className="py-14 px-5 text-center text-dim space-y-2">
              <ClipboardCheck className="w-9 h-9 mx-auto mb-2 opacity-35" />
              <p className="text-sm font-medium text-muted">
                {filter === "PENDING"
                  ? "Không có yêu cầu nào cần bạn phê duyệt"
                  : "Không có mục nào khớp bộ lọc hiện tại"}
              </p>
              <p className="text-xs text-dim">
                {filter === "PENDING"
                  ? "Các đề xuất quá hạn hoặc do chính bạn gửi (nguyên tắc 4-mắt) không tính vào hàng chờ duyệt."
                  : "Thử chuyển sang tab “Tất cả” hoặc làm mới danh sách."}
              </p>
              {filter === "PENDING" && stats.myPending > 0 && (
                <button
                  type="button"
                  onClick={() => setFilter("MY_PENDING")}
                  className="btn-ghost btn-sm mt-2"
                >
                  Xem {stats.myPending} đề xuất của tôi đang chờ duyệt
                </button>
              )}
            </div>
          ) : (
            <div className="divide-y divide-line max-h-[620px] overflow-y-auto">
              {filteredItems.map((item) => {
                const isSelected = selectedItem?.id === item.id;
                const payload = item.action_payload || {};
                const issuer =
                  typeof payload.issued_by_name === "string"
                    ? payload.issued_by_name
                    : null;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleSelect(item)}
                    className={`w-full text-left px-4 py-3.5 transition-colors cursor-pointer ${
                      isSelected
                        ? "bg-accent-soft/60"
                        : "hover:bg-paper-subtle/70"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <StatusBadge n={item} />
                      <span className="text-[11px] text-dim tabular-nums">
                        {formatRelativeTimeVi(item.created_at)}
                      </span>
                    </div>
                    <p className="text-[13.5px] font-semibold text-ink line-clamp-1">
                      {!item.is_read && (
                        <span
                          className="inline-block w-1.5 h-1.5 rounded-full mr-1.5 align-middle"
                          style={{ background: "var(--accent)" }}
                        />
                      )}
                      {item.title}
                    </p>
                    <p className="text-xs text-muted line-clamp-2 mt-0.5">
                      {item.message}
                    </p>
                    {issuer && (
                      <div className="text-[11px] text-dim mt-1.5 flex items-center gap-1">
                        <UserCheck className="w-3 h-3" />
                        <span>{issuer}</span>
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Right Detail Dossier */}
        <div className="lg:col-span-7 rounded-2xl border border-line bg-paper-white p-5">
          {!selectedItem ? (
            <div className="py-16 text-center text-dim">
              <Bot className="w-10 h-10 mx-auto mb-3 opacity-35" />
              <p className="text-sm font-medium text-muted">
                Chọn một yêu cầu ở cột bên trái để xem hồ sơ chi tiết
              </p>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex items-start justify-between gap-3 flex-wrap border-b border-line pb-4">
                <div className="space-y-1.5 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <StatusBadge n={selectedItem} />
                    {selectedPayload.effect === "critical" && (
                      <span
                        className="px-2 py-0.5 rounded-full text-[11px] font-semibold"
                        style={{
                          background: "rgba(239, 68, 68, 0.12)",
                          color: "var(--rose)",
                        }}
                      >
                        Mức Critical · Cần 2 người duyệt
                      </span>
                    )}
                    {round1Approved && (
                      <span
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold"
                        style={{
                          background: "rgba(245, 158, 11, 0.14)",
                          color: "var(--amber)",
                        }}
                      >
                        <UserCheck className="w-3.5 h-3.5" />
                        {round1ApproverName
                          ? `Đã duyệt lượt 1 (${round1ApproverName}) · Chờ lượt 2`
                          : "Đã duyệt lượt 1 · Chờ lượt 2"}
                      </span>
                    )}
                    {selectedPayload.z3_status === "SAT" && (
                      <span
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium"
                        style={{
                          background: "rgba(16, 185, 129, 0.1)",
                          color: "var(--emerald)",
                        }}
                      >
                        <ShieldCheck className="w-3.5 h-3.5" />
                        Z3 Formal Verified
                      </span>
                    )}
                  </div>
                  <h2 className="text-lg font-bold text-ink leading-snug">
                    {selectedItem.title}
                  </h2>
                  <p className="text-xs text-dim tabular-nums">
                    Tạo lúc:{" "}
                    {selectedItem.created_at
                      ? new Date(selectedItem.created_at).toLocaleString("vi-VN")
                      : "Không rõ"}
                    {selectedDeadline ? ` · ${selectedDeadline.label}` : ""}
                  </p>
                </div>

                {selectedHref && (
                  <button
                    type="button"
                    onClick={() => {
                      if (onNavigateHref) {
                        onNavigateHref(selectedHref);
                      } else {
                        router.push(selectedHref);
                      }
                    }}
                    className="btn-ghost btn-sm shrink-0"
                  >
                    Mở phân hệ
                    <ExternalLink className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>

              {/* Metadata Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="rounded-xl border border-line bg-paper-subtle/50 p-3">
                  <div className="text-[11px] text-dim">Người đề xuất</div>
                  <div className="text-sm font-semibold text-ink mt-0.5">
                    {String(selectedPayload.issued_by_name || "Hệ thống / Thành viên")}
                  </div>
                  {typeof selectedPayload.issued_by_email === "string" &&
                    selectedPayload.issued_by_email && (
                      <div className="text-xs text-muted truncate">
                        {selectedPayload.issued_by_email}
                      </div>
                    )}
                </div>
                <div className="rounded-xl border border-line bg-paper-subtle/50 p-3">
                  <div className="text-[11px] text-dim">Phân hệ &amp; Hành động</div>
                  <div className="text-sm font-semibold text-ink mt-0.5">
                    {selectedModule.moduleLabel}
                  </div>
                  {selectedActionStr && (
                    <div className="text-xs font-mono text-muted flex items-center gap-1 mt-0.5 truncate">
                      <Terminal className="w-3 h-3 shrink-0" />
                      {selectedActionStr}
                    </div>
                  )}
                </div>
              </div>

              {/* Summary / Prompt */}
              <div className="rounded-xl border border-line p-3.5 space-y-1.5">
                <div className="text-xs font-semibold text-muted">
                  Nội dung yêu cầu
                </div>
                <p className="text-sm text-ink leading-relaxed">
                  {selectedItem.message}
                </p>
                {typeof selectedPayload.raw_input === "string" &&
                  selectedPayload.raw_input &&
                  selectedPayload.raw_input !== selectedItem.message && (
                    <p className="text-xs text-dim pt-1 border-t border-line">
                      Lệnh gốc: &ldquo;{selectedPayload.raw_input}&rdquo;
                    </p>
                  )}
              </div>

              {/* Structured Parameters */}
              {selectedParams.length > 0 && (
                <div className="rounded-xl border border-line overflow-hidden">
                  <div className="px-3.5 py-2 bg-paper-subtle/70 border-b border-line text-xs font-semibold text-muted">
                    Tham số thực thi
                  </div>
                  <div className="divide-y divide-line">
                    {selectedParams.map((entry) => (
                      <div
                        key={entry.key}
                        className="px-3.5 py-2 flex items-center justify-between gap-4 text-xs"
                      >
                        <span className="text-dim capitalize">{entry.key}</span>
                        <span className="text-ink font-medium text-right break-all">
                          {entry.value}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Outcome or Approval Actions */}
              {selectedPending && selectedOwn ? (
                <div className="rounded-xl border border-line bg-paper-subtle/60 p-4 flex items-center justify-between gap-3 flex-wrap">
                  <div className="flex items-center gap-2 text-xs text-muted">
                    <AlertTriangle className="w-4 h-4 text-amber shrink-0" />
                    <span>
                      Theo nguyên tắc bảo mật 4-mắt, bạn không thể tự duyệt yêu cầu do mình gửi.
                    </span>
                  </div>
                  {typeof selectedPayload.command_id === "string" &&
                    selectedPayload.command_id && (
                      <button
                        type="button"
                        disabled={selectedActing}
                        onClick={() =>
                          void cancelAiCommand(
                            selectedItem.id,
                            String(selectedPayload.command_id)
                          )
                        }
                        className="btn-ghost btn-sm hover:!text-error"
                      >
                        {selectedActing ? "Đang huỷ..." : "Huỷ yêu cầu này"}
                      </button>
                    )}
                </div>
              ) : selectedPending ? (
                <div className="pt-2 border-t border-line space-y-3">
                  {rejectOpenId === selectedItem.id ? (
                    <div className="rounded-xl border border-line bg-paper-subtle/60 p-3.5 space-y-2.5">
                      <div className="text-xs font-semibold text-ink">
                        Chọn hoặc nhập lý do từ chối
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {QUICK_REJECT_REASONS.map((preset) => (
                          <button
                            key={preset}
                            type="button"
                            onClick={() => setRejectReason(preset)}
                            className={`px-2.5 py-1 rounded-lg text-xs border transition-colors cursor-pointer ${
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
                        placeholder="Nhập lý do từ chối để phản hồi cho người đề xuất..."
                        className="w-full px-3 py-2 text-sm rounded-xl border border-line bg-paper-white text-ink focus:outline-none focus:border-accent"
                      />
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={selectedActing}
                          onClick={() => void handleReject(selectedItem.id)}
                          className="px-4 py-2 rounded-xl text-xs font-semibold text-white cursor-pointer disabled:opacity-50"
                          style={{ background: "var(--rose)" }}
                        >
                          {selectedActing ? "Đang xử lý..." : "Xác nhận từ chối"}
                        </button>
                        <button
                          type="button"
                          disabled={selectedActing}
                          onClick={() => {
                            setRejectOpenId(null);
                            setRejectReason("");
                          }}
                          className="btn-ghost btn-sm"
                        >
                          Quay lại
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center gap-2.5 flex-wrap">
                      <button
                        type="button"
                        disabled={selectedActing || alreadyApprovedRound1ByMe}
                        onClick={() =>
                          void actOnNotification(selectedItem.id, "approve")
                        }
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-semibold text-white cursor-pointer disabled:opacity-50 transition-opacity hover:opacity-90"
                        style={{ background: "var(--emerald)" }}
                      >
                        <CheckCircle2 className="w-4 h-4" />
                        {alreadyApprovedRound1ByMe
                          ? "Bạn đã duyệt lượt 1 — chờ người khác duyệt lượt 2"
                          : selectedActing
                          ? "Đang phê duyệt..."
                          : round1Approved
                          ? "Phê duyệt lượt 2 & Thực thi"
                          : "Phê duyệt & Thực thi"}
                      </button>
                      <button
                        type="button"
                        disabled={selectedActing}
                        onClick={() => setRejectOpenId(selectedItem.id)}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-semibold border cursor-pointer disabled:opacity-50 hover:bg-paper-subtle"
                        style={{
                          borderColor: "var(--rose)",
                          color: "var(--rose)",
                        }}
                      >
                        <XCircle className="w-4 h-4" />
                        Từ chối
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <div className="rounded-xl border border-line bg-paper-subtle/50 p-3.5 text-xs space-y-1">
                  <div className="font-semibold text-ink flex items-center gap-1.5">
                    {selectedItem.action_status === "APPROVED" ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald" />
                    ) : selectedItem.action_status === "REJECTED" ? (
                      <XCircle className="w-4 h-4 text-rose" />
                    ) : (
                      <ShieldAlert className="w-4 h-4 text-dim" />
                    )}
                    <span>
                      Trạng thái:{" "}
                      {selectedItem.action_status === "APPROVED"
                        ? "Đã phê duyệt"
                        : selectedItem.action_status === "REJECTED"
                        ? "Đã từ chối / huỷ"
                        : selectedExpired
                        ? "Đã hết hạn"
                        : "Thông báo hệ thống"}
                    </span>
                  </div>
                  {typeof selectedPayload.acted_by_name === "string" &&
                    selectedPayload.acted_by_name && (
                      <p className="text-muted">
                        Người xử lý: {selectedPayload.acted_by_name}
                      </p>
                    )}
                  {typeof selectedPayload.reject_reason === "string" &&
                    selectedPayload.reject_reason && (
                      <p className="text-muted">
                        Lý do: {selectedPayload.reject_reason}
                      </p>
                    )}
                  {typeof selectedPayload.result_message === "string" &&
                    selectedPayload.result_message && (
                      <p className="text-muted">
                        Kết quả: {selectedPayload.result_message}
                      </p>
                    )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
