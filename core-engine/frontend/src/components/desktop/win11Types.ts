// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";

export type SnapZone =
  | "none"
  | "maximized"
  | "left-half"
  | "right-half"
  | "left-wide"
  | "right-narrow"
  | "col-left"
  | "col-center"
  | "col-right"
  | "top-left"
  | "top-right"
  | "bottom-left"
  | "bottom-right";

export type VirtualDesktopId = 1 | 2;

export type TaskbarAlignment = "center" | "left";

export type DesktopIconSize = "sm" | "md" | "lg";

export type DesktopSortOrder = "default" | "name" | "category";

export type BuiltinWin11View =
  | "explorer"
  | "plugins-hub"
  | "task-manager"
  | "personalize"
  | "metabase"
  | "terminal"
  | "digital-twin"
  | "approvals"
  | "marketplace"
  | "mattermost"
  | "outline-wiki"
  | "tenant-settings"
  | "launchpad-overview"
  | "plugin-mfe";

export type PluginDomainGroup =
  | "operations"
  | "finance"
  | "hr"
  | "it_asset"
  | "analytics";

export interface Win11AppDefinition {
  id: string;
  title: string;
  shortTitle?: string;
  subtitle: string;
  category: "system" | "plugin" | "collaboration" | "utility";
  /** Domain bucket for clean organization of business plugins */
  pluginDomain?: PluginDomainGroup;
  /** Plugin code_name if category === "plugin" */
  pluginCode?: string;
  /** Corresponding Web Mode route (for "Mở toàn trang Web" button & breadcrumb badge) */
  route?: string;
  /** Direct native React OS surface view (zero outer wrapper iframe!) */
  builtinView: BuiltinWin11View;
  icon: React.ReactNode;
  accentColor: string;
  /** Rich Windows 11 3D Fluent jewel gradient for app squircle */
  iconGradient: string;
  tileBg: string;
  pinnedByDefault?: boolean;
  onDesktopByDefault?: boolean;
  defaultSize?: { width: number; height: number };
  badgeCount?: number;
  version?: string;
}

export interface Win11WindowRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface Win11WindowInstance {
  instanceId: string;
  appId: string;
  title: string;
  route?: string;
  pluginCode?: string;
  /** Optional deep-link sub-path (e.g. Mattermost channel/post path `/team/pl/id`) */
  subPath?: string | null;
  builtinView: BuiltinWin11View;
  rect: Win11WindowRect;
  /** Saved floating rect before maximize or snap so restoring brings back exact size */
  restoreRect: Win11WindowRect;
  minimized: boolean;
  alwaysOnTop?: boolean;
  snapZone: SnapZone;
  zIndex: number;
  desktopId: VirtualDesktopId;
  openedAt: number;
  reloadNonce: number;
}

export interface WallpaperPreset {
  id: string;
  name: string;
  subtitle: string;
  recommendedTheme: "light" | "dark";
  variant:
    | "bloom-dark"
    | "bloom-day"
    | "sapphire-silk"
    | "cyber-emerald"
    | "titanium-carbon"
    | "alabaster-studio";
  backgroundCss: string;
  previewCss: string;
}

export const WIN11_TASKBAR_HEIGHT = 48;
export const WIN11_COPILOT_WIDTH = 392;

