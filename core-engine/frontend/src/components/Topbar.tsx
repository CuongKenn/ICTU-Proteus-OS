// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useSession, signOut } from "next-auth/react";
import { usePathname } from "next/navigation";
import {
  Bell,
  Bot,
  ChevronDown,
  ChevronRight,
  Download,
  LogOut,
  Menu,
  Monitor,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { NotificationPanel } from "@/components/NotificationPanel";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { LanguageToggle } from "@/components/i18n/LanguageToggle";
import { useNotificationStore } from "@/store/notificationStore";
import { usePwaStore } from "@/store/pwaStore";
import { getPluginDisplayName } from "@/lib/pluginMeta";

interface TopbarProps {
  onOpenMobileMenu?: () => void;
}

export function Topbar({ onOpenMobileMenu }: TopbarProps) {
  const { data: session } = useSession();
  const pathname = usePathname();
  const [showNotifications, setShowNotifications] = useState(false);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const bellUnreadCount = useNotificationStore((s) => s.bellUnreadCount);
  const fetchServerNotifications = useNotificationStore(
    (s) => s.fetchServerNotifications
  );
  const canInstallPwa = usePwaStore((s) => s.canInstall);
  const isPwaInstalled = usePwaStore((s) => s.isInstalled);
  const promptPwaInstall = usePwaStore((s) => s.promptInstall);
  const cleanupPwaOnLogout = usePwaStore((s) => s.cleanupOnLogout);

  const handleLogout = async () => {
    try {
      await cleanupPwaOnLogout();
    } catch {
      // Best-effort SW cache cleanup
    }
    try {
      const res = await fetch("/api/auth/federated-logout");
      const data = await res.json();
      await signOut({ redirect: false });
      window.location.href = data.url || "/login";
    } catch {
      await signOut({ callbackUrl: "/login" });
    }
  };

  const pageMeta = (() => {
    if (pathname.startsWith("/launchpad"))
      return { title: "Dashboard Điều hành", pill: "H-P-D-I Workspace" };
    if (pathname.startsWith("/approvals"))
      return { title: "Trung tâm Phê duyệt", pill: "HITL & SLA Gate" };
    if (pathname.startsWith("/digital-twin"))
      return { title: "Bản sao số (Digital Twin)", pill: "ETSI NGSI-LD v1.6" };
    if (pathname.startsWith("/ai"))
      return { title: "Proteus AI", pill: "Z3 Formal Proof" };
    if (pathname.startsWith("/marketplace"))
      return { title: "Chợ Ứng dụng", pill: "Micro-Frontend Store" };
    if (pathname.startsWith("/settings"))
      return { title: "Cài đặt Hệ thống", pill: "Tenant & RBAC" };
    if (pathname.startsWith("/chat"))
      return { title: "Mattermost Chat", pill: "Keycloak SSO" };
    if (pathname.startsWith("/wiki"))
      return { title: "Outline Wiki", pill: "RAG Knowledge" };
    if (pathname.startsWith("/plugins/")) {
      const slug = pathname.replace("/plugins/", "").split("/")[0];
      return {
        title: slug ? getPluginDisplayName(slug) : "Phân hệ",
        pill: "Active MFE",
      };
    }
    return { title: "Workspace", pill: "Proteus OS" };
  })();

  const userInitial = (session?.user?.name || session?.user?.email || "U")
    .trim()
    .charAt(0)
    .toUpperCase();

  return (
    <header className="relative z-40 h-[60px] py-2.5 flex items-center justify-between px-4 md:px-6 shrink-0 bg-paper-white/90 backdrop-blur-xl border-b border-line shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
      {/* Left: Mobile drawer button + Modern Enterprise Breadcrumb */}
      <div className="flex items-center gap-2.5 min-w-0">
        {onOpenMobileMenu && (
          <button
            type="button"
            onClick={onOpenMobileMenu}
            className="icon-btn p-2 -ml-1 md:hidden"
            aria-label="Mở menu điều hướng"
          >
            <Menu className="w-5 h-5" />
          </button>
        )}
        <nav
          aria-label="Breadcrumb"
          className="flex items-center gap-2 text-sm min-w-0"
        >
          <span className="text-dim font-medium hidden sm:inline">
            ICTU Proteus OS
          </span>
          <ChevronRight className="w-3.5 h-3.5 text-ghost hidden sm:inline shrink-0" />
          <span className="font-heading font-bold text-ink truncate">
            {pageMeta.title}
          </span>
          <span className="hidden lg:inline-flex items-center px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-accent-soft text-accent border border-accent/20 shrink-0">
            {pageMeta.pill}
          </span>
        </nav>
      </div>

      {/* Right: Executive Quick Switchers & Utility Controls */}
      <div className="flex items-center gap-1.5 sm:gap-2">
        {/* Live Zero-Trust Security Pill */}
        <span className="hidden xl:inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">
          <ShieldCheck className="w-3.5 h-3.5" />
          <span>RLS Protected</span>
        </span>

        {/* PWA Install Prompt Button */}
        {canInstallPwa && !isPwaInstalled && (
          <button
            type="button"
            onClick={() => void promptPwaInstall()}
            className="hidden sm:inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg text-xs font-semibold border border-line-hi bg-paper-subtle/70 hover:bg-accent-soft hover:border-accent/40 hover:text-accent text-ink-soft transition-colors cursor-pointer"
            title="Cài đặt Proteus OS thành ứng dụng PWA"
            aria-label="Cài đặt ứng dụng"
          >
            <Download className="w-3.5 h-3.5 text-accent" />
            <span>Cài App</span>
          </button>
        )}

        {/* Proteus AI Quick Route */}
        {!pathname.startsWith("/ai") && (
          <Link
            href="/ai"
            title="Mở Trung tâm Trợ lý Proteus AI"
            className="hidden md:inline-flex h-8 px-2.5 rounded-lg border border-line-hi bg-paper-subtle/70 hover:border-accent/40 hover:bg-accent-soft hover:text-accent text-ink-soft text-xs font-semibold items-center gap-1.5 transition-colors"
          >
            <Bot className="w-3.5 h-3.5 text-accent" />
            <span>Proteus AI</span>
          </Link>
        )}

        {/* Windows 11 OS Mode Switcher */}
        <Link
          href="/desktop"
          title="Chuyển sang Giao diện Hệ điều hành Windows 11"
          className="h-8 px-3 rounded-lg bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm transition-all"
        >
          <svg
            width="13"
            height="13"
            viewBox="0 0 24 24"
            fill="none"
            aria-hidden="true"
            className="shrink-0"
          >
            <rect
              x="2.5"
              y="2.5"
              width="8.5"
              height="8.5"
              rx="1.5"
              fill="currentColor"
            />
            <rect
              x="13"
              y="2.5"
              width="8.5"
              height="8.5"
              rx="1.5"
              fill="currentColor"
            />
            <rect
              x="2.5"
              y="13"
              width="8.5"
              height="8.5"
              rx="1.5"
              fill="currentColor"
            />
            <rect
              x="13"
              y="13"
              width="8.5"
              height="8.5"
              rx="1.5"
              fill="currentColor"
            />
          </svg>
          <span className="hidden sm:inline">Windows 11 OS</span>
        </Link>
        <LanguageToggle />
        <ThemeToggle />

        {/* Notifications */}
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              const nextOpen = !showNotifications;
              setShowNotifications(nextOpen);
              setShowUserMenu(false);
              if (nextOpen) {
                void fetchServerNotifications();
              }
            }}
            className="icon-btn p-2 relative"
            aria-label="Thông báo"
          >
            <Bell className="w-[18px] h-[18px]" />
            {bellUnreadCount > 0 && (
              <span
                className="absolute top-1 right-1 min-w-[16px] h-4 px-1 text-[10px] font-semibold text-white rounded-full flex items-center justify-center pointer-events-none tabular-nums"
                style={{
                  background: "var(--rose)",
                }}
              >
                {bellUnreadCount > 99 ? "99+" : bellUnreadCount}
              </span>
            )}
          </button>
          {showNotifications && (
            <>
              <div
                className="fixed inset-0 z-40"
                onClick={() => setShowNotifications(false)}
              />
              <div className="absolute right-0 top-full mt-2 z-50">
                <NotificationPanel
                  onClose={() => setShowNotifications(false)}
                  currentUserId={
                    (session?.user as { id?: string } | undefined)?.id ?? null
                  }
                  currentUserEmail={session?.user?.email ?? null}
                />
              </div>
            </>
          )}
        </div>

        {/* Divider */}
        {session?.user && (
          <div className="h-5 w-px bg-line mx-0.5 hidden sm:block" />
        )}

        {/* User Menu */}
        {session?.user && (
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setShowUserMenu((v) => !v);
                setShowNotifications(false);
              }}
              className="flex items-center gap-2 px-2 py-1.5 rounded-xl hover:bg-paper-subtle border border-transparent hover:border-line transition-all cursor-pointer"
              aria-expanded={showUserMenu}
              aria-haspopup="menu"
            >
              <div
                className="w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold text-white shrink-0 shadow-sm"
                style={{
                  background:
                    "linear-gradient(135deg, #2563EB 0%, #4F46E5 100%)",
                }}
              >
                {userInitial}
              </div>
              <span className="text-[13px] font-semibold text-ink hidden lg:inline max-w-[140px] truncate">
                {session.user.name}
              </span>
              <ChevronDown
                className={`w-3.5 h-3.5 text-dim transition-transform duration-150 ${
                  showUserMenu ? "rotate-180" : ""
                }`}
              />
            </button>

            {showUserMenu && (
              <>
                <div
                  className="fixed inset-0 z-40"
                  onClick={() => setShowUserMenu(false)}
                />
                <div
                  role="menu"
                  className="absolute right-0 mt-2 w-60 rounded-2xl py-1.5 z-50 bg-paper-white border border-line-hi shadow-elevated animate-scale-in origin-top-right"
                >
                  <div className="px-4 py-3 border-b border-line">
                    <p className="text-[13px] font-bold text-ink truncate">
                      {session.user.name}
                    </p>
                    <p className="text-xs text-dim truncate mt-0.5">
                      {session.user.email}
                    </p>
                  </div>
                  <div className="p-1.5 space-y-0.5">
                    <Link
                      href="/desktop"
                      onClick={() => setShowUserMenu(false)}
                      className="w-full px-3 py-2 text-[13px] font-medium rounded-xl transition-colors flex items-center gap-2.5 text-ink hover:bg-paper-subtle"
                    >
                      <Monitor className="w-4 h-4 text-accent" />
                      Chế độ Windows 11 OS
                    </Link>
                    <Link
                      href="/settings"
                      onClick={() => setShowUserMenu(false)}
                      className="w-full px-3 py-2 text-[13px] font-medium rounded-xl transition-colors flex items-center gap-2.5 text-ink hover:bg-paper-subtle"
                    >
                      <Settings className="w-4 h-4 text-muted" />
                      Cài đặt Hệ thống
                    </Link>
                    <div className="my-1 h-px bg-line" />
                    <button
                      type="button"
                      role="menuitem"
                      onClick={handleLogout}
                      className="w-full text-left px-3 py-2 text-[13px] font-medium rounded-xl transition-colors flex items-center gap-2.5 text-error hover:bg-error/10 cursor-pointer"
                    >
                      <LogOut className="w-4 h-4" />
                      Đăng xuất
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </header>
  );
}
