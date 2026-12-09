// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useRouter } from "next/navigation";
import { signOut, useSession } from "next-auth/react";
import {
  Activity,
  BarChart3,
  ClipboardCheck,
  ExternalLink,
  Eye,
  EyeOff,
  FileText,
  LayoutDashboard,
  Lock,
  MessageSquare,
  Monitor,
  Network,
  Palette,
  RefreshCw,
  Settings,
  Sliders,
  Sparkles,
  SquareSplitHorizontal,
  Store,
  X,
} from "lucide-react";
import { clsx } from "clsx";
import {
  DesktopIconSize,
  SnapZone,
  TaskbarAlignment,
  VirtualDesktopId,
  WIN11_COPILOT_WIDTH,
  WIN11_TASKBAR_HEIGHT,
  WIN11_WALLPAPERS,
  Win11AppDefinition,
  Win11WindowInstance,
  Win11WindowRect,
  computeSnapRect,
} from "./win11Types";
import { Win11Window } from "./Win11Window";
import { Win11StartMenu } from "./Win11StartMenu";
import { Win11Taskbar } from "./Win11Taskbar";
import {
  Win11ExplorerView,
  Win11MetabaseView,
  Win11PersonalizeView,
  Win11TaskManagerView,
} from "./Win11BuiltinApps";
import { AIChatWidget } from "@/components/AIChatWidget";
import { usePlugins } from "@/hooks/usePlugins";
import { useRBAC } from "@/hooks/useRBAC";
import { useNotifications } from "@/hooks/useNotifications";
import { useNotificationStore } from "@/store/notificationStore";
import { getPluginDisplayName, getPluginVisual } from "@/lib/pluginMeta";
import { useTheme } from "@/components/ui/ThemeToggleProvider";

const PREFS_STORAGE_KEY = "proteus-win11-prefs-v1";

const DEFAULT_PINNED_IDS = [
  "this-pc",
  "digital-twin",
  "approvals",
  "marketplace",
  "metabase-bi",
  "mattermost",
  "task-manager",
  "win11-settings",
];

interface StoredWin11Prefs {
  wallpaperId?: string;
  alignment?: TaskbarAlignment;
  iconSize?: DesktopIconSize;
  showDesktopIcons?: boolean;
  pinnedIds?: string[];
}

