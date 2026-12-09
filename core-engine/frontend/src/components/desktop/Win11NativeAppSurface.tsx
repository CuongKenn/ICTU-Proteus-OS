// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Win11NativeAppSurface — Direct Native React Window Surface Engine
// Ensures 100% synchronization with Web Mode:
// - Mattermost & Outline Wiki use direct 1-level <SsoEmbed> (identical to /chat & /wiki, zero double-iframe!)
// - Digital Twin, Approvals, Marketplace, Settings, Launchpad share the exact same React/Zustand/NextAuth stores
// - Micro-Frontend Business Plugins use single-level MFE embed + PokaYokeGuideBar + live Theme postMessage sync

"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Blocks,
  BookOpen,
  Search,
  ShieldAlert,
  SquareSplitHorizontal,
  Store,
} from "lucide-react";
import { clsx } from "clsx";
import { SsoEmbed } from "@/components/ui/SsoEmbed";
import { DigitalTwinClient } from "@/components/digital-twin/DigitalTwinClient";
import { ApprovalsCenterClient } from "@/components/approvals/ApprovalsCenterClient";
import { MarketplaceClient } from "@/app/marketplace/MarketplaceClient";
import { SettingsClient } from "@/app/settings/SettingsClient";
import { LaunchpadClient } from "@/app/launchpad/LaunchpadClient";
import { PokaYokeGuideBar } from "@/components/plugins/PokaYokeGuideBar";
import { usePlugins } from "@/hooks/usePlugins";
import { useRBAC } from "@/hooks/useRBAC";
import {
  PLUGIN_DOMAIN_LABELS,
  PluginDomainGroup,
  SnapZone,
  Win11AppDefinition,
  Win11WindowInstance,
} from "./win11Types";
import { Win11FluentAppBadge } from "./Win11WallpaperCanvas";

// ─── Shared Single-Level Plugin MFE Resolver (Synced 1:1 with /plugins/[code_name]) ──

function resolvePluginBaseUrl(
  rawUrl: string | null | undefined,
  codeName: string
): string {
  const configuredMfe = (process.env.NEXT_PUBLIC_PLUGINS_MFE_URL || "")
    .trim()
    .replace(/\/+$/, "");
  const mfeBase = configuredMfe || "/plugins-mfe";

  if (!rawUrl || !rawUrl.trim()) {
    return `${mfeBase}/${codeName}`;
  }

  const expanded = rawUrl
    .trim()
    .replace(/\$\{PLUGINS_MFE_URL\}/g, mfeBase)
    .replace(/\/+$/, "");

  try {
    const parsed = new URL(
      expanded,
      typeof window !== "undefined"
        ? window.location.origin
        : "http://localhost:3000"
    );
    if (parsed.hostname.toLowerCase().startsWith("plugins.")) {
      let subPath = parsed.pathname.replace(/\/+$/, "");
      if (subPath === "/plugins-mfe") {
        subPath = "";
      } else if (subPath.startsWith("/plugins-mfe/")) {
        subPath = subPath.slice("/plugins-mfe".length);
      }
      const normalizedSubPath =
        subPath && subPath !== "/" ? subPath : `/${codeName}`;
      return `${mfeBase}${normalizedSubPath}${parsed.search}${parsed.hash}`;
    }
  } catch {
    // Fall through
  }

  return expanded;
}

function isInternalMfeUrl(url: string): boolean {
  const trimmed = url.trim();
  if (!trimmed) return false;
  if (trimmed.startsWith("/plugins-mfe")) return true;

  const configuredMfe = (process.env.NEXT_PUBLIC_PLUGINS_MFE_URL || "").trim();
  if (configuredMfe && trimmed.startsWith(configuredMfe.replace(/\/+$/, ""))) {
    return true;
  }

  try {
    const parsed = new URL(
      trimmed,
      typeof window !== "undefined"
        ? window.location.origin
        : "http://localhost:3000"
    );
    if (parsed.pathname.startsWith("/plugins-mfe")) return true;
    if (parsed.hostname.toLowerCase().startsWith("plugins.")) return true;
    if (
      typeof window !== "undefined" &&
      parsed.hostname === window.location.hostname &&
      !parsed.pathname.startsWith("/app/")
    ) {
      return true;
    }
  } catch {
    return false;
  }

  return false;
}

