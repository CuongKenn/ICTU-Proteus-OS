// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Bell,
  ChevronLeft,
  ChevronRight,
  CloudSun,
  Columns2,
  ExternalLink,
  Eye,
  Layers,
  Lock,
  Maximize2,
  Moon,
  Palette,
  Play,
  RotateCcw,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Square,
  SquareSplitHorizontal,
  Sun,
  Timer,
  Wifi,
  X,
} from "lucide-react";
import { clsx } from "clsx";
import {
  SnapZone,
  TaskbarAlignment,
  VirtualDesktopId,
  WIN11_TASKBAR_HEIGHT,
  WIN11_WALLPAPERS,
  Win11AppDefinition,
  Win11WindowInstance,
} from "./win11Types";
import { Win11FluentAppBadge } from "./Win11WallpaperCanvas";
import { useTheme } from "@/components/ui/ThemeToggleProvider";
import { useLang } from "@/components/i18n/LanguageContext";
import { NotificationPanel } from "@/components/NotificationPanel";

interface Win11TaskbarProps {
  apps: Win11AppDefinition[];
  pinnedIds: string[];
  windows: Win11WindowInstance[];
  focusedWindowId: string | null;
  activeDesktop: VirtualDesktopId;
  alignment: TaskbarAlignment;
  startOpen: boolean;
  widgetsOpen: boolean;
  commandOpen: boolean;
  copilotOpen: boolean;
  isFullscreen: boolean;
  nightLight: boolean;
  brightness: number;
  wallpaperId: string;
  bellUnreadCount: number;
  currentUserId: string | null;
  currentUserEmail: string | null;
  onToggleStart: () => void;
  onToggleWidgets: () => void;
  onToggleCommandPalette: () => void;
  onLaunchOrToggleApp: (appId: string) => void;
  onFocusWindow: (instanceId: string) => void;
  onCloseWindow: (instanceId: string) => void;
  onSnapWindow: (instanceId: string, zone: SnapZone) => void;
  onSwitchDesktop: (desktop: VirtualDesktopId) => void;
  onToggleCopilot: () => void;
  onToggleFullscreen: () => void;
  onToggleNightLight: () => void;
  onChangeBrightness: (value: number) => void;
  onChangeAlignment: (align: TaskbarAlignment) => void;
  onSelectWallpaper: (id: string) => void;
  onShowDesktopToggle: () => void;
  onRunSplitDemo: () => void;
  onLockScreen: () => void;
  onOpenSettingsApp: () => void;
  onSwitchToWebMode: () => void;
  onFetchNotifications: () => void;
  onNavigateHref: (href: string) => void;
}

function Windows11StartLogo() {
  return (
    <svg
      width="21"
      height="21"
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="win11-tl" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#60A5FA" />
          <stop offset="100%" stopColor="#2563EB" />
        </linearGradient>
        <linearGradient id="win11-br" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#3B82F6" />
          <stop offset="100%" stopColor="#1D4ED8" />
        </linearGradient>
      </defs>
      <rect
        x="2.2"
        y="2.2"
        width="8.8"
        height="8.8"
        rx="1.7"
        fill="url(#win11-tl)"
      />
      <rect x="13" y="2.2" width="8.8" height="8.8" rx="1.7" fill="#2563EB" />
      <rect x="2.2" y="13" width="8.8" height="8.8" rx="1.7" fill="#2563EB" />
      <rect
        x="13"
        y="13"
        width="8.8"
        height="8.8"
        rx="1.7"
        fill="url(#win11-br)"
      />
    </svg>
  );
}

