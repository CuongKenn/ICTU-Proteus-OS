// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React from "react";
import { clsx } from "clsx";
import { WallpaperPreset, Win11AppDefinition } from "./win11Types";

interface WallpaperCanvasProps {
  preset: WallpaperPreset;
  brightness?: number;
  nightLight?: boolean;
}

const PALETTES: Record<
  WallpaperPreset["variant"],
  {
    bgStart: string;
    bgMid: string;
    bgEnd: string;
    petal1A: string;
    petal1B: string;
    petal2A: string;
    petal2B: string;
    petal3A: string;
    petal3B: string;
    rimColor: string;
    orbA: string;
    orbB: string;
  }
> = {
  "ictu-royal": {
    bgStart: "#040B1C",
    bgMid: "#0A1E46",
    bgEnd: "#050F26",
    petal1A: "#38BDF8",
    petal1B: "#0284C7",
    petal2A: "#60A5FA",
    petal2B: "#1D4ED8",
    petal3A: "#818CF8",
    petal3B: "#1E3A8A",
    rimColor: "rgba(186, 230, 253, 0.35)",
    orbA: "rgba(2, 132, 199, 0.42)",
    orbB: "rgba(37, 99, 235, 0.28)",
  },
  "ictu-daylight": {
    bgStart: "#DBEAFE",
    bgMid: "#EFF6FF",
    bgEnd: "#E0F2FE",
    petal1A: "#38BDF8",
    petal1B: "#0284C7",
    petal2A: "#60A5FA",
    petal2B: "#2563EB",
    petal3A: "#93C5FD",
    petal3B: "#3B82F6",
    rimColor: "rgba(255, 255, 255, 0.85)",
    orbA: "rgba(14, 165, 233, 0.22)",
    orbB: "rgba(37, 99, 235, 0.18)",
  },
  "bloom-dark": {
    bgStart: "#030712",
    bgMid: "#08142c",
    bgEnd: "#040917",
    petal1A: "#60A5FA",
    petal1B: "#1D4ED8",
    petal2A: "#38BDF8",
    petal2B: "#1E3A8A",
    petal3A: "#818CF8",
    petal3B: "#172554",
    rimColor: "rgba(191, 219, 254, 0.72)",
    orbA: "rgba(37, 99, 235, 0.38)",
    orbB: "rgba(56, 189, 248, 0.22)",
  },
  "bloom-day": {
    bgStart: "#DBEAFE",
    bgMid: "#EFF6FF",
    bgEnd: "#E0E7FF",
    petal1A: "#3B82F6",
    petal1B: "#1D4ED8",
    petal2A: "#38BDF8",
    petal2B: "#2563EB",
    petal3A: "#93C5FD",
    petal3B: "#3B82F6",
    rimColor: "rgba(255, 255, 255, 0.92)",
    orbA: "rgba(59, 130, 246, 0.24)",
    orbB: "rgba(14, 165, 233, 0.18)",
  },
  "sapphire-silk": {
    bgStart: "#050714",
    bgMid: "#111636",
    bgEnd: "#070c1f",
    petal1A: "#818CF8",
    petal1B: "#4338CA",
    petal2A: "#22D3EE",
    petal2B: "#1D4ED8",
    petal3A: "#C084FC",
    petal3B: "#312E81",
    rimColor: "rgba(224, 231, 255, 0.68)",
    orbA: "rgba(99, 102, 241, 0.34)",
    orbB: "rgba(34, 211, 238, 0.22)",
  },
  "cyber-emerald": {
    bgStart: "#020d14",
    bgMid: "#06202b",
    bgEnd: "#030c17",
    petal1A: "#34D399",
    petal1B: "#047857",
    petal2A: "#38BDF8",
    petal2B: "#0369A1",
    petal3A: "#2DD4BF",
    petal3B: "#064E3B",
    rimColor: "rgba(167, 243, 208, 0.65)",
    orbA: "rgba(16, 185, 129, 0.30)",
    orbB: "rgba(14, 165, 233, 0.24)",
  },
};

/**
 * Renders the Official ICTU Transparent Emblem OS Wallpaper (or optional Fluent Bloom themes).
 */
