// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  ClipboardCheck,
  CloudSun,
  Command,
  CornerDownLeft,
  ExternalLink,
  Lock,
  Maximize2,
  Moon,
  Search,
  ShieldCheck,
  Sparkles,
  SquareSplitHorizontal,
  StickyNote,
  Terminal,
  X,
} from "lucide-react";
import { clsx } from "clsx";
import {
  SnapZone,
  Win11AppDefinition,
  Win11WindowRect,
} from "./win11Types";
import { Win11FluentAppBadge } from "./Win11WallpaperCanvas";

// ─── 1. Windows 11 Left Slide-Over Widgets Board ─────────────────────────────

interface WidgetsBoardProps {
  open: boolean;
  apps: Win11AppDefinition[];
  pendingApprovals: number;
  runningWindowsCount: number;
  onClose: () => void;
  onLaunchApp: (appId: string) => void;
  onOpenProteusAI: () => void;
}

const STICKY_NOTE_KEY = "proteus-win11-sticky-note-v1";

export function Win11WidgetsBoard({
  open,
  apps,
  pendingApprovals,
  runningWindowsCount,
  onClose,
  onLaunchApp,
  onOpenProteusAI,
}: WidgetsBoardProps) {
  const [noteText, setNoteText] = useState(
    "• Kiểm tra đồ thị Bản sao số Layer 3\n• Duyệt đề xuất mua sắm thiết bị Lab qua HITL\n• Chạy kiểm chứng Z3 Formal Proof trên Terminal"
  );
  const [now, setNow] = useState<Date>(() => new Date());

  useEffect(() => {
    try {
      const saved = localStorage.getItem(STICKY_NOTE_KEY);
      if (saved !== null) setNoteText(saved);
    } catch {
      // Ignore storage error
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    setNow(new Date());
    const t = setInterval(() => setNow(new Date()), 15000);
    return () => clearInterval(t);
  }, [open]);

  if (!open) return null;

  const pluginApps = apps.filter((a) => a.category === "plugin");
  const timeStr = now.toLocaleTimeString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <>
      <div
        className="fixed inset-0 z-[112]"
        onMouseDown={onClose}
        aria-hidden="true"
      />
      <aside
        role="dialog"
        aria-label="Proteus OS Widgets Board"
        onMouseDown={(e) => e.stopPropagation()}
        className="fixed left-3 top-3 bottom-[56px] z-[118] w-[420px] max-w-[calc(100vw-24px)] rounded-2xl p-4 overflow-y-auto select-none bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-200/90 dark:border-slate-700/90 shadow-[0_24px_64px_rgba(2,6,23,0.45)] animate-scale-in origin-bottom-left space-y-3.5"
      >
        <div className="flex items-center justify-between">
          <div>
            <div className="text-xl font-bold text-ink tabular-nums">
              {timeStr}
            </div>
            <div className="text-[11px] text-dim">
              Bảng tiện ích Điều hành · Proteus Widgets
            </div>
          </div>
          <div className="flex items-center gap-2">
            <div className="px-2.5 py-1 rounded-full bg-sky-500/15 text-sky-700 dark:text-sky-300 text-xs font-semibold flex items-center gap-1.5">
              <CloudSun className="w-3.5 h-3.5" />
              <span>24°C · Thái Nguyên</span>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Đóng Widgets"
              className="w-7 h-7 rounded-lg flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Widget 1: H-P-D-I 4-Space Live Telemetry Bento */}
        <div className="p-3.5 rounded-2xl bg-white/80 dark:bg-slate-800/75 border border-slate-200/80 dark:border-slate-700/70 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-ink flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              <span>Nhịp đập Kiến trúc H-P-D-I</span>
            </span>
            <span className="text-[10.5px] font-mono font-semibold text-emerald-600 dark:text-emerald-400">
              SLA 99.9%
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            {[
              ["H · Human Space", "Keycloak SSO Active", "bg-blue-600"],
              ["P · Process Space", "n8n Event Bus Ready", "bg-amber-500"],
              ["D · Data & Twin", "FORCE RLS + Hasura", "bg-emerald-500"],
              ["I · Agentic AI", "Z3 Proof + HITL Gate", "bg-violet-600"],
            ].map(([title, sub, bar]) => (
              <div
                key={title}
                className="p-2.5 rounded-xl bg-slate-100/80 dark:bg-slate-900/70 border border-slate-200/60 dark:border-slate-700/60"
              >
                <div className="text-[11px] font-bold text-ink">{title}</div>
                <div className="text-[10.5px] text-dim mt-0.5 truncate">
                  {sub}
                </div>
                <div className="w-full h-1 rounded-full bg-slate-300/60 dark:bg-slate-700 mt-2 overflow-hidden">
                  <div className={clsx("h-full w-[92%] rounded-full", bar)} />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Widget 2: HITL Approval & AI Copilot Quick Card */}
        <div className="grid grid-cols-2 gap-2.5">
          <button
            type="button"
            onClick={() => {
              onLaunchApp("approvals");
              onClose();
            }}
            className="p-3.5 rounded-2xl bg-amber-500/10 hover:bg-amber-500/15 border border-amber-500/30 text-left transition-colors cursor-pointer"
          >
            <div className="flex items-center justify-between">
              <ClipboardCheck className="w-4 h-4 text-amber-600 dark:text-amber-400" />
              <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-amber-500 text-white">
                {pendingApprovals} chờ
              </span>
            </div>
            <div className="text-xs font-bold text-ink mt-2">
              Phê duyệt HITL
            </div>
            <div className="text-[10.5px] text-dim mt-0.5">
              Kiểm soát lệnh ghi AI
            </div>
          </button>

          <button
            type="button"
            onClick={() => {
              onOpenProteusAI();
              onClose();
            }}
            className="p-3.5 rounded-2xl bg-blue-600/10 hover:bg-blue-600/15 border border-blue-500/30 text-left transition-colors cursor-pointer"
          >
            <div className="flex items-center justify-between">
              <Sparkles className="w-4 h-4 text-blue-600 dark:text-blue-400" />
              <span className="text-[10px] font-mono font-semibold text-blue-600 dark:text-blue-300">
                {runningWindowsCount} cửa sổ
              </span>
            </div>
            <div className="text-xs font-bold text-ink mt-2">
              Proteus AI
            </div>
            <div className="text-[10.5px] text-dim mt-0.5">
              Trợ lý Z3 + RAG cạnh phải
            </div>
          </button>
        </div>

        {/* Widget 3: Windows Sticky Notes (Executive Scratchpad) */}
        <div className="p-3.5 rounded-2xl bg-amber-100/85 dark:bg-amber-950/45 border border-amber-300/70 dark:border-amber-700/50 space-y-2">
          <div className="flex items-center justify-between text-amber-900 dark:text-amber-200">
            <span className="text-xs font-bold flex items-center gap-1.5">
              <StickyNote className="w-3.5 h-3.5" />
              <span>Sticky Notes · Ghi chú Điều hành</span>
            </span>
            <span className="text-[10px] opacity-75">Tự động lưu</span>
          </div>
          <textarea
            rows={3}
            value={noteText}
            onChange={(e) => {
              setNoteText(e.target.value);
              try {
                localStorage.setItem(STICKY_NOTE_KEY, e.target.value);
              } catch {
                // Ignore
              }
            }}
            aria-label="Ghi chú nhanh"
            className="w-full bg-transparent text-xs text-amber-950 dark:text-amber-100 placeholder:text-amber-700/60 resize-none focus:outline-none leading-relaxed select-text"
          />
        </div>

        {/* Widget 4: Active Micro-Frontend Shortcuts */}
        {pluginApps.length > 0 && (
          <div className="p-3.5 rounded-2xl bg-white/80 dark:bg-slate-800/75 border border-slate-200/80 dark:border-slate-700/70 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-ink">
                Phân hệ Nghiệp vụ ({pluginApps.length})
              </span>
              <button
                type="button"
                onClick={() => {
                  onLaunchApp("plugins-hub");
                  onClose();
                }}
                className="text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:underline cursor-pointer"
              >
                Mở Kho Phân hệ →
              </button>
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              {pluginApps.slice(0, 6).map((pl) => (
                <button
                  key={pl.id}
                  type="button"
                  onClick={() => {
                    onLaunchApp(pl.id);
                    onClose();
                  }}
                  className="flex items-center gap-2 p-1.5 rounded-xl hover:bg-black/5 dark:hover:bg-white/10 text-left transition-colors cursor-pointer"
                >
                  <Win11FluentAppBadge app={pl} size="xs" />
                  <span className="text-[11.5px] font-medium text-ink truncate">
                    {pl.shortTitle || pl.title}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </aside>
    </>
  );
}

// ─── 2. Windows 11 PowerToys Run / Floating Command Palette (Dead-Center) ────

interface CommandPaletteProps {
  open: boolean;
  apps: Win11AppDefinition[];
  isFullscreen: boolean;
  onClose: () => void;
  onLaunchApp: (appId: string) => void;
  onRunSplitDemo: () => void;
  onToggleFullscreen: () => void;
  onToggleTheme: () => void;
  onOpenProteusAI: () => void;
  onLockScreen: () => void;
  onSwitchToWebMode: () => void;
}

interface PaletteItem {
  id: string;
  title: string;
  subtitle: string;
  badge: React.ReactNode;
  tag: string;
  action: () => void;
}

export function Win11CommandPalette({
  open,
  apps,
  isFullscreen,
  onClose,
  onLaunchApp,
  onRunSplitDemo,
  onToggleFullscreen,
  onToggleTheme,
  onOpenProteusAI,
  onLockScreen,
  onSwitchToWebMode,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
      const t = setTimeout(() => inputRef.current?.focus(), 40);
      return () => clearTimeout(t);
    }
  }, [open]);

  const allItems = useMemo<PaletteItem[]>(() => {
    const appItems: PaletteItem[] = apps.map((app) => ({
      id: `app-${app.id}`,
      title: app.title,
      subtitle: app.subtitle,
      badge: <Win11FluentAppBadge app={app} size="sm" />,
      tag: app.category === "plugin" ? "Phân hệ MFE" : "Hệ thống OS",
      action: () => onLaunchApp(app.id),
    }));

    const makeActionIcon = (bg: string, node: React.ReactNode) => (
      <div
        style={{ background: bg }}
        className="w-7 h-7 rounded-[8px] flex items-center justify-center text-white shrink-0 shadow-sm"
      >
        {node}
      </div>
    );

    const systemCommands: PaletteItem[] = [
      {
        id: "cmd-split-50",
        title: "Chia đôi Màn hình 50/50 (Snap Layout Demo)",
        subtitle: "Ghép song song Bản sao số Digital Twin & Trung tâm Phê duyệt",
        badge: makeActionIcon(
          "linear-gradient(135deg,#2563EB,#06B6D4)",
          <SquareSplitHorizontal className="w-4 h-4" />
        ),
        tag: "Lệnh Hệ thống",
        action: onRunSplitDemo,
      },
      {
        id: "cmd-fullscreen",
        title: isFullscreen
          ? "Thoát chế độ Toàn màn hình Hệ điều hành"
          : "Bật Toàn màn hình Hệ điều hành (F11 Showcase)",
        subtitle: "Ẩn thanh trình duyệt để trình chiếu Proteus OS toàn màn hình",
        badge: makeActionIcon(
          "linear-gradient(135deg,#4F46E5,#7C3AED)",
          <Maximize2 className="w-4 h-4" />
        ),
        tag: "Trình chiếu",
        action: onToggleFullscreen,
      },
      {
        id: "cmd-proteus-ai",
        title: "Mở Trợ lý Proteus AI (Ghim cạnh phải)",
        subtitle: "Trợ lý tự hành tích hợp Z3 Formal Proof & HITL",
        badge: makeActionIcon(
          "linear-gradient(135deg,#7C3AED,#EC4899)",
          <Sparkles className="w-4 h-4" />
        ),
        tag: "Agentic AI",
        action: onOpenProteusAI,
      },
      {
        id: "cmd-terminal",
        title: "Mở Proteus Terminal (Proteus Kernel CLI)",
        subtitle: "Chạy neofetch, z3-proof và kiểm tra dịch vụ lõi",
        badge: makeActionIcon(
          "linear-gradient(135deg,#1E293B,#0F172A)",
          <Terminal className="w-4 h-4" />
        ),
        tag: "Developer",
        action: () => onLaunchApp("win11-terminal"),
      },
      {
        id: "cmd-theme",
        title: "Chuyển đổi Chế độ Sáng / Tối (Mica ↔ Acrylic)",
        subtitle: "Đồng bộ tức thì trên toàn bộ cửa sổ Micro-Frontend",
        badge: makeActionIcon(
          "linear-gradient(135deg,#0284C7,#2563EB)",
          <Moon className="w-4 h-4" />
        ),
        tag: "Giao diện",
        action: onToggleTheme,
      },
      {
        id: "cmd-lock",
        title: "Khóa màn hình Proteus OS (Alt + L)",
        subtitle: "Bảo vệ phiên làm việc Keycloak Zero-Trust",
        badge: makeActionIcon(
          "linear-gradient(135deg,#D97706,#B45309)",
          <Lock className="w-4 h-4" />
        ),
        tag: "Bảo mật",
        action: onLockScreen,
      },
      {
        id: "cmd-web",
        title: "Quay về Giao diện Web Truyền thống (/launchpad)",
        subtitle: "Chuyển sang chế độ Web Workspace tiêu chuẩn",
        badge: makeActionIcon(
          "linear-gradient(135deg,#059669,#047857)",
          <ExternalLink className="w-4 h-4" />
        ),
        tag: "Chuyển chế độ",
        action: onSwitchToWebMode,
      },
    ];

    return [...systemCommands, ...appItems];
  }, [
    apps,
    isFullscreen,
    onLaunchApp,
    onRunSplitDemo,
    onToggleFullscreen,
    onToggleTheme,
    onOpenProteusAI,
    onLockScreen,
    onSwitchToWebMode,
  ]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return allItems.slice(0, 10);
    return allItems
      .filter(
        (it) =>
          it.title.toLowerCase().includes(q) ||
          it.subtitle.toLowerCase().includes(q) ||
          it.tag.toLowerCase().includes(q)
      )
      .slice(0, 12);
  }, [allItems, query]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  if (!open) return null;

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((i) => (filtered.length ? (i + 1) % filtered.length : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((i) =>
        filtered.length ? (i - 1 + filtered.length) % filtered.length : 0
      );
    } else if (e.key === "Enter" && filtered[activeIndex]) {
      e.preventDefault();
      filtered[activeIndex].action();
      onClose();
    } else if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    }
  };

  return (
    <>
      <div
        className="fixed inset-0 z-[135] bg-slate-950/25 backdrop-blur-[2px]"
        onMouseDown={onClose}
        aria-hidden="true"
      />
      {/* Dead-Center Outer Flex Positioning Wrapper */}
      <div className="fixed inset-x-0 top-[14vh] z-[140] flex justify-center px-3 pointer-events-none">
        <div
          role="dialog"
          aria-label="Proteus Command Launcher"
          onMouseDown={(e) => e.stopPropagation()}
          onKeyDown={handleKeyDown}
          className="pointer-events-auto w-[580px] max-w-full rounded-2xl overflow-hidden select-none bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-200/90 dark:border-slate-700/90 shadow-[0_28px_72px_rgba(2,6,23,0.5)] animate-scale-in"
        >
          <div className="h-12 px-4 border-b border-slate-200/80 dark:border-slate-800 flex items-center gap-3">
            <Search className="w-[18px] h-[18px] text-blue-600 dark:text-blue-400 shrink-0" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Gõ tên tính năng, phân hệ hoặc lệnh điều hành (Alt + Space)..."
              className="flex-1 bg-transparent text-sm font-medium text-ink placeholder:text-dim focus:outline-none"
            />
            <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-200/75 dark:bg-slate-800 text-[10.5px] font-mono text-dim">
              <Command className="w-3 h-3" />
              <span>Run</span>
            </span>
          </div>

          <div className="max-h-[340px] overflow-y-auto p-2 space-y-0.5">
            {filtered.map((item, idx) => {
              const active = idx === activeIndex;
              return (
                <button
                  key={item.id}
                  type="button"
                  onMouseEnter={() => setActiveIndex(idx)}
                  onClick={() => {
                    item.action();
                    onClose();
                  }}
                  className={clsx(
                    "w-full flex items-center justify-between gap-3 px-3 py-2 rounded-xl text-left transition-colors cursor-pointer",
                    active
                      ? "bg-blue-600 text-white"
                      : "text-ink hover:bg-black/5 dark:hover:bg-white/10"
                  )}
                >
                  <div className="flex items-center gap-3 min-w-0 flex-1">
                    {item.badge}
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-semibold truncate">
                        {item.title}
                      </div>
                      <div
                        className={clsx(
                          "text-[11px] truncate",
                          active ? "text-blue-100" : "text-dim"
                        )}
                      >
                        {item.subtitle}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <span
                      className={clsx(
                        "text-[10px] font-semibold px-2 py-0.5 rounded-full",
                        active
                          ? "bg-white/20 text-white"
                          : "bg-slate-200/80 dark:bg-slate-800 text-dim"
                      )}
                    >
                      {item.tag}
                    </span>
                    {active && <CornerDownLeft className="w-3.5 h-3.5" />}
                  </div>
                </button>
              );
            })}
          </div>

          <div className="h-8 px-4 bg-slate-100/90 dark:bg-slate-950/70 border-t border-slate-200/80 dark:border-slate-800 flex items-center justify-between text-[10.5px] text-dim">
            <span>↑↓ Di chuyển · Enter Thực thi · Esc Đóng</span>
            <span>Command Launcher · Proteus OS</span>
          </div>
        </div>
      </div>
    </>
  );
}

// ─── 3. Windows 11 Snap Assist Overlay (Fills Empty Opposite Half) ───────────

interface SnapAssistProps {
  targetZone: SnapZone;
  bounds: Win11WindowRect;
  candidates: Win11AppDefinition[];
  onPickApp: (appId: string, zone: SnapZone) => void;
  onDismiss: () => void;
}

export function Win11SnapAssistOverlay({
  targetZone,
  bounds,
  candidates,
  onPickApp,
  onDismiss,
}: SnapAssistProps) {
  return (
    <div
      role="region"
      aria-label="Proteus OS Snap Assist"
      style={{
        left: bounds.x,
        top: bounds.y,
        width: bounds.width,
        height: bounds.height,
      }}
      className="absolute z-[92] rounded-xl bg-slate-900/50 dark:bg-slate-950/60 backdrop-blur-xl border-2 border-dashed border-blue-400/70 p-5 flex flex-col justify-center items-center animate-fade-in"
    >
      <div className="max-w-md w-full p-4 rounded-2xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-200/90 dark:border-slate-700 shadow-2xl space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-xs font-bold text-ink flex items-center gap-1.5">
              <SquareSplitHorizontal className="w-3.5 h-3.5 text-blue-600" />
              <span>Proteus OS Snap Assist</span>
            </div>
            <div className="text-[11px] text-dim mt-0.5">
              Chọn ứng dụng để ghép vào nửa màn hình còn lại
            </div>
          </div>
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Đóng Snap Assist"
            className="w-7 h-7 rounded-lg flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2">
          {candidates.slice(0, 6).map((app) => (
            <button
              key={app.id}
              type="button"
              onClick={() => onPickApp(app.id, targetZone)}
              className="flex items-center gap-2.5 p-2.5 rounded-xl border border-slate-200/80 dark:border-slate-700/80 bg-slate-50/80 dark:bg-slate-800/80 hover:border-blue-500 hover:bg-blue-600/10 transition-all text-left cursor-pointer group"
            >
              <Win11FluentAppBadge app={app} size="sm" />
              <div className="min-w-0 flex-1">
                <div className="text-xs font-semibold text-ink truncate">
                  {app.shortTitle || app.title}
                </div>
                <div className="text-[10px] text-blue-600 dark:text-blue-400 flex items-center gap-0.5 opacity-80 group-hover:opacity-100">
                  <span>Ghép vào đây</span>
                  <ArrowRight className="w-2.5 h-2.5" />
                </div>
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
