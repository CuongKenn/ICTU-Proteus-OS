// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useState } from "react";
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
  }[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    title: "Không gian làm việc",
    items: [
      { id: "launchpad", label: "Dashboard", icon: LayoutDashboard, href: "/launchpad" },
      { id: "desktop", label: "Windows 11 OS", icon: Monitor, href: "/desktop" },
      { id: "approvals", label: "Phê duyệt", icon: ClipboardCheck, href: "/approvals" },
      { id: "digital-twin", label: "Bản sao số (Digital Twin)", icon: Network, href: "/digital-twin" },
      { id: "ai", label: "Proteus AI", icon: Bot, href: "/ai" },
      { id: "marketplace", label: "Marketplace", icon: Store, href: "/marketplace" },
    ],
  },
  {
    title: "Cộng tác & Ứng dụng",
    items: [
      { id: "chat", label: "Mattermost", icon: MessageSquare, href: "/chat" },
      { id: "wiki", label: "Outline Wiki", icon: FileText, href: "/wiki" },
    ],
  },
  {
    title: "Quản trị hệ thống",
    items: [
      { id: "settings", label: "Settings", icon: Settings, href: "/settings" },
    ],
  },
];

interface SidebarProps {
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

function ProteusMark() {
  return (
    <svg
      width="30"
      height="30"
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="shrink-0"
      aria-hidden="true"
    >
      <rect width="32" height="32" rx="9" fill="#2563EB" />
      <path
        d="M9 10.5L16 6.5L23 10.5V18.5L16 22.5L9 18.5V10.5Z"
        stroke="white"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <circle cx="16" cy="14.5" r="2.5" fill="white" />
      <path d="M16 22.5V26" stroke="white" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export function Sidebar({ mobileOpen = false, onCloseMobile }: SidebarProps) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const { plugins } = usePlugins();
  const { canAccessPlugin } = useRBAC();
  const pendingCount = useNotificationStore((s) => s.pendingCount);

  const activePlugins = (plugins || []).filter(
    (p) =>
      String(p.status).toUpperCase() === "ACTIVE" &&
      (typeof canAccessPlugin === "function" ? canAccessPlugin(p) : true)
  );

  const renderNavContent = (isCompact: boolean, closeOnNav: boolean) => (
    <>
      {/* Brand Lockup */}
      <div className="h-14 flex items-center justify-between px-4 shrink-0 border-b border-white/10">
        <Link
          href="/launchpad"
          onClick={closeOnNav ? onCloseMobile : undefined}
          className="flex items-center gap-2.5 overflow-hidden"
        >
          <ProteusMark />
          {!isCompact && (
            <div className="flex flex-col leading-none">
              <span className="font-heading text-[15px] font-bold tracking-tight text-white whitespace-nowrap">
                Proteus <span className="text-blue-400">OS</span>
              </span>
              <span className="text-[11px] text-slate-400 mt-0.5 whitespace-nowrap">
                Enterprise Workspace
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
      <nav aria-label="Điều hướng chính" className="flex-1 py-4 px-2.5 space-y-5 overflow-y-auto">
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="space-y-1">
            {!isCompact ? (
              <div className="px-2.5 pb-1 text-[11px] font-semibold text-slate-400/90 tracking-wide">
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
                    isCompact ? "justify-center px-2 py-2.5" : "px-2.5 py-2"
                  )}
                  title={isCompact ? item.label : undefined}
                  aria-current={isActive ? "page" : undefined}
                >
                  <item.icon className="w-[17px] h-[17px] shrink-0" strokeWidth={isActive ? 2.1 : 1.75} />
                  {!isCompact && <span className="truncate flex-1">{item.label}</span>}
                  {!isCompact && item.id === "approvals" && pendingCount > 0 && (
                    <span
                      className="text-[10px] font-semibold px-1.5 py-0.2 rounded-full text-white tabular-nums shrink-0"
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

        {/* Dynamic Active Business Plugins */}
        {activePlugins.length > 0 && (
          <div className="space-y-1">
            {!isCompact ? (
              <div className="px-2.5 pb-1 flex items-center justify-between text-[11px] font-semibold text-slate-400/90 tracking-wide">
                <span>Phân hệ đang chạy</span>
                <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-white/10 text-slate-300 tabular-nums">
                  {activePlugins.length}
                </span>
              </div>
            ) : (
              <div className="mx-2 my-1 h-px bg-white/10" />
            )}
            {activePlugins.map((plugin) => {
              const href = `/plugins/${plugin.code_name}`;
              const isActive = pathname === href || pathname.startsWith(href + "/");
              const label = plugin.display_name || getPluginDisplayName(plugin.code_name);
              const visual = getPluginVisual(plugin.code_name, plugin.category, "w-[16px] h-[16px]");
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
                  <span className="shrink-0" style={{ color: isActive ? "#FFFFFF" : visual.accentColor }}>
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
          collapsed ? "w-[66px]" : "w-[244px]"
        )}
      >
        {renderNavContent(collapsed, false)}

        {/* Footer Collapse Control */}
        <div className="p-2.5 border-t border-white/10 shrink-0">
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className={clsx(
              "w-full h-9 rounded-xl text-xs font-medium flex items-center gap-2 text-slate-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer",
              collapsed ? "justify-center px-0" : "justify-start px-2.5"
            )}
            aria-label={collapsed ? "Mở rộng thanh điều hướng" : "Thu gọn thanh điều hướng"}
          >
            {collapsed ? (
              <PanelLeftOpen className="w-4 h-4 shrink-0" />
            ) : (
              <>
                <PanelLeftClose className="w-4 h-4 shrink-0" />
                <span>Thu gọn</span>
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
