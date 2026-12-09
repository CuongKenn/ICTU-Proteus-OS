// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  BarChart3,
  CheckCircle2,
  Cpu,
  ExternalLink,
  FolderOpen,
  HardDrive,
  Info,
  LayoutGrid,
  Monitor,
  Palette,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  SquareSplitHorizontal,
  XCircle,
} from "lucide-react";
import { clsx } from "clsx";
import {
  DesktopIconSize,
  TaskbarAlignment,
  WIN11_WALLPAPERS,
  Win11AppDefinition,
  Win11WindowInstance,
} from "./win11Types";
import { useTheme } from "@/components/ui/ThemeToggleProvider";

// ─── 1. Windows 11 File & Module Explorer ("This PC") ────────────────────────

interface ExplorerProps {
  apps: Win11AppDefinition[];
  onLaunchApp: (appId: string) => void;
}

export function Win11ExplorerView({ apps, onLaunchApp }: ExplorerProps) {
  const [driveFilter, setDriveFilter] = useState<
    "all" | "system" | "plugin" | "collaboration"
  >("all");
  const [query, setQuery] = useState("");

  const pluginCount = useMemo(
    () => apps.filter((a) => a.category === "plugin").length,
    [apps]
  );

  const filteredApps = useMemo(() => {
    return apps.filter((app) => {
      if (driveFilter !== "all" && app.category !== driveFilter) return false;
      if (!query.trim()) return true;
      const q = query.trim().toLowerCase();
      return (
        app.title.toLowerCase().includes(q) ||
        app.subtitle.toLowerCase().includes(q)
      );
    });
  }, [apps, driveFilter, query]);

  return (
    <div className="h-full w-full flex flex-col bg-paper text-ink select-none">
      {/* Explorer Ribbon / Address Bar */}
      <div className="h-11 px-3 border-b border-line bg-paper-white flex items-center gap-2.5 shrink-0">
        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-paper-subtle border border-line text-xs text-ink-soft flex-1 min-w-0">
          <Monitor className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400 shrink-0" />
          <span className="text-dim">This PC</span>
          <span className="text-ghost">›</span>
          <span className="font-medium text-ink truncate">
            {driveFilter === "all"
              ? "Toàn bộ Hệ sinh thái Proteus OS"
              : driveFilter === "system"
                ? "Hệ thống Lõi (C:)"
                : driveFilter === "plugin"
                  ? "Kho Phân hệ Nghiệp vụ (D:)"
                  : "Không gian Cộng tác & Tri thức (E:)"}
          </span>
        </div>

        <div className="relative w-52 sm:w-64 shrink-0">
          <Search className="w-3.5 h-3.5 text-dim absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm trong This PC..."
            className="w-full h-7 pl-8 pr-2.5 rounded-md bg-paper-subtle border border-line text-xs text-ink placeholder:text-dim focus:outline-none focus:border-blue-500"
          />
        </div>
      </div>

      {/* Main Split Body */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Left Navigation Pane */}
        <aside className="w-48 sm:w-52 border-r border-line bg-paper-white/70 p-2.5 space-y-1 overflow-y-auto shrink-0">
          <div className="px-2 py-1 text-[11px] font-semibold text-dim uppercase tracking-wider">
            This PC
          </div>
          {[
            {
              id: "all" as const,
              label: "Tổng quan Thiết bị",
              icon: Monitor,
              color: "text-blue-600 dark:text-blue-400",
            },
            {
              id: "system" as const,
              label: "Hệ thống Lõi (C:)",
              icon: HardDrive,
              color: "text-cyan-600 dark:text-cyan-400",
            },
            {
              id: "plugin" as const,
              label: `Phân hệ MFE (D:) [${pluginCount}]`,
              icon: FolderOpen,
              color: "text-amber-600 dark:text-amber-400",
            },
            {
              id: "collaboration" as const,
              label: "Cộng tác & BI (E:)",
              icon: FolderOpen,
              color: "text-emerald-600 dark:text-emerald-400",
            },
          ].map((nav) => {
            const Icon = nav.icon;
            const active = driveFilter === nav.id;
            return (
              <button
                key={nav.id}
                type="button"
                onClick={() => setDriveFilter(nav.id)}
                className={clsx(
                  "w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer text-left",
                  active
                    ? "bg-blue-600/12 text-blue-700 dark:text-blue-300"
                    : "text-ink-soft hover:bg-paper-subtle"
                )}
              >
                <Icon className={clsx("w-4 h-4 shrink-0", nav.color)} />
                <span className="truncate">{nav.label}</span>
              </button>
            );
          })}
        </aside>

        {/* Right Content Area */}
        <div className="flex-1 overflow-y-auto p-4 space-y-5">
          {/* Virtual Organization Drives */}
          {driveFilter === "all" && !query.trim() && (
            <section>
              <h3 className="text-xs font-semibold text-ink-soft mb-2.5 flex items-center gap-1.5">
                <span>Thiết bị và Ổ đĩa Tổ chức (3)</span>
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <button
                  type="button"
                  onClick={() => setDriveFilter("system")}
                  className="flex items-start gap-3 p-3 rounded-xl border border-line bg-paper-white hover:border-blue-500/50 transition-all text-left cursor-pointer"
                >
                  <div className="w-10 h-10 rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400 flex items-center justify-center shrink-0">
                    <HardDrive className="w-5 h-5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-semibold text-ink truncate">
                      Hệ thống Lõi H-P-D-I (C:)
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-paper-subtle mt-1.5 overflow-hidden">
                      <div className="h-full w-[68%] bg-blue-600 rounded-full" />
                    </div>
                    <div className="text-[11px] text-dim mt-1">
                      RLS + Keycloak + Z3 Active
                    </div>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => setDriveFilter("plugin")}
                  className="flex items-start gap-3 p-3 rounded-xl border border-line bg-paper-white hover:border-blue-500/50 transition-all text-left cursor-pointer"
                >
                  <div className="w-10 h-10 rounded-lg bg-amber-500/10 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
                    <HardDrive className="w-5 h-5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-semibold text-ink truncate">
                      Phân hệ Nghiệp vụ (D:)
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-paper-subtle mt-1.5 overflow-hidden">
                      <div
                        className="h-full bg-emerald-600 rounded-full"
                        style={{
                          width: `${Math.min(100, Math.max(20, pluginCount * 10))}%`,
                        }}
                      />
                    </div>
                    <div className="text-[11px] text-dim mt-1">
                      {pluginCount} Micro-Frontend đang chạy
                    </div>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => setDriveFilter("collaboration")}
                  className="flex items-start gap-3 p-3 rounded-xl border border-line bg-paper-white hover:border-blue-500/50 transition-all text-left cursor-pointer"
                >
                  <div className="w-10 h-10 rounded-lg bg-violet-500/10 text-violet-600 dark:text-violet-400 flex items-center justify-center shrink-0">
                    <HardDrive className="w-5 h-5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-semibold text-ink truncate">
                      Cộng tác & Tri thức (E:)
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-paper-subtle mt-1.5 overflow-hidden">
                      <div className="h-full w-[54%] bg-violet-600 rounded-full" />
                    </div>
                    <div className="text-[11px] text-dim mt-1">
                      Mattermost · Outline · Metabase BI
                    </div>
                  </div>
                </button>
              </div>
            </section>
          )}

          {/* Application Tiles */}
          <section>
            <h3 className="text-xs font-semibold text-ink-soft mb-2.5">
              Ứng dụng & Phân hệ ({filteredApps.length}) — Nhấp để mở cửa sổ
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {filteredApps.map((app) => (
                <button
                  key={app.id}
                  type="button"
                  onClick={() => onLaunchApp(app.id)}
                  className="flex items-center gap-3 p-2.5 rounded-xl border border-line bg-paper-white hover:bg-paper-subtle/70 hover:border-blue-500/40 transition-all text-left cursor-pointer group"
                >
                  <div
                    className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0 transition-transform group-hover:scale-105"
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
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

// ─── 2. Proteus Windows 11 Task Manager ──────────────────────────────────────

interface TaskManagerProps {
  windows: Win11WindowInstance[];
  apps: Win11AppDefinition[];
  onFocusWindow: (instanceId: string) => void;
  onCloseWindow: (instanceId: string) => void;
}

export function Win11TaskManagerView({
  windows,
  apps,
  onFocusWindow,
  onCloseWindow,
}: TaskManagerProps) {
  const [tab, setTab] = useState<"processes" | "services">("processes");
  const activePlugins = useMemo(
    () => apps.filter((a) => a.category === "plugin"),
    [apps]
  );

  const coreServices = [
    {
      name: "Keycloak Identity & Federation SSO",
      layer: "Layer 1 — Human Space",
      status: "Running",
      detail: "OIDC JWT + PKCE · Zero-Trust Session",
    },
    {
      name: "PostgreSQL 15 Row-Level Security (RLS)",
      layer: "Layer 2 — Data Space",
      status: "Running",
      detail: "FORCE ROW LEVEL SECURITY · Tenant Isolation",
    },
    {
      name: "Hasura GraphQL + Digital Twin Outbox",
      layer: "Layer 3 — Digital Twin",
      status: "Running",
      detail: "Live State Graph · Transactional Outbox",
    },
    {
      name: "Z3 SMT Formal Verification & HITL Gate",
      layer: "Layer 4 — Agentic Intelligence",
      status: "Running",
      detail: "NL → DX-DSL → Z3 Proof → Mattermost Approval",
    },
    {
      name: "n8n Event-Driven Workflow Engine",
      layer: "Layer 2 — Process Space",
      status: "Running",
      detail: "Async Webhook & Domain Event Bus",
    },
  ];

  return (
    <div className="h-full w-full flex flex-col bg-paper text-ink select-none">
      {/* Header Tabs */}
      <div className="h-11 px-3 border-b border-line bg-paper-white flex items-center justify-between shrink-0">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setTab("processes")}
            className={clsx(
              "px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 cursor-pointer transition-colors",
              tab === "processes"
                ? "bg-blue-600 text-white"
                : "text-ink-soft hover:bg-paper-subtle"
            )}
          >
            <Activity className="w-3.5 h-3.5" />
            <span>Cửa sổ đang chạy ({windows.length})</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("services")}
            className={clsx(
              "px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 cursor-pointer transition-colors",
              tab === "services"
                ? "bg-blue-600 text-white"
                : "text-ink-soft hover:bg-paper-subtle"
            )}
          >
            <Cpu className="w-3.5 h-3.5" />
            <span>Dịch vụ Lõi & Phân hệ ({coreServices.length + activePlugins.length})</span>
          </button>
        </div>

        <div className="hidden sm:flex items-center gap-2 text-[11px] text-emerald-600 dark:text-emerald-400 font-medium">
          <ShieldCheck className="w-3.5 h-3.5" />
          <span>Zero-Trust RLS Bảo vệ</span>
        </div>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto p-3.5">
        {tab === "processes" ? (
          <div className="rounded-xl border border-line bg-paper-white overflow-hidden">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-line bg-paper-subtle/60 text-dim">
                  <th className="py-2.5 px-3 font-semibold">Tiến trình Cửa sổ</th>
                  <th className="py-2.5 px-3 font-semibold">Bàn làm việc</th>
                  <th className="py-2.5 px-3 font-semibold">Trạng thái</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {windows.map((w) => {
                  const stateLabel = w.minimized
                    ? "Đã thu nhỏ"
                    : w.snapZone === "maximized"
                      ? "Toàn màn hình"
                      : w.snapZone !== "none"
                        ? `Snap (${w.snapZone})`
                        : "Cửa sổ nổi";
                  return (
                    <tr key={w.instanceId} className="hover:bg-paper-subtle/40">
                      <td className="py-2.5 px-3 font-medium text-ink">
                        <div>{w.title}</div>
                        <div className="text-[11px] text-dim font-mono">
                          {w.route || `win11://${w.builtinView}`}
                        </div>
                      </td>
                      <td className="py-2.5 px-3 text-ink-soft">
                        Desktop {w.desktopId}
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-500/10 text-emerald-700 dark:text-emerald-300">
                          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                          {stateLabel}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => onFocusWindow(w.instanceId)}
                            className="px-2 py-1 rounded-md text-[11px] font-medium bg-paper-subtle hover:bg-blue-600/15 hover:text-blue-600 transition-colors cursor-pointer"
                          >
                            Chuyển tới
                          </button>
                          <button
                            type="button"
                            onClick={() => onCloseWindow(w.instanceId)}
                            className="px-2 py-1 rounded-md text-[11px] font-medium bg-rose-500/10 text-rose-600 hover:bg-rose-600 hover:text-white transition-colors cursor-pointer inline-flex items-center gap-1"
                          >
                            <XCircle className="w-3 h-3" />
                            <span>End Task</span>
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {coreServices.map((svc) => (
                <div
                  key={svc.name}
                  className="p-3 rounded-xl border border-line bg-paper-white flex items-start justify-between gap-2"
                >
                  <div>
                    <div className="text-xs font-semibold text-ink">{svc.name}</div>
                    <div className="text-[11px] text-blue-600 dark:text-blue-400 font-medium mt-0.5">
                      {svc.layer}
                    </div>
                    <div className="text-[11px] text-dim mt-0.5">{svc.detail}</div>
                  </div>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-emerald-500/12 text-emerald-700 dark:text-emerald-300 shrink-0">
                    <CheckCircle2 className="w-3 h-3" />
                    {svc.status}
                  </span>
                </div>
              ))}
            </div>

            {activePlugins.length > 0 && (
              <div>
                <div className="text-xs font-semibold text-ink-soft mb-2">
                  Micro-Frontend Plugins Đang Kích Hoạt ({activePlugins.length})
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
                  {activePlugins.map((pl) => (
                    <div
                      key={pl.id}
                      className="px-3 py-2 rounded-lg border border-line bg-paper-white flex items-center gap-2.5"
                    >
                      <span style={{ color: pl.accentColor }}>{pl.icon}</span>
                      <span className="text-xs font-medium text-ink truncate flex-1">
                        {pl.title}
                      </span>
                      <span className="w-2 h-2 rounded-full bg-emerald-500 shrink-0" />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ─── 3. Windows 11 Personalization & System Settings ─────────────────────────

interface PersonalizeProps {
  wallpaperId: string;
  onSelectWallpaper: (id: string) => void;
  taskbarAlignment: TaskbarAlignment;
  onChangeAlignment: (align: TaskbarAlignment) => void;
  iconSize: DesktopIconSize;
  onChangeIconSize: (size: DesktopIconSize) => void;
  showDesktopIcons: boolean;
  onToggleDesktopIcons: () => void;
  onRunSplitDemo: () => void;
  onSwitchToWebMode: () => void;
}

export function Win11PersonalizeView({
  wallpaperId,
  onSelectWallpaper,
  taskbarAlignment,
  onChangeAlignment,
  iconSize,
  onChangeIconSize,
  showDesktopIcons,
  onToggleDesktopIcons,
  onRunSplitDemo,
  onSwitchToWebMode,
}: PersonalizeProps) {
  const { theme, setTheme } = useTheme();
  const [section, setSection] = useState<"wallpaper" | "taskbar" | "about">(
    "wallpaper"
  );

  const activeWallpaper =
    WIN11_WALLPAPERS.find((w) => w.id === wallpaperId) || WIN11_WALLPAPERS[0];

  return (
    <div className="h-full w-full flex bg-paper text-ink select-none overflow-hidden">
      {/* Left Settings Rail */}
      <aside className="w-48 sm:w-56 border-r border-line bg-paper-white/80 p-3 space-y-1 shrink-0 overflow-y-auto">
        <div className="px-2 pb-2 mb-1 border-b border-line">
          <div className="text-xs font-bold text-ink">Windows 11 Settings</div>
          <div className="text-[11px] text-dim">Proteus Fluent Shell</div>
        </div>
        {[
          { id: "wallpaper" as const, label: "Cá nhân hóa & Hình nền", icon: Palette },
          { id: "taskbar" as const, label: "Taskbar & Đa nhiệm Snap", icon: LayoutGrid },
          { id: "about" as const, label: "Thông tin Hệ điều hành", icon: Info },
        ].map((item) => {
          const Icon = item.icon;
          const active = section === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setSection(item.id)}
              className={clsx(
                "w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-xs font-medium transition-colors cursor-pointer text-left",
                active
                  ? "bg-blue-600/12 text-blue-700 dark:text-blue-300"
                  : "text-ink-soft hover:bg-paper-subtle"
              )}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="truncate">{item.label}</span>
            </button>
          );
        })}

        <div className="pt-4">
          <button
            type="button"
            onClick={onSwitchToWebMode}
            className="w-full px-3 py-2 rounded-lg border border-line bg-paper-subtle hover:border-blue-500/50 text-xs font-semibold text-ink flex items-center justify-center gap-1.5 cursor-pointer transition-colors"
          >
            <ExternalLink className="w-3.5 h-3.5" />
            <span>Về Giao diện Web</span>
          </button>
        </div>
      </aside>

      {/* Main Settings Content */}
      <div className="flex-1 overflow-y-auto p-5 space-y-5">
        {section === "wallpaper" && (
          <>
            {/* Live Monitor Preview */}
            <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4 p-4 rounded-2xl border border-line bg-paper-white">
              <div
                className="w-48 h-28 rounded-xl border-2 border-slate-700/60 shadow-md relative overflow-hidden shrink-0"
                style={{ background: activeWallpaper.backgroundCss }}
              >
                <div className="absolute inset-x-4 top-3 bottom-5 rounded-md bg-white/85 dark:bg-slate-900/85 backdrop-blur-sm border border-white/30 p-2">
                  <div className="w-12 h-1.5 rounded bg-blue-500/70 mb-1.5" />
                  <div className="w-20 h-1 rounded bg-slate-400/50" />
                </div>
                <div className="absolute inset-x-0 bottom-0 h-3.5 bg-slate-900/75 backdrop-blur flex items-center justify-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-xs bg-blue-400" />
                  <span className="w-1.5 h-1.5 rounded-xs bg-white/60" />
                  <span className="w-1.5 h-1.5 rounded-xs bg-white/60" />
                </div>
              </div>
              <div>
                <h3 className="text-sm font-bold text-ink">
                  {activeWallpaper.name}
                </h3>
                <p className="text-xs text-dim mt-0.5">
                  {activeWallpaper.subtitle}
                </p>
                <div className="flex items-center gap-2 mt-3">
                  <button
                    type="button"
                    onClick={() => setTheme("light")}
                    className={clsx(
                      "px-3 py-1.5 rounded-lg text-xs font-semibold border cursor-pointer transition-colors",
                      theme === "light"
                        ? "bg-blue-600 text-white border-blue-600"
                        : "bg-paper-subtle text-ink border-line"
                    )}
                  >
                    Chế độ Sáng (Light Mica)
                  </button>
                  <button
                    type="button"
                    onClick={() => setTheme("dark")}
                    className={clsx(
                      "px-3 py-1.5 rounded-lg text-xs font-semibold border cursor-pointer transition-colors",
                      theme === "dark"
                        ? "bg-blue-600 text-white border-blue-600"
                        : "bg-paper-subtle text-ink border-line"
                    )}
                  >
                    Chế độ Tối (Dark Acrylic)
                  </button>
                </div>
              </div>
            </div>

            {/* Wallpaper Grid */}
            <div>
              <h4 className="text-xs font-semibold text-ink-soft mb-2.5">
                Chọn hình nền Windows 11 ({WIN11_WALLPAPERS.length})
              </h4>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {WIN11_WALLPAPERS.map((wp) => {
                  const selected = wp.id === wallpaperId;
                  return (
                    <button
                      key={wp.id}
                      type="button"
                      onClick={() => onSelectWallpaper(wp.id)}
                      className={clsx(
                        "p-2.5 rounded-xl border text-left transition-all cursor-pointer",
                        selected
                          ? "border-blue-600 ring-2 ring-blue-500/25 bg-paper-white"
                          : "border-line bg-paper-white hover:border-blue-500/40"
                      )}
                    >
                      <div
                        className="w-full h-20 rounded-lg mb-2 border border-black/10"
                        style={{ background: wp.previewCss }}
                      />
                      <div className="text-xs font-semibold text-ink truncate">
                        {wp.name}
                      </div>
                      <div className="text-[11px] text-dim truncate">
                        {wp.subtitle}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          </>
        )}

        {section === "taskbar" && (
          <div className="space-y-4">
            <div className="p-4 rounded-xl border border-line bg-paper-white flex items-center justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-ink">
                  Vị trí biểu tượng trên Thanh Taskbar
                </div>
                <div className="text-[11px] text-dim mt-0.5">
                  Chính giữa chuẩn Windows 11 hoặc căn góc trái truyền thống
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => onChangeAlignment("center")}
                  className={clsx(
                    "px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer",
                    taskbarAlignment === "center"
                      ? "bg-blue-600 text-white"
                      : "bg-paper-subtle text-ink"
                  )}
                >
                  Chính giữa (Win 11)
                </button>
                <button
                  type="button"
                  onClick={() => onChangeAlignment("left")}
                  className={clsx(
                    "px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer",
                    taskbarAlignment === "left"
                      ? "bg-blue-600 text-white"
                      : "bg-paper-subtle text-ink"
                  )}
                >
                  Căn trái
                </button>
              </div>
            </div>

            <div className="p-4 rounded-xl border border-line bg-paper-white flex items-center justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-ink">
                  Biểu tượng ngoài Màn hình nền (Desktop Icons)
                </div>
                <div className="text-[11px] text-dim mt-0.5">
                  Tùy chỉnh kích thước hoặc ẩn biểu tượng để trình chiếu sạch
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                {(["sm", "md", "lg"] as DesktopIconSize[]).map((sz) => (
                  <button
                    key={sz}
                    type="button"
                    onClick={() => onChangeIconSize(sz)}
                    className={clsx(
                      "px-2.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer uppercase",
                      iconSize === sz && showDesktopIcons
                        ? "bg-blue-600 text-white"
                        : "bg-paper-subtle text-ink"
                    )}
                  >
                    {sz}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={onToggleDesktopIcons}
                  className="px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-paper-subtle text-ink cursor-pointer"
                >
                  {showDesktopIcons ? "Ẩn Icon" : "Hiện Icon"}
                </button>
              </div>
            </div>

            <div className="p-4 rounded-xl border border-blue-500/30 bg-blue-500/5 flex items-center justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-ink flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-blue-600" />
                  <span>Bố cục Trình diễn Đa nhiệm Snap Layout (50 / 50)</span>
                </div>
                <div className="text-[11px] text-dim mt-0.5">
                  Tự động mở và chia đôi màn hình: Bản sao số Digital Twin + Trung tâm Phê duyệt
                </div>
              </div>
              <button
                type="button"
                onClick={onRunSplitDemo}
                className="px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 shrink-0 cursor-pointer"
              >
                <SquareSplitHorizontal className="w-3.5 h-3.5" />
                <span>Chạy Demo Chia đôi</span>
              </button>
            </div>
          </div>
        )}

        {section === "about" && (
          <div className="p-4 rounded-2xl border border-line bg-paper-white space-y-3">
            <div className="flex items-center gap-3 pb-3 border-b border-line">
              <div className="w-11 h-11 rounded-xl bg-blue-600 text-white flex items-center justify-center font-bold text-lg">
                P
              </div>
              <div>
                <div className="text-sm font-bold text-ink">
                  ICTU Proteus OS — Windows 11 Enterprise Desktop Shell
                </div>
                <div className="text-xs text-dim">
                  Phiên bản v1.3.2 · Kiến trúc 4 Không gian H-P-D-I + Bản sao số Layer 3
                </div>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
              <div className="p-2.5 rounded-lg bg-paper-subtle/60">
                <span className="text-dim">Giấy phép Mã nguồn mở:</span>
                <div className="font-semibold text-ink mt-0.5">
                  GNU AGPL-3.0-or-later (100% FSFE REUSE 3.3)
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-paper-subtle/60">
                <span className="text-dim">Cơ chế Đa nhiệm:</span>
                <div className="font-semibold text-ink mt-0.5">
                  Windows 11 Snap Layouts + Copilot Dock + Virtual Desktops
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-paper-subtle/60">
                <span className="text-dim">Bảo mật Dữ liệu:</span>
                <div className="font-semibold text-ink mt-0.5">
                  Keycloak OIDC SSO + PostgreSQL FORCE RLS
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-paper-subtle/60">
                <span className="text-dim">Kiểm chứng AI Tự hành:</span>
                <div className="font-semibold text-ink mt-0.5">
                  Z3 SMT Solver Formal Proof + Mattermost HITL
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ─── 4. Metabase BI Analytics OS Window ──────────────────────────────────────

interface MetabaseDashboardItem {
  dashboard_id: number;
  plugin_code: string;
  plugin_name: string;
  title: string;
}

export function Win11MetabaseView() {
  const [dashboards, setDashboards] = useState<MetabaseDashboardItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [embedUrl, setEmbedUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadDashboards = async (forceSync = false) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const endpoint = forceSync
        ? "/api/embed/metabase/sync"
        : "/api/embed/metabase/dashboards";
      const res = await fetch(endpoint, {
        method: forceSync ? "POST" : "GET",
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data?.error || "Chưa kết nối được dịch vụ Metabase BI");
      }
      const list: MetabaseDashboardItem[] = Array.isArray(data?.dashboards)
        ? data.dashboards
        : [];
      setDashboards(list);
      if (list.length > 0) {
        const firstId = list[0].dashboard_id;
        setSelectedId(firstId);
        const embRes = await fetch(
          `/api/embed/metabase?dashboard_id=${firstId}`
        );
        const embData = await embRes.json().catch(() => ({}));
        if (embRes.ok && embData?.url) {
          setEmbedUrl(embData.url);
        }
      } else {
        setEmbedUrl(null);
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Không thể tải bảng phân tích BI"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadDashboards(false);
  }, []);

  const handleSelectDashboard = async (id: number) => {
    setSelectedId(id);
    setLoading(true);
    try {
      const embRes = await fetch(`/api/embed/metabase?dashboard_id=${id}`);
      const embData = await embRes.json().catch(() => ({}));
      if (embRes.ok && embData?.url) {
        setEmbedUrl(embData.url);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="h-full w-full flex flex-col bg-paper text-ink">
      <div className="h-11 px-3 border-b border-line bg-paper-white flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <BarChart3 className="w-4 h-4 text-blue-600 shrink-0" />
          <span className="text-xs font-semibold text-ink truncate">
            Metabase BI Analytics
          </span>
          {dashboards.length > 0 && (
            <select
              value={selectedId ?? ""}
              onChange={(e) => void handleSelectDashboard(Number(e.target.value))}
              className="ml-2 h-7 px-2 rounded-md border border-line bg-paper-subtle text-xs text-ink"
            >
              {dashboards.map((d) => (
                <option key={d.dashboard_id} value={d.dashboard_id}>
                  {d.title || d.plugin_name}
                </option>
              ))}
            </select>
          )}
        </div>
        <button
          type="button"
          onClick={() => void loadDashboards(true)}
          className="px-2.5 py-1 rounded-md bg-paper-subtle hover:bg-blue-600/15 text-xs font-medium text-ink flex items-center gap-1.5 cursor-pointer"
        >
          <RefreshCw className={clsx("w-3.5 h-3.5", loading && "animate-spin")} />
          <span>Đồng bộ BI</span>
        </button>
      </div>

      <div className="flex-1 relative bg-paper">
        {embedUrl ? (
          <iframe
            src={embedUrl}
            title="Metabase BI Analytics"
            className="w-full h-full border-0"
          />
        ) : (
          <div className="h-full flex flex-col items-center justify-center p-6 text-center">
            <BarChart3 className="w-10 h-10 text-blue-500/70 mb-2" />
            <div className="text-sm font-semibold text-ink">
              {loading
                ? "Đang đồng bộ Dashboard phân tích..."
                : errorMsg || "Chưa có Dashboard BI nào được khởi tạo"}
            </div>
            <p className="text-xs text-dim max-w-md mt-1">
              Khi dịch vụ Metabase đang chạy và các phân hệ nghiệp vụ được cài đặt, báo cáo JWT-signed theo Tenant sẽ tự động nhúng trực tiếp tại cửa sổ này.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