function Win11CalendarAndFocusCard() {
  const [viewDate, setViewDate] = useState<Date>(() => new Date());
  const [focusRunning, setFocusRunning] = useState(false);
  const [focusSeconds, setFocusSeconds] = useState(25 * 60);

  useEffect(() => {
    if (!focusRunning) return;
    const t = setInterval(() => {
      setFocusSeconds((s) => (s > 0 ? s - 1 : 0));
    }, 1000);
    return () => clearInterval(t);
  }, [focusRunning]);

  const today = new Date();
  const year = viewDate.getFullYear();
  const month = viewDate.getMonth();

  const daysGrid = useMemo(() => {
    const firstDay = new Date(year, month, 1);
    const startOffset = (firstDay.getDay() + 6) % 7;
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const cells: (number | null)[] = [];
    for (let i = 0; i < startOffset; i += 1) cells.push(null);
    for (let d = 1; d <= daysInMonth; d += 1) cells.push(d);
    return cells;
  }, [year, month]);

  const monthLabel = viewDate.toLocaleDateString("vi-VN", {
    month: "long",
    year: "numeric",
  });
  const mins = String(Math.floor(focusSeconds / 60)).padStart(2, "0");
  const secs = String(focusSeconds % 60).padStart(2, "0");

  return (
    <div className="w-[360px] max-w-full rounded-2xl p-4 bg-white/94 dark:bg-slate-900/94 backdrop-blur-2xl border border-white/50 dark:border-slate-700/80 shadow-2xl select-none space-y-3">
      <div className="flex items-center justify-between pb-2 border-b border-slate-200/80 dark:border-slate-800">
        <div>
          <div className="text-xs font-bold text-ink capitalize">
            {today.toLocaleDateString("vi-VN", {
              weekday: "long",
              day: "2-digit",
              month: "long",
            })}
          </div>
          <div className="text-[11px] text-dim capitalize">{monthLabel}</div>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setViewDate(new Date(year, month - 1, 1))}
            aria-label="Tháng trước"
            className="w-7 h-7 rounded-lg flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setViewDate(new Date(year, month + 1, 1))}
            aria-label="Tháng sau"
            className="w-7 h-7 rounded-lg flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div>
        <div className="grid grid-cols-7 text-center text-[10.5px] font-semibold text-dim mb-1">
          {["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map((d) => (
            <span key={d}>{d}</span>
          ))}
        </div>
        <div className="grid grid-cols-7 gap-y-1 text-center text-xs">
          {daysGrid.map((day, idx) => {
            if (!day) return <span key={`empty-${idx}`} />;
            const isToday =
              day === today.getDate() &&
              month === today.getMonth() &&
              year === today.getFullYear();
            return (
              <span
                key={day}
                className={clsx(
                  "w-7 h-7 mx-auto rounded-full flex items-center justify-center tabular-nums",
                  isToday
                    ? "bg-blue-600 text-white font-bold shadow-sm"
                    : "text-ink hover:bg-black/5 dark:hover:bg-white/10"
                )}
              >
                {day}
              </span>
            );
          })}
        </div>
      </div>

      <div className="pt-2.5 border-t border-slate-200/80 dark:border-slate-800 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Timer className="w-4 h-4 text-blue-600 dark:text-blue-400" />
          <div>
            <div className="text-[11px] font-semibold text-ink">
              Phiên Tập trung (Focus)
            </div>
            <div className="text-xs font-mono font-bold text-blue-600 dark:text-blue-400">
              {mins}:{secs}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setFocusRunning((r) => !r)}
            className="px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-[11px] font-semibold flex items-center gap-1 cursor-pointer"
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
            className="w-7 h-7 rounded-lg flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}

