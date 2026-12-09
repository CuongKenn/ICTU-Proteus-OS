// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Bell,
  Columns2,
  ExternalLink,
  Layers,
  Lock,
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
  copilotOpen: boolean;
  wallpaperId: string;
  bellUnreadCount: number;
  currentUserId: string | null;
  currentUserEmail: string | null;
  onToggleStart: () => void;
  onLaunchOrToggleApp: (appId: string) => void;
  onFocusWindow: (instanceId: string) => void;
  onCloseWindow: (instanceId: string) => void;
  onSnapWindow: (instanceId: string, zone: SnapZone) => void;
  onSwitchDesktop: (desktop: VirtualDesktopId) => void;
  onToggleCopilot: () => void;
  onChangeAlignment: (align: TaskbarAlignment) => void;
  onSelectWallpaper: (id: string) => void;
  onShowDesktopToggle: () => void;
  onRunSplitDemo: () => void;
  onLockScreen: () => void;
  onOpenSettingsApp: () => void;
  onSwitchToWebMode: () => void;
  onFetchNotifications: () => void;
}

function Windows11StartLogo() {
  return (
    <svg
      width="20"
      height="20"
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <rect x="2.5" y="2.5" width="8.5" height="8.5" rx="1.6" fill="#3B82F6" />
      <rect x="13" y="2.5" width="8.5" height="8.5" rx="1.6" fill="#2563EB" />
      <rect x="2.5" y="13" width="8.5" height="8.5" rx="1.6" fill="#2563EB" />
      <rect x="13" y="13" width="8.5" height="8.5" rx="1.6" fill="#1D4ED8" />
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
  copilotOpen,
  wallpaperId,
  bellUnreadCount,
  currentUserId,
  currentUserEmail,
  onToggleStart,
  onLaunchOrToggleApp,
  onFocusWindow,
  onCloseWindow,
  onSnapWindow,
  onSwitchDesktop,
  onToggleCopilot,
  onChangeAlignment,
  onSelectWallpaper,
  onShowDesktopToggle,
  onRunSplitDemo,
  onLockScreen,
  onOpenSettingsApp,
  onSwitchToWebMode,
  onFetchNotifications,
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

  const taskbarApps = useMemo(() => {
    const appMap = new Map<string, Win11AppDefinition>();
    apps.forEach((a) => appMap.set(a.id, a));

    const ordered: Win11AppDefinition[] = [];
    pinnedIds.forEach((id) => {
      const found = appMap.get(id);
      if (found && !ordered.some((x) => x.id === found.id)) {
        ordered.push(found);
      }
    });

    // Also include any running app on active virtual desktop that isn't pinned
    desktopWindows.forEach((w) => {
      const found = appMap.get(w.appId);
      if (found && !ordered.some((x) => x.id === found.id)) {
        ordered.push(found);
      }
    });

    return ordered;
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

  return (
    <>
      {(showTaskView || showQuickSettings || showNotificationFlyout) && (
        <div
          className="fixed inset-0 z-[105]"
          onMouseDown={closeFlyouts}
          aria-hidden="true"
        />
      )}

      {/* ─── Task View / Virtual Desktops Switcher Flyout ─────────────────── */}
      {showTaskView && (
        <div
          onMouseDown={(e) => e.stopPropagation()}
          className={clsx(
            "fixed bottom-[58px] z-[115] p-3.5 rounded-2xl bg-white/90 dark:bg-slate-900/90 backdrop-blur-2xl border border-white/50 dark:border-slate-700/80 shadow-2xl select-none",
            alignment === "center"
              ? "left-1/2 -translate-x-1/2"
              : "left-3"
          )}
        >
          <div className="text-[11px] font-semibold text-dim mb-2 flex items-center justify-between gap-6">
            <span>Windows 11 Virtual Desktops (Task View)</span>
            <button
              type="button"
              onClick={() => {
                onRunSplitDemo();
                setShowTaskView(false);
              }}
              className="text-blue-600 dark:text-blue-400 hover:underline flex items-center gap-1 cursor-pointer"
            >
              <SquareSplitHorizontal className="w-3 h-3" />
              <span>Chia đôi 50/50</span>
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2.5 w-[340px] max-w-[88vw]">
            {(
              [
                [1, "Desktop 1 · Tác nghiệp"],
                [2, "Desktop 2 · Bản sao số & BI"],
              ] as const
            ).map(([deskId, label]) => {
              const count = windows.filter((w) => w.desktopId === deskId).length;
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
                      ? "border-blue-600 bg-blue-600/10 ring-2 ring-blue-500/20"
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
      )}

      {/* ─── Windows 11 Quick Settings Flyout (Bottom-Right) ──────────────── */}
      {showQuickSettings && (
        <div
          role="dialog"
          aria-label="Windows 11 Quick Settings"
          onMouseDown={(e) => e.stopPropagation()}
          className="fixed right-3 bottom-[58px] z-[115] w-[340px] max-w-[calc(100vw-24px)] p-4 rounded-2xl bg-white/92 dark:bg-slate-900/92 backdrop-blur-2xl border border-white/50 dark:border-slate-700/80 shadow-2xl select-none space-y-3.5"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-ink">
              Cài đặt nhanh (Quick Settings)
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-emerald-500/12 text-emerald-700 dark:text-emerald-300">
              <ShieldCheck className="w-3 h-3" />
              Zero-Trust RLS
            </span>
          </div>

          {/* Tile Toggles */}
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              className={clsx(
                "p-2.5 rounded-xl border text-left transition-colors cursor-pointer flex items-center gap-2.5",
                theme === "dark"
                  ? "bg-blue-600 text-white border-blue-600"
                  : "bg-slate-100 dark:bg-slate-800 text-ink border-slate-300/70 dark:border-slate-700"
              )}
            >
              {theme === "dark" ? (
                <Moon className="w-4 h-4 shrink-0" />
              ) : (
                <Sun className="w-4 h-4 shrink-0" />
              )}
              <div className="min-w-0">
                <div className="text-xs font-semibold truncate">
                  {theme === "dark" ? "Dark Acrylic" : "Light Mica"}
                </div>
                <div className="text-[10px] opacity-80">Giao diện</div>
              </div>
            </button>

            <button
              type="button"
              onClick={onToggleCopilot}
              className={clsx(
                "p-2.5 rounded-xl border text-left transition-colors cursor-pointer flex items-center gap-2.5",
                copilotOpen
                  ? "bg-blue-600 text-white border-blue-600"
                  : "bg-slate-100 dark:bg-slate-800 text-ink border-slate-300/70 dark:border-slate-700"
              )}
            >
              <Sparkles className="w-4 h-4 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold truncate">Copilot AI</div>
                <div className="text-[10px] opacity-80">
                  {copilotOpen ? "Đang ghim" : "Đang ẩn"}
                </div>
              </div>
            </button>

            <button
              type="button"
              onClick={() =>
                onChangeAlignment(alignment === "center" ? "left" : "center")
              }
              className="p-2.5 rounded-xl border border-slate-300/70 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 text-ink text-left cursor-pointer flex items-center gap-2.5"
            >
              <Columns2 className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold truncate">Taskbar</div>
                <div className="text-[10px] text-dim">
                  {alignment === "center" ? "Chính giữa" : "Căn trái"}
                </div>
              </div>
            </button>

            <button
              type="button"
              onClick={() => {
                setShowQuickSettings(false);
                onLockScreen();
              }}
              className="p-2.5 rounded-xl border border-slate-300/70 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 text-ink text-left cursor-pointer flex items-center gap-2.5"
            >
              <Lock className="w-4 h-4 text-amber-600 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold truncate">Khóa máy</div>
                <div className="text-[10px] text-dim">Win11 Lock</div>
              </div>
            </button>
          </div>

          {/* Instant Wallpaper Swatches */}
          <div>
            <div className="text-[11px] font-semibold text-dim mb-1.5 flex items-center gap-1.5">
              <Palette className="w-3.5 h-3.5" />
              <span>Hình nền Windows 11</span>
            </div>
            <div className="grid grid-cols-5 gap-1.5">
              {WIN11_WALLPAPERS.map((wp) => (
                <button
                  key={wp.id}
                  type="button"
                  title={wp.name}
                  onClick={() => onSelectWallpaper(wp.id)}
                  style={{ background: wp.previewCss }}
                  className={clsx(
                    "h-9 rounded-lg border transition-transform cursor-pointer",
                    wallpaperId === wp.id
                      ? "border-blue-600 ring-2 ring-blue-500/40 scale-105"
                      : "border-black/15 hover:scale-105"
                  )}
                />
              ))}
            </div>
          </div>

          {/* Footer Shortcuts */}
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
              <span>Mở Settings đầy đủ</span>
            </button>
            <button
              type="button"
              onClick={onSwitchToWebMode}
              className="text-xs font-semibold text-ink-soft hover:text-ink flex items-center gap-1 cursor-pointer"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              <span>Chế độ Web</span>
            </button>
          </div>
        </div>
      )}

      {/* ─── Windows 11 Notification & Calendar Flyout (Bottom-Right) ─────── */}
      {showNotificationFlyout && (
        <div
          onMouseDown={(e) => e.stopPropagation()}
          className="fixed right-3 bottom-[58px] z-[115] max-w-[calc(100vw-24px)]"
        >
          <NotificationPanel
            onClose={() => setShowNotificationFlyout(false)}
            currentUserId={currentUserId}
            currentUserEmail={currentUserEmail}
          />
        </div>
      )}

      {/* ═══════════════════════════════════════════════════════════════════════
          WINDOWS 11 BOTTOM TASKBAR (48px Acrylic)
         ═══════════════════════════════════════════════════════════════════════ */}
      <footer
        aria-label="Windows 11 Taskbar"
        style={{ height: WIN11_TASKBAR_HEIGHT }}
        className="fixed inset-x-0 bottom-0 z-[100] px-2.5 flex items-center justify-between select-none bg-white/84 dark:bg-slate-950/84 backdrop-blur-2xl border-t border-slate-300/70 dark:border-slate-800/90"
      >
        {/* Left balance spacer when centered */}
        {alignment === "center" ? (
          <div className="hidden lg:flex items-center gap-2 min-w-[190px]">
            <button
              type="button"
              onClick={onSwitchToWebMode}
              title="Quay lại Giao diện Web truyền thống (/launchpad)"
              className="h-8 px-2.5 rounded-lg hover:bg-black/6 dark:hover:bg-white/10 text-xs font-medium text-ink-soft hover:text-ink flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <ExternalLink className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
              <span>Giao diện Web</span>
            </button>
          </div>
        ) : null}

        {/* ─── Center (or Left) App Strip ───────────────────────────────────── */}
        <div className="flex items-center gap-1 overflow-x-auto no-scrollbar py-1">
          {/* Start Button */}
          <button
            type="button"
            onClick={() => {
              closeFlyouts();
              onToggleStart();
            }}
            aria-label="Start"
            title="Start (Proteus Windows 11)"
            className={clsx(
              "w-10 h-10 rounded-lg flex items-center justify-center transition-all active:scale-90 cursor-pointer shrink-0",
              startOpen
                ? "bg-blue-600/15 ring-1 ring-blue-500/30"
                : "hover:bg-black/7 dark:hover:bg-white/10"
            )}
          >
            <Windows11StartLogo />
          </button>

          {/* Taskbar Search Pill */}
          <button
            type="button"
            onClick={() => {
              closeFlyouts();
              if (!startOpen) onToggleStart();
            }}
            aria-label="Tìm kiếm phân hệ"
            className="hidden sm:flex items-center gap-2 h-8 px-3 mx-0.5 rounded-full bg-slate-200/75 dark:bg-slate-800/85 hover:bg-slate-200 dark:hover:bg-slate-800 border border-slate-300/60 dark:border-slate-700/70 text-xs text-dim transition-colors cursor-pointer shrink-0"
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
                : "text-ink-soft hover:bg-black/7 dark:hover:bg-white/10"
            )}
          >
            <Layers className="w-[18px] h-[18px]" />
            <span className="absolute bottom-1 right-1.5 text-[9px] font-bold text-blue-600 dark:text-blue-400">
              {activeDesktop}
            </span>
          </button>

          <div className="h-5 w-px bg-slate-300/70 dark:bg-slate-700/70 mx-1 shrink-0" />

          {/* Pinned & Active Application Icons */}
          {taskbarApps.map((app) => {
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
                  title={app.title}
                  aria-label={app.title}
                  className={clsx(
                    "relative w-10 h-10 rounded-lg flex items-center justify-center transition-all active:scale-90 cursor-pointer",
                    isActiveFocused
                      ? "bg-black/8 dark:bg-white/14 shadow-2xs"
                      : "hover:bg-black/6 dark:hover:bg-white/10"
                  )}
                >
                  <span
                    className="w-6 h-6 rounded-md flex items-center justify-center"
                    style={{
                      background: app.tileBg,
                      color: app.accentColor,
                    }}
                  >
                    {app.icon}
                  </span>

                  {/* Badge count (e.g. Pending Approvals) */}
                  {typeof app.badgeCount === "number" && app.badgeCount > 0 && (
                    <span className="absolute top-1 right-1 min-w-[14px] h-3.5 px-1 rounded-full bg-amber-500 text-white text-[9px] font-bold flex items-center justify-center">
                      {app.badgeCount > 9 ? "9+" : app.badgeCount}
                    </span>
                  )}

                  {/* Windows 11 Signature Running Indicator Pill */}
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

                {/* Hover Window Preview Card for Running Apps */}
                {hoveredAppId === app.id && appWin && (
                  <div className="hidden md:block absolute bottom-11 left-1/2 -translate-x-1/2 pb-1.5 z-[130]">
                    <div className="w-52 p-2.5 rounded-xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-xl border border-slate-300/80 dark:border-slate-700 shadow-xl">
                      <div className="flex items-center justify-between gap-1.5 mb-2">
                        <button
                          type="button"
                          onClick={() => onFocusWindow(appWin.instanceId)}
                          className="text-[11.5px] font-semibold text-ink truncate text-left flex-1 hover:text-blue-600 cursor-pointer"
                        >
                          {appWin.title}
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
          })}
        </div>

        {/* ─── Right System Tray ────────────────────────────────────────────── */}
        <div className="flex items-center gap-1 shrink-0">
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
              "h-9 px-2.5 rounded-lg flex items-center gap-1.5 text-xs font-semibold transition-all cursor-pointer",
              copilotOpen
                ? "bg-blue-600 text-white shadow-xs"
                : "bg-blue-600/10 text-blue-700 dark:text-blue-300 hover:bg-blue-600/20"
            )}
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Copilot</span>
          </button>

          {/* Compact Web Switcher on smaller viewports */}
          <button
            type="button"
            onClick={onSwitchToWebMode}
            title="Quay lại Giao diện Web (/launchpad)"
            className={clsx(
              "h-9 px-2 rounded-lg hover:bg-black/6 dark:hover:bg-white/10 text-xs font-semibold text-ink-soft cursor-pointer",
              alignment === "center" ? "lg:hidden flex items-center gap-1" : "flex items-center gap-1"
            )}
          >
            <ExternalLink className="w-3.5 h-3.5 text-blue-600" />
            <span className="hidden md:inline">Web</span>
          </button>

          {/* Language Toggle (VI / EN) */}
          <button
            type="button"
            onClick={() => setLang(lang === "vi" ? "en" : "vi")}
            title="Chuyển ngôn ngữ VI / EN"
            className="h-8 px-2 rounded-md hover:bg-black/6 dark:hover:bg-white/10 text-[11px] font-bold text-ink-soft uppercase cursor-pointer"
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
            title="Quick Settings (Giao diện, Hình nền, RLS)"
            className={clsx(
              "h-9 px-2 rounded-lg flex items-center gap-1.5 transition-colors cursor-pointer",
              showQuickSettings
                ? "bg-black/10 dark:bg-white/15 text-ink"
                : "text-ink-soft hover:bg-black/6 dark:hover:bg-white/10"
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
                : "hover:bg-black/6 dark:hover:bg-white/10"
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
            className="w-2 h-8 ml-0.5 rounded-xs border-l border-slate-300/70 dark:border-slate-700/80 hover:bg-blue-500/30 cursor-pointer"
          />
        </div>
      </footer>
    </>
  );
}
