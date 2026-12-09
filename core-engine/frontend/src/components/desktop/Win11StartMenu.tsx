// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Lock,
  LogOut,
  Pin,
  PinOff,
  Power,
  Search,
  Sparkles,
  SquareSplitHorizontal,
  XCircle,
} from "lucide-react";
import { clsx } from "clsx";
import { TaskbarAlignment, Win11AppDefinition } from "./win11Types";

interface Win11StartMenuProps {
  open: boolean;
  alignment: TaskbarAlignment;
  apps: Win11AppDefinition[];
  pinnedIds: string[];
  recentIds: string[];
  userName: string;
  userEmail: string;
  onClose: () => void;
  onLaunchApp: (appId: string) => void;
  onTogglePin: (appId: string) => void;
  onOpenCopilot: () => void;
  onRunSplitDemo: () => void;
  onLockScreen: () => void;
  onCloseAllWindows: () => void;
  onSwitchToWebMode: () => void;
  onLogout: () => void;
}

export function Win11StartMenu({
  open,
  alignment,
  apps,
  pinnedIds,
  recentIds,
  userName,
  userEmail,
  onClose,
  onLaunchApp,
  onTogglePin,
  onOpenCopilot,
  onRunSplitDemo,
  onLockScreen,
  onCloseAllWindows,
  onSwitchToWebMode,
  onLogout,
}: Win11StartMenuProps) {
  const [query, setQuery] = useState("");
  const [showAllApps, setShowAllApps] = useState(false);
  const [showPowerMenu, setShowPowerMenu] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      setShowAllApps(false);
      setShowPowerMenu(false);
      const t = setTimeout(() => inputRef.current?.focus(), 60);
      return () => clearTimeout(t);
    }
  }, [open]);

  const appMap = useMemo(() => {
    const m = new Map<string, Win11AppDefinition>();
    apps.forEach((a) => m.set(a.id, a));
    return m;
  }, [apps]);

  const pinnedApps = useMemo(() => {
    const list: Win11AppDefinition[] = [];
    pinnedIds.forEach((id) => {
      const found = appMap.get(id);
      if (found) list.push(found);
    });
    // Append any active plugins not yet explicitly unpinned/listed if list is short
    if (list.length < 12) {
      apps.forEach((a) => {
        if (a.category === "plugin" && !list.some((x) => x.id === a.id)) {
          list.push(a);
        }
      });
    }
    return list;
  }, [apps, appMap, pinnedIds]);

  const recentApps = useMemo(() => {
    const items: Win11AppDefinition[] = [];
    recentIds.forEach((id) => {
      const found = appMap.get(id);
      if (found && !items.some((x) => x.id === found.id)) {
        items.push(found);
      }
    });
    return items.slice(0, 4);
  }, [appMap, recentIds]);

  const searchResults = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return apps;
    return apps.filter(
      (a) =>
        a.title.toLowerCase().includes(q) ||
        a.subtitle.toLowerCase().includes(q) ||
        a.id.toLowerCase().includes(q)
    );
  }, [apps, query]);

  if (!open) return null;

  const userInitial = (userName || userEmail || "P").trim().charAt(0).toUpperCase();
  const isSearching = query.trim().length > 0;

  return (
    <>
      {/* Backdrop click catcher */}
      <div
        className="fixed inset-0 z-[110]"
        onMouseDown={onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-label="Windows 11 Start Menu"
        onMouseDown={(e) => e.stopPropagation()}
        className={clsx(
          "fixed bottom-[58px] z-[120] w-[620px] max-w-[calc(100vw-20px)] rounded-2xl overflow-hidden select-none",
          "bg-white/88 dark:bg-slate-900/88 backdrop-blur-2xl border border-white/50 dark:border-slate-700/80",
          "shadow-[0_28px_70px_rgba(2,6,23,0.45),0_4px_16px_rgba(2,6,23,0.2)] animate-scale-in",
          alignment === "center"
            ? "left-1/2 -translate-x-1/2 origin-bottom"
            : "left-3 origin-bottom-left"
        )}
      >
        {/* ─── Top Search Bar ───────────────────────────────────────────────── */}
        <div className="px-6 pt-5 pb-3">
          <div className="relative">
            <Search className="w-4 h-4 text-blue-600 dark:text-blue-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tìm kiếm ứng dụng, phân hệ nghiệp vụ, cài đặt..."
              className="w-full h-9 pl-10 pr-4 rounded-full text-xs font-medium bg-slate-100/90 dark:bg-slate-800/90 border border-slate-300/70 dark:border-slate-700 border-b-2 border-b-blue-600 text-ink placeholder:text-dim focus:outline-none"
            />
          </div>
        </div>

        {/* ─── Body: Pinned Grid OR All Apps / Search Results ───────────────── */}
        <div className="px-6 pb-4 max-h-[410px] overflow-y-auto">
          {isSearching || showAllApps ? (
            <div>
              <div className="flex items-center justify-between mb-2.5">
                <span className="text-xs font-bold text-ink">
                  {isSearching
                    ? `Kết quả tìm kiếm (${searchResults.length})`
                    : `Tất cả ứng dụng (${apps.length})`}
                </span>
                {!isSearching && (
                  <button
                    type="button"
                    onClick={() => setShowAllApps(false)}
                    className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-slate-200/70 dark:bg-slate-800 text-ink hover:bg-slate-300/70 dark:hover:bg-slate-700 flex items-center gap-1 cursor-pointer"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                    <span>Quay lại</span>
                  </button>
                )}
              </div>

              <div className="space-y-1">
                {searchResults.map((app) => {
                  const isPinned = pinnedIds.includes(app.id);
                  return (
                    <div
                      key={app.id}
                      className="flex items-center justify-between gap-2 px-2.5 py-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/8 transition-colors group"
                    >
                      <button
                        type="button"
                        onClick={() => {
                          onLaunchApp(app.id);
                          onClose();
                        }}
                        className="flex items-center gap-3 flex-1 min-w-0 text-left cursor-pointer"
                      >
                        <div
                          className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0"
                          style={{
                            background: app.tileBg,
                            color: app.accentColor,
                          }}
                        >
                          {app.icon}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-semibold text-ink truncate">
                            {app.title}
                          </div>
                          <div className="text-[11px] text-dim truncate">
                            {app.subtitle}
                          </div>
                        </div>
                      </button>

                      <button
                        type="button"
                        onClick={() => onTogglePin(app.id)}
                        title={
                          isPinned ? "Bỏ ghim khỏi Start/Taskbar" : "Ghim vào Start/Taskbar"
                        }
                        className="p-1.5 rounded-lg text-dim hover:text-blue-600 hover:bg-blue-500/10 opacity-75 group-hover:opacity-100 cursor-pointer"
                      >
                        {isPinned ? (
                          <PinOff className="w-3.5 h-3.5" />
                        ) : (
                          <Pin className="w-3.5 h-3.5" />
                        )}
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <>
              {/* Pinned Apps Section */}
              <div className="flex items-center justify-between mb-2.5">
                <span className="text-xs font-bold text-ink">Đã ghim</span>
                <button
                  type="button"
                  onClick={() => setShowAllApps(true)}
                  className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-slate-200/75 dark:bg-slate-800/90 text-ink hover:bg-slate-300/70 dark:hover:bg-slate-700 flex items-center gap-1 cursor-pointer transition-colors"
                >
                  <span>Tất cả ứng dụng</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="grid grid-cols-4 sm:grid-cols-6 gap-1.5">
                {pinnedApps.slice(0, 18).map((app) => (
                  <button
                    key={app.id}
                    type="button"
                    onClick={() => {
                      onLaunchApp(app.id);
                      onClose();
                    }}
                    className="relative flex flex-col items-center justify-start gap-1.5 py-2.5 px-1.5 rounded-xl hover:bg-black/6 dark:hover:bg-white/8 active:scale-95 transition-all cursor-pointer group"
                  >
                    <div
                      className="w-10 h-10 rounded-xl flex items-center justify-center shadow-xs transition-transform group-hover:-translate-y-0.5"
                      style={{
                        background: app.tileBg,
                        color: app.accentColor,
                      }}
                    >
                      {app.icon}
                    </div>
                    <span className="text-[11px] font-medium text-ink text-center leading-tight line-clamp-2 w-full">
                      {app.shortTitle || app.title}
                    </span>
                    {typeof app.badgeCount === "number" && app.badgeCount > 0 && (
                      <span className="absolute top-1.5 right-2.5 min-w-[16px] h-4 px-1 rounded-full bg-amber-500 text-white text-[10px] font-bold flex items-center justify-center">
                        {app.badgeCount > 99 ? "99+" : app.badgeCount}
                      </span>
                    )}
                  </button>
                ))}
              </div>

              {/* Recommended / Quick Multitasking Actions */}
              <div className="mt-5 pt-3.5 border-t border-slate-200/70 dark:border-slate-700/60">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-bold text-ink">
                    Đề xuất & Tác vụ nhanh
                  </span>
                  <span className="text-[10.5px] text-dim">
                    Windows 11 Productivity
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      onRunSplitDemo();
                      onClose();
                    }}
                    className="flex items-center gap-2.5 p-2 rounded-xl hover:bg-blue-500/10 border border-transparent hover:border-blue-500/25 transition-all text-left cursor-pointer"
                  >
                    <div className="w-8 h-8 rounded-lg bg-blue-600/15 text-blue-600 dark:text-blue-400 flex items-center justify-center shrink-0">
                      <SquareSplitHorizontal className="w-4 h-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-ink truncate">
                        Chia đôi 50/50: Bản sao số + Phê duyệt
                      </div>
                      <div className="text-[10.5px] text-dim truncate">
                        Mở ngay bố cục đa nhiệm Snap Layout
                      </div>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      onOpenCopilot();
                      onClose();
                    }}
                    className="flex items-center gap-2.5 p-2 rounded-xl hover:bg-violet-500/10 border border-transparent hover:border-violet-500/25 transition-all text-left cursor-pointer"
                  >
                    <div className="w-8 h-8 rounded-lg bg-violet-600/15 text-violet-600 dark:text-violet-400 flex items-center justify-center shrink-0">
                      <Sparkles className="w-4 h-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-ink truncate">
                        Mở Proteus Copilot AI (Cạnh phải)
                      </div>
                      <div className="text-[10.5px] text-dim truncate">
                        Z3 Formal Proof + RAG + HITL
                      </div>
                    </div>
                  </button>

                  {recentApps.slice(0, 2).map((app) => (
                    <button
                      key={app.id}
                      type="button"
                      onClick={() => {
                        onLaunchApp(app.id);
                        onClose();
                      }}
                      className="flex items-center gap-2.5 p-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/8 transition-colors text-left cursor-pointer"
                    >
                      <div
                        className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0"
                        style={{
                          background: app.tileBg,
                          color: app.accentColor,
                        }}
                      >
                        {app.icon}
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-ink truncate">
                          {app.title}
                        </div>
                        <div className="text-[10.5px] text-dim truncate">
                          Vừa mở gần đây
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>

        {/* ─── Bottom User Profile & Power Bar ──────────────────────────────── */}
        <div className="h-14 px-6 bg-slate-200/65 dark:bg-slate-950/65 border-t border-slate-300/60 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-full bg-blue-600 text-white text-xs font-bold flex items-center justify-center shrink-0">
              {userInitial}
            </div>
            <div className="min-w-0">
              <div className="text-xs font-semibold text-ink truncate">
                {userName}
              </div>
              <div className="text-[10.5px] text-dim truncate">
                {userEmail || "Keycloak Zero-Trust SSO"}
              </div>
            </div>
          </div>

          <div className="relative flex items-center gap-1.5">
            <button
              type="button"
              onClick={onSwitchToWebMode}
              title="Quay về Giao diện Web truyền thống (/launchpad)"
              className="px-2.5 py-1.5 rounded-lg text-[11.5px] font-semibold bg-white/80 dark:bg-slate-800 border border-slate-300/70 dark:border-slate-700 text-ink hover:border-blue-500 flex items-center gap-1.5 cursor-pointer transition-colors"
            >
              <ExternalLink className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
              <span className="hidden sm:inline">Giao diện Web</span>
            </button>

            <button
              type="button"
              onClick={() => setShowPowerMenu((v) => !v)}
              aria-label="Nguồn và Phiên làm việc"
              title="Khóa màn hình / Đăng xuất"
              className="w-8 h-8 rounded-lg flex items-center justify-center text-ink hover:bg-black/8 dark:hover:bg-white/10 cursor-pointer transition-colors"
            >
              <Power className="w-4 h-4" />
            </button>

            {showPowerMenu && (
              <div className="absolute right-0 bottom-11 w-52 p-1.5 rounded-xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-xl border border-slate-300/80 dark:border-slate-700 shadow-xl z-30">
                <button
                  type="button"
                  onClick={() => {
                    setShowPowerMenu(false);
                    onClose();
                    onLockScreen();
                  }}
                  className="w-full px-3 py-2 rounded-lg text-xs font-medium text-ink hover:bg-black/6 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                >
                  <Lock className="w-3.5 h-3.5 text-blue-600" />
                  <span>Khóa màn hình (Alt + L)</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setShowPowerMenu(false);
                    onCloseAllWindows();
                  }}
                  className="w-full px-3 py-2 rounded-lg text-xs font-medium text-ink hover:bg-black/6 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                >
                  <XCircle className="w-3.5 h-3.5 text-amber-600" />
                  <span>Đóng tất cả cửa sổ</span>
                </button>
                <div className="my-1 h-px bg-slate-200 dark:bg-slate-800" />
                <button
                  type="button"
                  onClick={() => {
                    setShowPowerMenu(false);
                    onLogout();
                  }}
                  className="w-full px-3 py-2 rounded-lg text-xs font-medium text-rose-600 hover:bg-rose-500/10 flex items-center gap-2.5 cursor-pointer"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span>Đăng xuất SSO</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