export function Win11Taskbar({
  apps,
  pinnedIds,
  windows,
  focusedWindowId,
  activeDesktop,
  alignment,
  startOpen,
  widgetsOpen,
  commandOpen,
  copilotOpen,
  isFullscreen,
  nightLight,
  brightness,
  wallpaperId,
  bellUnreadCount,
  currentUserId,
  currentUserEmail,
  onToggleStart,
  onToggleWidgets,
  onToggleCommandPalette,
  onLaunchOrToggleApp,
  onFocusWindow,
  onCloseWindow,
  onSnapWindow,
  onSwitchDesktop,
  onToggleCopilot,
  onToggleFullscreen,
  onToggleNightLight,
  onChangeBrightness,
  onChangeAlignment,
  onSelectWallpaper,
  onShowDesktopToggle,
  onRunSplitDemo,
  onLockScreen,
  onOpenSettingsApp,
  onSwitchToWebMode,
  onFetchNotifications,
  onNavigateHref,
}: Win11TaskbarProps) {
  const { theme, toggleTheme } = useTheme();
  const { lang, setLang } = useLang();
  const [clockNow, setClockNow] = useState<Date | null>(null);
  const [hoveredAppId, setHoveredAppId] = useState<string | null>(null);
  const [showTaskView, setShowTaskView] = useState(false);
  const [showQuickSettings, setShowQuickSettings] = useState(false);
  const [showNotificationFlyout, setShowNotificationFlyout] = useState(false);

  useEffect(() => {
    setClockNow(new Date());
    const timer = setInterval(() => setClockNow(new Date()), 15000);
    return () => clearInterval(timer);
  }, []);

  const desktopWindows = useMemo(
    () => windows.filter((w) => w.desktopId === activeDesktop),
    [windows, activeDesktop]
  );

  // Cleanly separate Core OS Taskbar Apps from Running Business Plugin Windows!
  const { coreTaskbarApps, runningPluginApps } = useMemo(() => {
    const appMap = new Map<string, Win11AppDefinition>();
    apps.forEach((a) => appMap.set(a.id, a));

    const coreList: Win11AppDefinition[] = [];
    pinnedIds.forEach((id) => {
      const found = appMap.get(id);
      if (
        found &&
        found.category !== "plugin" &&
        !coreList.some((x) => x.id === found.id)
      ) {
        coreList.push(found);
      }
    });

    const pluginList: Win11AppDefinition[] = [];
    desktopWindows.forEach((w) => {
      const found = appMap.get(w.appId);
      if (!found) return;
      if (found.category === "plugin") {
        if (!pluginList.some((x) => x.id === found.id)) {
          pluginList.push(found);
        }
      } else if (!coreList.some((x) => x.id === found.id)) {
        coreList.push(found);
      }
    });

    return { coreTaskbarApps: coreList, runningPluginApps: pluginList };
  }, [apps, pinnedIds, desktopWindows]);

  const timeStr = clockNow
    ? clockNow.toLocaleTimeString("vi-VN", {
        hour: "2-digit",
        minute: "2-digit",
      })
    : "--:--";
  const dateStr = clockNow
    ? clockNow.toLocaleDateString("vi-VN", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
      })
    : "--/--/----";

  const closeFlyouts = () => {
    setShowTaskView(false);
    setShowQuickSettings(false);
    setShowNotificationFlyout(false);
  };

  const renderTaskbarAppButton = (app: Win11AppDefinition) => {
    const appWin = desktopWindows.find((w) => w.appId === app.id);
    const isRunning = Boolean(appWin);
    const isActiveFocused =
      Boolean(appWin) &&
      !appWin?.minimized &&
      appWin?.instanceId === focusedWindowId;

    return (
      <div
        key={app.id}
        className="relative shrink-0"
        onMouseEnter={() => setHoveredAppId(app.id)}
        onMouseLeave={() =>
          setHoveredAppId((cur) => (cur === app.id ? null : cur))
        }
      >
        <button
          type="button"
          onClick={() => {
            closeFlyouts();
            onLaunchOrToggleApp(app.id);
          }}
          title={
            app.category === "plugin" ? `[Phân hệ] ${app.title}` : app.title
          }
          aria-label={app.title}
          className={clsx(
            "relative w-10 h-10 rounded-lg flex items-center justify-center transition-all active:scale-90 cursor-pointer group",
            isActiveFocused
              ? "bg-black/10 dark:bg-white/15 shadow-sm"
              : "hover:bg-black/5 dark:hover:bg-white/10"
          )}
        >
          <Win11FluentAppBadge
            app={app}
            size="sm"
            className="transition-transform group-hover:-translate-y-0.5"
          />

          {typeof app.badgeCount === "number" && app.badgeCount > 0 && (
            <span className="absolute top-0.5 right-0.5 min-w-[15px] h-3.5 px-1 rounded-full bg-amber-500 text-white text-[9px] font-bold flex items-center justify-center shadow-sm">
              {app.badgeCount > 9 ? "9+" : app.badgeCount}
            </span>
          )}

          {isRunning && (
            <span
              className={clsx(
                "absolute bottom-0.5 h-[3px] rounded-full transition-all duration-200",
                isActiveFocused
                  ? "w-4 bg-blue-600 dark:bg-blue-400"
                  : "w-1.5 bg-slate-400 dark:bg-slate-500"
              )}
            />
          )}
        </button>

        {hoveredAppId === app.id && appWin && (
          <div className="hidden md:block absolute bottom-11 left-1/2 -translate-x-1/2 pb-1.5 z-[130]">
            <div className="w-56 p-2.5 rounded-xl bg-white/96 dark:bg-slate-900/96 backdrop-blur-xl border border-slate-300/80 dark:border-slate-700 shadow-2xl">
              <div className="flex items-center justify-between gap-1.5 mb-2">
                <button
                  type="button"
                  onClick={() => onFocusWindow(appWin.instanceId)}
                  className="flex items-center gap-1.5 text-[11.5px] font-semibold text-ink truncate text-left flex-1 hover:text-blue-600 cursor-pointer"
                >
                  <Win11FluentAppBadge app={app} size="xs" />
                  <span className="truncate">{appWin.title}</span>
                </button>
                <button
                  type="button"
                  onClick={() => onCloseWindow(appWin.instanceId)}
                  aria-label={`Đóng ${appWin.title}`}
                  className="w-5 h-5 rounded flex items-center justify-center text-dim hover:bg-[#E81123] hover:text-white cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => {
                    onFocusWindow(appWin.instanceId);
                    onSnapWindow(appWin.instanceId, "left-half");
                    setHoveredAppId(null);
                  }}
                  className="flex-1 py-1 rounded bg-slate-100 dark:bg-slate-800 hover:bg-blue-600 hover:text-white text-[10.5px] font-medium transition-colors cursor-pointer"
                >
                  Snap Trái
                </button>
                <button
                  type="button"
                  onClick={() => {
                    onFocusWindow(appWin.instanceId);
                    onSnapWindow(appWin.instanceId, "right-half");
                    setHoveredAppId(null);
                  }}
                  className="flex-1 py-1 rounded bg-slate-100 dark:bg-slate-800 hover:bg-blue-600 hover:text-white text-[10.5px] font-medium transition-colors cursor-pointer"
                >
                  Snap Phải
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    );
  };

  return (
    <>
      {(showTaskView || showQuickSettings || showNotificationFlyout) && (
        <div
          className="fixed inset-0 z-[105]"
          onMouseDown={closeFlyouts}
          aria-hidden="true"
        />
      )}

      {/* ─── Task View / Virtual Desktops Switcher Flyout (Dead-Center Wrapper) ─ */}
      {showTaskView && (
        <div
          className={clsx(
            "fixed inset-x-0 bottom-[56px] z-[115] flex px-3 pointer-events-none",
            alignment === "center" ? "justify-center" : "justify-start"
          )}
        >
          <div
            onMouseDown={(e) => e.stopPropagation()}
            className="pointer-events-auto p-3.5 rounded-2xl bg-white/92 dark:bg-slate-900/92 backdrop-blur-2xl border border-white/50 dark:border-slate-700/80 shadow-2xl select-none animate-scale-in"
          >
            <div className="text-[11px] font-semibold text-dim mb-2 flex items-center justify-between gap-6">
              <span>Windows 11 Virtual Desktops (Task View)</span>
              <button
                type="button"
                onClick={() => {
                  onRunSplitDemo();
                  setShowTaskView(false);
                }}
                className="text-blue-600 dark:text-blue-400 hover:underline flex items-center gap-1 cursor-pointer font-bold"
              >
                <SquareSplitHorizontal className="w-3 h-3" />
                <span>Chia đôi 50/50</span>
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2.5 w-[356px] max-w-[88vw]">
              {(
                [
                  [1, "Desktop 1 · Điều hành Tác nghiệp"],
                  [2, "Desktop 2 · Bản sao số & Phân tích BI"],
                ] as const
              ).map(([deskId, label]) => {
                const count = windows.filter((w) => w.desktopId === deskId)
                  .length;
                const isCurrent = activeDesktop === deskId;
                return (
                  <button
                    key={deskId}
                    type="button"
                    onClick={() => {
                      onSwitchDesktop(deskId);
                      setShowTaskView(false);
                    }}
                    className={clsx(
                      "p-2.5 rounded-xl border text-left transition-all cursor-pointer",
                      isCurrent
                        ? "border-blue-600 bg-blue-600/12 ring-2 ring-blue-500/20"
                        : "border-slate-300/70 dark:border-slate-700 bg-white/60 dark:bg-slate-800/60 hover:border-blue-500/40"
                    )}
                  >
                    <div className="text-xs font-bold text-ink">{label}</div>
                    <div className="text-[11px] text-dim mt-1">
                      {count} cửa sổ đang mở
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* ─── Windows 11 Quick Settings Flyout v2 (Bottom-Right) ───────────── */}
      {showQuickSettings && (
        <div
          role="dialog"
          aria-label="Windows 11 Quick Settings"
          onMouseDown={(e) => e.stopPropagation()}
          className="fixed right-3 bottom-[56px] z-[115] w-[356px] max-w-[calc(100vw-24px)] p-4 rounded-2xl bg-white/94 dark:bg-slate-900/94 backdrop-blur-2xl border border-white/50 dark:border-slate-700/80 shadow-2xl select-none space-y-3.5 animate-scale-in origin-bottom-right"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-ink">
              Windows 11 Control Center
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-emerald-500/12 text-emerald-700 dark:text-emerald-300">
              <ShieldCheck className="w-3 h-3" />
              Zero-Trust RLS
            </span>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              className={clsx(
                "p-2.5 rounded-xl border text-left transition-colors cursor-pointer flex flex-col gap-1.5",
                theme === "dark"
                  ? "bg-blue-600 text-white border-blue-600"
                  : "bg-slate-100 dark:bg-slate-800 text-ink border-slate-300/70 dark:border-slate-700"
              )}
            >
              {theme === "dark" ? (
                <Moon className="w-4 h-4" />
              ) : (
                <Sun className="w-4 h-4" />
              )}
              <div className="text-[11px] font-semibold truncate">
                {theme === "dark" ? "Dark Mode" : "Light Mica"}
              </div>
            </button>

            <button
              type="button"
              onClick={onToggleFullscreen}
              className={clsx(
                "p-2.5 rounded-xl border text-left transition-colors cursor-pointer flex flex-col gap-1.5",
                isFullscreen
                  ? "bg-blue-600 text-white border-blue-600"
                  : "bg-slate-100 dark:bg-slate-800 text-ink border-slate-300/70 dark:border-slate-700"
              )}
            >
              <Maximize2 className="w-4 h-4" />
              <div className="text-[11px] font-semibold truncate">
                Fullscreen
              </div>
            </button>

            <button
              type="button"
              onClick={onToggleNightLight}
              className={clsx(
                "p-2.5 rounded-xl border text-left transition-colors cursor-pointer flex flex-col gap-1.5",
                nightLight
                  ? "bg-amber-500 text-white border-amber-500"
                  : "bg-slate-100 dark:bg-slate-800 text-ink border-slate-300/70 dark:border-slate-700"
              )}
            >
              <Eye className="w-4 h-4" />
              <div className="text-[11px] font-semibold truncate">
                Night Light
              </div>
            </button>

            <button
              type="button"
              onClick={onToggleCopilot}
              className={clsx(
                "p-2.5 rounded-xl border text-left transition-colors cursor-pointer flex flex-col gap-1.5",
                copilotOpen
                  ? "bg-blue-600 text-white border-blue-600"
                  : "bg-slate-100 dark:bg-slate-800 text-ink border-slate-300/70 dark:border-slate-700"
              )}
            >
              <Sparkles className="w-4 h-4" />
              <div className="text-[11px] font-semibold truncate">
                Copilot AI
              </div>
            </button>

            <button
              type="button"
              onClick={() =>
                onChangeAlignment(alignment === "center" ? "left" : "center")
              }
              className="p-2.5 rounded-xl border border-slate-300/70 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 text-ink text-left cursor-pointer flex flex-col gap-1.5"
            >
              <Columns2 className="w-4 h-4 text-blue-600 dark:text-blue-400" />
              <div className="text-[11px] font-semibold truncate">
                {alignment === "center" ? "Căn giữa" : "Căn trái"}
              </div>
            </button>

            <button
              type="button"
              onClick={() => {
                setShowQuickSettings(false);
                onLockScreen();
              }}
              className="p-2.5 rounded-xl border border-slate-300/70 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 text-ink text-left cursor-pointer flex flex-col gap-1.5"
            >
              <Lock className="w-4 h-4 text-amber-600" />
              <div className="text-[11px] font-semibold truncate">
                Khóa máy
              </div>
            </button>
          </div>

          <div className="flex items-center gap-3 px-1">
            <Sun className="w-4 h-4 text-dim shrink-0" />
            <input
              type="range"
              min={45}
              max={100}
              value={brightness}
              onChange={(e) => onChangeBrightness(Number(e.target.value))}
              aria-label="Độ sáng màn hình"
              className="flex-1 accent-blue-600 cursor-pointer"
            />
            <span className="text-[11px] font-mono text-dim w-8 text-right">
              {brightness}%
            </span>
          </div>

          <div>
            <div className="text-[11px] font-semibold text-dim mb-1.5 flex items-center gap-1.5">
              <Palette className="w-3.5 h-3.5" />
              <span>Hình nền 3D Windows 11 Bloom</span>
            </div>
            <div className="grid grid-cols-6 gap-1.5">
              {WIN11_WALLPAPERS.map((wp) => (
                <button
                  key={wp.id}
                  type="button"
                  title={wp.name}
                  onClick={() => onSelectWallpaper(wp.id)}
                  style={{ background: wp.previewCss }}
                  className={clsx(
                    "h-8 rounded-lg border transition-transform cursor-pointer",
                    wallpaperId === wp.id
                      ? "border-blue-600 ring-2 ring-blue-500/45 scale-105"
                      : "border-black/15 hover:scale-105"
                  )}
                />
              ))}
            </div>
          </div>

          <div className="pt-2.5 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between">
            <button
              type="button"
              onClick={() => {
                setShowQuickSettings(false);
                onOpenSettingsApp();
              }}
              className="text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline flex items-center gap-1.5 cursor-pointer"
            >
              <Settings className="w-3.5 h-3.5" />
              <span>Windows Settings</span>
            </button>
            <button
              type="button"
              onClick={onSwitchToWebMode}
              className="text-xs font-semibold text-ink-soft hover:text-ink flex items-center gap-1 cursor-pointer"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              <span>Giao diện Web</span>
            </button>
          </div>
        </div>
      )}

      {/* ─── Two-Card Windows 11 Notification + Monthly Calendar Stack ────── */}
      {showNotificationFlyout && (
        <div
          onMouseDown={(e) => e.stopPropagation()}
          className="fixed right-3 bottom-[56px] z-[115] max-w-[calc(100vw-24px)] max-h-[calc(100vh-74px)] overflow-y-auto flex flex-col gap-2.5 items-end animate-scale-in origin-bottom-right"
        >
          <NotificationPanel
            onClose={() => setShowNotificationFlyout(false)}
            currentUserId={currentUserId}
            currentUserEmail={currentUserEmail}
            onNavigateHref={onNavigateHref}
          />
          <Win11CalendarAndFocusCard />
        </div>
      )}

      {/* ═══════════════════════════════════════════════════════════════════════
          WINDOWS 11 24H2 BOTTOM TASKBAR — Mathematically Symmetric 3-Col Grid
         ═══════════════════════════════════════════════════════════════════════ */}
      <footer
        aria-label="Windows 11 Taskbar"
        style={{ height: WIN11_TASKBAR_HEIGHT }}
        className={clsx(
          "fixed inset-x-0 bottom-0 z-[100] px-2.5 items-center select-none bg-white/86 dark:bg-slate-950/86 backdrop-blur-2xl border-t border-white/45 dark:border-slate-800/90 shadow-[0_-4px_24px_rgba(2,6,23,0.18)]",
          alignment === "center"
            ? "grid grid-cols-[1fr_auto_1fr]"
            : "flex justify-between"
        )}
      >
        {/* ─── Column 1 (Left): Weather / H-P-D-I Widgets Pill ────────────── */}
        {alignment === "center" ? (
          <div className="flex items-center justify-start min-w-0">
            <button
              type="button"
              onClick={() => {
                closeFlyouts();
                onToggleWidgets();
              }}
              aria-label="Mở Windows 11 Widgets"
              title="Mở bảng tiện ích Windows 11 Widgets (Alt + W)"
              className={clsx(
                "hidden lg:flex h-9 px-2.5 rounded-lg items-center gap-2 transition-colors cursor-pointer",
                widgetsOpen
                  ? "bg-blue-600/15 ring-1 ring-blue-500/35"
                  : "hover:bg-black/5 dark:hover:bg-white/10"
              )}
            >
              <div
                className="w-6 h-6 rounded-md flex items-center justify-center text-white shrink-0 shadow-sm"
                style={{
                  background:
                    "linear-gradient(135deg, #38BDF8 0%, #2563EB 100%)",
                }}
              >
                <CloudSun className="w-3.5 h-3.5" />
              </div>
              <div className="text-left leading-tight">
                <div className="text-[11.5px] font-bold text-ink">
                  24°C · SLA 99.9%
                </div>
                <div className="text-[10px] text-emerald-600 dark:text-emerald-400 font-medium">
                  H-P-D-I Live
                </div>
              </div>
            </button>
          </div>
        ) : null}

        {/* ─── Column 2 (Dead-Center or Left): Start + Core OS + Running Plugins ─ */}
        <div className="flex items-center justify-center gap-1 overflow-x-auto no-scrollbar py-1">
          {/* Start Button */}
          <button
            type="button"
            onClick={() => {
              closeFlyouts();
              onToggleStart();
            }}
            aria-label="Start"
            title="Start (Alt + S)"
            className={clsx(
              "w-10 h-10 rounded-lg flex items-center justify-center transition-all active:scale-90 cursor-pointer shrink-0",
              startOpen
                ? "bg-blue-600/16 ring-1 ring-blue-500/35"
                : "hover:bg-black/5 dark:hover:bg-white/10"
            )}
          >
            <Windows11StartLogo />
          </button>

          {/* Taskbar Search Pill -> Opens Floating Command Palette */}
          <button
            type="button"
            onClick={() => {
              closeFlyouts();
              onToggleCommandPalette();
            }}
            aria-label="Tìm kiếm phân hệ"
            title="Windows Search & Command Launcher (Alt + Space)"
            className={clsx(
              "hidden sm:flex items-center gap-2 h-8 px-3 mx-0.5 rounded-full border text-xs transition-colors cursor-pointer shrink-0",
              commandOpen
                ? "bg-blue-600/15 border-blue-500/40 text-blue-700 dark:text-blue-300"
                : "bg-slate-200/80 dark:bg-slate-800/90 hover:bg-slate-200 dark:hover:bg-slate-800 border-slate-300/65 dark:border-slate-700/75 text-dim"
            )}
          >
            <Search className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
            <span className="pr-1">Tìm kiếm...</span>
          </button>

          {/* Task View (Virtual Desktops) */}
          <button
            type="button"
            onClick={() => {
              setShowQuickSettings(false);
              setShowNotificationFlyout(false);
              setShowTaskView((v) => !v);
            }}
            title={`Task View — Đang ở Desktop ${activeDesktop}`}
            aria-label="Task View"
            className={clsx(
              "w-10 h-10 rounded-lg flex items-center justify-center transition-all cursor-pointer shrink-0 relative",
              showTaskView
                ? "bg-blue-600/15 text-blue-600 dark:text-blue-400"
                : "text-ink-soft hover:bg-black/5 dark:hover:bg-white/10"
            )}
          >
            <Layers className="w-[18px] h-[18px]" />
            <span className="absolute bottom-1 right-1.5 text-[9px] font-bold text-blue-600 dark:text-blue-400">
              {activeDesktop}
            </span>
          </button>

          {alignment === "left" && (
            <button
              type="button"
              onClick={() => {
                closeFlyouts();
                onToggleWidgets();
              }}
              title="Windows 11 Widgets"
              aria-label="Mở Windows 11 Widgets"
              className={clsx(
                "w-10 h-10 rounded-lg flex items-center justify-center transition-all cursor-pointer shrink-0",
                widgetsOpen
                  ? "bg-blue-600/15 text-blue-600"
                  : "text-sky-600 dark:text-sky-400 hover:bg-black/5 dark:hover:bg-white/10"
              )}
            >
              <CloudSun className="w-[18px] h-[18px]" />
            </button>
          )}

          <div className="h-5 w-px bg-slate-300/75 dark:bg-slate-700/75 mx-1 shrink-0" />

          {/* Group A: Core Pinned System Apps */}
          {coreTaskbarApps.map(renderTaskbarAppButton)}

          {/* Group B: Separated Active Business Plugin Windows (Never mixed with Core OS!) */}
          {runningPluginApps.length > 0 && (
            <>
              <div
                className="h-5 w-px bg-amber-500/45 mx-1 shrink-0"
                title="Phân hệ Nghiệp vụ đang mở"
              />
              {runningPluginApps.map(renderTaskbarAppButton)}
            </>
          )}
        </div>

        {/* ─── Column 3 (Right): System Tray ──────────────────────────────── */}
        <div className="flex items-center justify-end gap-1 shrink-0">
          {/* Proteus Copilot AI Dock Button */}
          <button
            type="button"
            onClick={() => {
              closeFlyouts();
              onToggleCopilot();
            }}
            title="Proteus Copilot AI (Z3 + RAG + HITL)"
            aria-label="Proteus Copilot AI"
            className={clsx(
              "h-[34px] px-2.5 rounded-lg flex items-center gap-1.5 text-xs font-semibold transition-all cursor-pointer",
              copilotOpen
                ? "text-white shadow-sm"
                : "bg-blue-600/12 text-blue-700 dark:text-blue-300 hover:bg-blue-600/20"
            )}
            style={
              copilotOpen
                ? {
                    background:
                      "linear-gradient(135deg, #2563EB 0%, #7C3AED 100%)",
                  }
                : undefined
            }
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Copilot</span>
          </button>

          {/* Fullscreen OS Showcase Button */}
          <button
            type="button"
            onClick={onToggleFullscreen}
            title={
              isFullscreen
                ? "Thoát chế độ Toàn màn hình Hệ điều hành"
                : "Bật Toàn màn hình Hệ điều hành (Ẩn thanh trình duyệt)"
            }
            aria-label="Toàn màn hình Hệ điều hành"
            className={clsx(
              "hidden md:flex h-[34px] w-[34px] rounded-lg items-center justify-center transition-colors cursor-pointer",
              isFullscreen
                ? "bg-blue-600 text-white"
                : "text-ink-soft hover:bg-black/5 dark:hover:bg-white/10"
            )}
          >
            <Maximize2 className="w-3.5 h-3.5" />
          </button>

          {/* Web Mode Switcher Pill */}
          <button
            type="button"
            onClick={onSwitchToWebMode}
            title="Quay lại Giao diện Web (/launchpad)"
            className="h-[34px] px-2 rounded-lg hover:bg-black/5 dark:hover:bg-white/10 text-xs font-semibold text-ink-soft hover:text-ink flex items-center gap-1 cursor-pointer"
          >
            <ExternalLink className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
            <span className="hidden xl:inline">Giao diện Web</span>
          </button>

          {/* Language Toggle (VI / EN) */}
          <button
            type="button"
            onClick={() => setLang(lang === "vi" ? "en" : "vi")}
            title="Chuyển ngôn ngữ VI / EN"
            className="h-8 px-1.5 rounded-md hover:bg-black/5 dark:hover:bg-white/10 text-[11px] font-bold text-ink-soft uppercase cursor-pointer"
          >
            {lang}
          </button>

          {/* System Status Cluster -> Quick Settings */}
          <button
            type="button"
            onClick={() => {
              setShowTaskView(false);
              setShowNotificationFlyout(false);
              setShowQuickSettings((v) => !v);
            }}
            aria-label="Mở Quick Settings"
            title="Control Center (Dark/Light, Fullscreen, Night Light, Hình nền)"
            className={clsx(
              "h-9 px-2 rounded-lg flex items-center gap-1.5 transition-colors cursor-pointer",
              showQuickSettings
                ? "bg-black/10 dark:bg-white/15 text-ink"
                : "text-ink-soft hover:bg-black/5 dark:hover:bg-white/10"
            )}
          >
            <Wifi className="w-3.5 h-3.5" />
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
            {theme === "dark" ? (
              <Moon className="w-3.5 h-3.5" />
            ) : (
              <Sun className="w-3.5 h-3.5" />
            )}
          </button>

          {/* Date / Time + Notification Bell */}
          <button
            type="button"
            onClick={() => {
              setShowTaskView(false);
              setShowQuickSettings(false);
              const next = !showNotificationFlyout;
              setShowNotificationFlyout(next);
              if (next) onFetchNotifications();
            }}
            aria-label="Thông báo và Ngày giờ"
            className={clsx(
              "relative h-9 px-2 rounded-lg flex items-center gap-2 transition-colors cursor-pointer",
              showNotificationFlyout
                ? "bg-black/10 dark:bg-white/15"
                : "hover:bg-black/5 dark:hover:bg-white/10"
            )}
          >
            <div className="text-right leading-tight hidden sm:block">
              <div className="text-[11.5px] font-semibold text-ink tabular-nums">
                {timeStr}
              </div>
              <div className="text-[10.5px] text-dim tabular-nums">
                {dateStr}
              </div>
            </div>
            <div className="relative">
              <Bell className="w-4 h-4 text-ink-soft" />
              {bellUnreadCount > 0 && (
                <span className="absolute -top-1.5 -right-1.5 min-w-[15px] h-[15px] px-1 rounded-full bg-rose-600 text-white text-[9.5px] font-bold flex items-center justify-center tabular-nums">
                  {bellUnreadCount > 99 ? "99+" : bellUnreadCount}
                </span>
              )}
            </div>
          </button>

          {/* Windows 11 Far-Right "Show Desktop" Sliver */}
          <button
            type="button"
            onClick={onShowDesktopToggle}
            title="Show Desktop (Thu nhỏ / Khôi phục toàn bộ cửa sổ)"
            aria-label="Show Desktop"
            className="w-2 h-8 ml-0.5 rounded-sm border-l border-slate-300/75 dark:border-slate-700/85 hover:bg-blue-500/35 cursor-pointer"
          />
        </div>
      </footer>
    </>
  );
}