export function Win11WallpaperCanvas({
  preset,
  brightness = 100,
  nightLight = false,
}: WallpaperCanvasProps) {
  const pal = PALETTES[preset.variant] || PALETTES["ictu-royal"];
  const uid = `wp-${preset.variant}`;
  const isIctuEmblem =
    preset.variant === "ictu-royal" || preset.variant === "ictu-daylight";
  const isLight = preset.recommendedTheme === "light";

  return (
    <div
      className="fixed inset-0 pointer-events-none overflow-hidden"
      aria-hidden="true"
    >
      {/* Base Atmospheric Gradient */}
      <div
        className="absolute inset-0 transition-all duration-500"
        style={{
          background: `linear-gradient(135deg, ${pal.bgStart} 0%, ${pal.bgMid} 52%, ${pal.bgEnd} 100%)`,
        }}
      />

      {/* Ambient Depth Orbs */}
      <div
        className="absolute -top-24 left-1/4 w-[60vw] h-[60vw] rounded-full blur-[120px] opacity-80"
        style={{ background: pal.orbA }}
      />
      <div
        className="absolute -bottom-32 right-1/5 w-[50vw] h-[50vw] rounded-full blur-[130px] opacity-75"
        style={{ background: pal.orbB }}
      />

      {isIctuEmblem ? (
        /* ─── ICTU Official Transparent Emblem OS Wallpaper ──────────────── */
        <div className="absolute inset-0 flex items-center justify-center pb-12">
          {/* Subtle Architectural Grid & Concentric Orbital Halo Rings */}
          <svg
            viewBox="0 0 1600 1000"
            preserveAspectRatio="xMidYMid slice"
            className="absolute inset-0 w-full h-full"
          >
            <defs>
              <radialGradient id={`${uid}-halo`} cx="50%" cy="50%" r="36%">
                <stop
                  offset="0%"
                  stopColor={isLight ? "#FFFFFF" : "#38BDF8"}
                  stopOpacity={isLight ? "0.75" : "0.28"}
                />
                <stop
                  offset="52%"
                  stopColor={isLight ? "#93C5FD" : "#1D4ED8"}
                  stopOpacity={isLight ? "0.25" : "0.14"}
                />
                <stop offset="100%" stopColor="#000000" stopOpacity="0" />
              </radialGradient>
            </defs>
            <circle cx="800" cy="485" r="430" fill={`url(#${uid}-halo)`} />
            <circle
              cx="800"
              cy="485"
              r="245"
              fill="none"
              stroke={
                isLight
                  ? "rgba(37, 99, 235, 0.16)"
                  : "rgba(125, 211, 252, 0.18)"
              }
              strokeWidth="1.2"
            />
            <circle
              cx="800"
              cy="485"
              r="315"
              fill="none"
              stroke={
                isLight
                  ? "rgba(37, 99, 235, 0.10)"
                  : "rgba(96, 165, 250, 0.12)"
              }
              strokeWidth="1"
              strokeDasharray="6 10"
            />
            <circle
              cx="800"
              cy="485"
              r="395"
              fill="none"
              stroke={
                isLight
                  ? "rgba(37, 99, 235, 0.06)"
                  : "rgba(56, 189, 248, 0.07)"
              }
              strokeWidth="1"
            />
          </svg>

          {/* Centered Transparent Cutout ICTU Emblem */}
          <div className="relative flex flex-col items-center justify-center">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/ictu-emblem.png"
              alt="ICTU Emblem"
              draggable={false}
              className={clsx(
                "w-[270px] h-[270px] sm:w-[340px] sm:h-[340px] md:w-[390px] md:h-[390px] object-contain select-none transition-transform duration-500",
                isLight
                  ? "drop-shadow-[0_22px_48px_rgba(29,78,216,0.22)]"
                  : "drop-shadow-[0_26px_64px_rgba(14,165,233,0.38)]"
              )}
            />
          </div>
        </div>
      ) : (
        /* ─── Sculpted 3D Windows 11 Bloom Silk Petals SVG ──────────────── */
        <svg
          viewBox="0 0 1600 1000"
          preserveAspectRatio="xMidYMid slice"
          className="absolute inset-0 w-full h-full"
        >
          <defs>
            <linearGradient id={`${uid}-p1`} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor={pal.petal1A} stopOpacity="0.95" />
              <stop offset="55%" stopColor={pal.petal1B} stopOpacity="0.88" />
              <stop offset="100%" stopColor={pal.bgMid} stopOpacity="0.35" />
            </linearGradient>
            <linearGradient id={`${uid}-p2`} x1="15%" y1="0%" x2="85%" y2="100%">
              <stop offset="0%" stopColor={pal.petal2A} stopOpacity="0.92" />
              <stop offset="60%" stopColor={pal.petal2B} stopOpacity="0.85" />
              <stop offset="100%" stopColor={pal.bgStart} stopOpacity="0.25" />
            </linearGradient>
            <linearGradient id={`${uid}-p3`} x1="100%" y1="10%" x2="0%" y2="90%">
              <stop offset="0%" stopColor={pal.petal3A} stopOpacity="0.9" />
              <stop offset="58%" stopColor={pal.petal3B} stopOpacity="0.82" />
              <stop offset="100%" stopColor={pal.bgEnd} stopOpacity="0.2" />
            </linearGradient>
            <radialGradient id={`${uid}-core`} cx="50%" cy="46%" r="34%">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.35" />
              <stop offset="48%" stopColor={pal.petal1A} stopOpacity="0.22" />
              <stop offset="100%" stopColor={pal.petal1B} stopOpacity="0" />
            </radialGradient>
            <filter
              id={`${uid}-shadow`}
              x="-15%"
              y="-15%"
              width="130%"
              height="130%"
            >
              <feDropShadow
                dx="0"
                dy="22"
                stdDeviation="26"
                floodColor="#020617"
                floodOpacity="0.45"
              />
            </filter>
          </defs>

          <path
            d="M 800 500 C 590 210, 290 255, 345 520 C 392 750, 665 760, 800 500 Z"
            fill={`url(#${uid}-p2)`}
            stroke={pal.rimColor}
            strokeWidth="1.4"
            filter={`url(#${uid}-shadow)`}
          />
          <path
            d="M 800 500 C 1015 200, 1315 265, 1255 530 C 1202 762, 925 765, 800 500 Z"
            fill={`url(#${uid}-p3)`}
            stroke={pal.rimColor}
            strokeWidth="1.4"
            filter={`url(#${uid}-shadow)`}
          />
          <path
            d="M 800 520 C 610 350, 625 95, 805 110 C 985 125, 995 360, 800 520 Z"
            fill={`url(#${uid}-p1)`}
            stroke={pal.rimColor}
            strokeWidth="1.6"
            filter={`url(#${uid}-shadow)`}
          />
          <path
            d="M 800 485 C 650 560, 440 785, 595 885 C 735 975, 845 735, 800 485 Z"
            fill={`url(#${uid}-p3)`}
            stroke={pal.rimColor}
            strokeWidth="1.3"
            filter={`url(#${uid}-shadow)`}
          />
          <path
            d="M 800 485 C 955 560, 1165 785, 1005 885 C 865 975, 755 735, 800 485 Z"
            fill={`url(#${uid}-p1)`}
            stroke={pal.rimColor}
            strokeWidth="1.3"
            filter={`url(#${uid}-shadow)`}
          />
          <path
            d="M 800 495 C 685 370, 720 225, 802 230 C 888 235, 915 375, 800 495 Z"
            fill={`url(#${uid}-p2)`}
            stroke={pal.rimColor}
            strokeWidth="1.6"
          />
          <circle cx="800" cy="485" r="320" fill={`url(#${uid}-core)`} />
        </svg>
      )}

      {/* Night Light Warm Filter Overlay */}
      {nightLight && (
        <div
          className="fixed inset-0 z-[190] pointer-events-none transition-opacity duration-300"
          style={{ background: "rgba(251, 146, 60, 0.12)" }}
        />
      )}

      {/* Display Brightness Dimmer Overlay */}
      {brightness < 100 && (
        <div
          className="fixed inset-0 z-[191] pointer-events-none transition-opacity duration-150"
          style={{
            background: `rgba(0, 0, 0, ${Math.min(0.65, (100 - brightness) / 130)})`,
          }}
        />
      )}
    </div>
  );
}

