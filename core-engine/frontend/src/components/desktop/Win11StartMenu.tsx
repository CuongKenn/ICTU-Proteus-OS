// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Blocks,
  ExternalLink,
  Layers,
  Lock,
  LogOut,
  Maximize2,
  Pin,
  PinOff,
  Power,
  Search,
  Sparkles,
  SquareSplitHorizontal,
  Terminal,
  XCircle,
} from "lucide-react";
import { clsx } from "clsx";
import {
  PLUGIN_DOMAIN_LABELS,
  PluginDomainGroup,
  TaskbarAlignment,
  Win11AppDefinition,
} from "./win11Types";
import { Win11FluentAppBadge } from "./Win11WallpaperCanvas";

interface Win11StartMenuProps {
  open: boolean;
  alignment: TaskbarAlignment;
  apps: Win11AppDefinition[];
  pinnedIds: string[];
  recentIds: string[];
  userName: string;
  userEmail: string;
  isFullscreen: boolean;
  onClose: () => void;
  onLaunchApp: (appId: string) => void;
  onTogglePin: (appId: string) => void;
  onOpenProteusAI: () => void;
  onRunSplitDemo: () => void;
  onToggleFullscreen: () => void;
  onLockScreen: () => void;
  onCloseAllWindows: () => void;
  onSwitchToWebMode: () => void;
  onLogout: () => void;
}

type StartSectionTab = "core" | "plugins" | "all";

