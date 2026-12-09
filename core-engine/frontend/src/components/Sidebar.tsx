// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { clsx } from "clsx";
import {
  LayoutDashboard,
  Monitor,
  Bot,
  ClipboardCheck,
  Network,
  Store,
  Settings,
  MessageSquare,
  FileText,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  ShieldCheck,
  ChevronDown,
  X,
} from "lucide-react";
import { usePlugins } from "@/hooks/usePlugins";
import { useRBAC } from "@/hooks/useRBAC";
import { getPluginDisplayName, getPluginVisual } from "@/lib/pluginMeta";
import { useNotificationStore } from "@/store/notificationStore";

interface NavGroup {
  title: string;
  items: {
    id: string;
    label: string;
    icon: React.ElementType;
    href: string;
    highlight?: boolean;
  }[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    title: "Không gian Điều hành",
    items: [
      { id: "launchpad", label: "Dashboard", icon: LayoutDashboard, href: "/launchpad" },
      { id: "desktop", label: "Windows 11 OS", icon: Monitor, href: "/desktop", highlight: true },
      { id: "digital-twin", label: "Bản sao số (Digital Twin)", icon: Network, href: "/digital-twin" },
      { id: "approvals", label: "Trung tâm Phê duyệt", icon: ClipboardCheck, href: "/approvals" },
      { id: "ai", label: "Proteus AI", icon: Bot, href: "/ai" },
      { id: "marketplace", label: "Chợ Ứng dụng", icon: Store, href: "/marketplace" },
    ],
  },
  {
    title: "Cộng tác & Tri thức",
    items: [
      { id: "chat", label: "Mattermost Chat", icon: MessageSquare, href: "/chat" },
      { id: "wiki", label: "Outline Wiki", icon: FileText, href: "/wiki" },
    ],
  },
  {
    title: "Quản trị Hệ thống",
    items: [
      { id: "settings", label: "Cài đặt Hệ thống", icon: Settings, href: "/settings" },
    ],
  },
];

interface SidebarProps {
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

function ProteusBrandBadge() {
  return (
    <div className="relative w-9 h-9 rounded-xl bg-gradient-to-br from-blue-500 to-indigo-700 p-0.5 shadow-[0_4px_14px_rgba(37,99,235,0.45)] shrink-0 flex items-center justify-center overflow-hidden">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/ictu-emblem.png"
        alt="ICTU Proteus OS"
        className="w-7 h-7 object-contain drop-shadow-sm"
      />
    </div>
  );
}

export function Sidebar({ mobileOpen = false, onCloseMobile }: SidebarProps) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [pluginsExpanded, setPluginsExpanded] = useState(true);
  const [pluginQuery, setPluginQuery] = useState("");
  const { plugins } = usePlugins();
  const { canAccessPlugin } = useRBAC();
  const pendingCount = useNotificationStore((s) => s.pendingCount);

  const activePlugins = useMemo(
    () =>
      (plugins || []).filter(
        (p) =>
          String(p.status).toUpperCase() === "ACTIVE" &&
          (typeof canAccessPlugin === "function" ? canAccessPlugin(p) : true)
      ),
    [plugins, canAccessPlugin]
  );

  const filteredPlugins = useMemo(() => {
    const q = pluginQuery.trim().toLowerCase();
    if (!q) return activePlugins;
    return activePlugins.filter((p) => {
      const label = p.display_name || getPluginDisplayName(p.code_name);
      return (
        label.toLowerCase().includes(q) ||
        p.code_name.toLowerCase().includes(q)
      );
    });
  }, [activePlugins, pluginQuery]);