/**
 * Rich 3D Windows 11 Fluent Jewel Icon Badge used uniformly across Desktop,
 * Taskbar, Start Menu, Window Titlebars, Explorer, and Snap Assist.
 */
export function Win11FluentAppBadge({
  app,
  size = "md",
  className,
}: {
  app: Pick<Win11AppDefinition, "icon" | "iconGradient" | "accentColor">;
  size?: "xs" | "sm" | "md" | "lg";
  className?: string;
}) {
  const sizeClass =
    size === "xs"
      ? "w-5 h-5 rounded-[6px] [&_svg]:w-3.5 [&_svg]:h-3.5"
      : size === "sm"
        ? "w-7 h-7 rounded-[8px] [&_svg]:w-4 [&_svg]:h-4"
        : size === "lg"
          ? "w-12 h-12 rounded-[14px] [&_svg]:w-6 [&_svg]:h-6"
          : "w-10 h-10 rounded-[11px] [&_svg]:w-5 [&_svg]:h-5";

  return (
    <div
      style={{
        background: app.iconGradient,
        boxShadow:
          "inset 0 1px 1px rgba(255, 255, 255, 0.46), inset 0 -1px 2px rgba(0, 0, 0, 0.24), 0 4px 10px rgba(2, 6, 23, 0.22)",
      }}
      className={clsx(
        "flex items-center justify-center text-white shrink-0 select-none [&_svg]:drop-shadow-[0_1px_2px_rgba(0,0,0,0.28)]",
        sizeClass,
        className
      )}
    >
      {app.icon}
    </div>
  );
}
