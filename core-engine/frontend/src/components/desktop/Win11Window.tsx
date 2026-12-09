// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useRef, useState } from "react";
import { ExternalLink, Minus, RotateCw, X } from "lucide-react";
import { clsx } from "clsx";
import {
  SnapZone,
  Win11AppDefinition,
  Win11WindowInstance,
  Win11WindowRect,
  buildOsWindowSrc,
  computeSnapRect,
} from "./win11Types";

interface Win11WindowProps {
  win: Win11WindowInstance;
  app?: Win11AppDefinition;
  isFocused: boolean;
  stageWidth: number;
  stageHeight: number;
  anyWindowDragging: boolean;
  onDragStateChange: (dragging: boolean) => void;
  onPreviewSnapChange: (zone: SnapZone | null) => void;
  onFocus: (instanceId: string) => void;
  onMinimize: (instanceId: string) => void;
  onClose: (instanceId: string) => void;
  onSnap: (instanceId: string, zone: SnapZone) => void;
  onMoveResize: (instanceId: string, rect: Win11WindowRect) => void;
  onReload: (instanceId: string) => void;
  onOpenRouteFullPage: (route: string) => void;
  renderBuiltinContent: (win: Win11WindowInstance) => React.ReactNode;
}

export function Win11Window({
  win,
  app,
  isFocused,
  stageWidth,
  stageHeight,
  anyWindowDragging,
  onDragStateChange,
  onPreviewSnapChange,
  onFocus,
  onMinimize,
  onClose,
  onSnap,
  onMoveResize,
  onReload,
  onOpenRouteFullPage,
  renderBuiltinContent,
}: Win11WindowProps) {
  const [showSnapMenu, setShowSnapMenu] = useState(false);
  const [iframeLoading, setIframeLoading] = useState(Boolean(win.route));
  const snapHoverTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (win.route) {
      setIframeLoading(true);
    }
  }, [win.route, win.reloadNonce]);

  useEffect(() => {
    return () => {
      if (snapHoverTimerRef.current) clearTimeout(snapHoverTimerRef.current);
    };
  }, []);

  const effectiveRect =
    win.snapZone === "none"
      ? win.rect
      : computeSnapRect(win.snapZone, stageWidth, stageHeight, win.rect);

  const openSnapMenuDelayed = () => {
    if (snapHoverTimerRef.current) clearTimeout(snapHoverTimerRef.current);
    snapHoverTimerRef.current = setTimeout(() => {
      setShowSnapMenu(true);
    }, 150);
  };

  const closeSnapMenuDelayed = () => {
    if (snapHoverTimerRef.current) clearTimeout(snapHoverTimerRef.current);
    snapHoverTimerRef.current = setTimeout(() => {
      setShowSnapMenu(false);
    }, 220);
  };

  // ─── Titlebar Drag + Edge Snap Detection ───────────────────────────────────
  const handleTitlebarMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    const target = e.target as HTMLElement;
    if (target.closest("[data-win11-control='true']")) return;

    onFocus(win.instanceId);
    e.preventDefault();

    const startClientX = e.clientX;
    const startClientY = e.clientY;
    let currentSnap = win.snapZone;
    let baseRect = effectiveRect;
    let pendingEdgeSnap: SnapZone | null = null;
    let hasMoved = false;

    onDragStateChange(true);

    const handleMouseMove = (ev: MouseEvent) => {
      const dx = ev.clientX - startClientX;
      const dy = ev.clientY - startClientY;
      if (!hasMoved && Math.hypot(dx, dy) < 4) return;
      hasMoved = true;

      // If window was snapped/maximized, unsnap proportionally under pointer
      if (currentSnap !== "none") {
        const restoredW = Math.min(win.restoreRect.width, stageWidth - 24);
        const restoredH = Math.min(win.restoreRect.height, stageHeight - 24);
        const ratio = Math.min(
          0.85,
          Math.max(0.15, (startClientX - effectiveRect.x) / Math.max(1, effectiveRect.width))
        );
        baseRect = {
          x: Math.max(0, startClientX - Math.round(restoredW * ratio)),
          y: Math.max(0, startClientY - 18),
          width: restoredW,
          height: restoredH,
        };
        currentSnap = "none";
        onSnap(win.instanceId, "none");
      }

      const nextX = Math.max(
        -Math.round(baseRect.width * 0.55),
        Math.min(stageWidth - 96, baseRect.x + dx)
      );
      const nextY = Math.max(0, Math.min(stageHeight - 42, baseRect.y + dy));

      onMoveResize(win.instanceId, {
        ...baseRect,
        x: nextX,
        y: nextY,
      });

      // Edge-snap detection inside desktop stage
      if (ev.clientY <= 12) {
        pendingEdgeSnap = "maximized";
      } else if (ev.clientX <= 16) {
        pendingEdgeSnap = "left-half";
      } else if (ev.clientX >= stageWidth - 16) {
        pendingEdgeSnap = "right-half";
      } else {
        pendingEdgeSnap = null;
      }
      onPreviewSnapChange(pendingEdgeSnap);
    };

    const handleMouseUp = () => {
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
      onDragStateChange(false);
      onPreviewSnapChange(null);
      if (pendingEdgeSnap) {
        onSnap(win.instanceId, pendingEdgeSnap);
      }
    };

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);
  };

  // ─── Multi-direction Resize ────────────────────────────────────────────────
  const startResize = (
    dir: "e" | "s" | "w" | "se" | "sw",
    e: React.MouseEvent<HTMLDivElement>
  ) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    onFocus(win.instanceId);

    if (win.snapZone !== "none") {
      onSnap(win.instanceId, "none");
    }

    const startX = e.clientX;
    const startY = e.clientY;
    const startRect = { ...effectiveRect };
    const minW = 380;
    const minH = 260;

    onDragStateChange(true);

    const onMove = (ev: MouseEvent) => {
      const dx = ev.clientX - startX;
      const dy = ev.clientY - startY;
      let { x, y, width, height } = startRect;

      if (dir.includes("e")) {
        width = Math.max(minW, Math.min(stageWidth - x, startRect.width + dx));
      }
      if (dir.includes("s")) {
        height = Math.max(minH, Math.min(stageHeight - y, startRect.height + dy));
      }
      if (dir.includes("w")) {
        const nextW = Math.max(minW, startRect.width - dx);
        const deltaW = startRect.width - nextW;
        x = Math.max(0, startRect.x + deltaW);
        width = nextW;
      }

      onMoveResize(win.instanceId, { x, y, width, height });
    };

    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      onDragStateChange(false);
    };

    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const isMaximized = win.snapZone === "maximized";
  const iframeSrc = win.route
    ? buildOsWindowSrc(win.route, win.reloadNonce)
    : undefined;

  return (
    <section
      aria-label={win.title}
      onMouseDown={() => {
        if (!isFocused) onFocus(win.instanceId);
      }}
      style={{
        left: effectiveRect.x,
        top: effectiveRect.y,
        width: effectiveRect.width,
        height: effectiveRect.height,
        zIndex: win.zIndex,
        display: win.minimized ? "none" : "flex",
      }}
      className={clsx(
        "absolute flex-col overflow-hidden bg-paper-white/95 dark:bg-slate-900/95 backdrop-blur-xl transition-shadow duration-150",
        isMaximized ? "rounded-none border-0" : "rounded-[10px] border",
        isFocused
          ? "border-blue-500/45 shadow-[0_22px_54px_rgba(2,6,23,0.36),0_0_0_1px_rgba(59,130,246,0.22)]"
          : "border-slate-300/70 dark:border-slate-700/75 shadow-[0_10px_28px_rgba(2,6,23,0.18)]"
      )}
    >
      {/* ─── Windows 11 Titlebar (38px) ─────────────────────────────────────── */}
      <div
        onMouseDown={handleTitlebarMouseDown}
        onDoubleClick={() =>
          onSnap(win.instanceId, isMaximized ? "none" : "maximized")
        }
        className={clsx(
          "h-[38px] pl-3 pr-0 flex items-center justify-between select-none shrink-0 border-b",
          isFocused
            ? "bg-slate-100/92 dark:bg-slate-900/95 border-slate-200/80 dark:border-slate-800"
            : "bg-slate-100/65 dark:bg-slate-900/70 border-slate-200/60 dark:border-slate-800/70 opacity-85"
        )}
      >
        {/* Left: App Icon + Title + Route Pill */}
        <div className="flex items-center gap-2 min-w-0 pr-2">
          {app && (
            <span
              className="w-5 h-5 rounded-[5px] flex items-center justify-center shrink-0"
              style={{
                background: app.tileBg,
                color: app.accentColor,
              }}
            >
              {app.icon}
            </span>
          )}
          <span className="text-[12.5px] font-semibold text-ink truncate">
            {win.title}
          </span>
          {win.route && (
            <span className="hidden md:inline-block text-[10.5px] font-mono px-1.5 py-0.5 rounded bg-black/5 dark:bg-white/10 text-dim truncate max-w-[180px]">
              {win.route}
            </span>
          )}
        </div>

        {/* Right: Quick Toolbar + Authentic Windows 11 Caption Controls */}
        <div
          data-win11-control="true"
          className="flex items-center h-full shrink-0"
        >
          {win.route && (
            <>
              <button
                type="button"
                onClick={() => onReload(win.instanceId)}
                title="Tải lại cửa sổ"
                aria-label="Tải lại cửa sổ"
                className="h-full w-8 flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              >
                <RotateCw className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => win.route && onOpenRouteFullPage(win.route)}
                title="Mở ở chế độ Web toàn trang"
                aria-label="Mở ở chế độ Web toàn trang"
                className="h-full w-8 flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              >
                <ExternalLink className="w-3.5 h-3.5" />
              </button>
            </>
          )}

          {/* Minimize (—) */}
          <button
            type="button"
            onClick={() => onMinimize(win.instanceId)}
            title="Thu nhỏ xuống Taskbar"
            aria-label="Thu nhỏ cửa sổ"
            className="h-full w-11 flex items-center justify-center text-ink-soft hover:bg-black/8 dark:hover:bg-white/10 transition-colors cursor-pointer"
          >
            <Minus className="w-3.5 h-3.5" strokeWidth={1.75} />
          </button>

          {/* Maximize / Restore (▢) + Windows 11 Snap Layout Hover Trigger */}
          <div
            className="relative h-full"
            onMouseEnter={openSnapMenuDelayed}
            onMouseLeave={closeSnapMenuDelayed}
          >
            <button
              type="button"
              onClick={() =>
                onSnap(win.instanceId, isMaximized ? "none" : "maximized")
              }
              title="Phóng to / Rê chuột để mở Windows 11 Snap Layouts"
              aria-label="Phóng to hoặc chia màn hình"
              className="h-full w-11 flex items-center justify-center text-ink-soft hover:bg-black/8 dark:hover:bg-white/10 transition-colors cursor-pointer"
            >
              {isMaximized ? (
                <svg
                  width="11"
                  height="11"
                  viewBox="0 0 12 12"
                  fill="none"
                  aria-hidden="true"
                >
                  <rect
                    x="1.5"
                    y="3.5"
                    width="7"
                    height="7"
                    rx="1"
                    stroke="currentColor"
                    strokeWidth="1.3"
                  />
                  <path
                    d="M3.5 3.5V2.2C3.5 1.8 3.8 1.5 4.2 1.5H9.8C10.2 1.5 10.5 1.8 10.5 2.2V7.8C10.5 8.2 10.2 8.5 9.8 8.5H8.5"
                    stroke="currentColor"
                    strokeWidth="1.3"
                  />
                </svg>
              ) : (
                <svg
                  width="10"
                  height="10"
                  viewBox="0 0 10 10"
                  fill="none"
                  aria-hidden="true"
                >
                  <rect
                    x="1"
                    y="1"
                    width="8"
                    height="8"
                    rx="1.2"
                    stroke="currentColor"
                    strokeWidth="1.3"
                  />
                </svg>
              )}
            </button>

            {/* ─── Windows 11 Snap Layouts Flyout ─────────────────────────── */}
            {showSnapMenu && (
              <div
                onMouseEnter={openSnapMenuDelayed}
                onMouseLeave={closeSnapMenuDelayed}
                className="absolute right-0 top-[36px] z-50 p-3 rounded-xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-300/80 dark:border-slate-700 shadow-2xl w-[288px]"
              >
                <div className="text-[11px] font-semibold text-dim mb-2 flex items-center justify-between">
                  <span>Windows 11 Snap Layouts</span>
                  <span className="text-[10px] text-blue-600 dark:text-blue-400">
                    Đa nhiệm
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  {/* Layout 1: 50 / 50 */}
                  <div className="h-12 p-1 rounded-lg bg-slate-100 dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700 grid grid-cols-2 gap-1">
                    <button
                      type="button"
                      title="Chia đôi bên trái (50%)"
                      onClick={() => {
                        onSnap(win.instanceId, "left-half");
                        setShowSnapMenu(false);
                      }}
                      className={clsx(
                        "rounded-[4px] border transition-colors cursor-pointer",
                        win.snapZone === "left-half"
                          ? "bg-blue-600 border-blue-600"
                          : "bg-slate-300/70 dark:bg-slate-700 border-slate-400/40 hover:bg-blue-500 hover:border-blue-500"
                      )}
                    />
                    <button
                      type="button"
                      title="Chia đôi bên phải (50%)"
                      onClick={() => {
                        onSnap(win.instanceId, "right-half");
                        setShowSnapMenu(false);
                      }}
                      className={clsx(
                        "rounded-[4px] border transition-colors cursor-pointer",
                        win.snapZone === "right-half"
                          ? "bg-blue-600 border-blue-600"
                          : "bg-slate-300/70 dark:bg-slate-700 border-slate-400/40 hover:bg-blue-500 hover:border-blue-500"
                      )}
                    />
                  </div>

                  {/* Layout 2: 65 / 35 */}
                  <div className="h-12 p-1 rounded-lg bg-slate-100 dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700 grid grid-cols-3 gap-1">
                    <button
                      type="button"
                      title="Khung chính rộng (65%)"
                      onClick={() => {
                        onSnap(win.instanceId, "left-wide");
                        setShowSnapMenu(false);
                      }}
                      className={clsx(
                        "col-span-2 rounded-[4px] border transition-colors cursor-pointer",
                        win.snapZone === "left-wide"
                          ? "bg-blue-600 border-blue-600"
                          : "bg-slate-300/70 dark:bg-slate-700 border-slate-400/40 hover:bg-blue-500 hover:border-blue-500"
                      )}
                    />
                    <button
                      type="button"
                      title="Khung phụ bên phải (35%)"
                      onClick={() => {
                        onSnap(win.instanceId, "right-narrow");
                        setShowSnapMenu(false);
                      }}
                      className={clsx(
                        "col-span-1 rounded-[4px] border transition-colors cursor-pointer",
                        win.snapZone === "right-narrow"
                          ? "bg-blue-600 border-blue-600"
                          : "bg-slate-300/70 dark:bg-slate-700 border-slate-400/40 hover:bg-blue-500 hover:border-blue-500"
                      )}
                    />
                  </div>

                  {/* Layout 3: 3 Columns */}
                  <div className="h-12 p-1 rounded-lg bg-slate-100 dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700 grid grid-cols-3 gap-1">
                    {(
                      [
                        ["col-left", "Cột trái (1/3)"],
                        ["col-center", "Cột giữa (1/3)"],
                        ["col-right", "Cột phải (1/3)"],
                      ] as const
                    ).map(([zone, tip]) => (
                      <button
                        key={zone}
                        type="button"
                        title={tip}
                        onClick={() => {
                          onSnap(win.instanceId, zone);
                          setShowSnapMenu(false);
                        }}
                        className={clsx(
                          "rounded-[4px] border transition-colors cursor-pointer",
                          win.snapZone === zone
                            ? "bg-blue-600 border-blue-600"
                            : "bg-slate-300/70 dark:bg-slate-700 border-slate-400/40 hover:bg-blue-500 hover:border-blue-500"
                        )}
                      />
                    ))}
                  </div>

                  {/* Layout 4: 2x2 Quadrants */}
                  <div className="h-12 p-1 rounded-lg bg-slate-100 dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700 grid grid-cols-2 grid-rows-2 gap-1">
                    {(
                      [
                        ["top-left", "Góc trên trái"],
                        ["top-right", "Góc trên phải"],
                        ["bottom-left", "Góc dưới trái"],
                        ["bottom-right", "Góc dưới phải"],
                      ] as const
                    ).map(([zone, tip]) => (
                      <button
                        key={zone}
                        type="button"
                        title={tip}
                        onClick={() => {
                          onSnap(win.instanceId, zone);
                          setShowSnapMenu(false);
                        }}
                        className={clsx(
                          "rounded-[3px] border transition-colors cursor-pointer",
                          win.snapZone === zone
                            ? "bg-blue-600 border-blue-600"
                            : "bg-slate-300/70 dark:bg-slate-700 border-slate-400/40 hover:bg-blue-500 hover:border-blue-500"
                        )}
                      />
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Close (✕) — Windows 11 Signature #E81123 Red Hover */}
          <button
            type="button"
            onClick={() => onClose(win.instanceId)}
            title="Đóng cửa sổ"
            aria-label={`Đóng ${win.title}`}
            className="h-full w-11 flex items-center justify-center text-ink-soft hover:bg-[#E81123] hover:text-white transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" strokeWidth={1.75} />
          </button>
        </div>
      </div>

      {/* ─── Window Client Surface ──────────────────────────────────────────── */}
      <div className="relative flex-1 min-h-0 bg-paper overflow-hidden">
        {win.builtinView ? (
          renderBuiltinContent(win)
        ) : iframeSrc ? (
          <>
            {iframeLoading && (
              <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-paper/90 backdrop-blur-xs gap-2.5">
                <div className="w-7 h-7 rounded-full border-2 border-blue-600 border-t-transparent animate-spin" />
                <span className="text-xs font-medium text-dim">
                  Đang khởi chạy {win.title}...
                </span>
              </div>
            )}
            <iframe
              key={`${win.instanceId}-${win.reloadNonce}`}
              name={`proteus-win11-${win.instanceId}`}
              src={iframeSrc}
              title={win.title}
              onLoad={() => setIframeLoading(false)}
              className="w-full h-full border-0 bg-paper"
            />
          </>
        ) : null}

        {/* Pointer Shield: prevents iframes from stealing mouse events during drag/resize or when unfocused */}
        {(anyWindowDragging || (!isFocused && Boolean(win.route))) && (
          <div
            onMouseDown={() => onFocus(win.instanceId)}
            className="absolute inset-0 z-20 bg-transparent"
          />
        )}
      </div>

      {/* ─── Resize Handles (Active when not maximized) ─────────────────────── */}
      {!isMaximized && (
        <>
          <div
            onMouseDown={(e) => startResize("e", e)}
            className="absolute top-2 bottom-3 right-0 w-1.5 cursor-ew-resize z-30"
          />
          <div
            onMouseDown={(e) => startResize("w", e)}
            className="absolute top-2 bottom-3 left-0 w-1.5 cursor-ew-resize z-30"
          />
          <div
            onMouseDown={(e) => startResize("s", e)}
            className="absolute left-3 right-3 bottom-0 h-1.5 cursor-ns-resize z-30"
          />
          <div
            onMouseDown={(e) => startResize("se", e)}
            className="absolute right-0 bottom-0 w-3.5 h-3.5 cursor-nwse-resize z-30"
          />
          <div
            onMouseDown={(e) => startResize("sw", e)}
            className="absolute left-0 bottom-0 w-3.5 h-3.5 cursor-nesw-resize z-30"
          />
        </>
      )}
    </section>
  );
}
