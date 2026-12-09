// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useState, useEffect } from "react";
import { createPortal } from "react-dom";
import { usePlugins } from "@/hooks/usePlugins";
import { AppIcon } from "@/components/ui/AppIcon";
import { useSession } from "next-auth/react";
import { useNotificationStore } from "@/store/notificationStore";
import {
  Blocks,
  BarChart3,
  FileText,
  MessageSquare,
  Workflow,
  X,
  Store,
  Bot,
  Calendar,
  RefreshCw,
  ExternalLink,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/store/authStore";
import { useRBAC } from "@/hooks/useRBAC";
import { useLang } from "@/components/i18n/LanguageContext";
import { SLAComplianceCard } from "@/components/sla/SLAComplianceCard";
import { getPluginVisual } from "@/lib/pluginMeta";

const N8N_URL = process.env.NEXT_PUBLIC_N8N_URL || "http://workflow.proteus.local";

interface MetabaseDashboardOption {
  dashboard_id: number;
  plugin_code: string;
  plugin_name: string;
  title: string;
}

export function LaunchpadClient() {
  const { data: session } = useSession();
  const { hasRole } = useAuthStore();
  const { isAdmin: rbacAdmin, canAccessPlugin } = useRBAC();
  const isAdmin =
    Boolean(rbacAdmin) ||
    hasRole("tenant_admin") ||
    hasRole("superadmin") ||
    hasRole("system_admin") ||
    hasRole("admin");
  const { plugins, isLoading } = usePlugins();
  const [activeApp, setActiveApp] = useState<string | null>(null);
  const [iframeUrl, setIframeUrl] = useState<string | null>(null);
  const [isIframeLoading, setIsIframeLoading] = useState(false);
  const [mbDashboards, setMbDashboards] = useState<MetabaseDashboardOption[]>([]);
  const [selectedDashboardId, setSelectedDashboardId] = useState<number | null>(null);
  const [isMbSyncing, setIsMbSyncing] = useState(false);
  const [mbEmptyReason, setMbEmptyReason] = useState<string | null>(null);
  const [mbPublicUrl, setMbPublicUrl] = useState<string | null>(null);
  const [isMounted, setIsMounted] = useState(false);
  const addToast = useNotificationStore((state) => state.addToast);
  const router = useRouter();
  const { t, lang } = useLang();

  useEffect(() => {
    setIsMounted(true);
  }, []);

  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape" && activeApp) closeIframe();
    };
    document.addEventListener("keydown", handleEsc);
    return () => document.removeEventListener("keydown", handleEsc);
  }, [activeApp]);

  const openIframe = (appId: string, url: string) => {
    setActiveApp(appId);
    setIframeUrl(url);
    setIsIframeLoading(true);
  };

  const loadMetabaseEmbedUrl = async (dashboardId: number) => {
    setIsIframeLoading(true);
    setMbEmptyReason(null);
    const res = await fetch(`/api/embed/metabase?dashboard_id=${dashboardId}`);
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data?.url) {
      throw new Error(data?.error || "Không thể tải báo cáo Metabase");
    }
    setIframeUrl(data.url);
  };

  const handleSelectMetabaseDashboard = async (dashboardId: number) => {
    setSelectedDashboardId(dashboardId);
    try {
      await loadMetabaseEmbedUrl(dashboardId);
    } catch (err) {
      setIsIframeLoading(false);
      addToast("error", err instanceof Error ? err.message : "Không thể tải báo cáo Metabase");
    }
  };

  const runMetabaseSync = async (): Promise<{
    dashboards: MetabaseDashboardOption[];
    emptyReason: string | null;
  }> => {
    setIsMbSyncing(true);
    try {
      const syncRes = await fetch("/api/embed/metabase/sync", { method: "POST" });
      const syncData = await syncRes.json().catch(() => ({}));
      if (!syncRes.ok) {
        throw new Error(syncData?.error || "Đồng bộ Metabase thất bại");
      }
      if (typeof syncData?.metabase_url === "string" && syncData.metabase_url) {
        setMbPublicUrl(syncData.metabase_url);
      }
      const syncedList: MetabaseDashboardOption[] = Array.isArray(syncData?.dashboards)
        ? syncData.dashboards
        : [];
      setMbDashboards(syncedList);
      let emptyReason: string | null = null;
      if (syncedList.length === 0) {
        const firstErr =
          Array.isArray(syncData?.errors) && syncData.errors.length > 0
            ? String(syncData.errors[0]?.error || "").trim()
            : "";
        const hasUnavailable =
          Array.isArray(syncData?.skipped) &&
          syncData.skipped.some((s: { reason?: string }) => s?.reason === "metabase_unavailable");
        if (firstErr) {
          emptyReason = `Đồng bộ Metabase chưa thành công: ${firstErr}`;
        } else if (hasUnavailable) {
          emptyReason =
            "Backend chưa xác thực được tới Metabase Admin API (kiểm tra METABASE_API_KEY hoặc kết nối PostgreSQL trên Metabase).";
        }
      }
      return { dashboards: syncedList, emptyReason };
    } finally {
      setIsMbSyncing(false);
    }
  };

  const handleSyncMetabase = async () => {
    setMbEmptyReason(null);
    setIsIframeLoading(true);
    try {
      const { dashboards: list, emptyReason } = await runMetabaseSync();
      if (list.length === 0) {
        setIframeUrl(null);
        setSelectedDashboardId(null);
        setIsIframeLoading(false);
        const reasonMsg =
          emptyReason ||
          "Chưa tạo được dashboard BI nào. Hãy kiểm tra lại kết nối Metabase hoặc cài đặt ít nhất một phân hệ có dữ liệu.";
        setMbEmptyReason(reasonMsg);
        addToast("error", reasonMsg);
        return;
      }
      const targetId =
        selectedDashboardId && list.some((d) => d.dashboard_id === selectedDashboardId)
          ? selectedDashboardId
          : list[0].dashboard_id;
      setSelectedDashboardId(targetId);
      await loadMetabaseEmbedUrl(targetId);
      addToast("success", "Đã đồng bộ dashboard Metabase BI thành công");
    } catch (err) {
      setIsIframeLoading(false);
      const errMsg = err instanceof Error ? err.message : "Không thể đồng bộ Metabase";
      setMbEmptyReason(errMsg);
      addToast("error", errMsg);
    }
  };

  const handleOpenMetabase = async () => {
    setActiveApp("metabase");
    setIsIframeLoading(true);
    setIframeUrl(null);
    setMbEmptyReason(null);
    try {
      const listRes = await fetch("/api/embed/metabase/dashboards");
      const listData = await listRes.json().catch(() => ({}));
      if (!listRes.ok) {
        throw new Error(listData?.error || "Không thể tải danh sách dashboard Metabase");
      }
      if (typeof listData?.metabase_url === "string" && listData.metabase_url) {
        setMbPublicUrl(listData.metabase_url);
      }
      let list: MetabaseDashboardOption[] = Array.isArray(listData?.dashboards)
        ? listData.dashboards
        : [];
      let syncEmptyReason: string | null = null;

      if (list.length === 0 && isAdmin) {
        try {
          const synced = await runMetabaseSync();
          list = synced.dashboards;
          syncEmptyReason = synced.emptyReason;
        } catch (syncErr) {
          list = [];
          syncEmptyReason =
            syncErr instanceof Error ? syncErr.message : "Không thể đồng bộ Metabase";
        }
      }

      setMbDashboards(list);
      if (list.length === 0) {
        setSelectedDashboardId(null);
        setIframeUrl(null);
        setIsIframeLoading(false);
        setMbEmptyReason(
          syncEmptyReason ||
            (isAdmin
              ? "Tổ chức chưa có dashboard BI nào được gắn. Nhấn 'Đồng bộ BI' để khởi tạo tự động cho các phân hệ đang chạy."
              : "Tổ chức chưa có dashboard BI khả dụng. Vui lòng liên hệ quản trị viên để đồng bộ báo cáo.")
        );
        return;
      }

      const target = list[0];
      setSelectedDashboardId(target.dashboard_id);
      await loadMetabaseEmbedUrl(target.dashboard_id);
    } catch (err) {
      setIsIframeLoading(false);
      addToast("error", err instanceof Error ? err.message : "Không thể tải báo cáo Metabase");
      setActiveApp(null);
    }
  };

  const closeIframe = () => {
    setActiveApp(null);
    setIframeUrl(null);
    setIsIframeLoading(false);
    setMbEmptyReason(null);
  };

  const handleOpenPlugin = (code_name: string) => {
    router.push(`/plugins/${code_name}`);
  };

  const getGreeting = () => {
    const hour = new Date().getHours();
    const timeOfDay =
      hour < 12
        ? t("launchpad.morning")
        : hour < 18
        ? t("launchpad.afternoon")
        : t("launchpad.evening");
    return lang === "en" ? `Good ${timeOfDay}` : `Chào buổi ${timeOfDay}`;
  };

  const visiblePlugins = plugins.filter((p) => {
    if (isAdmin) return true;
    if (typeof canAccessPlugin === "function") return canAccessPlugin(p);
    return Boolean(p.roles && p.roles.length > 0 && p.roles.some((r) => hasRole(r)));
  });

  const activePluginCount = visiblePlugins.filter((p) => p.status === "ACTIVE").length;

  return (
    <div className="relative">
      <div className="p-6 md:p-8 pb-24 max-w-[1200px] mx-auto space-y-8">
        {/* Executive Obsidian Hero Banner */}
        <div className="relative overflow-hidden rounded-2xl bg-[#0F172A] text-white p-6 md:p-8 border border-slate-800 shadow-elevated flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div
            className="pointer-events-none absolute inset-0 opacity-[0.07]"
            style={{
              backgroundImage:
                "linear-gradient(to right, #94A3B8 1px, transparent 1px), linear-gradient(to bottom, #94A3B8 1px, transparent 1px)",
              backgroundSize: "32px 32px",
            }}
            aria-hidden="true"
          />
          <div className="relative z-10">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 border border-white/15 text-xs font-medium text-slate-200 mb-3">
              <Calendar className="w-3.5 h-3.5 text-blue-400" />
              <span>
                {new Date().toLocaleDateString(lang === "en" ? "en-US" : "vi-VN", {
                  weekday: "long",
                  year: "numeric",
                  month: "long",
                  day: "numeric",
                })}
              </span>
            </div>
            <h1 className="text-2xl md:text-[28px] font-heading font-bold tracking-tight text-white">
              {getGreeting()}, {session?.user?.name || "bạn"}
            </h1>
            <p className="text-sm text-slate-300 mt-1.5 max-w-xl leading-relaxed">
              Trung tâm điều hành hợp nhất — hiện đang vận hành{" "}
              <span className="font-semibold text-white tabular-nums">{activePluginCount}</span> phân hệ nghiệp vụ cùng trợ lý Glass-box AI.
            </p>
          </div>

          <div className="relative z-10 flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => router.push("/ai")}
              className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-[13px] font-semibold bg-white/10 hover:bg-white/15 text-white border border-white/15 transition-colors cursor-pointer"
            >
              <Bot className="w-4 h-4 text-blue-400" />
              Proteus AI
            </button>
            <button
              type="button"
              onClick={() => router.push("/marketplace")}
              className="btn-accent py-2.5 px-4"
            >
              <Store className="w-4 h-4" />
              Marketplace
            </button>
          </div>
        </div>

        {/* System Core Tools (H-P-D) */}
        <section className="space-y-3.5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-heading font-semibold text-ink">
              {t("launchpad.system")}
            </h2>
            <span className="text-xs text-dim">Dịch vụ nền tảng lõi</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <AppIcon
              appName="Mattermost"
              subtitle="Giao tiếp & Phê duyệt"
              icon={<MessageSquare className="w-5 h-5 text-accent" strokeWidth={1.75} />}
              onClick={() => router.push("/chat")}
              isActive
            />
            <AppIcon
              appName="Outline Wiki"
              subtitle="Kho tri thức nội bộ"
              icon={<FileText className="w-5 h-5 text-ink-soft" strokeWidth={1.75} />}
              onClick={() => router.push("/wiki")}
              isActive
            />
            {isAdmin && (
              <AppIcon
                appName="n8n Workflow"
                subtitle="Tự động hóa quy trình"
                icon={<Workflow className="w-5 h-5" style={{ color: "var(--amber)" }} strokeWidth={1.75} />}
                onClick={() => openIframe("n8n", N8N_URL)}
                isActive
              />
            )}
            {isAdmin && (
              <AppIcon
                appName="Metabase"
                subtitle="Phân tích & Báo cáo BI"
                icon={<BarChart3 className="w-5 h-5" style={{ color: "var(--emerald)" }} strokeWidth={1.75} />}
                onClick={handleOpenMetabase}
                isActive
              />
            )}
          </div>
        </section>

        {/* Installed Business Modules */}
        <section className="space-y-3.5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <h2 className="text-sm font-heading font-semibold text-ink">
                {t("launchpad.plugins")}
              </h2>
              {!isLoading && visiblePlugins.length > 0 && (
                <span className="status-badge status-badge--active tabular-nums">
                  {activePluginCount} đang hoạt động
                </span>
              )}
            </div>
            {!isLoading && visiblePlugins.length > 0 && (
              <button
                type="button"
                onClick={() => router.push("/marketplace")}
                className="text-xs font-medium text-accent hover:underline cursor-pointer"
              >
                Quản lý ứng dụng
              </button>
            )}
          </div>

          {isLoading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
              {Array.from({ length: 6 }).map((_, i) => (
                <div
                  key={i}
                  className="card p-4 flex-row items-center gap-3.5 animate-pulse"
                >
                  <div className="w-11 h-11 rounded-lg bg-paper-subtle shrink-0" />
                  <div className="flex-1 space-y-2">
                    <div className="h-3.5 rounded bg-paper-subtle w-2/3" />
                    <div className="h-3 rounded bg-paper-subtle w-1/2" />
                  </div>
                </div>
              ))}
            </div>
          ) : visiblePlugins.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
              {visiblePlugins.map((plugin) => {
                const visual = getPluginVisual(plugin.code_name, plugin.category);
                return (
                  <AppIcon
                    key={plugin.id}
                    appName={plugin.display_name}
                    subtitle={plugin.category || plugin.code_name}
                    icon={<span style={{ color: visual.accentColor }}>{visual.icon}</span>}
                    onClick={() => handleOpenPlugin(plugin.code_name)}
                    isActive={plugin.status === "ACTIVE"}
                  />
                );
              })}
            </div>
          ) : (
            <div className="card p-10 text-center items-center border-dashed">
              <div className="w-12 h-12 rounded-xl flex items-center justify-center mb-4 bg-paper-subtle border border-line">
                <Blocks className="w-6 h-6 text-dim" />
              </div>
              <h3 className="text-base font-heading font-semibold text-ink mb-1.5">
                {t("launchpad.no_plugins")}
              </h3>
              <p className="text-sm text-muted max-w-md mb-5">
                Không gian làm việc của bạn chưa cài đặt phân hệ nghiệp vụ nào. Truy cập Marketplace để triển khai nhanh.
              </p>
              <button
                type="button"
                onClick={() => router.push("/marketplace")}
                className="btn-accent"
              >
                {t("launchpad.explore")}
              </button>
            </div>
          )}
        </section>

        {/* Generic SLA Watchdog Compliance Summary */}
        <SLAComplianceCard isAdmin={isAdmin} />
      </div>

      {/* Fullscreen Iframe Overlay — render qua Portal ra document.body để không bị Topbar che khuất */}
      {isMounted &&
        activeApp &&
        (iframeUrl || activeApp === "metabase") &&
        createPortal(
          <div className="fixed inset-0 z-[200] flex flex-col bg-paper animate-fade-in">
            <div className="h-14 flex items-center justify-between px-4 md:px-6 shrink-0 border-b border-line bg-paper-raised gap-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <span className="pulse-dot shrink-0" />
                <h2 className="text-sm font-semibold text-ink truncate">
                  {activeApp === "metabase"
                    ? "Metabase Analytics"
                    : activeApp === "n8n"
                    ? "n8n Workflow"
                    : plugins.find((p) => p.code_name === activeApp)?.display_name || activeApp}
                </h2>
              </div>

              <div className="flex items-center gap-2 min-w-0">
                {activeApp === "metabase" && mbDashboards.length > 0 && (
                  <select
                    aria-label="Chọn dashboard Metabase"
                    value={selectedDashboardId ?? ""}
                    onChange={(e) => {
                      const id = Number(e.target.value);
                      if (Number.isFinite(id) && id > 0) {
                        void handleSelectMetabaseDashboard(id);
                      }
                    }}
                    className="h-8 max-w-[280px] rounded-lg border border-line bg-paper px-2.5 text-xs font-medium text-ink focus:outline-none focus:ring-2 focus:ring-accent"
                  >
                    {mbDashboards.map((d) => (
                      <option key={d.dashboard_id} value={d.dashboard_id}>
                        {d.title}
                      </option>
                    ))}
                  </select>
                )}
                {activeApp === "metabase" && isAdmin && (
                  <button
                    type="button"
                    onClick={() => void handleSyncMetabase()}
                    disabled={isMbSyncing}
                    className="btn-ghost btn-sm text-xs inline-flex items-center gap-1.5 shrink-0"
                    title="Đồng bộ dashboard BI cho các phân hệ đã cài"
                  >
                    <RefreshCw
                      className={`w-3.5 h-3.5 ${isMbSyncing ? "animate-spin" : ""}`}
                    />
                    <span>{isMbSyncing ? "Đang đồng bộ..." : "Đồng bộ BI"}</span>
                  </button>
                )}
                {activeApp === "metabase" && mbPublicUrl && (
                  <a
                    href={mbPublicUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-ghost btn-sm text-xs inline-flex items-center gap-1.5 shrink-0"
                    title="Mở Metabase trong tab mới"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">Mở tab mới</span>
                  </a>
                )}
                <button
                  type="button"
                  onClick={closeIframe}
                  className="btn-ghost btn-sm shrink-0"
                  title="Đóng (Esc)"
                >
                  <X className="w-4 h-4" />
                  Đóng
                </button>
              </div>
            </div>
            <div className="flex-1 relative">
              {isIframeLoading && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 z-10 bg-paper">
                  <div
                    className="w-7 h-7 border-2 rounded-full animate-spin"
                    style={{ borderColor: "var(--line)", borderTopColor: "var(--accent)" }}
                  />
                  <span className="text-xs text-muted">
                    {isMbSyncing ? "Đang đồng bộ dashboard BI..." : "Đang tải ứng dụng..."}
                  </span>
                </div>
              )}
              {activeApp === "metabase" && mbEmptyReason && !iframeUrl && !isIframeLoading ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center bg-paper">
                  <div className="w-12 h-12 rounded-xl flex items-center justify-center mb-4 bg-paper-subtle border border-line">
                    <BarChart3 className="w-6 h-6 text-muted" />
                  </div>
                  <h3 className="text-base font-heading font-semibold text-ink mb-2">
                    Chưa có báo cáo Metabase BI
                  </h3>
                  <p className="text-sm text-muted max-w-md mb-5">{mbEmptyReason}</p>
                  <div className="flex flex-wrap items-center justify-center gap-3">
                    {isAdmin && (
                      <button
                        type="button"
                        onClick={() => void handleSyncMetabase()}
                        disabled={isMbSyncing}
                        className="btn-accent inline-flex items-center gap-2"
                      >
                        <RefreshCw
                          className={`w-4 h-4 ${isMbSyncing ? "animate-spin" : ""}`}
                        />
                        Đồng bộ BI ngay
                      </button>
                    )}
                    {mbPublicUrl && (
                      <a
                        href={mbPublicUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn-ghost inline-flex items-center gap-2"
                      >
                        <ExternalLink className="w-4 h-4" />
                        Mở Metabase trực tiếp
                      </a>
                    )}
                  </div>
                </div>
              ) : iframeUrl ? (
                <iframe
                  key={iframeUrl}
                  src={iframeUrl}
                  className="w-full h-full border-none"
                  onLoad={() => setIsIframeLoading(false)}
                  allow="clipboard-read; clipboard-write; fullscreen"
                  sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
                />
              ) : null}
            </div>
          </div>,
          document.body
        )}
    </div>
  );
}