export function WindowsDesktopShell() {
  const router = useRouter();
  const { data: session } = useSession();
  const { theme } = useTheme();
  const { plugins } = usePlugins();
  const { canAccessPlugin } = useRBAC();

  const currentUserId =
    (session?.user as { id?: string } | undefined)?.id ?? null;
  const currentUserEmail = session?.user?.email ?? null;
  const currentUserName =
    session?.user?.name || session?.user?.email || "Quản trị viên Proteus";

  useNotifications(Boolean(session), currentUserId, currentUserEmail);

  const pendingCount = useNotificationStore((s) => s.pendingCount);
  const bellUnreadCount = useNotificationStore((s) => s.bellUnreadCount);
  const fetchServerNotifications = useNotificationStore(
    (s) => s.fetchServerNotifications
  );

  // ─── Preferences State ─────────────────────────────────────────────────────
  const [wallpaperId, setWallpaperId] = useState<string>("bloom-cobalt");
  const [alignment, setAlignment] = useState<TaskbarAlignment>("center");
  const [iconSize, setIconSize] = useState<DesktopIconSize>("md");
  const [showDesktopIcons, setShowDesktopIcons] = useState<boolean>(true);
  const [pinnedIds, setPinnedIds] = useState<string[]>(DEFAULT_PINNED_IDS);
  const [recentIds, setRecentIds] = useState<string[]>([
    "digital-twin",
    "approvals",
  ]);
  const [prefsLoaded, setPrefsLoaded] = useState(false);

  // ─── OS Runtime State ──────────────────────────────────────────────────────
  const [windows, setWindows] = useState<Win11WindowInstance[]>([]);
  const [focusedWindowId, setFocusedWindowId] = useState<string | null>(null);
  const [activeDesktop, setActiveDesktop] = useState<VirtualDesktopId>(1);
  const [startOpen, setStartOpen] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [locked, setLocked] = useState(false);
  const [selectedDesktopAppId, setSelectedDesktopAppId] = useState<
    string | null
  >(null);
  const [refreshingIcons, setRefreshingIcons] = useState(false);
  const [anyWindowDragging, setAnyWindowDragging] = useState(false);
  const [previewSnapZone, setPreviewSnapZone] = useState<SnapZone | null>(null);
  const [contextMenu, setContextMenu] = useState<{
    x: number;
    y: number;
  } | null>(null);
  const [marquee, setMarquee] = useState<{
    startX: number;
    startY: number;
    curX: number;
    curY: number;
  } | null>(null);

  const stageRef = useRef<HTMLDivElement>(null);
  const nextZRef = useRef<number>(20);
  const [viewport, setViewport] = useState<{ w: number; h: number }>({
    w: 1366,
    h: 768,
  });

  // Load saved preferences once on mount
  useEffect(() => {
    try {
      const raw = localStorage.getItem(PREFS_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as StoredWin11Prefs;
        if (
          parsed.wallpaperId &&
          WIN11_WALLPAPERS.some((w) => w.id === parsed.wallpaperId)
        ) {
          setWallpaperId(parsed.wallpaperId);
        } else if (theme === "light") {
          setWallpaperId("bloom-light");
        }
        if (parsed.alignment === "center" || parsed.alignment === "left") {
          setAlignment(parsed.alignment);
        }
        if (
          parsed.iconSize === "sm" ||
          parsed.iconSize === "md" ||
          parsed.iconSize === "lg"
        ) {
          setIconSize(parsed.iconSize);
        }
        if (typeof parsed.showDesktopIcons === "boolean") {
          setShowDesktopIcons(parsed.showDesktopIcons);
        }
        if (Array.isArray(parsed.pinnedIds) && parsed.pinnedIds.length > 0) {
          setPinnedIds(parsed.pinnedIds);
        }
      } else if (theme === "light") {
        setWallpaperId("bloom-light");
      }
    } catch {
      // Ignore storage errors
    } finally {
      setPrefsLoaded(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!prefsLoaded) return;
    try {
      const payload: StoredWin11Prefs = {
        wallpaperId,
        alignment,
        iconSize,
        showDesktopIcons,
        pinnedIds,
      };
      localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(payload));
    } catch {
      // Ignore quota errors
    }
  }, [
    prefsLoaded,
    wallpaperId,
    alignment,
    iconSize,
    showDesktopIcons,
    pinnedIds,
  ]);

  // Track viewport size for Snap Layout computation
  useEffect(() => {
    const updateSize = () => {
      setViewport({
        w: window.innerWidth,
        h: window.innerHeight,
      });
    };
    updateSize();
    window.addEventListener("resize", updateSize);
    return () => window.removeEventListener("resize", updateSize);
  }, []);

  const copilotDocked = copilotOpen && viewport.w >= 900;
  const stageWidth = Math.max(
    360,
    viewport.w - (copilotDocked ? WIN11_COPILOT_WIDTH : 0)
  );
  const stageHeight = Math.max(260, viewport.h - WIN11_TASKBAR_HEIGHT);

  // ─── Dynamic Application Catalog (System + Collaboration + Active Plugins) ─
  const apps = useMemo<Win11AppDefinition[]>(() => {
    const systemApps: Win11AppDefinition[] = [
      {
        id: "this-pc",
        title: "This PC — Hệ sinh thái",
        shortTitle: "This PC",
        subtitle: "Quản lý ổ đĩa tổ chức & phân hệ",
        category: "utility",
        builtinView: "explorer",
        icon: <Monitor className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#2563EB",
        tileBg: "rgba(37, 99, 235, 0.14)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 920, height: 580 },
      },
      {
        id: "digital-twin",
        title: "Bản sao số (Digital Twin)",
        shortTitle: "Bản sao số",
        subtitle: "Đồ thị trạng thái tổ chức thời gian thực",
        category: "system",
        route: "/digital-twin",
        icon: <Network className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#0284C7",
        tileBg: "rgba(2, 132, 199, 0.15)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 1060, height: 650 },
      },
      {
        id: "approvals",
        title: "Trung tâm Phê duyệt",
        shortTitle: "Phê duyệt",
        subtitle: "Cổng kiểm soát HITL & SLA",
        category: "system",
        route: "/approvals",
        icon: <ClipboardCheck className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#D97706",
        tileBg: "rgba(217, 119, 6, 0.15)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        badgeCount: pendingCount,
        defaultSize: { width: 960, height: 620 },
      },
      {
        id: "marketplace",
        title: "Chợ Ứng dụng (Marketplace)",
        shortTitle: "Marketplace",
        subtitle: "Cài đặt & tổng hợp Micro-Frontend",
        category: "system",
        route: "/marketplace",
        icon: <Store className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#6D28D9",
        tileBg: "rgba(109, 40, 217, 0.14)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 1020, height: 640 },
      },
      {
        id: "metabase-bi",
        title: "Metabase BI Analytics",
        shortTitle: "Metabase BI",
        subtitle: "Phân tích dữ liệu quản trị đa chiều",
        category: "collaboration",
        builtinView: "metabase",
        icon: <BarChart3 className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#059669",
        tileBg: "rgba(5, 150, 105, 0.15)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 980, height: 620 },
      },
      {
        id: "mattermost",
        title: "Mattermost Chat",
        shortTitle: "Mattermost",
        subtitle: "Truyền thông nội bộ & kênh cảnh báo",
        category: "collaboration",
        route: "/chat",
        icon: <MessageSquare className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#2563EB",
        tileBg: "rgba(37, 99, 235, 0.14)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 980, height: 630 },
      },
      {
        id: "outline-wiki",
        title: "Outline Wiki",
        shortTitle: "Outline Wiki",
        subtitle: "Kho tri thức chuẩn hóa RAG",
        category: "collaboration",
        route: "/wiki",
        icon: <FileText className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#0284C7",
        tileBg: "rgba(2, 132, 199, 0.14)",
        onDesktopByDefault: true,
        defaultSize: { width: 960, height: 620 },
      },
      {
        id: "launchpad-overview",
        title: "Dashboard Tổng quan",
        shortTitle: "Dashboard",
        subtitle: "Bàn điều khiển SLA & Hệ sinh thái",
        category: "system",
        route: "/launchpad",
        icon: <LayoutDashboard className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#2563EB",
        tileBg: "rgba(37, 99, 235, 0.14)",
        defaultSize: { width: 1020, height: 640 },
      },
      {
        id: "tenant-settings",
        title: "Quản trị Tenant & Hệ thống",
        shortTitle: "Quản trị",
        subtitle: "RBAC, Thành viên & Kết nối SSO",
        category: "system",
        route: "/settings",
        icon: <Sliders className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#475569",
        tileBg: "rgba(100, 116, 139, 0.16)",
        defaultSize: { width: 960, height: 620 },
      },
      {
        id: "task-manager",
        title: "Task Manager (Tiến trình)",
        shortTitle: "Task Manager",
        subtitle: "Giám sát cửa sổ & dịch vụ H-P-D-I",
        category: "utility",
        builtinView: "task-manager",
        icon: <Activity className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#059669",
        tileBg: "rgba(5, 150, 105, 0.15)",
        pinnedByDefault: true,
        defaultSize: { width: 820, height: 520 },
      },
      {
        id: "win11-settings",
        title: "Windows 11 Settings",
        shortTitle: "Cài đặt OS",
        subtitle: "Cá nhân hóa Hình nền, Taskbar & Snap",
        category: "utility",
        builtinView: "personalize",
        icon: <Settings className="w-5 h-5" strokeWidth={1.8} />,
        accentColor: "#2563EB",
        tileBg: "rgba(37, 99, 235, 0.14)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 880, height: 560 },
      },
    ];

    const activePlugins = (plugins || []).filter(
      (p) =>
        String(p.status).toUpperCase() === "ACTIVE" &&
        (typeof canAccessPlugin === "function" ? canAccessPlugin(p) : true)
    );

    const pluginApps: Win11AppDefinition[] = activePlugins.map((p) => {
      const display = p.display_name || getPluginDisplayName(p.code_name);
      const visual = getPluginVisual(p.code_name, p.category, "w-5 h-5");
      return {
        id: `plugin:${p.code_name}`,
        title: display,
        shortTitle: display,
        subtitle: `Phân hệ Micro-Frontend · ${p.code_name}`,
        category: "plugin",
        route: `/plugins/${p.code_name}`,
        icon: visual.icon,
        accentColor: visual.accentColor,
        tileBg: visual.surfaceBg,
        onDesktopByDefault: true,
        defaultSize: { width: 1020, height: 640 },
      };
    });

    return [...systemApps, ...pluginApps];
  }, [plugins, canAccessPlugin, pendingCount]);

  const appById = useMemo(() => {
    const map = new Map<string, Win11AppDefinition>();
    apps.forEach((a) => map.set(a.id, a));
    return map;
  }, [apps]);

  const desktopIcons = useMemo(
    () => apps.filter((a) => a.onDesktopByDefault),
    [apps]
  );

  // ─── Window Operations ─────────────────────────────────────────────────────
  const bumpZ = () => {
    nextZRef.current += 1;
    return nextZRef.current;
  };

  const focusWindow = useCallback((instanceId: string) => {
    const z = bumpZ();
    setWindows((prev) => {
      const target = prev.find((w) => w.instanceId === instanceId);
      if (target) {
        setActiveDesktop(target.desktopId);
      }
      return prev.map((w) =>
        w.instanceId === instanceId ? { ...w, minimized: false, zIndex: z } : w
      );
    });
    setFocusedWindowId(instanceId);
  }, []);

  const openApp = useCallback(
    (appId: string, initialSnap: SnapZone = "none") => {
      const app = appById.get(appId);
      if (!app) return;

      setRecentIds((prev) =>
        [appId, ...prev.filter((id) => id !== appId)].slice(0, 8)
      );

      setWindows((prev) => {
        const existing = prev.find(
          (w) => w.appId === appId && w.desktopId === activeDesktop
        );
        const z = bumpZ();

        if (existing) {
          setFocusedWindowId(existing.instanceId);
          return prev.map((w) =>
            w.instanceId === existing.instanceId
              ? {
                  ...w,
                  minimized: false,
                  zIndex: z,
                  snapZone:
                    initialSnap !== "none" ? initialSnap : w.snapZone,
                }
              : w
          );
        }

        const defW = Math.min(
          app.defaultSize?.width ?? 960,
          Math.max(380, stageWidth - 36)
        );
        const defH = Math.min(
          app.defaultSize?.height ?? 610,
          Math.max(280, stageHeight - 36)
        );
        const cascadeOffset = (prev.length % 6) * 26;
        const baseX = Math.max(
          16,
          Math.min(
            stageWidth - defW - 16,
            Math.round((stageWidth - defW) / 2) - 40 + cascadeOffset
          )
        );
        const baseY = Math.max(
          14,
          Math.min(
            stageHeight - defH - 14,
            Math.round((stageHeight - defH) / 2) - 24 + cascadeOffset
          )
        );

        const floatingRect: Win11WindowRect = {
          x: baseX,
          y: baseY,
          width: defW,
          height: defH,
        };

        const instanceId = `win-${appId}-${Date.now()}-${Math.random()
          .toString(36)
          .slice(2, 6)}`;

        const created: Win11WindowInstance = {
          instanceId,
          appId: app.id,
          title: app.title,
          route: app.route,
          builtinView: app.builtinView,
          rect: floatingRect,
          restoreRect: floatingRect,
          minimized: false,
          snapZone: viewport.w < 768 ? "maximized" : initialSnap,
          zIndex: z,
          desktopId: activeDesktop,
          openedAt: Date.now(),
          reloadNonce: 0,
        };

        setFocusedWindowId(instanceId);
        return [...prev, created];
      });
    },
    [appById, activeDesktop, stageWidth, stageHeight, viewport.w]
  );

  const launchOrToggleTaskbarApp = useCallback(
    (appId: string) => {
      const existing = windows.find(
        (w) => w.appId === appId && w.desktopId === activeDesktop
      );
      if (!existing) {
        openApp(appId);
        return;
      }
      if (existing.minimized) {
        focusWindow(existing.instanceId);
        return;
      }
      if (focusedWindowId === existing.instanceId) {
        setWindows((prev) =>
          prev.map((w) =>
            w.instanceId === existing.instanceId
              ? { ...w, minimized: true }
              : w
          )
        );
        setFocusedWindowId(null);
      } else {
        focusWindow(existing.instanceId);
      }
    },
    [windows, activeDesktop, focusedWindowId, openApp, focusWindow]
  );

  const minimizeWindow = useCallback((instanceId: string) => {
    setWindows((prev) =>
      prev.map((w) =>
        w.instanceId === instanceId ? { ...w, minimized: true } : w
      )
    );
    setFocusedWindowId((cur) => (cur === instanceId ? null : cur));
  }, []);

  const closeWindow = useCallback((instanceId: string) => {
    setWindows((prev) => prev.filter((w) => w.instanceId !== instanceId));
    setFocusedWindowId((cur) => (cur === instanceId ? null : cur));
  }, []);

  const snapWindow = useCallback((instanceId: string, zone: SnapZone) => {
    const z = bumpZ();
    setWindows((prev) =>
      prev.map((w) => {
        if (w.instanceId !== instanceId) return w;
        const restoreRect = w.snapZone === "none" ? w.rect : w.restoreRect;
        return {
          ...w,
          snapZone: zone,
          rect: zone === "none" ? restoreRect : w.rect,
          restoreRect,
          minimized: false,
          zIndex: z,
        };
      })
    );
    setFocusedWindowId(instanceId);
  }, []);

  const moveResizeWindow = useCallback(
    (instanceId: string, rect: Win11WindowRect) => {
      setWindows((prev) =>
        prev.map((w) =>
          w.instanceId === instanceId
            ? {
                ...w,
                rect,
                restoreRect: w.snapZone === "none" ? rect : w.restoreRect,
              }
            : w
        )
      );
    },
    []
  );

  const reloadWindow = useCallback((instanceId: string) => {
    setWindows((prev) =>
      prev.map((w) =>
        w.instanceId === instanceId
          ? { ...w, reloadNonce: w.reloadNonce + 1 }
          : w
      )
    );
  }, []);

  // 1-Click Split-Screen Multitasking Demo (50/50)
  const runSplitScreenDemo = useCallback(() => {
    const visibleOnDesktop = windows
      .filter((w) => w.desktopId === activeDesktop && !w.minimized)
      .sort((a, b) => b.zIndex - a.zIndex);

    if (visibleOnDesktop.length >= 2) {
      snapWindow(visibleOnDesktop[0].instanceId, "left-half");
      snapWindow(visibleOnDesktop[1].instanceId, "right-half");
      return;
    }

    openApp("digital-twin", "left-half");
    setTimeout(() => {
      openApp("approvals", "right-half");
    }, 30);
  }, [windows, activeDesktop, snapWindow, openApp]);

  const toggleShowDesktop = useCallback(() => {
    const onDesk = windows.filter((w) => w.desktopId === activeDesktop);
    const anyVisible = onDesk.some((w) => !w.minimized);
    setWindows((prev) =>
      prev.map((w) =>
        w.desktopId === activeDesktop ? { ...w, minimized: anyVisible } : w
      )
    );
    if (anyVisible) setFocusedWindowId(null);
  }, [windows, activeDesktop]);

  const togglePinApp = useCallback((appId: string) => {
    setPinnedIds((prev) =>
      prev.includes(appId)
        ? prev.filter((id) => id !== appId)
        : [...prev, appId]
    );
  }, []);

  const triggerDesktopRefresh = () => {
    setRefreshingIcons(true);
    setTimeout(() => setRefreshingIcons(false), 260);
  };

  const switchToWebMode = useCallback(() => {
    router.push("/launchpad");
  }, [router]);

  const handleLogout = useCallback(async () => {
    try {
      const res = await fetch("/api/auth/federated-logout");
      const data = await res.json();
      await signOut({ redirect: false });
      window.location.href = data.url || "/login";
    } catch {
      await signOut({ callbackUrl: "/login" });
    }
  }, []);

  // Global OS Keyboard Shortcuts (Alt+S -> Start, Alt+L -> Lock, Esc -> Close overlays)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.key.toLowerCase() === "s") {
        e.preventDefault();
        setStartOpen((v) => !v);
      } else if (e.altKey && e.key.toLowerCase() === "l") {
        e.preventDefault();
        setStartOpen(false);
        setLocked(true);
      } else if (e.key === "Escape") {
        setStartOpen(false);
        setContextMenu(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  // Desktop Rubber-Band Selection Marquee
  const handleStageMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    setContextMenu(null);
    if (e.button !== 0) return;
    if (e.target !== e.currentTarget) return;

    setSelectedDesktopAppId(null);
    setStartOpen(false);

    const rect = stageRef.current?.getBoundingClientRect();
    if (!rect) return;
    const startX = e.clientX - rect.left;
    const startY = e.clientY - rect.top;

    setMarquee({ startX, startY, curX: startX, curY: startY });

    const onMove = (ev: MouseEvent) => {
      setMarquee({
        startX,
        startY,
        curX: Math.max(0, Math.min(stageWidth, ev.clientX - rect.left)),
        curY: Math.max(0, Math.min(stageHeight, ev.clientY - rect.top)),
      });
    };
    const onUp = () => {
      setMarquee(null);
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const handleDesktopContextMenu = (e: React.MouseEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement;
    if (target.closest("section[aria-label]")) return;
    e.preventDefault();
    setStartOpen(false);
    const menuW = 264;
    const menuH = 310;
    const x = Math.min(e.clientX, viewport.w - menuW - 12);
    const y = Math.min(e.clientY, stageHeight - menuH - 8);
    setContextMenu({ x: Math.max(8, x), y: Math.max(8, y) });
  };

  const activeWallpaper =
    WIN11_WALLPAPERS.find((w) => w.id === wallpaperId) || WIN11_WALLPAPERS[0];

  const isLightWallpaper = activeWallpaper.recommendedTheme === "light";

  const visibleWindowsOnDesktop = useMemo(
    () => windows.filter((w) => w.desktopId === activeDesktop),
    [windows, activeDesktop]
  );

  const previewSnapBounds = useMemo(() => {
    if (!previewSnapZone || previewSnapZone === "none") return null;
    return computeSnapRect(previewSnapZone, stageWidth, stageHeight, {
      x: 0,
      y: 0,
      width: 400,
      height: 300,
    });
  }, [previewSnapZone, stageWidth, stageHeight]);

  // Built-in OS window views renderer
  const renderBuiltinContent = (win: Win11WindowInstance) => {
    switch (win.builtinView) {
      case "explorer":
        return (
          <Win11ExplorerView
            apps={apps}
            onLaunchApp={(appId) => openApp(appId)}
          />
        );
      case "task-manager":
        return (
          <Win11TaskManagerView
            windows={windows}
            apps={apps}
            onFocusWindow={focusWindow}
            onCloseWindow={closeWindow}
          />
        );
      case "personalize":
        return (
          <Win11PersonalizeView
            wallpaperId={wallpaperId}
            onSelectWallpaper={setWallpaperId}
            taskbarAlignment={alignment}
            onChangeAlignment={setAlignment}
            iconSize={iconSize}
            onChangeIconSize={setIconSize}
            showDesktopIcons={showDesktopIcons}
            onToggleDesktopIcons={() => setShowDesktopIcons((v) => !v)}
            onRunSplitDemo={runSplitScreenDemo}
            onSwitchToWebMode={switchToWebMode}
          />
        );
      case "metabase":
        return <Win11MetabaseView />;
      default:
        return null;
    }
  };

  return (
    <div
      className="fixed inset-0 overflow-hidden select-none"
      style={{ background: activeWallpaper.backgroundCss }}
    >
      {/* ─── Desktop Workspace Area (Above 48px Taskbar) ───────────────────── */}
      <div
        className="relative flex w-full"
        style={{ height: `calc(100vh - ${WIN11_TASKBAR_HEIGHT}px)` }}
      >
        {/* Main Window & Icon Stage */}
        <div
          ref={stageRef}
          onMouseDown={handleStageMouseDown}
          onContextMenu={handleDesktopContextMenu}
          style={{ width: stageWidth, height: stageHeight }}
          className="relative overflow-hidden transition-[width] duration-200"
        >
          {/* ─── Desktop Shortcut Icons Grid (Top-to-Bottom Columns) ─────── */}
          {showDesktopIcons && (
            <div
              className={clsx(
                "p-3 h-full grid grid-flow-col content-start justify-start gap-1.5 pointer-events-none transition-opacity duration-150",
                refreshingIcons ? "opacity-0" : "opacity-100",
                iconSize === "sm"
                  ? "auto-cols-[76px] grid-rows-[repeat(auto-fill,74px)]"
                  : iconSize === "lg"
                    ? "auto-cols-[100px] grid-rows-[repeat(auto-fill,102px)]"
                    : "auto-cols-[88px] grid-rows-[repeat(auto-fill,88px)]"
              )}
            >
              {desktopIcons.map((app) => {
                const isSelected = selectedDesktopAppId === app.id;
                return (
                  <button
                    key={app.id}
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelectedDesktopAppId(app.id);
                      if (viewport.w < 768) {
                        openApp(app.id);
                      }
                    }}
                    onDoubleClick={(e) => {
                      e.stopPropagation();
                      openApp(app.id);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        openApp(app.id);
                      }
                    }}
                    title={`${app.title} (Nhấp đúp để mở cửa sổ)`}
                    className={clsx(
                      "pointer-events-auto relative flex flex-col items-center justify-center gap-1.5 p-1.5 rounded-lg border transition-all cursor-pointer",
                      isSelected
                        ? "bg-blue-500/28 border-blue-400/70 shadow-xs"
                        : "border-transparent hover:bg-white/15 dark:hover:bg-white/10"
                    )}
                  >
                    <div
                      className={clsx(
                        "rounded-xl flex items-center justify-center shadow-sm backdrop-blur-md",
                        iconSize === "sm"
                          ? "w-8 h-8"
                          : iconSize === "lg"
                            ? "w-12 h-12"
                            : "w-10 h-10"
                      )}
                      style={{
                        background: isLightWallpaper
                          ? "rgba(255,255,255,0.88)"
                          : "rgba(15,23,42,0.78)",
                        color: app.accentColor,
                        border: "1px solid rgba(255,255,255,0.22)",
                      }}
                    >
                      {app.icon}
                    </div>
                    <span
                      className={clsx(
                        "text-[11px] font-medium text-center leading-tight line-clamp-2 w-full px-0.5",
                        isLightWallpaper
                          ? "text-slate-900 drop-shadow-[0_1px_1px_rgba(255,255,255,0.85)]"
                          : "text-white drop-shadow-[0_1px_3px_rgba(0,0,0,0.9)]"
                      )}
                    >
                      {app.shortTitle || app.title}
                    </span>
                    {typeof app.badgeCount === "number" &&
                      app.badgeCount > 0 && (
                        <span className="absolute top-1 right-2 min-w-[16px] h-4 px-1 rounded-full bg-amber-500 text-white text-[10px] font-bold flex items-center justify-center shadow">
                          {app.badgeCount > 99 ? "99+" : app.badgeCount}
                        </span>
                      )}
                  </button>
                );
              })}
            </div>
          )}

          {/* ─── Subtle Desktop Quick-Action HUD (Top-Right when empty) ──── */}
          {visibleWindowsOnDesktop.filter((w) => !w.minimized).length === 0 && (
            <div className="hidden sm:flex flex-col items-end gap-2 absolute top-4 right-4 z-[5]">
              <div className="p-3.5 rounded-2xl bg-white/82 dark:bg-slate-900/80 backdrop-blur-xl border border-white/40 dark:border-slate-700/70 shadow-lg max-w-xs text-right">
                <div className="text-xs font-bold text-ink">
                  Proteus OS · Windows 11 Enterprise Mode
                </div>
                <p className="text-[11px] text-dim mt-0.5">
                  Nhấp đúp biểu tượng bên trái, bấm Start ở dưới hoặc thử ngay chế độ chia đôi màn hình Snap Layout.
                </p>
                <div className="flex items-center justify-end gap-1.5 mt-2.5">
                  <button
                    type="button"
                    onClick={() => openApp("this-pc")}
                    className="px-2.5 py-1.5 rounded-lg bg-paper-subtle hover:bg-blue-600/15 text-xs font-semibold text-ink cursor-pointer transition-colors"
                  >
                    Mở This PC
                  </button>
                  <button
                    type="button"
                    onClick={runSplitScreenDemo}
                    className="px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1 cursor-pointer transition-colors"
                  >
                    <SquareSplitHorizontal className="w-3.5 h-3.5" />
                    <span>Demo Chia đôi 50/50</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* ─── Rubber-Band Selection Marquee ───────────────────────────── */}
          {marquee && (
            <div
              style={{
                left: Math.min(marquee.startX, marquee.curX),
                top: Math.min(marquee.startY, marquee.curY),
                width: Math.abs(marquee.curX - marquee.startX),
                height: Math.abs(marquee.curY - marquee.startY),
              }}
              className="absolute z-[8] bg-blue-500/22 border border-blue-400/80 rounded-[2px] pointer-events-none"
            />
          )}

          {/* ─── Edge-Snap Translucent Glass Preview ─────────────────────── */}
          {previewSnapBounds && (
            <div
              style={{
                left: previewSnapBounds.x + 4,
                top: previewSnapBounds.y + 4,
                width: previewSnapBounds.width - 8,
                height: previewSnapBounds.height - 8,
              }}
              className="absolute z-[95] rounded-xl bg-blue-500/20 backdrop-blur-md border-2 border-blue-400/75 shadow-2xl pointer-events-none transition-all duration-100"
            />
          )}

          {/* ─── Active Windows Layer ────────────────────────────────────── */}
          {visibleWindowsOnDesktop.map((win) => (
            <Win11Window
              key={win.instanceId}
              win={win}
              app={appById.get(win.appId)}
              isFocused={focusedWindowId === win.instanceId && !win.minimized}
              stageWidth={stageWidth}
              stageHeight={stageHeight}
              anyWindowDragging={anyWindowDragging}
              onDragStateChange={setAnyWindowDragging}
              onPreviewSnapChange={setPreviewSnapZone}
              onFocus={focusWindow}
              onMinimize={minimizeWindow}
              onClose={closeWindow}
              onSnap={snapWindow}
              onMoveResize={moveResizeWindow}
              onReload={reloadWindow}
              onOpenRouteFullPage={(route) => router.push(route)}
              renderBuiltinContent={renderBuiltinContent}
            />
          ))}

          {/* ─── Right-Click Windows 11 Desktop Context Menu ─────────────── */}
          {contextMenu && (
            <div
              role="menu"
              aria-label="Desktop Context Menu"
              onMouseDown={(e) => e.stopPropagation()}
              style={{ left: contextMenu.x, top: contextMenu.y }}
              className="absolute z-[130] w-64 p-1.5 rounded-xl bg-white/92 dark:bg-slate-900/92 backdrop-blur-2xl border border-slate-300/80 dark:border-slate-700 shadow-2xl text-xs"
            >
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  triggerDesktopRefresh();
                  setContextMenu(null);
                }}
                className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/6 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5 text-blue-600" />
                <span>Làm mới màn hình (Refresh)</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setShowDesktopIcons((v) => !v);
                  setContextMenu(null);
                }}
                className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/6 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
              >
                {showDesktopIcons ? (
                  <EyeOff className="w-3.5 h-3.5 text-dim" />
                ) : (
                  <Eye className="w-3.5 h-3.5 text-blue-600" />
                )}
                <span>
                  {showDesktopIcons
                    ? "Ẩn biểu tượng Màn hình nền"
                    : "Hiện biểu tượng Màn hình nền"}
                </span>
              </button>

              <div className="my-1 h-px bg-slate-200 dark:bg-slate-800" />

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  runSplitScreenDemo();
                  setContextMenu(null);
                }}
                className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/6 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
              >
                <SquareSplitHorizontal className="w-3.5 h-3.5 text-blue-600" />
                <span>Chia đôi 50/50 các cửa sổ (Snap)</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setCopilotOpen(true);
                  setContextMenu(null);
                }}
                className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/6 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
              >
                <Sparkles className="w-3.5 h-3.5 text-violet-600" />
                <span>Mở Proteus Copilot AI</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  openApp("task-manager");
                  setContextMenu(null);
                }}
                className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/6 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
              >
                <Activity className="w-3.5 h-3.5 text-emerald-600" />
                <span>Quản lý Tiến trình (Task Manager)</span>
              </button>

              <div className="my-1 h-px bg-slate-200 dark:bg-slate-800" />

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  openApp("win11-settings");
                  setContextMenu(null);
                }}
                className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/6 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
              >
                <Palette className="w-3.5 h-3.5 text-blue-600" />
                <span>Cá nhân hóa (Personalize)</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={switchToWebMode}
                className="w-full px-3 py-2 rounded-lg text-blue-600 dark:text-blue-400 font-semibold hover:bg-blue-500/10 flex items-center gap-2.5 cursor-pointer"
              >
                <ExternalLink className="w-3.5 h-3.5" />
                <span>Chuyển sang Giao diện Web</span>
              </button>
            </div>
          )}
        </div>

        {/* ─── Windows 11 Copilot AI Docked Right Sidebar ──────────────────── */}
        {copilotOpen && (
          <aside
            aria-label="Proteus Copilot Sidebar"
            style={{
              width: viewport.w >= 900 ? WIN11_COPILOT_WIDTH : "100%",
            }}
            className={clsx(
              "h-full flex flex-col bg-paper-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border-l border-slate-300/80 dark:border-slate-800 z-[98]",
              viewport.w < 900 && "absolute inset-y-0 right-0 max-w-md shadow-2xl"
            )}
          >
            <div className="h-10 px-3.5 border-b border-line flex items-center justify-between shrink-0 bg-blue-600/6">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                <span className="text-xs font-bold text-ink">
                  Proteus Copilot
                </span>
                <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-blue-600/12 text-blue-700 dark:text-blue-300">
                  Z3 + HITL
                </span>
              </div>
              <button
                type="button"
                onClick={() => setCopilotOpen(false)}
                aria-label="Đóng Proteus Copilot"
                className="w-7 h-7 rounded-md flex items-center justify-center text-dim hover:text-ink hover:bg-black/6 dark:hover:bg-white/10 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="flex-1 min-h-0 overflow-hidden">
              <AIChatWidget mode="inline" />
            </div>
          </aside>
        )}
      </div>

      {/* ─── Centered Windows 11 Start Menu ────────────────────────────────── */}
      <Win11StartMenu
        open={startOpen}
        alignment={alignment}
        apps={apps}
        pinnedIds={pinnedIds}
        recentIds={recentIds}
        userName={currentUserName}
        userEmail={currentUserEmail || ""}
        onClose={() => setStartOpen(false)}
        onLaunchApp={(appId) => openApp(appId)}
        onTogglePin={togglePinApp}
        onOpenCopilot={() => setCopilotOpen(true)}
        onRunSplitDemo={runSplitScreenDemo}
        onLockScreen={() => setLocked(true)}
        onCloseAllWindows={() => {
          setWindows([]);
          setFocusedWindowId(null);
        }}
        onSwitchToWebMode={switchToWebMode}
        onLogout={handleLogout}
      />

      {/* ─── Windows 11 Fixed Bottom Taskbar ───────────────────────────────── */}
      <Win11Taskbar
        apps={apps}
        pinnedIds={pinnedIds}
        windows={windows}
        focusedWindowId={focusedWindowId}
        activeDesktop={activeDesktop}
        alignment={alignment}
        startOpen={startOpen}
        copilotOpen={copilotOpen}
        wallpaperId={wallpaperId}
        bellUnreadCount={bellUnreadCount}
        currentUserId={currentUserId}
        currentUserEmail={currentUserEmail}
        onToggleStart={() => setStartOpen((v) => !v)}
        onLaunchOrToggleApp={launchOrToggleTaskbarApp}
        onFocusWindow={focusWindow}
        onCloseWindow={closeWindow}
        onSnapWindow={snapWindow}
        onSwitchDesktop={setActiveDesktop}
        onToggleCopilot={() => setCopilotOpen((v) => !v)}
        onChangeAlignment={setAlignment}
        onSelectWallpaper={setWallpaperId}
        onShowDesktopToggle={toggleShowDesktop}
        onRunSplitDemo={runSplitScreenDemo}
        onLockScreen={() => setLocked(true)}
        onOpenSettingsApp={() => openApp("win11-settings")}
        onSwitchToWebMode={switchToWebMode}
        onFetchNotifications={() => void fetchServerNotifications()}
      />

      {/* ─── Windows 11 Fluent Lock Screen Overlay ─────────────────────────── */}
      {locked && (
        <Win11LockScreen
          userName={currentUserName}
          userEmail={currentUserEmail || ""}
          wallpaperCss={activeWallpaper.backgroundCss}
          onUnlock={() => setLocked(false)}
        />
      )}
    </div>
  );
}