export function Win11StartMenu({
  open,
  alignment,
  apps,
  pinnedIds,
  recentIds,
  userName,
  userEmail,
  isFullscreen,
  onClose,
  onLaunchApp,
  onTogglePin,
  onOpenProteusAI,
  onRunSplitDemo,
  onToggleFullscreen,
  onLockScreen,
  onCloseAllWindows,
  onSwitchToWebMode,
  onLogout,
}: Win11StartMenuProps) {
  const [query, setQuery] = useState("");
  const [sectionTab, setSectionTab] = useState<StartSectionTab>("core");
  const [showPowerMenu, setShowPowerMenu] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      setSectionTab("core");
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

  // Core System, Collaboration & Utility Apps ONLY (strictly separated from Business Plugins!)
  const coreApps = useMemo(
    () => apps.filter((a) => a.category !== "plugin"),
    [apps]
  );

  // Installed Business Plugins ONLY
  const pluginApps = useMemo(
    () => apps.filter((a) => a.category === "plugin"),
    [apps]
  );

  const groupedPlugins = useMemo(() => {
    const order: PluginDomainGroup[] = [
      "operations",
      "finance",
      "hr",
      "it_asset",
      "analytics",
    ];
    return order
      .map((dom) => ({
        domain: dom,
        label: PLUGIN_DOMAIN_LABELS[dom],
        items: pluginApps.filter(
          (a) => (a.pluginDomain || "operations") === dom
        ),
      }))
      .filter((g) => g.items.length > 0);
  }, [pluginApps]);

  const recentApps = useMemo(() => {
    const items: Win11AppDefinition[] = [];
    recentIds.forEach((id) => {
      const found = appMap.get(id);
      if (found && !items.some((x) => x.id === found.id)) {
        items.push(found);
      }
    });
    return items.slice(0, 2);
  }, [appMap, recentIds]);

  const searchResults = useMemo(() => {
    const q = query.trim().toLowerCase();
    const sorted = [...apps].sort((a, b) =>
      a.title.localeCompare(b.title, "vi")
    );
    if (!q) return sorted;
    return sorted.filter(
      (a) =>
        a.title.toLowerCase().includes(q) ||
        a.subtitle.toLowerCase().includes(q) ||
        a.id.toLowerCase().includes(q)
    );
  }, [apps, query]);

  if (!open) return null;

  const userInitial = (userName || userEmail || "P")
    .trim()
    .charAt(0)
    .toUpperCase();
  const isSearching = query.trim().length > 0;

  return (
    <>
      <div
        className="fixed inset-0 z-[110]"
        onMouseDown={onClose}
        aria-hidden="true"
      />

      {/* Outer Flex Positioning Wrapper: guarantees 100% dead-center alignment without CSS animation transform conflicts! */}
      <div
        className={clsx(
          "fixed inset-x-0 bottom-[56px] z-[120] flex px-3 pointer-events-none",
          alignment === "center" ? "justify-center" : "justify-start"
        )}
      >
        <div
          role="dialog"
          aria-label="Proteus OS Start Menu"
          onMouseDown={(e) => e.stopPropagation()}
          className={clsx(
            "pointer-events-auto w-[648px] max-w-full rounded-2xl overflow-hidden select-none",
            "bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-200/90 dark:border-slate-700/90",
            "shadow-[0_32px_78px_rgba(2,6,23,0.52),0_4px_16px_rgba(2,6,23,0.22)] animate-scale-in",
            alignment === "center" ? "origin-bottom" : "origin-bottom-left"
          )}
        >
          {/* ─── Top Search Bar + Clean 3-Way Segmented Tabs ──────────────── */}
          <div className="px-6 pt-5 pb-3 space-y-3 border-b border-slate-200/70 dark:border-slate-800/80">
            <div className="relative">
              <Search className="w-4 h-4 text-blue-600 dark:text-blue-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Tìm kiếm tính năng hệ thống, phân hệ nghiệp vụ, công cụ..."
                className="w-full h-10 pl-10 pr-4 rounded-full text-xs font-medium bg-slate-100/95 dark:bg-slate-800/95 border border-slate-300/75 dark:border-slate-700 border-b-2 border-b-blue-600 text-ink placeholder:text-dim focus:outline-none"
              />
            </div>

            {!isSearching && (
              <div className="flex items-center justify-between gap-2">
                <div className="inline-flex items-center p-1 rounded-xl bg-slate-200/75 dark:bg-slate-800/90 border border-slate-300/50 dark:border-slate-700/70">
                  <button
                    type="button"
                    onClick={() => setSectionTab("core")}
                    className={clsx(
                      "px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all cursor-pointer",
                      sectionTab === "core"
                        ? "bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm"
                        : "text-ink-soft hover:text-ink"
                    )}
                  >
                    <Layers className="w-3.5 h-3.5" />
                    <span>Hệ thống & Cộng tác ({coreApps.length})</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setSectionTab("plugins")}
                    className={clsx(
                      "px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all cursor-pointer",
                      sectionTab === "plugins"
                        ? "bg-white dark:bg-slate-900 text-amber-600 dark:text-amber-400 shadow-sm"
                        : "text-ink-soft hover:text-ink"
                    )}
                  >
                    <Blocks className="w-3.5 h-3.5" />
                    <span>Phân hệ Nghiệp vụ ({pluginApps.length})</span>
                  </button>
                </div>

                <button
                  type="button"
                  onClick={() =>
                    setSectionTab((cur) => (cur === "all" ? "core" : "all"))
                  }
                  className={clsx(
                    "px-3 py-1.5 rounded-lg text-[11.5px] font-semibold transition-colors cursor-pointer",
                    sectionTab === "all"
                      ? "bg-blue-600 text-white"
                      : "bg-slate-200/70 dark:bg-slate-800 text-ink-soft hover:text-ink"
                  )}
                >
                  {sectionTab === "all" ? "Đóng A–Z" : "Danh mục A–Z"}
                </button>
              </div>
            )}
          </div>

          {/* ─── Body Content ─────────────────────────────────────────────── */}
          <div className="px-6 py-4 max-h-[395px] overflow-y-auto">
            {isSearching || sectionTab === "all" ? (
              <div className="space-y-1">
                <div className="text-[11px] font-bold text-dim uppercase tracking-wider mb-2">
                  {isSearching
                    ? `Kết quả tìm kiếm (${searchResults.length})`
                    : `Toàn bộ danh mục A–Z (${searchResults.length})`}
                </div>
                {searchResults.map((app) => {
                  const isPinned = pinnedIds.includes(app.id);
                  const isPlugin = app.category === "plugin";
                  return (
                    <div
                      key={app.id}
                      className="flex items-center justify-between gap-2 px-2.5 py-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/10 transition-colors group"
                    >
                      <button
                        type="button"
                        onClick={() => {
                          onLaunchApp(app.id);
                          onClose();
                        }}
                        className="flex items-center gap-3 flex-1 min-w-0 text-left cursor-pointer"
                      >
                        <Win11FluentAppBadge app={app} size="sm" />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-semibold text-ink truncate">
                              {app.title}
                            </span>
                            <span
                              className={clsx(
                                "text-[10px] font-semibold px-1.5 py-0.5 rounded shrink-0",
                                isPlugin
                                  ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                                  : "bg-blue-500/15 text-blue-700 dark:text-blue-300"
                              )}
                            >
                              {isPlugin ? "Phân hệ MFE" : "Hệ thống"}
                            </span>
                          </div>
                          <div className="text-[11px] text-dim truncate">
                            {app.subtitle}
                          </div>
                        </div>
                      </button>

                      {!isPlugin && (
                        <button
                          type="button"
                          onClick={() => onTogglePin(app.id)}
                          title={
                            isPinned
                              ? "Bỏ ghim khỏi Taskbar"
                              : "Ghim vào Taskbar"
                          }
                          className="p-1.5 rounded-lg text-dim hover:text-blue-600 hover:bg-blue-500/10 opacity-75 group-hover:opacity-100 cursor-pointer"
                        >
                          {isPinned ? (
                            <PinOff className="w-3.5 h-3.5" />
                          ) : (
                            <Pin className="w-3.5 h-3.5" />
                          )}
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            ) : sectionTab === "plugins" ? (
              /* ─── TAB 2: Dedicated Business Plugins Grouped by Domain ──── */
              <div className="space-y-4">
                {pluginApps.length === 0 ? (
                  <div className="py-10 text-center space-y-2">
                    <Blocks className="w-10 h-10 text-dim/50 mx-auto" />
                    <div className="text-xs font-bold text-ink">
                      Chưa có Phân hệ Nghiệp vụ nào đang kích hoạt
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        onLaunchApp("marketplace");
                        onClose();
                      }}
                      className="px-3.5 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-semibold cursor-pointer"
                    >
                      Mở Marketplace để cài đặt
                    </button>
                  </div>
                ) : (
                  groupedPlugins.map((grp) => (
                    <div key={grp.domain} className="space-y-1.5">
                      <div className="flex items-center justify-between px-1">
                        <span className="text-[11px] font-bold text-dim uppercase tracking-wider">
                          {grp.label}
                        </span>
                        <span className="text-[10.5px] font-mono text-dim">
                          {grp.items.length} phân hệ
                        </span>
                      </div>
                      <div className="grid grid-cols-3 sm:grid-cols-4 gap-1.5">
                        {grp.items.map((app) => (
                          <button
                            key={app.id}
                            type="button"
                            onClick={() => {
                              onLaunchApp(app.id);
                              onClose();
                            }}
                            className="flex flex-col items-center justify-start gap-1.5 py-2.5 px-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/10 active:scale-95 transition-all cursor-pointer group"
                          >
                            <Win11FluentAppBadge
                              app={app}
                              size="md"
                              className="transition-transform group-hover:-translate-y-0.5"
                            />
                            <span className="text-[11px] font-medium text-ink text-center leading-tight line-clamp-2 w-full">
                              {app.shortTitle || app.title}
                            </span>
                          </button>
                        ))}
                      </div>
                    </div>
                  ))
                )}
              </div>
            ) : (
              /* ─── TAB 1: Strictly Core Platform & Collaboration Apps ───── */
              <>
                <div className="grid grid-cols-4 sm:grid-cols-6 gap-1.5">
                  {coreApps.map((app) => (
                    <button
                      key={app.id}
                      type="button"
                      onClick={() => {
                        onLaunchApp(app.id);
                        onClose();
                      }}
                      className="relative flex flex-col items-center justify-start gap-1.5 py-2.5 px-1.5 rounded-xl hover:bg-black/5 dark:hover:bg-white/10 active:scale-95 transition-all cursor-pointer group"
                    >
                      <Win11FluentAppBadge
                        app={app}
                        size="md"
                        className="transition-transform group-hover:-translate-y-0.5"
                      />
                      <span className="text-[11px] font-medium text-ink text-center leading-tight line-clamp-2 w-full">
                        {app.shortTitle || app.title}
                      </span>
                      {typeof app.badgeCount === "number" &&
                        app.badgeCount > 0 && (
                          <span className="absolute top-1.5 right-2.5 min-w-[16px] h-4 px-1 rounded-full bg-amber-500 text-white text-[10px] font-bold flex items-center justify-center shadow-sm">
                            {app.badgeCount > 99 ? "99+" : app.badgeCount}
                          </span>
                        )}
                    </button>
                  ))}
                </div>

                {/* Recommended / Quick Multitasking Actions */}
                <div className="mt-4 pt-3.5 border-t border-slate-200/70 dark:border-slate-700/60">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-bold text-ink">
                      Tác vụ Đa nhiệm & Hoạt động gần đây
                    </span>
                    <button
                      type="button"
                      onClick={() => setSectionTab("plugins")}
                      className="text-[11px] font-semibold text-blue-600 dark:text-blue-400 hover:underline cursor-pointer"
                    >
                      Xem {pluginApps.length} Phân hệ Nghiệp vụ →
                    </button>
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
                      <div
                        className="w-8 h-8 rounded-lg text-white flex items-center justify-center shrink-0 shadow-sm"
                        style={{
                          background:
                            "linear-gradient(135deg, #2563EB 0%, #06B6D4 100%)",
                        }}
                      >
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
                        onOpenProteusAI();
                        onClose();
                      }}
                      className="flex items-center gap-2.5 p-2 rounded-xl hover:bg-violet-500/10 border border-transparent hover:border-violet-500/25 transition-all text-left cursor-pointer"
                    >
                      <div
                        className="w-8 h-8 rounded-lg text-white flex items-center justify-center shrink-0 shadow-sm"
                        style={{
                          background:
                            "linear-gradient(135deg, #7C3AED 0%, #EC4899 100%)",
                        }}
                      >
                        <Sparkles className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-ink truncate">
                          Mở Trợ lý Proteus AI (Cạnh phải)
                        </div>
                        <div className="text-[10.5px] text-dim truncate">
                          Z3 Formal Proof + RAG + HITL
                        </div>
                      </div>
                    </button>

                    {recentApps.map((app) => (
                      <button
                        key={app.id}
                        type="button"
                        onClick={() => {
                          onLaunchApp(app.id);
                          onClose();
                        }}
                        className="flex items-center gap-2.5 p-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/10 transition-colors text-left cursor-pointer"
                      >
                        <Win11FluentAppBadge app={app} size="sm" />
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-ink truncate">
                            {app.title}
                          </div>
                          <div className="text-[10.5px] text-dim truncate">
                            Vừa sử dụng gần đây
                          </div>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>

          {/* ─── Bottom User Profile & Power Bar ──────────────────────────── */}
          <div className="h-14 px-6 bg-slate-200/70 dark:bg-slate-950/70 border-t border-slate-300/65 dark:border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2.5 min-w-0">
              <div
                className="w-8 h-8 rounded-full text-white text-xs font-bold flex items-center justify-center shrink-0 shadow-sm"
                style={{
                  background:
                    "linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%)",
                }}
              >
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
                onClick={() => {
                  onToggleFullscreen();
                  onClose();
                }}
                title="Bật/Tắt chế độ Toàn màn hình Hệ điều hành (F11)"
                className="px-2.5 py-1.5 rounded-lg text-[11.5px] font-semibold bg-blue-600/15 hover:bg-blue-600 hover:text-white text-blue-700 dark:text-blue-300 flex items-center gap-1.5 cursor-pointer transition-colors"
              >
                <Maximize2 className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">
                  {isFullscreen ? "Thoát F11" : "Toàn màn hình"}
                </span>
              </button>

              <button
                type="button"
                onClick={onSwitchToWebMode}
                title="Quay về Giao diện Web truyền thống (/launchpad)"
                className="px-2.5 py-1.5 rounded-lg text-[11.5px] font-semibold bg-white/85 dark:bg-slate-800 border border-slate-300/70 dark:border-slate-700 text-ink hover:border-blue-500 flex items-center gap-1.5 cursor-pointer transition-colors"
              >
                <ExternalLink className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
                <span className="hidden sm:inline">Giao diện Web</span>
              </button>

              <button
                type="button"
                onClick={() => setShowPowerMenu((v) => !v)}
                aria-label="Nguồn và Phiên làm việc"
                title="Khóa màn hình / Terminal / Đăng xuất"
                className="w-8 h-8 rounded-lg flex items-center justify-center text-ink hover:bg-black/10 dark:hover:bg-white/10 cursor-pointer transition-colors"
              >
                <Power className="w-4 h-4" />
              </button>

              {showPowerMenu && (
                <div className="absolute right-0 bottom-11 w-56 p-1.5 rounded-xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-xl border border-slate-300/80 dark:border-slate-700 shadow-2xl z-30">
                  <button
                    type="button"
                    onClick={() => {
                      setShowPowerMenu(false);
                      onLaunchApp("win11-terminal");
                      onClose();
                    }}
                    className="w-full px-3 py-2 rounded-lg text-xs font-medium text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                  >
                    <Terminal className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Mở Proteus Terminal</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setShowPowerMenu(false);
                      onClose();
                      onLockScreen();
                    }}
                    className="w-full px-3 py-2 rounded-lg text-xs font-medium text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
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
                    className="w-full px-3 py-2 rounded-lg text-xs font-medium text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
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
      </div>
    </>
  );
}