function buildSeamlessMfeSrc(baseUrl: string, reloadNonce = 0): string {
  let currentTheme = "light";
  if (typeof document !== "undefined") {
    const root = document.documentElement;
    currentTheme =
      root.classList.contains("dark") ||
      root.getAttribute("data-theme") === "dark"
        ? "dark"
        : "light";
  }

  try {
    const isRelative = baseUrl.startsWith("/");
    const parsed = new URL(baseUrl, "http://proteus.internal");
    parsed.searchParams.set("embed", "1");
    parsed.searchParams.set("theme", currentTheme);
    if (reloadNonce > 0) {
      parsed.searchParams.set("_r", String(reloadNonce));
    }
    if (isRelative) {
      return `${parsed.pathname}${parsed.search}${parsed.hash}`;
    }
    return parsed.toString();
  } catch {
    const sep = baseUrl.includes("?") ? "&" : "?";
    return `${baseUrl}${sep}embed=1&theme=${currentTheme}`;
  }
}

export function Win11PluginMfeSurface({
  codeName,
  reloadNonce = 0,
  onOpenMarketplace,
}: {
  codeName: string;
  reloadNonce?: number;
  onOpenMarketplace: () => void;
}) {
  const { plugins, isLoading } = usePlugins();
  const { canAccessPlugin, isLoading: rbacLoading } = useRBAC();
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const [iframeReady, setIframeReady] = useState(false);

  const plugin = useMemo(
    () => plugins.find((p) => p.code_name === codeName),
    [plugins, codeName]
  );

  const hasAccess =
    !plugin || typeof canAccessPlugin !== "function" || canAccessPlugin(plugin);

  const targetUrl = useMemo(() => {
    if (!plugin) return resolvePluginBaseUrl(null, codeName);
    const candidate = plugin.external_url || plugin.homepage_url;
    if (candidate && candidate.includes("github.com")) {
      return resolvePluginBaseUrl(null, codeName);
    }
    return resolvePluginBaseUrl(candidate, codeName);
  }, [plugin, codeName]);

  const isInternalMfe = useMemo(() => isInternalMfeUrl(targetUrl), [targetUrl]);
  const mfeSrc = useMemo(
    () =>
      isInternalMfe
        ? buildSeamlessMfeSrc(targetUrl, reloadNonce)
        : targetUrl,
    [isInternalMfe, targetUrl, reloadNonce]
  );

  useEffect(() => {
    setIframeReady(false);
  }, [mfeSrc]);

  useEffect(() => {
    if (!isInternalMfe || typeof document === "undefined") return;
    const syncThemeToIframe = () => {
      const nextTheme = document.documentElement.classList.contains("dark")
        ? "dark"
        : "light";
      try {
        iframeRef.current?.contentWindow?.postMessage(
          { type: "proteus-theme", theme: nextTheme },
          "*"
        );
      } catch {
        // Ignore cross-origin frame errors
      }
    };
    const observer = new MutationObserver(syncThemeToIframe);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class", "data-theme"],
    });
    return () => observer.disconnect();
  }, [isInternalMfe]);

  return (
    <div className="w-full h-full flex-1 min-h-0 flex flex-col bg-paper">
      {!isLoading && !rbacLoading && hasAccess && (
        <PokaYokeGuideBar pluginCode={codeName} />
      )}
      {isLoading || rbacLoading ? (
        <div className="flex-1 w-full h-full flex flex-col items-center justify-center gap-3 bg-paper">
          <div className="w-8 h-8 border-2 border-line-hi border-t-accent rounded-full animate-spin" />
          <p className="text-sm text-muted font-medium">
            Đang kết nối phân hệ {codeName}…
          </p>
        </div>
      ) : !hasAccess ? (
        <div className="flex-1 w-full h-full flex items-center justify-center p-6 bg-paper">
          <div className="card max-w-md w-full p-7 text-center flex flex-col items-center gap-4">
            <div className="w-12 h-12 rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-600">
              <ShieldAlert className="w-6 h-6" />
            </div>
            <div className="space-y-1.5">
              <h2 className="text-lg font-heading font-bold text-ink">
                Chưa có quyền truy cập phân hệ
              </h2>
              <p className="text-sm text-muted leading-relaxed">
                Tài khoản hiện tại chưa được cấp quyền sử dụng phân hệ{" "}
                <strong className="text-ink">
                  {plugin?.display_name || codeName}
                </strong>
                .
              </p>
            </div>
            <button
              type="button"
              onClick={onOpenMarketplace}
              className="btn-accent px-4 py-2 text-xs cursor-pointer"
            >
              Mở Marketplace
            </button>
          </div>
        </div>
      ) : isInternalMfe ? (
        <div className="relative flex-1 w-full h-full min-h-0 bg-paper">
          {!iframeReady && (
            <div className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 bg-paper">
              <div className="w-8 h-8 border-2 border-line-hi border-t-accent rounded-full animate-spin" />
              <p className="text-sm text-muted font-medium">
                Đang tải {plugin?.display_name || codeName}…
              </p>
            </div>
          )}
          <iframe
            key={`${codeName}-${reloadNonce}`}
            ref={iframeRef}
            src={mfeSrc}
            title={plugin?.display_name || codeName}
            onLoad={() => setIframeReady(true)}
            className="w-full h-full border-0 bg-paper"
            allow="clipboard-read; clipboard-write; fullscreen"
            sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-downloads"
          />
        </div>
      ) : (
        <SsoEmbed
          key={`${codeName}-${reloadNonce}`}
          baseUrl={targetUrl}
          title={plugin?.display_name || codeName}
          storageKey={`sso_plugin_${codeName}`}
          className="flex-1 h-full min-h-0"
        />
      )}
    </div>
  );
}