function Win11LockScreen({
  userName,
  userEmail,
  wallpaperCss,
  onUnlock,
}: {
  userName: string;
  userEmail: string;
  wallpaperCss: string;
  onUnlock: () => void;
}) {
  const [now, setNow] = useState<Date>(() => new Date());

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  const timeText = now.toLocaleTimeString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
  });
  const dateText = now.toLocaleDateString("vi-VN", {
    weekday: "long",
    day: "2-digit",
    month: "long",
    year: "numeric",
  });
  const initial = (userName || userEmail || "P").trim().charAt(0).toUpperCase();

  return (
    <div
      role="dialog"
      aria-label="Windows 11 Lock Screen"
      style={{ background: wallpaperCss }}
      className="fixed inset-0 z-[200] flex flex-col items-center justify-between py-16 px-6 text-white"
    >
      <div className="absolute inset-0 bg-slate-950/45 backdrop-blur-xl" />

      {/* Top Giant Windows 11 Clock */}
      <div className="relative z-10 text-center mt-6">
        <div className="text-7xl sm:text-8xl font-bold tracking-tight tabular-nums drop-shadow-md">
          {timeText}
        </div>
        <div className="text-base sm:text-lg font-medium text-white/90 mt-2 capitalize">
          {dateText}
        </div>
      </div>

      {/* Center User Unlock Card */}
      <div className="relative z-10 flex flex-col items-center gap-3 mb-8">
        <div className="w-20 h-20 rounded-full bg-blue-600/90 border-2 border-white/50 shadow-xl flex items-center justify-center text-2xl font-bold">
          {initial}
        </div>
        <div className="text-center">
          <div className="text-lg font-bold">{userName}</div>
          {userEmail && (
            <div className="text-xs text-white/75 mt-0.5">{userEmail}</div>
          )}
        </div>
        <button
          type="button"
          onClick={onUnlock}
          autoFocus
          className="mt-2 px-6 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold shadow-lg flex items-center gap-2 cursor-pointer transition-all"
        >
          <Lock className="w-3.5 h-3.5" />
          <span>Mở khóa Không gian làm việc</span>
        </button>
      </div>

      <div className="relative z-10 text-[11px] text-white/70">
        ICTU Proteus OS · Bảo vệ bởi Keycloak OIDC SSO & PostgreSQL RLS
      </div>
    </div>
  );
}