  const renderNavContent = (isCompact: boolean, closeOnNav: boolean) => (
    <>
      {/* Brand Lockup */}
      <div className="h-[60px] py-3 flex items-center justify-between px-4 shrink-0 border-b border-white/10">
        <Link
          href="/launchpad"
          onClick={closeOnNav ? onCloseMobile : undefined}
          className="flex items-center gap-2.5 overflow-hidden group"
        >
          <ProteusBrandBadge />
          {!isCompact && (
            <div className="flex flex-col leading-none">
              <div className="flex items-center gap-1.5">
                <span className="font-heading text-[15px] font-bold tracking-tight text-white whitespace-nowrap">
                  Proteus <span className="text-sky-400">OS</span>
                </span>
                <span className="text-[9.5px] font-mono font-semibold px-1.5 py-0.5 rounded bg-blue-500/20 text-sky-300 border border-blue-400/25">
                  ICTU
                </span>
              </div>
              <span className="text-[11px] text-slate-400 mt-1 whitespace-nowrap">
                Enterprise H-P-D-I Platform
              </span>
            </div>
          )}
        </Link>
        {closeOnNav && (
          <button
            type="button"
            onClick={onCloseMobile}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 md:hidden cursor-pointer"
            aria-label="Đóng thanh điều hướng"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      {/* Grouped Navigation */}
      <nav
        aria-label="Điều hướng chính"
        className="flex-1 py-3.5 px-2.5 space-y-4 overflow-y-auto"
      >
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="space-y-1">
            {!isCompact ? (
              <div className="px-2.5 pb-1 text-[10.5px] font-bold uppercase tracking-wider text-slate-400/80">
                {group.title}
              </div>
            ) : (
              <div className="mx-2 my-1 h-px bg-white/10" />
            )}
            {group.items.map((item) => {
              const isActive =
                pathname === item.href || pathname.startsWith(item.href + "/");
              return (
                <Link
                  key={item.id}
                  href={item.href}
                  onClick={closeOnNav ? onCloseMobile : undefined}
                  className={clsx(
                    "sidebar-nav-item",
                    isActive && "sidebar-nav-item--active",
                    item.highlight &&
                      !isActive &&
                      "bg-blue-500/10 text-sky-300 border-blue-500/20 hover:bg-blue-500/20",
                    isCompact ? "justify-center px-2 py-2.5" : "px-2.5 py-2"
                  )}
                  title={isCompact ? item.label : undefined}
                  aria-current={isActive ? "page" : undefined}
                >
                  <item.icon
                    className={clsx(
                      "w-[17px] h-[17px] shrink-0",
                      item.highlight && !isActive && "text-sky-400"
                    )}
                    strokeWidth={isActive ? 2.1 : 1.75}
                  />
                  {!isCompact && (
                    <span className="truncate flex-1">{item.label}</span>
                  )}
                  {!isCompact && item.highlight && (
                    <span className="text-[9.5px] font-bold px-1.5 py-0.5 rounded bg-blue-500/25 text-sky-200 shrink-0">
                      NEW
                    </span>
                  )}
                  {!isCompact && item.id === "approvals" && pendingCount > 0 && (
                    <span
                      className="text-[10px] font-bold px-1.5 py-0.5 rounded-full text-white tabular-nums shrink-0"
                      style={{ background: "var(--amber)" }}
                    >
                      {pendingCount > 99 ? "99+" : pendingCount}
                    </span>
                  )}
                </Link>
              );
            })}
          </div>
        ))}