export const WIN11_WALLPAPERS: WallpaperPreset[] = [
  {
    id: "bloom-cobalt",
    name: "Windows 11 Bloom Signature",
    subtitle: "Cánh hoa lụa 3D Fluent Cobalt nguyên bản",
    recommendedTheme: "dark",
    variant: "bloom-dark",
    backgroundCss:
      "radial-gradient(circle at 50% 45%, #1e40af 0%, #0f1f4b 42%, #050b1a 100%)",
    previewCss:
      "linear-gradient(135deg, #07122b 0%, #2563eb 52%, #60a5fa 100%)",
  },
  {
    id: "bloom-light",
    name: "Windows 11 Sun Valley Day",
    subtitle: "Ánh sáng lụa xanh ngọc tinh khiết ban ngày",
    recommendedTheme: "light",
    variant: "bloom-day",
    backgroundCss:
      "radial-gradient(circle at 50% 44%, #bfdbfe 0%, #dbeafe 46%, #eef2ff 100%)",
    previewCss:
      "linear-gradient(135deg, #e0f2fe 0%, #60a5fa 52%, #c7d2fe 100%)",
  },
  {
    id: "fluent-aurora",
    name: "Fluent Sapphire & Violet Silk",
    subtitle: "Dải lụa sóng âm 24H2 hiện đại",
    recommendedTheme: "dark",
    variant: "sapphire-silk",
    backgroundCss:
      "linear-gradient(145deg, #060919 0%, #161b40 48%, #09132c 100%)",
    previewCss:
      "linear-gradient(135deg, #1e1b4b 0%, #4f46e5 50%, #06b6d4 100%)",
  },
  {
    id: "ictu-cyber-emerald",
    name: "ICTU Digital Twin Matrix",
    subtitle: "Không gian điều hành Bản sao số H-P-D-I",
    recommendedTheme: "dark",
    variant: "cyber-emerald",
    backgroundCss:
      "linear-gradient(155deg, #03131a 0%, #072331 50%, #04101d 100%)",
    previewCss:
      "linear-gradient(135deg, #042f2e 0%, #059669 50%, #0284c7 100%)",
  },
  {
    id: "ictu-executive-slate",
    name: "Executive Titanium Carbon",
    subtitle: "Đơn sắc sang trọng chuẩn trình chiếu hội trường",
    recommendedTheme: "dark",
    variant: "titanium-carbon",
    backgroundCss:
      "linear-gradient(180deg, #0b1120 0%, #0f172a 52%, #060911 100%)",
    previewCss:
      "linear-gradient(135deg, #0f172a 0%, #334155 58%, #2563eb 100%)",
  },
  {
    id: "swiss-alabaster",
    name: "Swiss Alabaster Studio",
    subtitle: "Đồng bộ ngôn ngữ thiết kế Swiss Slate v4.0",
    recommendedTheme: "light",
    variant: "alabaster-studio",
    backgroundCss:
      "linear-gradient(135deg, #f5f4f0 0%, #e5e7eb 54%, #dbeafe 100%)",
    previewCss:
      "linear-gradient(135deg, #f4f3ef 0%, #cbd5e1 62%, #93c5fd 100%)",
  },
];

/**
 * Classifies a business plugin into a clean enterprise functional domain
 * so plugins are logically grouped and never chaotically mixed.
 */
export function classifyPluginDomain(
  codeName?: string,
  category?: string
): PluginDomainGroup {
  const s = `${codeName || ""} ${category || ""}`.toLowerCase();
  if (s.includes("maturity") || s.includes("hpdi") || s.includes("analytics")) {
    return "analytics";
  }
  if (
    s.includes("finance") ||
    s.includes("procurement") ||
    s.includes("contract") ||
    s.includes("expense") ||
    s.includes("budget")
  ) {
    return "finance";
  }
  if (
    s.includes("hr") ||
    s.includes("training") ||
    s.includes("staff") ||
    s.includes("leave")
  ) {
    return "hr";
  }
  if (
    s.includes("asset") ||
    s.includes("helpdesk") ||
    s.includes("lab") ||
    s.includes("device") ||
    /(^|[\s_-])it($|[\s_-])/.test(s)
  ) {
    return "it_asset";
  }
  return "operations";
}

export const PLUGIN_DOMAIN_LABELS: Record<PluginDomainGroup, string> = {
  operations: "Vận hành, Dự án & Văn bản",
  finance: "Tài chính, Mua sắm & Hợp đồng",
  hr: "Nhân sự & Đào tạo Nội bộ",
  it_asset: "Tài sản, Phòng Lab & CNTT",
  analytics: "Đánh giá Độ chín Số & Phân tích",
};

/**
 * Computes exact pixel geometry inside the desktop stage for any Windows 11 Snap Zone.
 */
