// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ExternalLink,
  LayoutGrid,
  Minus,
  Pin,
  RotateCw,
  X,
} from "lucide-react";
import { clsx } from "clsx";
import {
  BuiltinWin11View,
  SnapZone,
  Win11AppDefinition,
  Win11WindowInstance,
  Win11WindowRect,
  computeSnapRect,
} from "./win11Types";
import { Win11FluentAppBadge } from "./Win11WallpaperCanvas";

const IFRAME_BEARING_VIEWS: BuiltinWin11View[] = [
  "mattermost",
  "outline-wiki",
  "metabase",
  "plugin-mfe",
];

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
  onToggleAlwaysOnTop: (instanceId: string) => void;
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
  onToggleAlwaysOnTop,
  onMoveResize,
  onReload,
  onOpenRouteFullPage,
  renderBuiltinContent,
}: Win11WindowProps) {
  const [showSnapMenu, setShowSnapMenu] = useState(false);
  const snapHoverTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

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

      if (currentSnap !== "none") {
        const restoredW = Math.min(win.restoreRect.width, stageWidth - 24);
        const restoredH = Math.min(win.restoreRect.height, stageHeight - 24);
        const ratio = Math.min(
          0.85,
          Math.max(
            0.15,
            (startClientX - effectiveRect.x) / Math.max(1, effectiveRect.width)
          )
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
        height = Math.max(
          minH,
          Math.min(stageHeight - y, startRect.height + dy)
        );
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
  const hasEmbeddedIframe = IFRAME_BEARING_VIEWS.includes(win.builtinView);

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
        zIndex: win.alwaysOnTop ? win.zIndex + 500 : win.zIndex,
        display: win.minimized ? "none" : "flex",
      }}
      className={clsx(
        "absolute flex-col overflow-hidden bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl transition-shadow duration-150 animate-fade-in",
        isMaximized ? "rounded-none border-0" : "rounded-2xl border",
        isFocused
          ? "border-blue-500/55 shadow-[0_30px_72px_rgba(2,6,23,0.52),0_0_0_1px_rgba(59,130,246,0.3)]"
          : "border-slate-300/80 dark:border-slate-700/80 shadow-[0_14px_34px_rgba(2,6,23,0.26)]"
      )}
    >
      {/* ─── Windows 11 Mica Titlebar (41px) ────────────────────────────────── */}
      <div
        onMouseDown={handleTitlebarMouseDown}
        onDoubleClick={() =>
          onSnap(win.instanceId, isMaximized ? "none" : "maximized")
        }
        className={clsx(
          "h-[41px] pl-3.5 pr-0 flex items-center justify-between select-none shrink-0 border-b",
          isFocused
            ? "bg-slate-100/95 dark:bg-slate-900/95 border-slate-200/90 dark:border-slate-800"
            : "bg-slate-100/85 dark:bg-slate-900/85 border-slate-200/70 dark:border-slate-800/80 opacity-90"
        )}
      >
        {/* Left: 3D Fluent App Badge + Title + Live Capability Badge */}
        <div className="flex items-center gap-2.5 min-w-0 pr-2">
          {app && <Win11FluentAppBadge app={app} size="xs" />}
          <span className="text-[13px] font-bold text-slate-900 dark:text-slate-100 truncate">
            {win.title}
          </span>
          {win.builtinView === "digital-twin" && (
            <span className="hidden sm:inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 shrink-0">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              NGSI-LD LIVE
            </span>
          )}
          {win.builtinView === "marketplace" && (
            <span className="hidden sm:inline-block text-[10px] font-bold px-2 py-0.5 rounded-full bg-violet-500/15 text-violet-700 dark:text-violet-300 shrink-0">
              MFE STORE
            </span>
          )}
          {win.builtinView === "approvals" && (
            <span className="hidden sm:inline-block text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300 shrink-0">
              HITL &amp; Z3 GATE
            </span>
          )}
          {win.builtinView === "mattermost" && (
            <span className="hidden sm:inline-block text-[10px] font-bold px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-700 dark:text-blue-300 shrink-0">
              KEYCLOAK SSO
            </span>
          )}
          {app?.category === "plugin" && (
            <span className="hidden sm:inline-block text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-300 shrink-0">
              Phân hệ MFE
            </span>
          )}
          {win.alwaysOnTop && (
            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-blue-600/15 text-blue-600 dark:text-blue-400 shrink-0">
              Pinned
            </span>
          )}
        </div>

        {/* Right: Utility Controls + Authentic Windows 11 Caption Buttons */}
        <div
          data-win11-control="true"
          className="flex items-center h-full shrink-0"
        >
          {/* Always-on-Top Pin */}
          <button
            type="button"
            onClick={() => onToggleAlwaysOnTop(win.instanceId)}
            title={
              win.alwaysOnTop
                ? "Bỏ ghim cửa sổ luôn nổi trên cùng"
                : "Ghim cửa sổ luôn nổi trên cùng (Always on Top)"
            }
            aria-label="Ghim cửa sổ luôn nổi"
            className={clsx(
              "h-full w-8 hidden sm:flex items-center justify-center transition-colors cursor-pointer",
              win.alwaysOnTop
                ? "text-blue-600 dark:text-blue-400 bg-blue-500/10"
                : "text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10"
            )}
          >
            <Pin className="w-3.5 h-3.5" />
          </button>

          {/* Reload / Re-sync Surface */}
          <button
            type="button"
            onClick={() => onReload(win.instanceId)}
            title="Đồng bộ / Tải lại cửa sổ"
            aria-label="Tải lại cửa sổ"
            className="h-full w-8 flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
          >
            <RotateCw className="w-3.5 h-3.5" />
          </button>

          {/* Open Corresponding Full Web Route */}
          {win.route && (
            <button
              type="button"
              onClick={() => {
                if (!win.route) return;
                const fullHref =
                  win.route === "/chat" && win.subPath
                    ? `/chat?path=${encodeURIComponent(win.subPath)}`
                    : win.route;
                onOpenRouteFullPage(fullHref);
              }}
              title="Chuyển sang xem ở Giao diện Web toàn trang"
              aria-label="Mở ở chế độ Web toàn trang"
              className="h-full w-8 flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
            >
              <ExternalLink className="w-3.5 h-3.5" />
            </button>
          )}

          {/* Direct 1-Click Snap Layout Button */}
          <button
            type="button"
            onClick={() => setShowSnapMenu((v) => !v)}
            title="Mở bảng chia màn hình Proteus OS Snap Layouts"
            aria-label="Mở bảng Snap Layouts"
            className={clsx(
              "h-full w-9 flex items-center justify-center transition-colors cursor-pointer",
              showSnapMenu
                ? "text-blue-600 dark:text-blue-400 bg-blue-500/15"
                : "text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10"
            )}
          >
            <LayoutGrid className="w-3.5 h-3.5" />
          </button>

          {/* Minimize (—) */}
          <button
            type="button"
            onClick={() => onMinimize(win.instanceId)}
            title="Thu nhỏ xuống Taskbar"
            aria-label="Thu nhỏ cửa sổ"
            className="h-full w-11 flex items-center justify-center text-ink-soft hover:bg-black/10 dark:hover:bg-white/10 transition-colors cursor-pointer"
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
              title="Phóng to / Rê chuột để mở Proteus OS Snap Layouts"
              aria-label="Phóng to hoặc chia màn hình"
              className="h-full w-11 flex items-center justify-center text-ink-soft hover:bg-black/10 dark:hover:bg-white/10 transition-colors cursor-pointer"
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
                className="absolute right-0 top-[39px] z-50 p-3 rounded-xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-300/80 dark:border-slate-700 shadow-2xl w-[296px]"
              >
                <div className="text-[11px] font-semibold text-dim mb-2 flex items-center justify-between">
                  <span>Proteus OS Snap Layouts</span>
                  <span className="text-[10px] text-blue-600 dark:text-blue-400 font-bold">
                    12 vùng ghép
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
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

      {/* ─── Window Client Surface (Flex-Col Full Height — Zero Height Collapse!) ─ */}
      <div className="relative flex-1 w-full h-full min-h-0 flex flex-col bg-paper overflow-hidden">
        {renderBuiltinContent(win)}

        {(anyWindowDragging || (!isFocused && hasEmbeddedIframe)) && (
          <div
            onMouseDown={() => onFocus(win.instanceId)}
            className="absolute inset-0 z-20 bg-transparent"
          />
        )}
      </div>

      {/* ─── Resize Handles ─────────────────────────────────────────────────── */}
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
