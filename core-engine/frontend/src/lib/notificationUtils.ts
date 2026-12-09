// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import type { ServerNotification } from "@/store/notificationStore";

export const QUICK_REJECT_REASONS: string[] = [
  "Thiếu thông tin chi tiết",
  "Số liệu chưa chính xác",
  "Chưa đúng quy trình duyệt",
];

const MODULE_LABELS: Record<string, string> = {
  hr: "Nhân sự (HR Core)",
  finance: "Tài chính & Kế toán",
  crm: "Khách hàng (CRM)",
  asset: "Tài sản & Thiết bị",
  procurement: "Mua sắm & Đấu thầu",
  document: "Văn bản & Lưu trữ",
  it: "IT Helpdesk",
  meeting: "Phòng họp",
  project: "Dự án",
  core: "Hệ thống Proteus",
};

export function formatRelativeTimeVi(iso?: string | null): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "";
  const diffSec = Math.floor((Date.now() - dt.getTime()) / 1000);
  if (diffSec < 45) return "Vừa xong";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin} phút trước`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours} giờ trước`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays === 1) return "Hôm qua";
  return dt.toLocaleString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    day: "2-digit",
    month: "2-digit",
  });
}

export function getDeadlineInfo(
  deadlineIso?: unknown
): { isExpired: boolean; label: string; urgent: boolean } | null {
  if (typeof deadlineIso !== "string" || !deadlineIso.trim()) return null;
  const dt = new Date(deadlineIso);
  if (Number.isNaN(dt.getTime())) return null;
  const diffMs = dt.getTime() - Date.now();
  if (diffMs <= 0) {
    return { isExpired: true, label: "Đã quá hạn duyệt", urgent: true };
  }
  const diffMin = Math.ceil(diffMs / 60_000);
  if (diffMin < 60) {
    return {
      isExpired: false,
      label: `Còn ${diffMin} phút`,
      urgent: diffMin <= 10,
    };
  }
  const diffHours = Math.floor(diffMin / 60);
  const remMin = diffMin % 60;
  return {
    isExpired: false,
    label: remMin > 0 ? `Còn ${diffHours}g ${remMin}p` : `Còn ${diffHours} giờ`,
    urgent: false,
  };
}

export function humanizeActionName(action?: string | null): {
  moduleLabel: string;
  actionLabel: string;
} {
  const raw = String(action || "").trim();
  if (!raw) return { moduleLabel: "Hệ thống", actionLabel: "Yêu cầu" };
  const parts = raw.split(".");
  const prefix = parts[0] || "core";
  const moduleLabel =
    MODULE_LABELS[prefix] ||
    prefix
      .replace(/[-_]+/g, " ")
      .replace(/\b\w/g, (c) => c.toUpperCase());
  const tail = parts.slice(1).join(" · ").replace(/[_-]+/g, " ");
  return {
    moduleLabel,
    actionLabel: tail || raw,
  };
}

export function isNotificationExpired(n: ServerNotification): boolean {
  if (n.action_status === "EXPIRED" || n.action_status === "TIMEOUT") return true;
  if (n.action_status !== "PENDING") return false;
  const dl = n.action_payload?.approval_deadline;
  const info = getDeadlineInfo(dl);
  return Boolean(info?.isExpired);
}

export function isOwnApprovalRequest(
  n: ServerNotification,
  userId?: string | null,
  userEmail?: string | null
): boolean {
  if (n.category !== "AI_APPROVAL" && n.action_type !== "ai_command_approval") {
    return false;
  }
  const payload = n.action_payload || {};
  const issuerId =
    typeof payload.issued_by_user_id === "string" ? payload.issued_by_user_id : "";
  const issuerEmail =
    typeof payload.issued_by_email === "string" ? payload.issued_by_email : "";
  if (userId && issuerId && issuerId.toLowerCase() === userId.toLowerCase()) {
    return true;
  }
  if (userEmail && issuerEmail && issuerEmail.toLowerCase() === userEmail.toLowerCase()) {
    return true;
  }
  return false;
}

export function isActionableApproval(
  n: ServerNotification,
  userId?: string | null,
  userEmail?: string | null
): boolean {
  return (
    n.action_status === "PENDING" &&
    !isNotificationExpired(n) &&
    !isOwnApprovalRequest(n, userId, userEmail)
  );
}

export function isOwnPendingRequest(
  n: ServerNotification,
  userId?: string | null,
  userEmail?: string | null
): boolean {
  return (
    n.action_status === "PENDING" &&
    !isNotificationExpired(n) &&
    isOwnApprovalRequest(n, userId, userEmail)
  );
}

export function isApprovalNotification(n: ServerNotification): boolean {
  return (
    n.category === "AI_APPROVAL" ||
    n.category === "PLUGIN_APPROVAL" ||
    n.action_type === "ai_command_approval" ||
    n.action_type === "plugin_approval"
  );
}

export function isExcludedFromBell(n: ServerNotification): boolean {
  return (
    isApprovalNotification(n) ||
    n.category === "AI_RESULT" ||
    n.category === "SLA_WARNING" ||
    n.category === "SLA_BREACH" ||
    n.action_type === "ai_command_result"
  );
}

export function isCountableUnread(
  n: ServerNotification,
  userId?: string | null,
  userEmail?: string | null
): boolean {
  if (n.is_read) return false;
  if (isNotificationExpired(n)) return false;
  if (isOwnPendingRequest(n, userId, userEmail)) return false;
  return true;
}

export function isBellUnread(
  n: ServerNotification,
  userId?: string | null,
  userEmail?: string | null
): boolean {
  if (isExcludedFromBell(n)) return false;
  return isCountableUnread(n, userId, userEmail);
}

export function extractPayloadEntries(
  payload?: Record<string, unknown>
): Array<{ key: string; value: string }> {
  if (!payload) return [];
  const rawParams = payload.parameters;
  if (!rawParams || typeof rawParams !== "object" || Array.isArray(rawParams)) {
    return [];
  }
  return Object.entries(rawParams as Record<string, unknown>)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .slice(0, 10)
    .map(([k, v]) => ({
      key: k.replace(/_/g, " "),
      value: typeof v === "string" ? v : String(v),
    }));
}
