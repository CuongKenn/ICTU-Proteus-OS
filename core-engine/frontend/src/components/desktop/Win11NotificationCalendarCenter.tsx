// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  AtSign,
  Bell,
  Calendar as CalendarIcon,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  ClipboardCheck,
  Clock,
  ExternalLink,
  Hash,
  MessageSquare,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Square,
  Timer,
  X,
} from "lucide-react";
import { clsx } from "clsx";
import {
  useNotificationStore,
  type ServerNotification,
} from "@/store/notificationStore";
import {
  formatRelativeTimeVi,
  isActionableApproval,
  isBellUnread,
  isExcludedFromBell,
  isOwnPendingRequest,
} from "@/lib/notificationUtils";

interface Win11NotificationCalendarCenterProps {
  onClose: () => void;
  currentUserId: string | null;
  currentUserEmail: string | null;
  onNavigateHref: (href: string) => void;
  onOpenProteusAI: () => void;
}

type CenterTab = "all" | "chat" | "approvals";

interface AgendaItem {
  id: string;
  time: string;
  title: string;
  tag: string;
  color: string;
}

const AGENDA_STORAGE_KEY = "proteus-win11-agenda-v1";

const DEFAULT_TODAY_AGENDA: AgendaItem[] = [
  {
    id: "ag-1",
    time: "08:00",
    title: "Trình diễn Hệ điều hành Tổ chức ICTU Proteus OS",
    tag: "OLP PMNM 2026",
    color: "#2563EB",
  },
  {
    id: "ag-2",
    time: "10:30",
    title: "Đồng bộ Bản sao số NGSI-LD & Kiểm chứng Z3 HITL",
    tag: "H-P-D-I Live",
    color: "#059669",
  },
];

