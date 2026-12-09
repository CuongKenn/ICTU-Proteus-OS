// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Bell,
  CloudSun,
  Columns2,
  ExternalLink,
  Eye,
  Layers,
  Lock,
  Maximize2,
  Moon,
  Palette,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  SquareSplitHorizontal,
  Sun,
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
import { Win11NotificationCalendarCenter } from "./Win11NotificationCalendarCenter";
import { useTheme } from "@/components/ui/ThemeToggleProvider";
import { useLang } from "@/components/i18n/LanguageContext";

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
  proteusAiOpen: boolean;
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
  onToggleProteusAI: () => void;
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
  proteusAiOpen,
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
  onToggleProteusAI,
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

  // Cleanly separate Core OS Taskbar Apps from Running Business Plugin Windows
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
              ? "bg-slate-200/90 dark:bg-white/15 shadow-sm"
              : "hover:bg-slate-200/60 dark:hover:bg-white/10"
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
            <div className="w-56 p-2.5 rounded-xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-xl border border-slate-300/80 dark:border-slate-700 shadow-2xl">
              <div className="flex items-center justify-between gap-1.5 mb-2">
                <button
                  type="button"
                  onClick={() => onFocusWindow(appWin.instanceId)}
                  className="flex items-center gap-1.5 text-[11.5px] font-semibold text-slate-900 dark:text-white truncate text-left flex-1 hover:text-blue-600 cursor-pointer"
                >
                  <Win11FluentAppBadge app={app} size="xs" />
                  <span className="truncate">{appWin.title}</span>
                </button>
                <button
                  type="button"
                  onClick={() => onCloseWindow(appWin.instanceId)}
                  aria-label={`Đóng ${appWin.title}`}
                  className="w-5 h-5 rounded flex items-center justify-center text-slate-500 hover:bg-[#E81123] hover:text-white cursor-pointer"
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
                  className="flex-1 py-1 rounded bg-slate-100 dark:bg-slate-800 hover:bg-blue-600 hover:text-white text-slate-800 dark:text-slate-200 text-[10.5px] font-medium transition-colors cursor-pointer"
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
                  className="flex-1 py-1 rounded bg-slate-100 dark:bg-slate-800 hover:bg-blue-600 hover:text-white text-slate-800 dark:text-slate-200 text-[10.5px] font-medium transition-colors cursor-pointer"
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

      {/* ─── Task View / Virtual Desktops Switcher Flyout (Dead-Center) ────── */}
      {showTaskView && (
        <div
          className={clsx(
            "fixed inset-x-0 bottom-[56px] z-[115] flex px-3 pointer-events-none",
            alignment === "center" ? "justify-center" : "justify-start"
          )}
        >
          <div
            onMouseDown={(e) => e.stopPropagation()}
            className="pointer-events-auto p-3.5 rounded-2xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-200/90 dark:border-slate-700/90 shadow-2xl select-none animate-scale-in"
          >
            <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-2 flex items-center justify-between gap-6">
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
                        ? "border-blue-600 bg-blue-600/15 ring-2 ring-blue-500/20"
                        : "border-slate-300/70 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/70 hover:border-blue-500/40"
                    )}
                  >
                    <div className="text-xs font-bold text-slate-900 dark:text-white">
                      {label}
                    </div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
                      {count} cửa sổ đang mở
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* ─── Windows 11 Quick Settings Flyout (Solid Frosted Mica) ─────────── */}
      {showQuickSettings && (
        <div
          role="dialog"
          aria-label="Windows 11 Quick Settings"
          onMouseDown={(e) => e.stopPropagation()}
          className="fixed right-3 bottom-[56px] z-[115] w-[356px] max-w-[calc(100vw-24px)] p-4 rounded-2xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-200/90 dark:border-slate-700/90 shadow-2xl select-none space-y-3.5 animate-scale-in origin-bottom-right"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-900 dark:text-white">
              Windows 11 Control Center
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">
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
                  : "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white border-slate-300/70 dark:border-slate-700"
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
                  : "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white border-slate-300/70 dark:border-slate-700"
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
                  : "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white border-slate-300/70 dark:border-slate-700"
              )}
            >
              <Eye className="w-4 h-4" />
              <div className="text-[11px] font-semibold truncate">
                Night Light
              </div>
            </button>

            <button
              type="button"
              onClick={onToggleProteusAI}
              className={clsx(
                "p-2.5 rounded-xl border text-left transition-colors cursor-pointer flex flex-col gap-1.5",
                proteusAiOpen
                  ? "bg-blue-600 text-white border-blue-600"
                  : "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white border-slate-300/70 dark:border-slate-700"
              )}
            >
              <Sparkles className="w-4 h-4" />
              <div className="text-[11px] font-semibold truncate">
                Proteus AI
              </div>
            </button>

            <button
              type="button"
              onClick={() =>
                onChangeAlignment(alignment === "center" ? "left" : "center")
              }
              className="p-2.5 rounded-xl border border-slate-300/70 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white text-left cursor-pointer flex flex-col gap-1.5"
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
              className="p-2.5 rounded-xl border border-slate-300/70 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white text-left cursor-pointer flex flex-col gap-1.5"
            >
              <Lock className="w-4 h-4 text-amber-600" />
              <div className="text-[11px] font-semibold truncate">
                Khóa máy
              </div>
            </button>
          </div>

          <div className="flex items-center gap-3 px-1">
            <Sun className="w-4 h-4 text-slate-500 shrink-0" />
            <input
              type="range"
              min={45}
              max={100}
              value={brightness}
              onChange={(e) => onChangeBrightness(Number(e.target.value))}
              aria-label="Độ sáng màn hình"
              className="flex-1 accent-blue-600 cursor-pointer"
            />
            <span className="text-[11px] font-mono text-slate-500 w-8 text-right">
              {brightness}%
            </span>
          </div>

          <div>
            <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1.5 flex items-center gap-1.5">
              <Palette className="w-3.5 h-3.5" />
              <span>Hình nền Hệ điều hành ICTU &amp; Fluent</span>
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
              className="text-xs font-semibold text-slate-600 dark:text-slate-300 hover:text-blue-600 flex items-center gap-1 cursor-pointer"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              <span>Giao diện Web</span>
            </button>
          </div>
        </div>
      )}

      {/* ─── Redesigned Unified Windows 11 Notification & Calendar Center ──── */}
      {showNotificationFlyout && (
        <Win11NotificationCalendarCenter
          onClose={() => setShowNotificationFlyout(false)}
          currentUserId={currentUserId}
          currentUserEmail={currentUserEmail}
          onNavigateHref={onNavigateHref}
          onOpenProteusAI={onToggleProteusAI}
        />
      )}

      {/* ═══════════════════════════════════════════════════════════════════════
          WINDOWS 11 24H2 BOTTOM TASKBAR — High-Contrast Frosted Mica (/95 & /90)
         ═══════════════════════════════════════════════════════════════════════ */}
      <footer
        aria-label="Windows 11 Taskbar"
        style={{ height: WIN11_TASKBAR_HEIGHT }}
        className={clsx(
          "fixed inset-x-0 bottom-0 z-[100] px-2.5 items-center select-none bg-white/95 dark:bg-slate-950/90 backdrop-blur-2xl border-t border-slate-200/90 dark:border-slate-800/90 shadow-[0_-4px_24px_rgba(2,6,23,0.22)]",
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
                  : "hover:bg-slate-200/70 dark:hover:bg-white/10"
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
                <div className="text-[11.5px] font-bold text-slate-900 dark:text-slate-100">
                  24°C · SLA 99.9%
                </div>
                <div className="text-[10px] text-emerald-600 dark:text-emerald-400 font-semibold">
                  H-P-D-I Live
                </div>
              </div>
            </button>
          </div>
        ) : null}

        {/* ─── Column 2 (Dead-Center): Start + Core OS + Running Plugins ──── */}
        <div className="flex items-center justify-center gap-1 overflow-x-auto no-scrollbar py-1">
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
                ? "bg-blue-600/15 ring-1 ring-blue-500/35"
                : "hover:bg-slate-200/70 dark:hover:bg-white/10"
            )}
          >
            <Windows11StartLogo />
          </button>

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
                : "bg-slate-100 dark:bg-slate-800/90 hover:bg-slate-200/80 dark:hover:bg-slate-800 border-slate-300/80 dark:border-slate-700 text-slate-600 dark:text-slate-300"
            )}
          >
            <Search className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
            <span className="pr-1">Tìm kiếm...</span>
          </button>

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
                : "text-slate-700 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-white/10"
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
                  : "text-sky-600 dark:text-sky-400 hover:bg-slate-200/70 dark:hover:bg-white/10"
              )}
            >
              <CloudSun className="w-[18px] h-[18px]" />
            </button>
          )}

          <div className="h-5 w-px bg-slate-300 dark:bg-slate-700 mx-1 shrink-0" />

          {coreTaskbarApps.map(renderTaskbarAppButton)}

          {runningPluginApps.length > 0 && (
            <>
              <div
                className="h-5 w-px bg-amber-500/50 mx-1 shrink-0"
                title="Phân hệ Nghiệp vụ đang mở"
              />
              {runningPluginApps.map(renderTaskbarAppButton)}
            </>
          )}
        </div>

        {/* ─── Column 3 (Right): System Tray ──────────────────────────────── */}
        <div className="flex items-center justify-end gap-1 shrink-0">
          {/* Proteus AI Dock Button (Renamed from Copilot -> Proteus!) */}
          <button
            type="button"
            onClick={() => {
              closeFlyouts();
              onToggleProteusAI();
            }}
            title="Trợ lý Điều hành Proteus AI (Z3 + RAG + HITL)"
            aria-label="Proteus AI"
            className={clsx(
              "h-[34px] px-3 rounded-lg flex items-center gap-1.5 text-xs font-bold transition-all cursor-pointer",
              proteusAiOpen
                ? "text-white shadow-sm"
                : "bg-blue-600/15 text-blue-700 dark:text-blue-300 hover:bg-blue-600/25"
            )}
            style={
              proteusAiOpen
                ? {
                    background:
                      "linear-gradient(135deg, #2563EB 0%, #7C3AED 100%)",
                  }
                : undefined
            }
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Proteus</span>
          </button>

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
                : "text-slate-700 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-white/10"
            )}
          >
            <Maximize2 className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={onSwitchToWebMode}
            title="Quay lại Giao diện Web (/launchpad)"
            className="h-[34px] px-2 rounded-lg hover:bg-slate-200/70 dark:hover:bg-white/10 text-xs font-semibold text-slate-700 dark:text-slate-200 flex items-center gap-1 cursor-pointer"
          >
            <ExternalLink className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
            <span className="hidden xl:inline">Giao diện Web</span>
          </button>

          <button
            type="button"
            onClick={() => setLang(lang === "vi" ? "en" : "vi")}
            title="Chuyển ngôn ngữ VI / EN"
            className="h-8 px-1.5 rounded-md hover:bg-slate-200/70 dark:hover:bg-white/10 text-[11px] font-bold text-slate-700 dark:text-slate-200 uppercase cursor-pointer"
          >
            {lang}
          </button>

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
                ? "bg-slate-200 dark:bg-white/15 text-slate-900 dark:text-white"
                : "text-slate-700 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-white/10"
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
                ? "bg-slate-200 dark:bg-white/15"
                : "hover:bg-slate-200/70 dark:hover:bg-white/10"
            )}
          >
            <div className="text-right leading-tight hidden sm:block">
              <div className="text-[11.5px] font-bold text-slate-900 dark:text-slate-100 tabular-nums">
                {timeStr}
              </div>
              <div className="text-[10.5px] text-slate-600 dark:text-slate-400 tabular-nums">
                {dateStr}
              </div>
            </div>
            <div className="relative">
              <Bell className="w-4 h-4 text-slate-700 dark:text-slate-200" />
              {bellUnreadCount > 0 && (
                <span className="absolute -top-1.5 -right-1.5 min-w-[15px] h-[15px] px-1 rounded-full bg-rose-600 text-white text-[9.5px] font-bold flex items-center justify-center tabular-nums">
                  {bellUnreadCount > 99 ? "99+" : bellUnreadCount}
                </span>
              )}
            </div>
          </button>

          <button
            type="button"
            onClick={onShowDesktopToggle}
            title="Show Desktop (Thu nhỏ / Khôi phục toàn bộ cửa sổ)"
            aria-label="Show Desktop"
            className="w-2 h-8 ml-0.5 rounded-sm border-l border-slate-300 dark:border-slate-700 hover:bg-blue-500/35 cursor-pointer"
          />
        </div>
      </footer>
    </>
  );
}
