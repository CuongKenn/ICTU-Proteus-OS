// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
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
  List,
  Maximize2,
  Monitor,
  Palette,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  SquareSplitHorizontal,
  Sun,
  Terminal,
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
import { Win11FluentAppBadge } from "./Win11WallpaperCanvas";
import { useTheme } from "@/components/ui/ThemeToggleProvider";

// ─── 1. Windows 11 File & Module Explorer ("This PC") v2 ─────────────────────

interface ExplorerProps {
  apps: Win11AppDefinition[];
  onLaunchApp: (appId: string) => void;
  onRunSplitDemo?: () => void;
}

export function Win11ExplorerView({
  apps,
  onLaunchApp,
  onRunSplitDemo,
}: ExplorerProps) {
  const [driveFilter, setDriveFilter] = useState<
    "all" | "system" | "plugin" | "collaboration" | "utility"
  >("all");
  const [viewStyle, setViewStyle] = useState<"tiles" | "details">("tiles");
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
      {/* Windows 11 Command Bar */}
      <div className="h-10 px-3 border-b border-line bg-paper-subtle/50 flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-1.5">
          {onRunSplitDemo && (
            <button
              type="button"
              onClick={onRunSplitDemo}
              className="px-2.5 py-1 rounded-md text-xs font-medium text-ink hover:bg-blue-600/12 hover:text-blue-600 dark:hover:text-blue-400 flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <SquareSplitHorizontal className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
              <span>Chia đôi cửa sổ 50/50</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => onLaunchApp("win11-terminal")}
            className="px-2.5 py-1 rounded-md text-xs font-medium text-ink-soft hover:bg-paper-white flex items-center gap-1.5 transition-colors cursor-pointer"
          >
            <Terminal className="w-3.5 h-3.5 text-emerald-600" />
            <span className="hidden sm:inline">Mở trong Terminal</span>
          </button>
        </div>

        <div className="flex items-center gap-1 bg-paper-white p-0.5 rounded-lg border border-line">
          <button
            type="button"
            onClick={() => setViewStyle("tiles")}
            title="Chế độ Lưới Tiles"
            className={clsx(
              "px-2 py-1 rounded-md text-[11px] font-medium flex items-center gap-1 cursor-pointer",
              viewStyle === "tiles"
                ? "bg-blue-600 text-white"
                : "text-dim hover:text-ink"
            )}
          >
            <LayoutGrid className="w-3 h-3" />
            <span>Tiles</span>
          </button>
          <button
            type="button"
            onClick={() => setViewStyle("details")}
            title="Chế độ Chi tiết Details"
            className={clsx(
              "px-2 py-1 rounded-md text-[11px] font-medium flex items-center gap-1 cursor-pointer",
              viewStyle === "details"
                ? "bg-blue-600 text-white"
                : "text-dim hover:text-ink"
            )}
          >
            <List className="w-3 h-3" />
            <span>Details</span>
          </button>
        </div>
      </div>

      {/* Explorer Address & Search Bar */}
      <div className="h-11 px-3 border-b border-line bg-paper-white flex items-center gap-2.5 shrink-0">
        <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-paper-subtle/75 border border-line text-xs text-ink-soft flex-1 min-w-0">
          <Monitor className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400 shrink-0" />
          <button
            type="button"
            onClick={() => setDriveFilter("all")}
            className="text-dim hover:text-blue-600 cursor-pointer"
          >
            This PC
          </button>
          <span className="text-ghost">›</span>
          <span className="font-semibold text-ink truncate">
            {driveFilter === "all"
              ? "Toàn bộ Hệ sinh thái Proteus OS"
              : driveFilter === "system"
                ? "Hệ thống Lõi (C:)"
                : driveFilter === "plugin"
                  ? "Kho Phân hệ Nghiệp vụ (D:)"
                  : driveFilter === "collaboration"
                    ? "Không gian Cộng tác & Tri thức (E:)"
                    : "Công cụ Hệ điều hành (X:)"}
          </span>
        </div>

        <div className="relative w-48 sm:w-64 shrink-0">
          <Search className="w-3.5 h-3.5 text-dim absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm trong This PC..."
            className="w-full h-8 pl-8 pr-2.5 rounded-lg bg-paper-subtle/75 border border-line text-xs text-ink placeholder:text-dim focus:outline-none focus:border-blue-500"
          />
        </div>
      </div>

      {/* Main Split Body */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Left Navigation Pane */}
        <aside className="w-48 sm:w-52 border-r border-line bg-paper-white/75 p-2.5 space-y-1 overflow-y-auto shrink-0">
          <div className="px-2 py-1 text-[10.5px] font-bold text-dim uppercase tracking-wider">
            This PC · Proteus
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
            {
              id: "utility" as const,
              label: "Công cụ OS (X:)",
              icon: Terminal,
              color: "text-violet-600 dark:text-violet-400",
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
                    ? "bg-blue-600/12 text-blue-700 dark:text-blue-300 font-semibold"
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
          {driveFilter === "all" && !query.trim() && (
            <section>
              <h3 className="text-xs font-bold text-ink-soft mb-2.5 flex items-center gap-1.5">
                <span>Thiết bị và Ổ đĩa Tổ chức (3)</span>
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <button
                  type="button"
                  onClick={() => setDriveFilter("system")}
                  className="flex items-start gap-3 p-3 rounded-xl border border-line bg-paper-white hover:border-blue-500/50 shadow-sm transition-all text-left cursor-pointer"
                >
                  <div
                    className="w-10 h-10 rounded-xl text-white flex items-center justify-center shrink-0 shadow-sm"
                    style={{
                      background:
                        "linear-gradient(135deg, #3B82F6 0%, #1D4ED8 100%)",
                    }}
                  >
                    <HardDrive className="w-5 h-5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-bold text-ink truncate">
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
                  className="flex items-start gap-3 p-3 rounded-xl border border-line bg-paper-white hover:border-blue-500/50 shadow-sm transition-all text-left cursor-pointer"
                >
                  <div
                    className="w-10 h-10 rounded-xl text-white flex items-center justify-center shrink-0 shadow-sm"
                    style={{
                      background:
                        "linear-gradient(135deg, #F59E0B 0%, #D97706 100%)",
                    }}
                  >
                    <HardDrive className="w-5 h-5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-bold text-ink truncate">
                      Phân hệ Nghiệp vụ (D:)
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-paper-subtle mt-1.5 overflow-hidden">
                      <div
                        className="h-full bg-emerald-600 rounded-full"
                        style={{
                          width: `${Math.min(100, Math.max(22, pluginCount * 10))}%`,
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
                  className="flex items-start gap-3 p-3 rounded-xl border border-line bg-paper-white hover:border-blue-500/50 shadow-sm transition-all text-left cursor-pointer"
                >
                  <div
                    className="w-10 h-10 rounded-xl text-white flex items-center justify-center shrink-0 shadow-sm"
                    style={{
                      background:
                        "linear-gradient(135deg, #8B5CF6 0%, #6D28D9 100%)",
                    }}
                  >
                    <HardDrive className="w-5 h-5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-bold text-ink truncate">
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

          <section>
            <h3 className="text-xs font-bold text-ink-soft mb-2.5">
              Ứng dụng & Phân hệ ({filteredApps.length}) — Nhấp để khởi chạy cửa sổ
            </h3>

            {viewStyle === "tiles" ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                {filteredApps.map((app) => (
                  <button
                    key={app.id}
                    type="button"
                    onClick={() => onLaunchApp(app.id)}
                    className="flex items-center gap-3 p-2.5 rounded-xl border border-line bg-paper-white hover:bg-paper-subtle/70 hover:border-blue-500/45 shadow-sm transition-all text-left cursor-pointer group"
                  >
                    <Win11FluentAppBadge
                      app={app}
                      size="md"
                      className="transition-transform group-hover:scale-105"
                    />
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
            ) : (
              <div className="rounded-xl border border-line bg-paper-white overflow-hidden">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-line bg-paper-subtle/60 text-dim">
                      <th className="py-2 px-3 font-semibold">Tên Phân hệ</th>
                      <th className="py-2 px-3 font-semibold">Phân loại</th>
                      <th className="py-2 px-3 font-semibold">Định tuyến</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {filteredApps.map((app) => (
                      <tr
                        key={app.id}
                        onClick={() => onLaunchApp(app.id)}
                        className="hover:bg-blue-600/8 cursor-pointer"
                      >
                        <td className="py-2 px-3 flex items-center gap-2.5 font-medium text-ink">
                          <Win11FluentAppBadge app={app} size="xs" />
                          <span>{app.title}</span>
                        </td>
                        <td className="py-2 px-3 capitalize text-dim">
                          {app.category}
                        </td>
                        <td className="py-2 px-3 font-mono text-[11px] text-dim">
                          {app.route || `win11://${app.builtinView}`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      </div>

      {/* Windows 11 Explorer Status Footer */}
      <div className="h-7 px-3 border-t border-line bg-paper-white text-[11px] text-dim flex items-center justify-between shrink-0">
        <span>{filteredApps.length} mục hiển thị</span>
        <span>Zero-Trust Multi-Tenant Workspace · AGPL-3.0</span>
      </div>
    </div>
  );
}

// ─── 2. Proteus Windows 11 Task Manager v2 (with Live Telemetry Sparklines) ─

interface TaskManagerProps {
  windows: Win11WindowInstance[];
  apps: Win11AppDefinition[];
  onFocusWindow: (instanceId: string) => void;
  onCloseWindow: (instanceId: string) => void;
}

function TelemetrySparkline({
  points,
  stroke,
  fill,
}: {
  points: number[];
  stroke: string;
  fill: string;
}) {
  const pathD = useMemo(() => {
    if (points.length === 0) return "";
    const step = 120 / Math.max(1, points.length - 1);
    return points
      .map((val, idx) => {
        const x = (idx * step).toFixed(1);
        const y = (34 - Math.min(32, Math.max(3, (val / 100) * 30))).toFixed(1);
        return `${idx === 0 ? "M" : "L"} ${x} ${y}`;
      })
      .join(" ");
  }, [points]);

  return (
    <svg
      viewBox="0 0 120 36"
      className="w-full h-9 overflow-visible"
      aria-hidden="true"
    >
      {pathD && (
        <>
          <path d={`${pathD} L 120 36 L 0 36 Z`} fill={fill} />
          <path
            d={pathD}
            fill="none"
            stroke={stroke}
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        </>
      )}
    </svg>
  );
}

export function Win11TaskManagerView({
  windows,
  apps,
  onFocusWindow,
  onCloseWindow,
}: TaskManagerProps) {
  const [tab, setTab] = useState<"processes" | "performance" | "services">(
    "processes"
  );
  const [cpuSeries, setCpuSeries] = useState<number[]>([
    18, 22, 19, 27, 24, 21, 29, 23, 20, 25, 22, 24,
  ]);
  const [z3Series, setZ3Series] = useState<number[]>([
    8, 11, 9, 10, 12, 9, 8, 11, 10, 9, 8, 10,
  ]);

  useEffect(() => {
    const timer = setInterval(() => {
      setCpuSeries((prev) => [
        ...prev.slice(1),
        Math.min(68, Math.max(12, 16 + windows.length * 4 + ((Date.now() / 1000) % 9))),
      ]);
      setZ3Series((prev) => [
        ...prev.slice(1),
        Math.min(25, Math.max(6, 8 + ((Date.now() / 700) % 7))),
      ]);
    }, 2000);
    return () => clearInterval(timer);
  }, [windows.length]);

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

  const latestCpu = Math.round(cpuSeries[cpuSeries.length - 1] ?? 22);
  const latestZ3 = Math.round(z3Series[z3Series.length - 1] ?? 9);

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
            <span>Tiến trình ({windows.length})</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("performance")}
            className={clsx(
              "px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 cursor-pointer transition-colors",
              tab === "performance"
                ? "bg-blue-600 text-white"
                : "text-ink-soft hover:bg-paper-subtle"
            )}
          >
            <BarChart3 className="w-3.5 h-3.5" />
            <span>Hiệu năng H-P-D-I</span>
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
            <span>Dịch vụ Lõi ({coreServices.length + activePlugins.length})</span>
          </button>
        </div>

        <div className="hidden sm:flex items-center gap-2 text-[11px] text-emerald-600 dark:text-emerald-400 font-semibold">
          <ShieldCheck className="w-3.5 h-3.5" />
          <span>FORCE RLS · 100% Isolated</span>
        </div>
      </div>

      {/* Top Live Mini Metrics Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 px-3.5 pt-3 shrink-0">
        <div className="p-2.5 rounded-xl border border-line bg-paper-white">
          <div className="flex items-center justify-between text-[11px] text-dim">
            <span>Kernel Event Bus</span>
            <span className="font-mono font-bold text-blue-600">
              {latestCpu}%
            </span>
          </div>
          <TelemetrySparkline
            points={cpuSeries}
            stroke="#2563EB"
            fill="rgba(37, 99, 235, 0.14)"
          />
        </div>
        <div className="p-2.5 rounded-xl border border-line bg-paper-white">
          <div className="flex items-center justify-between text-[11px] text-dim">
            <span>Z3 SMT Latency</span>
            <span className="font-mono font-bold text-emerald-600">
              {latestZ3} ms
            </span>
          </div>
          <TelemetrySparkline
            points={z3Series.map((x) => x * 3)}
            stroke="#059669"
            fill="rgba(5, 150, 105, 0.14)"
          />
        </div>
        <div className="p-2.5 rounded-xl border border-line bg-paper-white flex flex-col justify-between">
          <span className="text-[11px] text-dim">Cửa sổ Đa nhiệm</span>
          <div className="text-lg font-bold text-ink tabular-nums">
            {windows.length}{" "}
            <span className="text-[11px] font-normal text-dim">active</span>
          </div>
          <span className="text-[10.5px] text-blue-600 dark:text-blue-400 font-medium">
            Snap Layout Ready
          </span>
        </div>
        <div className="p-2.5 rounded-xl border border-line bg-paper-white flex flex-col justify-between">
          <span className="text-[11px] text-dim">Micro-Frontends</span>
          <div className="text-lg font-bold text-ink tabular-nums">
            {activePlugins.length}{" "}
            <span className="text-[11px] font-normal text-dim">mounted</span>
          </div>
          <span className="text-[10.5px] text-emerald-600 dark:text-emerald-400 font-medium">
            SSO Token Synced
          </span>
        </div>
      </div>

      {/* Main Tab Body */}
      <div className="flex-1 overflow-y-auto p-3.5">
        {tab === "processes" && (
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
        )}

        {tab === "performance" && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="p-4 rounded-xl border border-line bg-paper-white space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-ink">
                  Kiến trúc 4 Không gian H-P-D-I
                </span>
                <span className="text-[11px] font-mono text-emerald-600 font-semibold">
                  ONLINE 100%
                </span>
              </div>
              <p className="text-xs text-dim leading-relaxed">
                Mọi thao tác trên cửa sổ Micro-Frontend đều đi qua lớp BFF Zero-Trust, đóng dấu Tenant Context vào phiên giao dịch PostgreSQL RLS và đồng bộ tức thì lên đồ thị Bản sao số Layer 3.
              </p>
            </div>
            <div className="p-4 rounded-xl border border-line bg-paper-white space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-ink">
                  Cổng Kiểm chứng Toán học Z3 SMT
                </span>
                <span className="text-[11px] font-mono text-blue-600 font-semibold">
                  FORMAL PROOF
                </span>
              </div>
              <p className="text-xs text-dim leading-relaxed">
                Tất cả lệnh ghi dữ liệu của Proteus Copilot AI đều được biên dịch sang DX-DSL, kiểm chứng ràng buộc bất biến bằng Z3 Solver trước khi gửi yêu cầu phê duyệt HITL qua Mattermost.
              </p>
            </div>
          </div>
        )}

        {tab === "services" && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {coreServices.map((svc) => (
                <div
                  key={svc.name}
                  className="p-3 rounded-xl border border-line bg-paper-white flex items-start justify-between gap-2"
                >
                  <div>
                    <div className="text-xs font-semibold text-ink">
                      {svc.name}
                    </div>
                    <div className="text-[11px] text-blue-600 dark:text-blue-400 font-medium mt-0.5">
                      {svc.layer}
                    </div>
                    <div className="text-[11px] text-dim mt-0.5">
                      {svc.detail}
                    </div>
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
                      <Win11FluentAppBadge app={pl} size="xs" />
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

// ─── 3. Windows Terminal (Proteus Kernel Shell & Z3 Verifier Console) ────────

interface TerminalProps {
  apps: Win11AppDefinition[];
  windows: Win11WindowInstance[];
  userName: string;
  onLaunchApp: (appId: string) => void;
  onRunSplitDemo: () => void;
}

interface TerminalEntry {
  id: string;
  command?: string;
  lines: { text: string; tone?: "default" | "accent" | "ok" | "warn" | "dim" }[];
}

export function Win11TerminalView({
  apps,
  windows,
  userName,
  onLaunchApp,
  onRunSplitDemo,
}: TerminalProps) {
  const [activeTab, setActiveTab] = useState<"ps" | "z3">("ps");
  const [input, setInput] = useState("");
  const [entries, setEntries] = useState<TerminalEntry[]>(() => [
    {
      id: "boot-banner",
      lines: [
        {
          text: "ICTU Proteus OS [Version 1.3.2-win11-fluent · Build 26100]",
          tone: "accent",
        },
        {
          text: "(c) 2026 CuongKenn & ICTU Team · Licensed under GNU AGPL-3.0-or-later (100% REUSE 3.3).",
          tone: "dim",
        },
        {
          text: "Gõ 'help' hoặc nhấp các nút lệnh nhanh bên dưới để kiểm tra Kernel, Plugin và Z3 Solver.",
          tone: "ok",
        },
      ],
    },
  ]);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [entries, activeTab]);

  const executeCommand = (rawCmd: string) => {
    const cmd = rawCmd.trim();
    if (!cmd) return;
    const lower = cmd.toLowerCase();

    if (lower === "clear" || lower === "cls") {
      setEntries([]);
      setInput("");
      return;
    }

    let response: TerminalEntry["lines"] = [];
    const activePlugins = apps.filter((a) => a.category === "plugin");

    if (lower === "help") {
      response = [
        { text: "Danh sách lệnh Proteus OS Kernel Shell:", tone: "accent" },
        { text: "  neofetch    Hiển thị kiến trúc hệ điều hành Proteus OS & H-P-D-I" },
        { text: "  plugins     Liệt kê toàn bộ Micro-Frontend Plugins đang ACTIVE" },
        { text: "  z3-proof    Chạy mô phỏng kiểm chứng hình thức Z3 SMT (SAT & UNSAT)" },
        { text: "  status      Kiểm tra trạng thái Zero-Trust RLS, SSO & Cửa sổ đang mở" },
        { text: "  snap 50-50  Tự động chia đôi màn hình 50/50 (Snap Layout)" },
        { text: "  open <id>   Mở nhanh ứng dụng (vd: open digital-twin, open approvals)" },
        { text: "  clear       Xóa màn hình Terminal" },
      ];
    } else if (lower === "neofetch" || lower === "sysinfo") {
      response = [
        { text: "   ██████╗ ██████╗  ██████╗ ████████╗███████╗██╗   ██╗███████╗", tone: "accent" },
        { text: "   ██╔══██╗██╔══██╗██╔═══██╗╚══██╔══╝██╔════╝██║   ██║██╔════╝", tone: "accent" },
        { text: "   ██████╔╝██████╔╝██║   ██║   ██║   █████╗  ██║   ██║███████╗", tone: "accent" },
        { text: "   ██╔═══╝ ██╔══██╗██║   ██║   ██║   ██╔══╝  ██║   ██║╚════██║", tone: "accent" },
        { text: "   ██║     ██║  ██║╚██████╔╝   ██║   ███████╗╚██████╔╝███████║", tone: "accent" },
        { text: `  User       : ${userName} (Keycloak OIDC SSO)`, tone: "ok" },
        { text: "  OS Shell   : Proteus Windows 11 Fluent Desktop (24H2 Mica)" },
        { text: "  Architecture: 4-Space H-P-D-I + Layer 3 Live Digital Twin" },
        { text: "  Isolation  : PostgreSQL 15 FORCE ROW LEVEL SECURITY (Multi-Tenant)" },
        { text: "  AI Safety  : Z3 Theorem Prover + Mattermost HITL Gate" },
        { text: `  Ecosystem  : ${activePlugins.length} Active MFE Plugins · ${windows.length} Running Windows` },
        { text: "  License    : GNU AGPL-3.0-or-later (FSFE REUSE 3.3 Certified)", tone: "ok" },
      ];
    } else if (lower === "plugins" || lower === "ls") {
      response =
        activePlugins.length > 0
          ? [
              {
                text: `Đang kích hoạt ${activePlugins.length} phân hệ Micro-Frontend:`,
                tone: "accent",
              },
              ...activePlugins.map((p, idx) => ({
                text: `  [${idx + 1}] ${p.title.padEnd(28, " ")} -> ${p.route}`,
                tone: "ok" as const,
              })),
            ]
          : [
              {
                text: "Hiện chưa có Plugin động trong phiên mock/offline — mở 'open marketplace' để cài đặt.",
                tone: "warn",
              },
            ];
    } else if (lower === "z3-proof" || lower === "z3" || lower === "verify") {
      response = [
        { text: "[Z3-SMT] Khởi chạy bộ giải định lý Microsoft Z3 trên tập luật Poka-yoke...", tone: "accent" },
        { text: "  Case 1: CREATE procurement_request (amount = 35,000,000 VND, tenant = current_rls)", tone: "default" },
        { text: "    ⊢ TenantIsolation(SAT) ∧ BudgetPositive(SAT) ∧ HITLRequired(WRITE) => VERIFIED [SAT · 8.4ms]", tone: "ok" },
        { text: "  Case 2: TRANSFER asset (from_room = 'C1-202', to_room = 'C1-202')", tone: "default" },
        { text: "    ⊢ Invariant ¬(source == destination) violated! => BLOCKED [UNSAT · 4.1ms]", tone: "warn" },
      ];
    } else if (lower === "status") {
      response = [
        { text: "● Keycloak OIDC Session      : ACTIVE (Zero-Trust BFF Cookie)", tone: "ok" },
        { text: "● PostgreSQL FORCE RLS       : ENFORCED (app.current_tenant_id)", tone: "ok" },
        { text: "● Hasura Digital Twin Stream : READY (Outbox Event Sync)", tone: "ok" },
        { text: `● Active Desktop Windows     : ${windows.length} cửa sổ đang quản lý`, tone: "accent" },
      ];
    } else if (lower === "snap 50-50" || lower === "snap") {
      onRunSplitDemo();
      response = [
        {
          text: "✓ Đã kích hoạt Windows 11 Snap Layout 50/50 (Bản sao số | Trung tâm Phê duyệt).",
          tone: "ok",
        },
      ];
    } else if (lower.startsWith("open ")) {
      const target = lower.replace("open ", "").trim();
      const matched = apps.find(
        (a) =>
          a.id.toLowerCase() === target ||
          a.id.toLowerCase() === `plugin:${target}` ||
          a.title.toLowerCase().includes(target)
      );
      if (matched) {
        onLaunchApp(matched.id);
        response = [
          { text: `✓ Đã mở cửa sổ '${matched.title}'.`, tone: "ok" },
        ];
      } else {
        response = [
          {
            text: `Không tìm thấy ứng dụng '${target}'. Thử: open digital-twin, open approvals, open marketplace.`,
            tone: "warn",
          },
        ];
      }
    } else {
      response = [
        {
          text: `Lệnh '${cmd}' không xác định. Gõ 'help' để xem danh sách lệnh Proteus OS.`,
          tone: "warn",
        },
      ];
    }

    setEntries((prev) => [
      ...prev,
      {
        id: `cmd-${Date.now()}-${Math.random().toString(36).slice(2, 5)}`,
        command: cmd,
        lines: response,
      },
    ]);
    setInput("");
  };

  return (
    <div className="h-full w-full flex flex-col bg-[#0b0f19] text-slate-100 font-mono text-xs select-text">
      {/* Windows Terminal Tab Strip */}
      <div className="h-9 px-2 bg-[#151b2b] border-b border-slate-800 flex items-center justify-between shrink-0 select-none">
        <div className="flex items-center gap-1 pt-1">
          <button
            type="button"
            onClick={() => setActiveTab("ps")}
            className={clsx(
              "h-8 px-3 rounded-t-lg text-[11.5px] font-sans font-semibold flex items-center gap-2 cursor-pointer transition-colors",
              activeTab === "ps"
                ? "bg-[#0b0f19] text-white border-t border-x border-slate-700/70"
                : "text-slate-400 hover:text-white hover:bg-white/5"
            )}
          >
            <Terminal className="w-3.5 h-3.5 text-blue-400" />
            <span>Proteus Kernel Shell</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("z3")}
            className={clsx(
              "h-8 px-3 rounded-t-lg text-[11.5px] font-sans font-semibold flex items-center gap-2 cursor-pointer transition-colors",
              activeTab === "z3"
                ? "bg-[#0b0f19] text-white border-t border-x border-slate-700/70"
                : "text-slate-400 hover:text-white hover:bg-white/5"
            )}
          >
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            <span>Z3 Formal Proof Inspector</span>
          </button>
        </div>

        <span className="text-[10.5px] text-slate-400 pr-2 hidden sm:inline">
          Windows Terminal · AGPL-3.0
        </span>
      </div>

      {activeTab === "ps" ? (
        <>
          {/* Console Output */}
          <div className="flex-1 overflow-y-auto p-3.5 space-y-2.5 leading-relaxed">
            {entries.map((entry) => (
              <div key={entry.id} className="space-y-1">
                {entry.command && (
                  <div className="flex items-center gap-1.5 text-sky-300">
                    <span className="text-emerald-400">proteus@ictu-os</span>
                    <span className="text-slate-500">:</span>
                    <span className="text-blue-400">~/desktop</span>
                    <span className="text-slate-400">$</span>
                    <span className="text-white font-semibold">
                      {entry.command}
                    </span>
                  </div>
                )}
                {entry.lines.map((ln, idx) => (
                  <div
                    key={idx}
                    className={clsx(
                      "whitespace-pre-wrap break-words",
                      ln.tone === "accent"
                        ? "text-sky-400 font-semibold"
                        : ln.tone === "ok"
                          ? "text-emerald-400"
                          : ln.tone === "warn"
                            ? "text-amber-400"
                            : ln.tone === "dim"
                              ? "text-slate-400"
                              : "text-slate-200"
                    )}
                  >
                    {ln.text}
                  </div>
                ))}
              </div>
            ))}

            {/* Prompt Input */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                executeCommand(input);
              }}
              className="flex items-center gap-1.5 pt-1"
            >
              <span className="text-emerald-400 shrink-0">proteus@ictu-os</span>
              <span className="text-blue-400 shrink-0">~/desktop$</span>
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Nhập lệnh (help, neofetch, z3-proof, plugins)..."
                aria-label="Proteus Terminal Input"
                className="flex-1 bg-transparent text-white placeholder:text-slate-600 focus:outline-none"
              />
            </form>
            <div ref={endRef} />
          </div>

          {/* 1-Click Judge Demo Command Chips */}
          <div className="px-3 py-2 border-t border-slate-800/90 bg-[#111624] flex items-center gap-1.5 flex-wrap select-none shrink-0">
            <span className="text-[10.5px] font-sans text-slate-400 mr-1">
              Lệnh nhanh:
            </span>
            {[
              "neofetch",
              "z3-proof",
              "plugins",
              "status",
              "snap 50-50",
              "open digital-twin",
              "clear",
            ].map((chip) => (
              <button
                key={chip}
                type="button"
                onClick={() => executeCommand(chip)}
                className="px-2 py-0.5 rounded bg-slate-800 hover:bg-blue-600 text-slate-200 hover:text-white text-[11px] transition-colors cursor-pointer"
              >
                {chip}
              </button>
            ))}
          </div>
        </>
      ) : (
        <div className="flex-1 overflow-y-auto p-4 space-y-3 font-sans">
          <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-start gap-3">
            <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
            <div>
              <div className="text-xs font-bold text-emerald-300">
                SAT Proof · Ràng buộc Toàn vẹn Nghiệp vụ Hợp lệ (8.4 ms)
              </div>
              <div className="text-[11px] text-slate-300 mt-1 font-mono">
                ∀ req ∈ ProcurementWrite: req.tenant_id == session.tenant_id ∧ req.amount &gt; 0 ∧ req.amount ≤ 500_000_000 ⊢ SAT
              </div>
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-start gap-3">
            <ShieldAlert className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <div className="text-xs font-bold text-amber-300">
                UNSAT Poka-yoke · Chặn Lệnh Tự dịch chuyển Tài sản Trùng phòng (4.1 ms)
              </div>
              <div className="text-[11px] text-slate-300 mt-1 font-mono">
                AssetTransfer(source=&quot;C1-202&quot;, target=&quot;C1-202&quot;) ∧ Invariant(source ≠ target) ⊢ UNSAT (Blocked before DB/Webhook)
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              setActiveTab("ps");
              executeCommand("z3-proof");
            }}
            className="px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Play className="w-3.5 h-3.5" />
            <span>Chạy Kiểm chứng Trực tiếp trên Shell</span>
          </button>
        </div>
      )}
    </div>
  );
}

// ─── 4. Windows 11 Personalization & System Settings v2 ──────────────────────

interface PersonalizeProps {
  wallpaperId: string;
  onSelectWallpaper: (id: string) => void;
  taskbarAlignment: TaskbarAlignment;
  onChangeAlignment: (align: TaskbarAlignment) => void;
  iconSize: DesktopIconSize;
  onChangeIconSize: (size: DesktopIconSize) => void;
  showDesktopIcons: boolean;
  onToggleDesktopIcons: () => void;
  nightLight: boolean;
  onToggleNightLight: () => void;
  brightness: number;
  onChangeBrightness: (v: number) => void;
  isFullscreen: boolean;
  onToggleFullscreen: () => void;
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
  nightLight,
  onToggleNightLight,
  brightness,
  onChangeBrightness,
  isFullscreen,
  onToggleFullscreen,
  onRunSplitDemo,
  onSwitchToWebMode,
}: PersonalizeProps) {
  const { theme, setTheme } = useTheme();
  const [section, setSection] = useState<
    "wallpaper" | "display" | "taskbar" | "about"
  >("wallpaper");

  const activeWallpaper =
    WIN11_WALLPAPERS.find((w) => w.id === wallpaperId) || WIN11_WALLPAPERS[0];

  return (
    <div className="h-full w-full flex bg-paper text-ink select-none overflow-hidden">
      {/* Left Settings Rail */}
      <aside className="w-48 sm:w-56 border-r border-line bg-paper-white/80 p-3 space-y-1 shrink-0 overflow-y-auto">
        <div className="px-2 pb-2 mb-1 border-b border-line">
          <div className="text-xs font-bold text-ink">Windows 11 Settings</div>
          <div className="text-[11px] text-dim">Proteus 24H2 Fluent Shell</div>
        </div>
        {[
          { id: "wallpaper" as const, label: "Cá nhân hóa & Hình nền", icon: Palette },
          { id: "display" as const, label: "Màn hình & Trình chiếu", icon: Sun },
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
                  ? "bg-blue-600/12 text-blue-700 dark:text-blue-300 font-semibold"
                  : "text-ink-soft hover:bg-paper-subtle"
              )}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="truncate">{item.label}</span>
            </button>
          );
        })}

        <div className="pt-4 space-y-2">
          <button
            type="button"
            onClick={onToggleFullscreen}
            className="w-full px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer transition-colors"
          >
            <Maximize2 className="w-3.5 h-3.5" />
            <span>{isFullscreen ? "Thoát Toàn màn hình" : "Toàn màn hình OS (F11)"}</span>
          </button>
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
            <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4 p-4 rounded-2xl border border-line bg-paper-white">
              <div
                className="w-52 h-28 rounded-xl border-2 border-slate-700/60 shadow-md relative overflow-hidden shrink-0"
                style={{ background: activeWallpaper.previewCss }}
              >
                <div className="absolute inset-x-4 top-3 bottom-5 rounded-md bg-white/85 dark:bg-slate-900/85 backdrop-blur-sm border border-white/30 p-2">
                  <div className="w-12 h-1.5 rounded bg-blue-500/70 mb-1.5" />
                  <div className="w-20 h-1 rounded bg-slate-400/50" />
                </div>
                <div className="absolute inset-x-0 bottom-0 h-3.5 bg-slate-900/75 backdrop-blur flex items-center justify-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-sm bg-blue-400" />
                  <span className="w-1.5 h-1.5 rounded-sm bg-white/60" />
                  <span className="w-1.5 h-1.5 rounded-sm bg-white/60" />
                </div>
              </div>
              <div>
                <h3 className="text-sm font-bold text-ink">
                  {activeWallpaper.name}
                </h3>
                <p className="text-xs text-dim mt-0.5">
                  {activeWallpaper.subtitle}
                </p>
                <div className="flex flex-wrap items-center gap-2 mt-3">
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
                    Light Mica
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
                    Dark Acrylic
                  </button>
                </div>
              </div>
            </div>

            <div>
              <h4 className="text-xs font-semibold text-ink-soft mb-2.5">
                Bộ sưu tập Hình nền 3D Windows 11 Bloom ({WIN11_WALLPAPERS.length})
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

        {section === "display" && (
          <div className="space-y-4">
            <div className="p-4 rounded-xl border border-line bg-paper-white space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-xs font-semibold text-ink">
                    Độ sáng Màn hình (Display Brightness)
                  </div>
                  <div className="text-[11px] text-dim">
                    Điều chỉnh cường độ hiển thị phù hợp máy chiếu hội trường
                  </div>
                </div>
                <span className="text-xs font-mono font-bold text-blue-600">
                  {brightness}%
                </span>
              </div>
              <input
                type="range"
                min={45}
                max={100}
                value={brightness}
                onChange={(e) => onChangeBrightness(Number(e.target.value))}
                className="w-full accent-blue-600 cursor-pointer"
              />
            </div>

            <div className="p-4 rounded-xl border border-line bg-paper-white flex items-center justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-ink">
                  Chế độ Bảo vệ mắt (Windows Night Light)
                </div>
                <div className="text-[11px] text-dim">
                  Giảm ánh sáng xanh khi làm việc ca tối
                </div>
              </div>
              <button
                type="button"
                onClick={onToggleNightLight}
                className={clsx(
                  "px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer",
                  nightLight
                    ? "bg-amber-500 text-white"
                    : "bg-paper-subtle text-ink"
                )}
              >
                {nightLight ? "Đang bật" : "Đang tắt"}
              </button>
            </div>

            <div className="p-4 rounded-xl border border-blue-500/30 bg-blue-500/6 flex items-center justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-ink">
                  Chế độ Toàn màn hình Hệ điều hành (Trình diễn Ban Giám Khảo)
                </div>
                <div className="text-[11px] text-dim">
                  Ẩn hoàn toàn thanh địa chỉ trình duyệt để biến màn hình thành Hệ điều hành Windows 11 nguyên bản
                </div>
              </div>
              <button
                type="button"
                onClick={onToggleFullscreen}
                className="px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shrink-0 cursor-pointer"
              >
                {isFullscreen ? "Thoát Fullscreen" : "Bật Fullscreen"}
              </button>
            </div>
          </div>
        )}

        {section === "taskbar" && (
          <div className="space-y-4">
            <div className="p-4 rounded-xl border border-line bg-paper-white flex items-center justify-between gap-4">
              <div>
                <div className="text-xs font-semibold text-ink">
                  Căn chỉnh Thanh Taskbar
                </div>
                <div className="text-[11px] text-dim mt-0.5">
                  Chính giữa chuẩn Windows 11 hoặc căn góc trái cổ điển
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
                  Tùy chỉnh kích thước hoặc ẩn biểu tượng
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
              <div
                className="w-11 h-11 rounded-xl text-white flex items-center justify-center font-bold text-lg shadow-sm"
                style={{
                  background:
                    "linear-gradient(135deg, #3B82F6 0%, #1D4ED8 100%)",
                }}
              >
                P
              </div>
              <div>
                <div className="text-sm font-bold text-ink">
                  ICTU Proteus OS — Windows 11 Enterprise Edition (24H2)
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
                  Snap Layouts + Snap Assist + Widgets + Copilot Dock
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

// ─── 5. Metabase BI Analytics OS Window ──────────────────────────────────────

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
          <BarChart3 className="w-4 h-4 text-emerald-600 shrink-0" />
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
            <BarChart3 className="w-10 h-10 text-emerald-500/75 mb-2" />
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