export function Win11NotificationCalendarCenter({
  onClose,
  currentUserId,
  currentUserEmail,
  onNavigateHref,
  onOpenProteusAI,
}: Win11NotificationCalendarCenterProps) {
  const {
    notifications,
    serverNotifications,
    isLoadingServer,
    streamConnected,
    bellUnreadCount,
    pendingCount,
    markAllBellAsRead,
    markServerRead,
    fetchServerNotifications,
  } = useNotificationStore();

  const [tab, setTab] = useState<CenterTab>("all");
  const [now, setNow] = useState<Date>(() => new Date());
  const [viewDate, setViewDate] = useState<Date>(() => new Date());
  const [selectedDay, setSelectedDay] = useState<number>(() =>
    new Date().getDate()
  );
  const [calendarExpanded, setCalendarExpanded] = useState(true);
  const [agendaItems, setAgendaItems] =
    useState<AgendaItem[]>(DEFAULT_TODAY_AGENDA);
  const [addingAgenda, setAddingAgenda] = useState(false);
  const [newAgendaTitle, setNewAgendaTitle] = useState("");
  const [focusRunning, setFocusRunning] = useState(false);
  const [focusSeconds, setFocusSeconds] = useState(25 * 60);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(AGENDA_STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved) as AgendaItem[];
        if (Array.isArray(parsed) && parsed.length > 0) {
          setAgendaItems(parsed);
        }
      }
    } catch {
      // Ignore storage error
    }
  }, []);

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    if (!focusRunning) return;
    const t = setInterval(() => {
      setFocusSeconds((s) => (s > 0 ? s - 1 : 0));
    }, 1000);
    return () => clearInterval(t);
  }, [focusRunning]);

  const bellItems = useMemo(
    () => serverNotifications.filter((n) => !isExcludedFromBell(n)),
    [serverNotifications]
  );

  const chatItems = useMemo(
    () => bellItems.filter((n) => n.category === "CHAT_MENTION"),
    [bellItems]
  );

  const approvalItems = useMemo(
    () =>
      serverNotifications.filter(
        (n) =>
          isActionableApproval(n, currentUserId, currentUserEmail) ||
          isOwnPendingRequest(n, currentUserId, currentUserEmail) ||
          n.action_status === "PENDING"
      ),
    [serverNotifications, currentUserId, currentUserEmail]
  );

  const chatUnreadCount = useMemo(
    () =>
      chatItems.filter((n) => isBellUnread(n, currentUserId, currentUserEmail))
        .length,
    [chatItems, currentUserId, currentUserEmail]
  );

  const visibleNotifications = useMemo(() => {
    if (tab === "chat") return chatItems;
    if (tab === "approvals") return approvalItems;
    return bellItems;
  }, [tab, bellItems, chatItems, approvalItems]);

  const resolveHref = (item: ServerNotification): string => {
    const rawHref = item.action_payload?.href;
    if (typeof rawHref === "string" && rawHref.startsWith("/")) {
      return rawHref;
    }
    if (item.category === "CHAT_MENTION") return "/chat";
    if (item.action_status === "PENDING") return "/approvals";
    return "/approvals";
  };

  const handleClickNotification = (item: ServerNotification) => {
    if (!item.is_read) {
      void markServerRead(item.id);
    }
    const href = resolveHref(item);
    onClose();
    onNavigateHref(href);
  };

  const handleAddAgenda = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = newAgendaTitle.trim();
    if (!trimmed) return;
    const created: AgendaItem = {
      id: `ag-${Date.now()}`,
      time: now.toLocaleTimeString("vi-VN", {
        hour: "2-digit",
        minute: "2-digit",
      }),
      title: trimmed,
      tag: `Ngày ${selectedDay}/${viewDate.getMonth() + 1}`,
      color: "#7C3AED",
    };
    const next = [...agendaItems, created];
    setAgendaItems(next);
    setNewAgendaTitle("");
    setAddingAgenda(false);
    try {
      localStorage.setItem(AGENDA_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore quota
    }
  };

  // Calendar math
  const year = viewDate.getFullYear();
  const month = viewDate.getMonth();
  const daysGrid = useMemo(() => {
    const firstDay = new Date(year, month, 1);
    const startOffset = (firstDay.getDay() + 6) % 7; // Monday = 0
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const prevMonthDays = new Date(year, month, 0).getDate();

    const cells: { day: number; inMonth: boolean }[] = [];
    for (let i = startOffset - 1; i >= 0; i -= 1) {
      cells.push({ day: prevMonthDays - i, inMonth: false });
    }
    for (let d = 1; d <= daysInMonth; d += 1) {
      cells.push({ day: d, inMonth: true });
    }
    while (cells.length % 7 !== 0) {
      cells.push({
        day: cells.length - (startOffset + daysInMonth) + 1,
        inMonth: false,
      });
    }
    return cells;
  }, [year, month]);

  const liveClockStr = now.toLocaleTimeString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  const fullDateVi = now.toLocaleDateString("vi-VN", {
    weekday: "long",
    day: "2-digit",
    month: "long",
    year: "numeric",
  });
  const monthYearVi = viewDate.toLocaleDateString("vi-VN", {
    month: "long",
    year: "numeric",
  });

  const focusMins = String(Math.floor(focusSeconds / 60)).padStart(2, "0");
  const focusSecs = String(focusSeconds % 60).padStart(2, "0");

  return (
    <div
      role="dialog"
      aria-label="Trung tâm Thông báo và Lịch Điều hành"
      onMouseDown={(e) => e.stopPropagation()}
      className="fixed right-3 bottom-[56px] z-[118] w-[404px] max-w-[calc(100vw-24px)] max-h-[calc(100vh-68px)] flex flex-col gap-2.5 select-none animate-scale-in origin-bottom-right"
    >
      {/* ═══════════════════════════════════════════════════════════════════
          CARD 1: UNIFIED NOTIFICATIONS & DEMO ACTION CENTER
         ═══════════════════════════════════════════════════════════════════ */}
      <section className="rounded-2xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-200/90 dark:border-slate-700/90 shadow-[0_24px_60px_rgba(2,6,23,0.42)] overflow-hidden flex flex-col min-h-0">
        {/* Header */}
        <div className="px-4 py-3 border-b border-slate-200/80 dark:border-slate-800 flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <div
              className="w-8 h-8 rounded-xl flex items-center justify-center text-white shrink-0 shadow-sm"
              style={{
                background: "linear-gradient(135deg, #3B82F6 0%, #1D4ED8 100%)",
              }}
            >
              <Bell className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="text-[13px] font-bold text-slate-900 dark:text-white truncate">
                  Trung tâm Thông báo
                </span>
                {bellUnreadCount > 0 && (
                  <span className="px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-blue-600 text-white tabular-nums">
                    {bellUnreadCount}
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">
                <span
                  className={clsx(
                    "w-1.5 h-1.5 rounded-full",
                    streamConnected ? "bg-emerald-500" : "bg-amber-500"
                  )}
                />
                <span>
                  {streamConnected
                    ? "Đồng bộ SSE thời gian thực"
                    : "Đồng bộ định kỳ"}
                </span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={() => void fetchServerNotifications()}
              title="Làm mới thông báo"
              aria-label="Làm mới thông báo"
              className="w-7 h-7 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
            >
              <RefreshCw
                className={clsx("w-3.5 h-3.5", isLoadingServer && "animate-spin")}
              />
            </button>
            {bellUnreadCount > 0 && (
              <button
                type="button"
                onClick={() => void markAllBellAsRead()}
                title="Đánh dấu đã đọc tất cả"
                aria-label="Đánh dấu đã đọc tất cả"
                className="w-7 h-7 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" />
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              title="Đóng bảng thông báo"
              aria-label="Đóng bảng thông báo"
              className="w-7 h-7 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-rose-500/15 hover:text-rose-600 cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* 3 Demo-Friendly Filter Pills */}
        <div className="px-3.5 py-2 bg-slate-50/90 dark:bg-slate-950/60 border-b border-slate-200/80 dark:border-slate-800 flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => setTab("all")}
            className={clsx(
              "px-2.5 py-1 rounded-lg text-xs font-semibold transition-colors cursor-pointer",
              tab === "all"
                ? "bg-blue-600 text-white shadow-sm"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800"
            )}
          >
            Tất cả
          </button>
          <button
            type="button"
            onClick={() => setTab("chat")}
            className={clsx(
              "px-2.5 py-1 rounded-lg text-xs font-semibold flex items-center gap-1 transition-colors cursor-pointer",
              tab === "chat"
                ? "bg-blue-600 text-white shadow-sm"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800"
            )}
          >
            <AtSign className="w-3 h-3" />
            <span>Mattermost</span>
            {chatUnreadCount > 0 && (
              <span
                className={clsx(
                  "px-1.5 rounded-full text-[10px] font-bold tabular-nums",
                  tab === "chat"
                    ? "bg-white/25 text-white"
                    : "bg-blue-600/15 text-blue-600 dark:text-blue-400"
                )}
              >
                {chatUnreadCount}
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={() => setTab("approvals")}
            className={clsx(
              "px-2.5 py-1 rounded-lg text-xs font-semibold flex items-center gap-1 transition-colors cursor-pointer",
              tab === "approvals"
                ? "bg-amber-500 text-white shadow-sm"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800"
            )}
          >
            <ClipboardCheck className="w-3 h-3" />
            <span>Phê duyệt</span>
            {pendingCount > 0 && (
              <span
                className={clsx(
                  "px-1.5 rounded-full text-[10px] font-bold tabular-nums",
                  tab === "approvals"
                    ? "bg-white/25 text-white"
                    : "bg-amber-500/20 text-amber-700 dark:text-amber-300"
                )}
              >
                {pendingCount}
              </span>
            )}
          </button>
        </div>

        {/* Notification List (Compact Scrollable) */}
        <div className="max-h-[196px] overflow-y-auto divide-y divide-slate-200/75 dark:divide-slate-800/80">
          {visibleNotifications.length === 0 && notifications.length === 0 ? (
            <div className="py-6 px-4 text-center space-y-1.5">
              <Bell className="w-7 h-7 text-slate-400 dark:text-slate-500 mx-auto" />
              <div className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                {tab === "chat"
                  ? "Chưa có lượt nhắc @mention mới từ Mattermost"
                  : tab === "approvals"
                    ? "Không có yêu cầu phê duyệt HITL nào đang tồn đọng"
                    : "Mọi thông báo hệ thống đã được xử lý"}
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Dùng dải nút tác vụ nhanh bên dưới để mở ngay Mattermost, Phê duyệt hoặc Proteus AI khi demo.
              </p>
            </div>
          ) : (
            visibleNotifications.slice(0, 8).map((n) => {
              const payload = n.action_payload || {};
              const channelName =
                typeof payload.channel_name === "string" &&
                payload.channel_name.trim()
                  ? payload.channel_name.trim()
                  : null;
              const isChat = n.category === "CHAT_MENTION";
              const isPending = n.action_status === "PENDING";

              return (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => handleClickNotification(n)}
                  className={clsx(
                    "w-full text-left px-4 py-2.5 hover:bg-blue-500/10 transition-colors cursor-pointer flex flex-col gap-1",
                    !n.is_read && "bg-blue-500/5"
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      {!n.is_read && (
                        <span className="w-1.5 h-1.5 rounded-full bg-blue-600 shrink-0" />
                      )}
                      <span
                        className={clsx(
                          "text-[10px] font-bold px-1.5 py-0.5 rounded shrink-0",
                          isChat
                            ? "bg-blue-600/15 text-blue-700 dark:text-blue-300"
                            : isPending
                              ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                              : "bg-slate-200 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
                        )}
                      >
                        {isChat
                          ? "@Mattermost"
                          : isPending
                            ? "Chờ duyệt HITL"
                            : "Hệ thống"}
                      </span>
                      {channelName && (
                        <span className="text-[11px] text-slate-500 dark:text-slate-400 truncate inline-flex items-center gap-0.5">
                          <Hash className="w-3 h-3 shrink-0" />
                          {channelName}
                        </span>
                      )}
                    </div>
                    <span className="text-[10.5px] text-slate-400 tabular-nums shrink-0">
                      {n.created_at ? formatRelativeTimeVi(n.created_at) : ""}
                    </span>
                  </div>

                  <div className="text-xs font-semibold text-slate-900 dark:text-slate-100 line-clamp-1">
                    {n.title}
                  </div>
                  {n.message && (
                    <div className="text-[11.5px] text-slate-600 dark:text-slate-300 line-clamp-2 break-words">
                      {n.message}
                    </div>
                  )}
                  <div className="text-[11px] font-semibold text-blue-600 dark:text-blue-400 inline-flex items-center gap-1 mt-0.5">
                    <span>
                      {isChat ? "Mở cửa sổ Mattermost" : "Mở xử lý ngay"}
                    </span>
                    <ExternalLink className="w-3 h-3" />
                  </div>
                </button>
              );
            })
          )}
        </div>

        {/* 1-Click Stage Demo Action Bar */}
        <div className="px-3.5 py-2 bg-slate-100/90 dark:bg-slate-950/75 border-t border-slate-200/80 dark:border-slate-800 grid grid-cols-3 gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => {
              onClose();
              onNavigateHref("/chat");
            }}
            className="py-1.5 px-2 rounded-lg bg-white dark:bg-slate-800 hover:bg-blue-600 hover:text-white text-slate-700 dark:text-slate-200 border border-slate-200/80 dark:border-slate-700 text-[11px] font-semibold flex items-center justify-center gap-1 transition-colors cursor-pointer"
          >
            <MessageSquare className="w-3 h-3" />
            <span>Mattermost</span>
          </button>
          <button
            type="button"
            onClick={() => {
              onClose();
              onNavigateHref("/approvals");
            }}
            className="py-1.5 px-2 rounded-lg bg-white dark:bg-slate-800 hover:bg-amber-500 hover:text-white text-slate-700 dark:text-slate-200 border border-slate-200/80 dark:border-slate-700 text-[11px] font-semibold flex items-center justify-center gap-1 transition-colors cursor-pointer"
          >
            <ClipboardCheck className="w-3 h-3" />
            <span>Duyệt ({pendingCount})</span>
          </button>
          <button
            type="button"
            onClick={() => {
              onClose();
              onOpenProteusAI();
            }}
            className="py-1.5 px-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-[11px] font-semibold flex items-center justify-center gap-1 transition-colors cursor-pointer"
          >
            <Sparkles className="w-3 h-3" />
            <span>Proteus AI</span>
          </button>
        </div>
      </section>

      {/* ═══════════════════════════════════════════════════════════════════
          CARD 2: REDESIGNED HIGH-CONTRAST WINDOWS 11 CALENDAR & AGENDA
         ═══════════════════════════════════════════════════════════════════ */}
      <section className="rounded-2xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-200/90 dark:border-slate-700/90 shadow-[0_24px_60px_rgba(2,6,23,0.42)] overflow-hidden shrink-0">
        {/* Hero Digital Clock & Full Vietnamese Date Header */}
        <div className="px-4 py-3 bg-gradient-to-r from-blue-600/10 via-sky-500/5 to-transparent border-b border-slate-200/80 dark:border-slate-800 flex items-center justify-between gap-2">
          <div>
            <div className="text-xl font-bold text-slate-900 dark:text-white tabular-nums tracking-tight leading-none">
              {liveClockStr}
            </div>
            <div className="text-xs font-medium text-blue-600 dark:text-blue-400 capitalize mt-1">
              {fullDateVi}
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                const d = new Date();
                setViewDate(d);
                setSelectedDay(d.getDate());
              }}
              className="px-2.5 py-1 rounded-lg bg-slate-200/80 dark:bg-slate-800 hover:bg-blue-600 hover:text-white text-[11px] font-semibold text-slate-700 dark:text-slate-200 transition-colors cursor-pointer"
            >
              Hôm nay
            </button>
            <button
              type="button"
              onClick={() => setCalendarExpanded((v) => !v)}
              aria-label={calendarExpanded ? "Thu gọn lịch" : "Mở rộng lịch"}
              className="w-7 h-7 rounded-lg bg-slate-200/80 dark:bg-slate-800 flex items-center justify-center text-slate-700 dark:text-slate-200 cursor-pointer"
            >
              {calendarExpanded ? (
                <ChevronDown className="w-4 h-4" />
              ) : (
                <ChevronUp className="w-4 h-4" />
              )}
            </button>
          </div>
        </div>

        {calendarExpanded && (
          <div className="p-3.5 space-y-3">
            {/* Month Switcher */}
            <div className="flex items-center justify-between px-1">
              <div className="flex items-center gap-1.5 text-xs font-bold text-slate-900 dark:text-white capitalize">
                <CalendarIcon className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
                <span>{monthYearVi}</span>
              </div>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setViewDate(new Date(year, month - 1, 1))}
                  aria-label="Tháng trước"
                  className="w-7 h-7 rounded-lg flex items-center justify-center text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800 cursor-pointer"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setViewDate(new Date(year, month + 1, 1))}
                  aria-label="Tháng sau"
                  className="w-7 h-7 rounded-lg flex items-center justify-center text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800 cursor-pointer"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>

            {/* Crisp High-Contrast Day Grid */}
            <div>
              <div className="grid grid-cols-7 text-center text-[11px] font-bold mb-1">
                {["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map((d, idx) => (
                  <span
                    key={d}
                    className={
                      idx === 6
                        ? "text-rose-600 dark:text-rose-400"
                        : "text-slate-500 dark:text-slate-400"
                    }
                  >
                    {d}
                  </span>
                ))}
              </div>

              <div className="grid grid-cols-7 gap-y-1 text-center">
                {daysGrid.map((cell, idx) => {
                  const isToday =
                    cell.inMonth &&
                    cell.day === now.getDate() &&
                    month === now.getMonth() &&
                    year === now.getFullYear();
                  const isSelected = cell.inMonth && cell.day === selectedDay;

                  return (
                    <button
                      key={`${cell.inMonth ? "m" : "o"}-${idx}`}
                      type="button"
                      disabled={!cell.inMonth}
                      onClick={() => cell.inMonth && setSelectedDay(cell.day)}
                      className={clsx(
                        "relative w-8 h-8 mx-auto rounded-full text-xs flex items-center justify-center tabular-nums transition-all",
                        !cell.inMonth
                          ? "text-slate-300 dark:text-slate-600 cursor-default"
                          : isToday
                            ? "bg-blue-600 text-white font-bold shadow-md ring-2 ring-blue-400/40 cursor-pointer"
                            : isSelected
                              ? "bg-blue-600/15 text-blue-700 dark:text-blue-300 ring-1 ring-blue-500 font-bold cursor-pointer"
                              : "text-slate-800 dark:text-slate-100 font-medium hover:bg-slate-200/75 dark:hover:bg-slate-800 cursor-pointer"
                      )}
                    >
                      <span>{cell.day}</span>
                      {isToday && (
                        <span className="absolute bottom-1 w-1 h-1 rounded-full bg-white" />
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Interactive Executive Agenda & Focus Session */}
            <div className="pt-2.5 border-t border-slate-200/80 dark:border-slate-800 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold text-slate-700 dark:text-slate-200 flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
                  <span>
                    Lịch trình Điều hành ({selectedDay}/{month + 1})
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => setAddingAgenda((v) => !v)}
                  className="text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:underline inline-flex items-center gap-0.5 cursor-pointer"
                >
                  <Plus className="w-3 h-3" />
                  <span>Thêm lịch</span>
                </button>
              </div>

              {addingAgenda && (
                <form onSubmit={handleAddAgenda} className="flex gap-1.5">
                  <input
                    type="text"
                    value={newAgendaTitle}
                    onChange={(e) => setNewAgendaTitle(e.target.value)}
                    placeholder="Nhập sự kiện / lịch nhắc điều hành..."
                    className="flex-1 h-7 px-2.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-xs text-slate-900 dark:text-white focus:outline-none focus:border-blue-500"
                  />
                  <button
                    type="submit"
                    className="h-7 px-2.5 rounded-lg bg-blue-600 text-white text-xs font-semibold cursor-pointer"
                  >
                    Lưu
                  </button>
                </form>
              )}

              <div className="space-y-1.5 max-h-[86px] overflow-y-auto">
                {agendaItems.map((ag) => (
                  <div
                    key={ag.id}
                    className="flex items-center gap-2 px-2.5 py-1.5 rounded-xl bg-slate-100/90 dark:bg-slate-800/85 border border-slate-200/70 dark:border-slate-700/70"
                  >
                    <span
                      className="w-1 h-6 rounded-full shrink-0"
                      style={{ background: ag.color }}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-[11.5px] font-semibold text-slate-900 dark:text-slate-100 truncate">
                        {ag.title}
                      </div>
                      <div className="text-[10px] text-slate-500 dark:text-slate-400">
                        {ag.time} · {ag.tag}
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              {/* Focus Session Bar */}
              <div className="pt-2 border-t border-slate-200/70 dark:border-slate-800 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Timer className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                  <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Phiên Tập trung (Focus):
                  </span>
                  <span className="text-xs font-mono font-bold text-blue-600 dark:text-blue-400 tabular-nums">
                    {focusMins}:{focusSecs}
                  </span>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => setFocusRunning((r) => !r)}
                    className="px-2.5 py-1 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-[11px] font-semibold flex items-center gap-1 cursor-pointer"
                  >
                    {focusRunning ? (
                      <>
                        <Square className="w-3 h-3" />
                        <span>Dừng</span>
                      </>
                    ) : (
                      <>
                        <Play className="w-3 h-3" />
                        <span>Bắt đầu</span>
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setFocusRunning(false);
                      setFocusSeconds(25 * 60);
                    }}
                    aria-label="Đặt lại đồng hồ tập trung"
                    className="w-6 h-6 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-slate-200 dark:hover:bg-slate-800 cursor-pointer"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
