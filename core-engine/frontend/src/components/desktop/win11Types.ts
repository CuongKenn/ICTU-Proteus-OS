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

export type BuiltinWin11View =
  | "explorer"
  | "task-manager"
  | "personalize"
  | "metabase";

export interface Win11AppDefinition {
  id: string;
  title: string;
  shortTitle?: string;
  subtitle: string;
  category: "system" | "plugin" | "collaboration" | "utility";
  /** Internal route for iframe window, if backed by a Next.js / MFE page */
  route?: string;
  /** Native React OS view inside window (0ms instant load) */
  builtinView?: BuiltinWin11View;
  icon: React.ReactNode;
  accentColor: string;
  tileBg: string;
  pinnedByDefault?: boolean;
  onDesktopByDefault?: boolean;
  defaultSize?: { width: number; height: number };
  badgeCount?: number;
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
  builtinView?: BuiltinWin11View;
  rect: Win11WindowRect;
  /** Saved floating rect before maximize or snap so restoring brings back exact size */
  restoreRect: Win11WindowRect;
  minimized: boolean;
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
  backgroundCss: string;
  previewCss: string;
}

export const WIN11_TASKBAR_HEIGHT = 48;
export const WIN11_COPILOT_WIDTH = 388;

export const WIN11_WALLPAPERS: WallpaperPreset[] = [
  {
    id: "bloom-cobalt",
    name: "Windows 11 Bloom Cobalt",
    subtitle: "Sắc xanh Fluent tiêu chuẩn doanh nghiệp",
    recommendedTheme: "dark",
    backgroundCss:
      "radial-gradient(circle at 50% 42%, rgba(59, 130, 246, 0.55) 0%, rgba(37, 99, 235, 0.36) 24%, rgba(29, 78, 216, 0.18) 46%, transparent 72%), radial-gradient(circle at 22% 28%, rgba(56, 189, 248, 0.34) 0%, transparent 45%), radial-gradient(circle at 78% 68%, rgba(99, 102, 241, 0.36) 0%, transparent 48%), linear-gradient(135deg, #071126 0%, #0c1e42 45%, #09152e 100%)",
    previewCss:
      "linear-gradient(135deg, #0b1d42 0%, #2563eb 52%, #38bdf8 100%)",
  },
  {
    id: "bloom-light",
    name: "Windows 11 Bloom Light",
    subtitle: "Nền sáng tinh khiết chuẩn văn phòng ban ngày",
    recommendedTheme: "light",
    backgroundCss:
      "radial-gradient(circle at 52% 44%, rgba(37, 99, 235, 0.30) 0%, rgba(96, 165, 250, 0.22) 28%, transparent 65%), radial-gradient(circle at 18% 24%, rgba(14, 165, 233, 0.22) 0%, transparent 46%), radial-gradient(circle at 82% 76%, rgba(129, 140, 248, 0.22) 0%, transparent 50%), linear-gradient(145deg, #dbeafe 0%, #eff6ff 48%, #e0e7ff 100%)",
    previewCss:
      "linear-gradient(135deg, #dbeafe 0%, #60a5fa 55%, #c7d2fe 100%)",
  },
  {
    id: "fluent-aurora",
    name: "Proteus Aurora Mesh",
    subtitle: "Dải cực quang H-P-D-I hiện đại",
    recommendedTheme: "dark",
    backgroundCss:
      "radial-gradient(circle at 25% 25%, rgba(16, 185, 129, 0.28) 0%, transparent 46%), radial-gradient(circle at 74% 30%, rgba(59, 130, 246, 0.36) 0%, transparent 48%), radial-gradient(circle at 55% 78%, rgba(139, 92, 246, 0.28) 0%, transparent 52%), linear-gradient(160deg, #060b16 0%, #0f172a 52%, #0b1324 100%)",
    previewCss:
      "linear-gradient(135deg, #065f46 0%, #1d4ed8 52%, #6d28d9 100%)",
  },
  {
    id: "ictu-executive-slate",
    name: "ICTU Executive Slate",
    subtitle: "Đơn sắc tối giản cho trình chiếu hội trường",
    recommendedTheme: "dark",
    backgroundCss:
      "radial-gradient(circle at 50% 0%, rgba(37, 99, 235, 0.22) 0%, transparent 58%), linear-gradient(180deg, #0f172a 0%, #111827 54%, #090d16 100%)",
    previewCss:
      "linear-gradient(135deg, #0f172a 0%, #1e293b 60%, #2563eb 100%)",
  },
  {
    id: "swiss-alabaster",
    name: "Swiss Alabaster Mica",
    subtitle: "Đồng bộ bảng màu Swiss Slate v4.0",
    recommendedTheme: "light",
    backgroundCss:
      "radial-gradient(circle at 80% 18%, rgba(37, 99, 235, 0.14) 0%, transparent 45%), radial-gradient(circle at 18% 82%, rgba(5, 150, 105, 0.12) 0%, transparent 45%), linear-gradient(135deg, #f4f3ef 0%, #e5e7eb 55%, #dbeafe 100%)",
    previewCss:
      "linear-gradient(135deg, #f4f3ef 0%, #cbd5e1 65%, #93c5fd 100%)",
  },
];

/**
 * Computes exact pixel geometry inside the desktop stage for any Windows 11 Snap Zone.
 */
export function computeSnapRect(
  zone: SnapZone,
  stageWidth: number,
  stageHeight: number,
  fallbackRect: Win11WindowRect
): Win11WindowRect {
  const pad = zone === "maximized" ? 0 : 6;
  const gap = 6;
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
 * Appends `osWindow=1` cleanly to internal routes so AppShell renders chromeless inside windows.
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