// ─── Dedicated "Kho Phân hệ Nghiệp vụ" (Business Plugins Hub Window) ─────────

export function Win11PluginsHubView({
  pluginApps,
  onLaunchPlugin,
  onOpenMarketplace,
}: {
  pluginApps: Win11AppDefinition[];
  onLaunchPlugin: (appId: string, snap?: SnapZone) => void;
  onOpenMarketplace: () => void;
}) {
  const [domainFilter, setDomainFilter] = useState<"all" | PluginDomainGroup>(
    "all"
  );
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    return pluginApps.filter((app) => {
      if (domainFilter !== "all" && app.pluginDomain !== domainFilter) {
        return false;
      }
      if (!query.trim()) return true;
      const q = query.trim().toLowerCase();
      return (
        app.title.toLowerCase().includes(q) ||
        app.subtitle.toLowerCase().includes(q)
      );
    });
  }, [pluginApps, domainFilter, query]);

  const grouped = useMemo(() => {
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
        items: filtered.filter((a) => (a.pluginDomain || "operations") === dom),
      }))
      .filter((g) => g.items.length > 0);
  }, [filtered]);

  return (
    <div className="h-full w-full flex flex-col bg-paper text-ink select-none">
      {/* Header Toolbar */}
      <div className="px-4 py-3 border-b border-line bg-paper-white flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <div
            className="w-9 h-9 rounded-xl text-white flex items-center justify-center shadow-sm"
            style={{
              background: "linear-gradient(135deg, #F59E0B 0%, #D97706 100%)",
            }}
          >
            <Blocks className="w-5 h-5" />
          </div>
          <div>
            <div className="text-sm font-bold text-ink">
              Kho Phân hệ Nghiệp vụ Đã Cài Đặt ({pluginApps.length})
            </div>
            <div className="text-[11px] text-dim">
              Tách biệt hoàn toàn khỏi Tính năng Hệ thống Lõi · Phân nhóm theo phòng ban nghiệp vụ
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="relative w-52 sm:w-64">
            <Search className="w-3.5 h-3.5 text-dim absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tìm nhanh phân hệ..."
              className="w-full h-8 pl-8 pr-3 rounded-lg bg-paper-subtle border border-line text-xs text-ink placeholder:text-dim focus:outline-none focus:border-blue-500"
            />
          </div>
          <button
            type="button"
            onClick={onOpenMarketplace}
            className="h-8 px-3 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer transition-colors"
          >
            <Store className="w-3.5 h-3.5" />
            <span>Cài thêm từ Marketplace</span>
          </button>
        </div>
      </div>

      {/* Domain Filter Pills */}
      <div className="px-4 py-2 border-b border-line bg-paper-subtle/50 flex items-center gap-1.5 overflow-x-auto no-scrollbar shrink-0">
        <button
          type="button"
          onClick={() => setDomainFilter("all")}
          className={clsx(
            "px-3 py-1 rounded-full text-xs font-semibold whitespace-nowrap cursor-pointer transition-colors",
            domainFilter === "all"
              ? "bg-blue-600 text-white"
              : "bg-paper-white text-ink-soft border border-line hover:border-blue-500/40"
          )}
        >
          Tất cả ({pluginApps.length})
        </button>
        {(Object.keys(PLUGIN_DOMAIN_LABELS) as PluginDomainGroup[]).map(
          (dom) => {
            const count = pluginApps.filter(
              (a) => (a.pluginDomain || "operations") === dom
            ).length;
            if (count === 0) return null;
            return (
              <button
                key={dom}
                type="button"
                onClick={() => setDomainFilter(dom)}
                className={clsx(
                  "px-3 py-1 rounded-full text-xs font-semibold whitespace-nowrap cursor-pointer transition-colors",
                  domainFilter === dom
                    ? "bg-blue-600 text-white"
                    : "bg-paper-white text-ink-soft border border-line hover:border-blue-500/40"
                )}
              >
                {PLUGIN_DOMAIN_LABELS[dom]} ({count})
              </button>
            );
          }
        )}
      </div>

      {/* Grouped Plugin Cards */}
      <div className="flex-1 overflow-y-auto p-4 space-y-5">
        {pluginApps.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center p-8">
            <Blocks className="w-12 h-12 text-dim/50 mb-3" />
            <div className="text-sm font-bold text-ink">
              Chưa có Phân hệ Nghiệp vụ nào được kích hoạt
            </div>
            <p className="text-xs text-dim max-w-md mt-1">
              Mở Chợ Ứng dụng (Marketplace) để cài đặt các phân hệ Quản lý Dự án, Nhân sự, Tài chính, Tài sản hoặc tổng hợp mới bằng AI Plugin Studio.
            </p>
            <button
              type="button"
              onClick={onOpenMarketplace}
              className="mt-4 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold cursor-pointer"
            >
              Khám phá Marketplace
            </button>
          </div>
        ) : (
          grouped.map((grp) => (
            <section key={grp.domain} className="space-y-2.5">
              <div className="flex items-center gap-2">
                <h3 className="text-xs font-bold text-ink uppercase tracking-wide">
                  {grp.label}
                </h3>
                <span className="text-[10.5px] font-mono px-1.5 py-0.5 rounded bg-paper-subtle text-dim">
                  {grp.items.length}
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {grp.items.map((app) => (
                  <div
                    key={app.id}
                    className="p-3 rounded-xl border border-line bg-paper-white hover:border-blue-500/45 shadow-sm transition-all flex items-center justify-between gap-2.5"
                  >
                    <button
                      type="button"
                      onClick={() => onLaunchPlugin(app.id)}
                      className="flex items-center gap-3 min-w-0 flex-1 text-left cursor-pointer group"
                    >
                      <Win11FluentAppBadge
                        app={app}
                        size="md"
                        className="transition-transform group-hover:scale-105"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="text-xs font-bold text-ink truncate">
                          {app.title}
                        </div>
                        <div className="text-[11px] text-dim truncate mt-0.5">
                          {app.pluginCode}
                        </div>
                      </div>
                    </button>

                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        title="Mở ghép nửa trái màn hình (Snap Left 50%)"
                        onClick={() => onLaunchPlugin(app.id, "left-half")}
                        className="p-1.5 rounded-lg bg-paper-subtle hover:bg-blue-600 hover:text-white text-dim transition-colors cursor-pointer"
                      >
                        <SquareSplitHorizontal className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          ))
        )}
      </div>
    </div>
  );
}

// ─── Unified Native Surface Dispatcher for Core Apps & Collaboration ─────────

export function Win11CoreNativeSurface({
  win,
  onNavigateHref,
  onOpenMarketplace,
}: {
  win: Win11WindowInstance;
  onNavigateHref: (href: string) => void;
  onOpenMarketplace: () => void;
}) {
  const mattermostUrl =
    process.env.NEXT_PUBLIC_MATTERMOST_URL || "http://chat.proteus.local";
  const wikiUrl =
    process.env.NEXT_PUBLIC_OUTLINE_URL || "http://wiki.proteus.local";

  switch (win.builtinView) {
    case "mattermost":
      return (
        <div className="w-full h-full flex-1 min-h-0 flex flex-col bg-paper">
          <SsoEmbed
            key={`mm-${win.reloadNonce}-${win.subPath || ""}`}
            baseUrl={mattermostUrl}
            ssoUrl={`${mattermostUrl}/oauth/gitlab/login`}
            title="Mattermost Chat"
            storageKey="sso_mattermost"
            initialPath={win.subPath}
            className="flex-1 h-full min-h-0"
          />
        </div>
      );

    case "outline-wiki":
      return (
        <div className="w-full h-full flex-1 min-h-0 flex flex-col bg-paper">
          {wikiUrl ? (
            <SsoEmbed
              key={`wiki-${win.reloadNonce}`}
              baseUrl={wikiUrl}
              ssoUrl={`${wikiUrl}/auth/oidc`}
              title="Outline Wiki"
              storageKey="sso_outline"
              className="flex-1 h-full min-h-0"
            />
          ) : (
            <div className="flex flex-col items-center justify-center h-full gap-3 text-dim p-6">
              <BookOpen className="w-12 h-12 opacity-40" />
              <p className="text-sm">
                Tích hợp Outline Wiki chưa được cấu hình URL.
              </p>
            </div>
          )}
        </div>
      );

    case "digital-twin":
      return (
        <div
          key={`dt-${win.reloadNonce}`}
          className="w-full h-full flex-1 min-h-0 overflow-y-auto bg-paper [transform:translateZ(0)]"
        >
          <DigitalTwinClient />
        </div>
      );

    case "approvals":
      return (
        <div
          key={`ap-${win.reloadNonce}`}
          className="w-full h-full flex-1 min-h-0 overflow-y-auto bg-paper [transform:translateZ(0)]"
        >
          <ApprovalsCenterClient onNavigateHref={onNavigateHref} />
        </div>
      );

    case "marketplace":
      return (
        <div
          key={`mp-${win.reloadNonce}`}
          className="w-full h-full flex-1 min-h-0 overflow-y-auto bg-paper [transform:translateZ(0)]"
        >
          <MarketplaceClient
            onOpenPlugin={(codeName) => onNavigateHref(`/plugins/${codeName}`)}
          />
        </div>
      );

    case "tenant-settings":
      return (
        <div
          key={`st-${win.reloadNonce}`}
          className="w-full h-full flex-1 min-h-0 overflow-y-auto bg-paper p-4 md:p-6 [transform:translateZ(0)]"
        >
          <SettingsClient />
        </div>
      );

    case "launchpad-overview":
      return (
        <div
          key={`lp-${win.reloadNonce}`}
          className="w-full h-full flex-1 min-h-0 overflow-y-auto bg-paper [transform:translateZ(0)]"
        >
          <LaunchpadClient />
        </div>
      );

    case "plugin-mfe":
      return (
        <Win11PluginMfeSurface
          codeName={win.pluginCode || win.appId.replace(/^plugin:/, "")}
          reloadNonce={win.reloadNonce}
          onOpenMarketplace={onOpenMarketplace}
        />
      );

    default:
      return null;
  }
}