export function computeSnapRect(
  zone: SnapZone,
  stageWidth: number,
  stageHeight: number,
  fallbackRect: Win11WindowRect
): Win11WindowRect {
  const pad = zone === "maximized" ? 0 : 7;
  const gap = 7;
  const usableW = Math.max(360, stageWidth - pad * 2);
  const usableH = Math.max(260, stageHeight - pad * 2);

  switch (zone) {
    case "maximized":
      return { x: 0, y: 0, width: stageWidth, height: stageHeight };
    case "left-half": {
      const w = Math.floor((usableW - gap) / 2);
      return { x: pad, y: pad, width: w, height: usableH };
    }
    case "right-half": {
      const leftW = Math.floor((usableW - gap) / 2);
      const w = usableW - gap - leftW;
      return { x: pad + leftW + gap, y: pad, width: w, height: usableH };
    }
    case "left-wide": {
      const w = Math.floor((usableW - gap) * 0.64);
      return { x: pad, y: pad, width: w, height: usableH };
    }
    case "right-narrow": {
      const leftW = Math.floor((usableW - gap) * 0.64);
      const w = usableW - gap - leftW;
      return { x: pad + leftW + gap, y: pad, width: w, height: usableH };
    }
    case "col-left": {
      const colW = Math.floor((usableW - gap * 2) / 3);
      return { x: pad, y: pad, width: colW, height: usableH };
    }
    case "col-center": {
      const colW = Math.floor((usableW - gap * 2) / 3);
      return { x: pad + colW + gap, y: pad, width: colW, height: usableH };
    }
    case "col-right": {
      const colW = Math.floor((usableW - gap * 2) / 3);
      const lastW = usableW - gap * 2 - colW * 2;
      return {
        x: pad + (colW + gap) * 2,
        y: pad,
        width: lastW,
        height: usableH,
      };
    }
    case "top-left": {
      const w = Math.floor((usableW - gap) / 2);
      const h = Math.floor((usableH - gap) / 2);
      return { x: pad, y: pad, width: w, height: h };
    }
    case "top-right": {
      const leftW = Math.floor((usableW - gap) / 2);
      const w = usableW - gap - leftW;
      const h = Math.floor((usableH - gap) / 2);
      return { x: pad + leftW + gap, y: pad, width: w, height: h };
    }
    case "bottom-left": {
      const w = Math.floor((usableW - gap) / 2);
      const topH = Math.floor((usableH - gap) / 2);
      const h = usableH - gap - topH;
      return { x: pad, y: pad + topH + gap, width: w, height: h };
    }
    case "bottom-right": {
      const leftW = Math.floor((usableW - gap) / 2);
      const w = usableW - gap - leftW;
      const topH = Math.floor((usableH - gap) / 2);
      const h = usableH - gap - topH;
      return {
        x: pad + leftW + gap,
        y: pad + topH + gap,
        width: w,
        height: h,
      };
    }
    case "none":
    default:
      return fallbackRect;
  }
}

/**
 * Returns the complementary half-screen zone for Windows 11 Snap Assist.
 */
export function getComplementarySnapZone(
  zone: SnapZone
): "left-half" | "right-half" | "left-wide" | "right-narrow" | null {
  switch (zone) {
    case "left-half":
      return "right-half";
    case "right-half":
      return "left-half";
    case "left-wide":
      return "right-narrow";
    case "right-narrow":
      return "left-wide";
    default:
      return null;
  }
}

/**
 * Appends `osWindow=1` cleanly to internal routes if ever opened as chromeless URL.
 */
export function buildOsWindowSrc(route: string, reloadNonce = 0): string {
  try {
    const hasOrigin = /^https?:\/\//i.test(route);
    if (hasOrigin) return route;
    const [pathPart, hashPart] = route.split("#");
    const [pathname, queryString] = pathPart.split("?");
    const params = new URLSearchParams(queryString || "");
    params.set("osWindow", "1");
    if (reloadNonce > 0) {
      params.set("_r", String(reloadNonce));
    }
    const rebuilt = `${pathname}?${params.toString()}`;
    return hashPart ? `${rebuilt}#${hashPart}` : rebuilt;
  } catch {
    return route.includes("?") ? `${route}&osWindow=1` : `${route}?osWindow=1`;
  }
}
