// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useMemo, useRef, useState, useEffect } from "react";
import Link from "next/link";
import { ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PokaYokeGuideBar } from "@/components/plugins/PokaYokeGuideBar";
import { SsoEmbed } from "@/components/ui/SsoEmbed";
import { usePlugins } from "@/hooks/usePlugins";
import { useRBAC } from "@/hooks/useRBAC";

interface PluginPageProps {
  params: {
    code_name: string;
  };
}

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
      typeof window !== "undefined" ? window.location.origin : "http://localhost:3000"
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
    // Fall through and return expanded as-is
  }

  return expanded;
}

function isInternalMfeUrl(url: string): boolean {
  const trimmed = url.trim();
  if (!trimmed) return false;

  if (trimmed.startsWith("/plugins-mfe")) {
    return true;
  }

  const configuredMfe = (process.env.NEXT_PUBLIC_PLUGINS_MFE_URL || "").trim();
  if (configuredMfe && trimmed.startsWith(configuredMfe.replace(/\/+$/, ""))) {
    return true;
  }

  try {
    const parsed = new URL(
      trimmed,
      typeof window !== "undefined" ? window.location.origin : "http://localhost:3000"
    );
    if (parsed.pathname.startsWith("/plugins-mfe")) {
      return true;
    }
    if (parsed.hostname.toLowerCase().startsWith("plugins.")) {
      return true;
    }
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

function buildSeamlessMfeSrc(baseUrl: string): string {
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
    if (isRelative) {
      return `${parsed.pathname}${parsed.search}${parsed.hash}`;
    }
    return parsed.toString();
  } catch {
    const sep = baseUrl.includes("?") ? "&" : "?";
    return `${baseUrl}${sep}embed=1&theme=${currentTheme}`;
  }
}

export default function PluginPage({ params }: PluginPageProps) {
  const { code_name } = params;
  const { plugins, isLoading } = usePlugins();
  const { canAccessPlugin, isLoading: rbacLoading } = useRBAC();
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const [iframeReady, setIframeReady] = useState(false);

  const plugin = useMemo(
    () => plugins.find((p) => p.code_name === code_name),
    [plugins, code_name]
  );

  const hasAccess =
    !plugin || typeof canAccessPlugin !== "function" || canAccessPlugin(plugin);

  const targetUrl = useMemo(() => {
    if (!plugin) {
      return resolvePluginBaseUrl(null, code_name);
    }
    const candidate = plugin.external_url || plugin.homepage_url;
    if (candidate && candidate.includes("github.com")) {
      return resolvePluginBaseUrl(null, code_name);
    }
    return resolvePluginBaseUrl(candidate, code_name);
  }, [plugin, code_name]);

  const isInternalMfe = useMemo(() => isInternalMfeUrl(targetUrl), [targetUrl]);
  const mfeSrc = useMemo(
    () => (isInternalMfe ? buildSeamlessMfeSrc(targetUrl) : targetUrl),
    [isInternalMfe, targetUrl]
  );

  useEffect(() => {
    setIframeReady(false);
  }, [mfeSrc]);

  // Đồng bộ theme Sáng/Tối tức thời từ Core Engine xuống MFE iframe qua postMessage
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
        // Ignore cross-origin frame errors if any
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
    <AppShell>
      <div className="w-full h-[calc(100vh-64px)] flex flex-col">
        {!isLoading && !rbacLoading && hasAccess && <PokaYokeGuideBar pluginCode={code_name} />}
        {isLoading || rbacLoading ? (
          <div className="w-full h-full min-h-[420px] flex flex-col items-center justify-center gap-3 bg-paper">
            <div className="w-8 h-8 border-2 border-line-hi border-t-accent rounded-full animate-spin" />
            <p className="text-sm text-muted font-medium">
              Đang tải phân hệ {code_name}…
            </p>
          </div>
        ) : !hasAccess ? (
          <div className="w-full h-full min-h-[420px] flex items-center justify-center p-6 bg-paper">
            <div className="card max-w-md w-full p-7 text-center flex flex-col items-center gap-4">
              <div className="w-12 h-12 rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-600">
                <ShieldAlert className="w-6 h-6" />
              </div>
              <div className="space-y-1.5">
                <h2 className="text-lg font-heading font-bold text-ink">
                  Chưa có quyền truy cập phân hệ
                </h2>
                <p className="text-sm text-muted leading-relaxed">
                  Tài khoản hiện tại chưa được cấp vai trò hoặc quyền sử dụng phân hệ{" "}
                  <strong className="text-ink">{plugin?.display_name || code_name}</strong>.
                  Vui lòng liên hệ Quản trị viên tổ chức.
                </p>
              </div>
              <Link href="/launchpad" className="btn-accent px-4 py-2 text-xs">
                Quay về Dashboard
              </Link>
            </div>
          </div>
        ) : isInternalMfe ? (
          <div className="relative flex-1 w-full h-full min-h-0 bg-paper">
            {!iframeReady && (
              <div className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 bg-paper">
                <div className="w-8 h-8 border-2 border-line-hi border-t-accent rounded-full animate-spin" />
                <p className="text-sm text-muted font-medium">
                  Đang mở {plugin?.display_name || code_name}…
                </p>
              </div>
            )}
            <iframe
              ref={iframeRef}
              src={mfeSrc}
              title={plugin?.display_name || code_name}
              onLoad={() => setIframeReady(true)}
              className="w-full h-full border-0 bg-paper"
              allow="clipboard-read; clipboard-write; fullscreen"
              sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-downloads"
            />
          </div>
        ) : (
          <SsoEmbed
            baseUrl={targetUrl}
            title={plugin?.display_name || code_name}
            storageKey={`sso_plugin_${code_name}`}
          />
        )}
      </div>
    </AppShell>
  );
}