        {/* Dynamic Active Business Plugins (Collapsible + Searchable!) */}
        {activePlugins.length > 0 && (
          <div className="space-y-1.5 pt-1 border-t border-white/10">
            {!isCompact ? (
              <>
                <button
                  type="button"
                  onClick={() => setPluginsExpanded((v) => !v)}
                  className="w-full px-2.5 py-1 flex items-center justify-between text-[10.5px] font-bold uppercase tracking-wider text-slate-400/90 hover:text-white transition-colors cursor-pointer"
                >
                  <span>Phân hệ Nghiệp vụ</span>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 border border-emerald-500/25 tabular-nums">
                      {activePlugins.length}
                    </span>
                    <ChevronDown
                      className={clsx(
                        "w-3.5 h-3.5 transition-transform",
                        !pluginsExpanded && "-rotate-90"
                      )}
                    />
                  </div>
                </button>

                {pluginsExpanded && activePlugins.length >= 5 && (
                  <div className="px-2 pb-1">
                    <div className="relative">
                      <Search className="w-3 h-3 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        value={pluginQuery}
                        onChange={(e) => setPluginQuery(e.target.value)}
                        placeholder="Lọc nhanh phân hệ..."
                        aria-label="Lọc nhanh phân hệ"
                        className="w-full h-7 pl-7 pr-2 rounded-lg bg-white/5 border border-white/10 text-[11.5px] text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-blue-400/60"
                      />
                    </div>
                  </div>
                )}
              </>
            ) : (
              <div className="mx-2 my-1 h-px bg-white/10" />
            )}

            {(isCompact || pluginsExpanded) &&
              filteredPlugins.map((plugin) => {
                const href = `/plugins/${plugin.code_name}`;
                const isActive =
                  pathname === href || pathname.startsWith(href + "/");
                const label =
                  plugin.display_name || getPluginDisplayName(plugin.code_name);
                const visual = getPluginVisual(
                  plugin.code_name,
                  plugin.category,
                  "w-[16px] h-[16px]"
                );
                return (
                  <Link
                    key={plugin.id || plugin.code_name}
                    href={href}
                    onClick={closeOnNav ? onCloseMobile : undefined}
                    className={clsx(
                      "sidebar-nav-item",
                      isActive && "sidebar-nav-item--active",
                      isCompact ? "justify-center px-2 py-2.5" : "px-2.5 py-2"
                    )}
                    title={isCompact ? label : undefined}
                    aria-current={isActive ? "page" : undefined}
                  >
                    <span
                      className="shrink-0"
                      style={{
                        color: isActive ? "#FFFFFF" : visual.accentColor,
                      }}
                    >
                      {visual.icon}
                    </span>
                    {!isCompact && <span className="truncate">{label}</span>}
                  </Link>
                );
              })}
          </div>
        )}
      </nav>
    </>
  );

  return (
    <>
      {/* Desktop Sidebar */}
      <aside
        className={clsx(
          "hidden md:flex flex-col h-full shrink-0 sidebar-rail transition-[width] duration-200",
          collapsed ? "w-[68px]" : "w-[252px]"
        )}
      >
        {renderNavContent(collapsed, false)}

        {/* Security Status + Footer Collapse Control */}
        <div className="p-2.5 border-t border-white/10 shrink-0 space-y-1.5">
          {!collapsed && (
            <div className="px-2.5 py-1.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-between text-[11px]">
              <span className="flex items-center gap-1.5 text-emerald-300 font-semibold">
                <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
                <span>Zero-Trust RLS</span>
              </span>
              <span className="text-[10px] font-mono text-emerald-400/90">
                SSO ON
              </span>
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className={clsx(
              "w-full h-9 rounded-xl text-xs font-medium flex items-center gap-2 text-slate-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer",
              collapsed ? "justify-center px-0" : "justify-start px-2.5"
            )}
            aria-label={
              collapsed ? "Mở rộng thanh điều hướng" : "Thu gọn thanh điều hướng"
            }
          >
            {collapsed ? (
              <PanelLeftOpen className="w-4 h-4 shrink-0" />
            ) : (
              <>
                <PanelLeftClose className="w-4 h-4 shrink-0" />
                <span>Thu gọn thanh bên</span>
              </>
            )}
          </button>
        </div>
      </aside>

      {/* Mobile Drawer Overlay */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-[2px] animate-fade-in"
            onClick={onCloseMobile}
          />
          <aside className="relative z-10 flex flex-col w-[268px] max-w-[82vw] h-full sidebar-rail shadow-modal animate-fade-in">
            {renderNavContent(false, true)}
          </aside>
        </div>
      )}
    </>
  );
}
