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
  ArrowDownAZ,
  BarChart3,
  Blocks,
  ClipboardCheck,
  ExternalLink,
  Eye,
  EyeOff,
  FileText,
  Info,
  LayoutDashboard,
  Lock,
  Maximize2,
  MessageSquare,
  Monitor,
  Network,
  Palette,
  Pin,
  PinOff,
  RefreshCw,
  Search,
  Settings,
  Sliders,
  Sparkles,
  SquareSplitHorizontal,
  Store,
  Terminal,
  X,
} from "lucide-react";
import { clsx } from "clsx";
import {
  DesktopIconSize,
  DesktopSortOrder,
  SnapZone,
  TaskbarAlignment,
  VirtualDesktopId,
  WIN11_COPILOT_WIDTH,
  WIN11_TASKBAR_HEIGHT,
  WIN11_WALLPAPERS,
  Win11AppDefinition,
  Win11WindowInstance,
  Win11WindowRect,
  classifyPluginDomain,
  computeSnapRect,
  getComplementarySnapZone,
} from "./win11Types";
import {
  Win11FluentAppBadge,
  Win11WallpaperCanvas,
} from "./Win11WallpaperCanvas";
import { Win11Window } from "./Win11Window";
import { Win11StartMenu } from "./Win11StartMenu";
import { Win11Taskbar } from "./Win11Taskbar";
import {
  Win11CommandPalette,
  Win11SnapAssistOverlay,
  Win11WidgetsBoard,
} from "./Win11WidgetsAndLauncher";
import {
  Win11ExplorerView,
  Win11MetabaseView,
  Win11PersonalizeView,
  Win11TaskManagerView,
  Win11TerminalView,
} from "./Win11BuiltinApps";
import {
  Win11CoreNativeSurface,
  Win11PluginsHubView,
} from "./Win11NativeAppSurface";
import { AIChatWidget } from "@/components/AIChatWidget";
import { usePlugins } from "@/hooks/usePlugins";
import { useRBAC } from "@/hooks/useRBAC";
import { useNotifications } from "@/hooks/useNotifications";
import { useNotificationStore } from "@/store/notificationStore";
import { getPluginDisplayName, getPluginVisual } from "@/lib/pluginMeta";
import { useTheme } from "@/components/ui/ThemeToggleProvider";

const PREFS_STORAGE_KEY = "proteus-win11-prefs-v3";

const DEFAULT_PINNED_IDS = [
  "this-pc",
  "plugins-hub",
  "digital-twin",
  "approvals",
  "marketplace",
  "mattermost",
  "metabase-bi",
  "win11-terminal",
  "task-manager",
  "win11-settings",
];

const PLUGIN_GRADIENTS: Record<string, string> = {
  asset: "linear-gradient(135deg, #3B82F6 0%, #1D4ED8 100%)",
  hr: "linear-gradient(135deg, #8B5CF6 0%, #6D28D9 100%)",
  helpdesk: "linear-gradient(135deg, #06B6D4 0%, #0284C7 100%)",
  finance: "linear-gradient(135deg, #10B981 0%, #047857 100%)",
  project: "linear-gradient(135deg, #F59E0B 0%, #D97706 100%)",
  crm: "linear-gradient(135deg, #EC4899 0%, #BE185D 100%)",
  document: "linear-gradient(135deg, #6366F1 0%, #4338CA 100%)",
  meeting: "linear-gradient(135deg, #14B8A6 0%, #0F766E 100%)",
  procurement: "linear-gradient(135deg, #F97316 0%, #C2410C 100%)",
  maturity: "linear-gradient(135deg, #22C55E 0%, #15803D 100%)",
};

function resolvePluginGradient(codeName: string): string {
  const lower = codeName.toLowerCase();
  for (const [key, grad] of Object.entries(PLUGIN_GRADIENTS)) {
    if (lower.includes(key)) return grad;
  }
  return "linear-gradient(135deg, #3B82F6 0%, #4F46E5 100%)";
}

interface StoredWin11Prefs {
  wallpaperId?: string;
  alignment?: TaskbarAlignment;
  iconSize?: DesktopIconSize;
  sortOrder?: DesktopSortOrder;
  showDesktopIcons?: boolean;
  nightLight?: boolean;
  brightness?: number;
  pinnedIds?: string[];
}

export function WindowsDesktopShell() {
  const router = useRouter();
  const { data: session } = useSession();
  const { theme, toggleTheme } = useTheme();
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
  const [sortOrder, setSortOrder] = useState<DesktopSortOrder>("default");
  const [showDesktopIcons, setShowDesktopIcons] = useState<boolean>(true);
  const [nightLight, setNightLight] = useState<boolean>(false);
  const [brightness, setBrightness] = useState<number>(100);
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
  const [widgetsOpen, setWidgetsOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [locked, setLocked] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [snapAssistZone, setSnapAssistZone] = useState<SnapZone | null>(null);
  const [propertiesAppId, setPropertiesAppId] = useState<string | null>(null);
  const [selectedDesktopAppId, setSelectedDesktopAppId] = useState<
    string | null
  >(null);
  const [refreshingIcons, setRefreshingIcons] = useState(false);
  const [anyWindowDragging, setAnyWindowDragging] = useState(false);
  const [previewSnapZone, setPreviewSnapZone] = useState<SnapZone | null>(null);
  const [contextMenu, setContextMenu] = useState<{
    x: number;
    y: number;
    appId?: string;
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
    w: 1440,
    h: 900,
  });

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
        if (
          parsed.sortOrder === "default" ||
          parsed.sortOrder === "name" ||
          parsed.sortOrder === "category"
        ) {
          setSortOrder(parsed.sortOrder);
        }
        if (typeof parsed.showDesktopIcons === "boolean") {
          setShowDesktopIcons(parsed.showDesktopIcons);
        }
        if (typeof parsed.nightLight === "boolean") {
          setNightLight(parsed.nightLight);
        }
        if (
          typeof parsed.brightness === "number" &&
          parsed.brightness >= 45 &&
          parsed.brightness <= 100
        ) {
          setBrightness(parsed.brightness);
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
        sortOrder,
        showDesktopIcons,
        nightLight,
        brightness,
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
    sortOrder,
    showDesktopIcons,
    nightLight,
    brightness,
    pinnedIds,
  ]);

  useEffect(() => {
    const updateSize = () => {
      setViewport({
        w: window.innerWidth,
        h: window.innerHeight,
      });
    };
    const onFsChange = () => {
      setIsFullscreen(Boolean(document.fullscreenElement));
    };
    updateSize();
    window.addEventListener("resize", updateSize);
    document.addEventListener("fullscreenchange", onFsChange);
    return () => {
      window.removeEventListener("resize", updateSize);
      document.removeEventListener("fullscreenchange", onFsChange);
    };
  }, []);

  const toggleFullscreen = useCallback(async () => {
    try {
      if (!document.fullscreenElement) {
        await document.documentElement.requestFullscreen?.();
      } else {
        await document.exitFullscreen?.();
      }
    } catch {
      // Ignore unsupported environment
    }
  }, []);

  const copilotDocked = copilotOpen && viewport.w >= 900;
  const stageWidth = Math.max(
    360,
    viewport.w - (copilotDocked ? WIN11_COPILOT_WIDTH : 0)
  );
  const stageHeight = Math.max(260, viewport.h - WIN11_TASKBAR_HEIGHT);

  // ─── Cleanly Separated Catalog: Core System Apps vs Business Plugins ───────
  const apps = useMemo<Win11AppDefinition[]>(() => {
    const activePlugins = (plugins || []).filter(
      (p) =>
        String(p.status).toUpperCase() === "ACTIVE" &&
        (typeof canAccessPlugin === "function" ? canAccessPlugin(p) : true)
    );

    // Individual plugins are NOT dumped onto the Desktop (`onDesktopByDefault: false`),
    // keeping Desktop clean & accessed via "Kho Phân hệ" folder, Start Menu Tab 2, or This PC!
    const pluginApps: Win11AppDefinition[] = activePlugins.map((p) => {
      const display = p.display_name || getPluginDisplayName(p.code_name);
      const visual = getPluginVisual(p.code_name, p.category, "w-5 h-5");
      return {
        id: `plugin:${p.code_name}`,
        title: display,
        shortTitle: display,
        subtitle: `Phân hệ Micro-Frontend · ${p.code_name}`,
        category: "plugin",
        pluginDomain: classifyPluginDomain(p.code_name, p.category),
        pluginCode: p.code_name,
        route: `/plugins/${p.code_name}`,
        builtinView: "plugin-mfe",
        icon: visual.icon,
        accentColor: visual.accentColor,
        iconGradient: resolvePluginGradient(p.code_name),
        tileBg: visual.surfaceBg,
        onDesktopByDefault: false,
        defaultSize: { width: 1060, height: 660 },
        version: p.version || "1.0.0",
      };
    });

    const systemApps: Win11AppDefinition[] = [
      {
        id: "this-pc",
        title: "This PC — Hệ sinh thái",
        shortTitle: "This PC",
        subtitle: "Quản lý ổ đĩa tổ chức & hệ thống",
        category: "utility",
        builtinView: "explorer",
        icon: <Monitor className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#2563EB",
        iconGradient:
          "linear-gradient(135deg, #38BDF8 0%, #2563EB 55%, #1D4ED8 100%)",
        tileBg: "rgba(37, 99, 235, 0.14)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 960, height: 610 },
        version: "24H2.132",
      },
      {
        id: "plugins-hub",
        title: "Kho Phân hệ Nghiệp vụ",
        shortTitle: "Kho Phân hệ",
        subtitle: `${pluginApps.length} phân hệ Micro-Frontend theo phòng ban`,
        category: "system",
        builtinView: "plugins-hub",
        icon: <Blocks className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#D97706",
        iconGradient:
          "linear-gradient(135deg, #FBBF24 0%, #F59E0B 52%, #D97706 100%)",
        tileBg: "rgba(245, 158, 11, 0.16)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        badgeCount: pluginApps.length > 0 ? pluginApps.length : undefined,
        defaultSize: { width: 980, height: 620 },
        version: "24H2",
      },
      {
        id: "digital-twin",
        title: "Bản sao số (Digital Twin)",
        shortTitle: "Bản sao số",
        subtitle: "Đồ thị trạng thái tổ chức thời gian thực",
        category: "system",
        route: "/digital-twin",
        builtinView: "digital-twin",
        icon: <Network className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#0284C7",
        iconGradient:
          "linear-gradient(135deg, #06B6D4 0%, #0284C7 55%, #1E40AF 100%)",
        tileBg: "rgba(2, 132, 199, 0.15)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 1120, height: 680 },
        version: "6.0.0",
      },
      {
        id: "approvals",
        title: "Trung tâm Phê duyệt",
        shortTitle: "Phê duyệt",
        subtitle: "Cổng kiểm soát HITL & SLA",
        category: "system",
        route: "/approvals",
        builtinView: "approvals",
        icon: <ClipboardCheck className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#EA580C",
        iconGradient:
          "linear-gradient(135deg, #FB923C 0%, #EA580C 55%, #C2410C 100%)",
        tileBg: "rgba(234, 88, 12, 0.15)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        badgeCount: pendingCount,
        defaultSize: { width: 1020, height: 650 },
        version: "1.3.2",
      },
      {
        id: "marketplace",
        title: "Chợ Ứng dụng (Marketplace)",
        shortTitle: "Marketplace",
        subtitle: "Cài đặt & tổng hợp Micro-Frontend",
        category: "system",
        route: "/marketplace",
        builtinView: "marketplace",
        icon: <Store className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#7C3AED",
        iconGradient:
          "linear-gradient(135deg, #A855F7 0%, #7C3AED 55%, #4F46E5 100%)",
        tileBg: "rgba(109, 40, 217, 0.14)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 1080, height: 660 },
        version: "1.3.2",
      },
      {
        id: "mattermost",
        title: "Mattermost Chat",
        shortTitle: "Mattermost",
        subtitle: "Truyền thông nội bộ & phê duyệt SSO",
        category: "collaboration",
        route: "/chat",
        builtinView: "mattermost",
        icon: <MessageSquare className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#2563EB",
        iconGradient:
          "linear-gradient(135deg, #60A5FA 0%, #2563EB 55%, #1E3A8A 100%)",
        tileBg: "rgba(37, 99, 235, 0.14)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 1040, height: 650 },
        version: "9.11",
      },
      {
        id: "outline-wiki",
        title: "Outline Wiki",
        shortTitle: "Outline Wiki",
        subtitle: "Kho tri thức chuẩn hóa RAG",
        category: "collaboration",
        route: "/wiki",
        builtinView: "outline-wiki",
        icon: <FileText className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#0284C7",
        iconGradient:
          "linear-gradient(135deg, #38BDF8 0%, #0EA5E9 55%, #0369A1 100%)",
        tileBg: "rgba(2, 132, 199, 0.14)",
        onDesktopByDefault: true,
        defaultSize: { width: 1020, height: 640 },
        version: "0.79",
      },
      {
        id: "metabase-bi",
        title: "Metabase BI Analytics",
        shortTitle: "Metabase BI",
        subtitle: "Phân tích dữ liệu quản trị đa chiều",
        category: "collaboration",
        builtinView: "metabase",
        icon: <BarChart3 className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#059669",
        iconGradient:
          "linear-gradient(135deg, #34D399 0%, #10B981 52%, #047857 100%)",
        tileBg: "rgba(5, 150, 105, 0.15)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 1020, height: 640 },
        version: "0.50.x",
      },
      {
        id: "win11-terminal",
        title: "Windows Terminal (Proteus CLI)",
        shortTitle: "Terminal",
        subtitle: "Kernel Shell & Z3 SMT Formal Verifier",
        category: "utility",
        builtinView: "terminal",
        icon: <Terminal className="w-5 h-5" strokeWidth={2} />,
        accentColor: "#0F172A",
        iconGradient:
          "linear-gradient(135deg, #334155 0%, #1E293B 55%, #090D16 100%)",
        tileBg: "rgba(30, 41, 59, 0.2)",
        pinnedByDefault: true,
        onDesktopByDefault: true,
        defaultSize: { width: 880, height: 550 },
        version: "1.21.24",
      },
      {
        id: "launchpad-overview",
        title: "Dashboard Tổng quan",
        shortTitle: "Dashboard",
        subtitle: "Bàn điều khiển SLA & Hệ sinh thái",
        category: "system",
        route: "/launchpad",
        builtinView: "launchpad-overview",
        icon: <LayoutDashboard className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#4F46E5",
        iconGradient:
          "linear-gradient(135deg, #6366F1 0%, #3B82F6 55%, #1D4ED8 100%)",
        tileBg: "rgba(79, 70, 229, 0.14)",
        defaultSize: { width: 1060, height: 650 },
        version: "1.3.2",
      },
      {
        id: "tenant-settings",
        title: "Quản trị Tenant & Hệ thống",
        shortTitle: "Quản trị",
        subtitle: "RBAC, Thành viên & Kết nối SSO",
        category: "system",
        route: "/settings",
        builtinView: "tenant-settings",
        icon: <Sliders className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#475569",
        iconGradient:
          "linear-gradient(135deg, #64748B 0%, #475569 55%, #1E293B 100%)",
        tileBg: "rgba(100, 116, 139, 0.16)",
        defaultSize: { width: 1000, height: 640 },
        version: "1.3.2",
      },
      {
        id: "task-manager",
        title: "Task Manager (Tiến trình)",
        shortTitle: "Task Manager",
        subtitle: "Giám sát cửa sổ & dịch vụ H-P-D-I",
        category: "utility",
        builtinView: "task-manager",
        icon: <Activity className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#059669",
        iconGradient:
          "linear-gradient(135deg, #10B981 0%, #059669 55%, #065F46 100%)",
        tileBg: "rgba(5, 150, 105, 0.15)",
        pinnedByDefault: true,
        defaultSize: { width: 880, height: 560 },
        version: "24H2",
      },
      {
        id: "win11-settings",
        title: "Windows 11 Settings",
        shortTitle: "Cài đặt OS",
        subtitle: "Cá nhân hóa Hình nền, Taskbar & Màn hình",
        category: "utility",
        builtinView: "personalize",
        icon: <Settings className="w-5 h-5" strokeWidth={1.9} />,
        accentColor: "#2563EB",
        iconGradient:
          "linear-gradient(135deg, #60A5FA 0%, #3B82F6 50%, #1D4ED8 100%)",
        tileBg: "rgba(37, 99, 235, 0.14)",
        pinnedByDefault: true,
        defaultSize: { width: 900, height: 580 },
        version: "24H2",
      },
    ];

    return [...systemApps, ...pluginApps];
  }, [plugins, canAccessPlugin, pendingCount]);

  const appById = useMemo(() => {
    const map = new Map<string, Win11AppDefinition>();
    apps.forEach((a) => map.set(a.id, a));
    return map;
  }, [apps]);

  const pluginAppsOnly = useMemo(
    () => apps.filter((a) => a.category === "plugin"),
    [apps]
  );

  // Desktop Icons: strictly Core OS & Workspace Pillars (never mixed with 15+ individual business plugins)
  const desktopIcons = useMemo(() => {
    const base = apps.filter((a) => a.onDesktopByDefault);
    if (sortOrder === "name") {
      return [...base].sort((a, b) => a.title.localeCompare(b.title, "vi"));
    }
    if (sortOrder === "category") {
      return [...base].sort((a, b) => a.category.localeCompare(b.category));
    }
    return base;
  }, [apps, sortOrder]);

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
    (
      appId: string,
      initialSnap: SnapZone = "none",
      subPath?: string | null
    ) => {
      const app = appById.get(appId);
      if (!app) return;

      setSnapAssistZone(null);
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
                  subPath: subPath !== undefined ? subPath : w.subPath,
                  snapZone: initialSnap !== "none" ? initialSnap : w.snapZone,
                }
              : w
          );
        }

        const defW = Math.min(
          app.defaultSize?.width ?? 1000,
          Math.max(380, stageWidth - 36)
        );
        const defH = Math.min(
          app.defaultSize?.height ?? 640,
          Math.max(280, stageHeight - 36)
        );
        const cascadeOffset = (prev.length % 6) * 24;
        const baseX = Math.max(
          16,
          Math.min(
            stageWidth - defW - 16,
            Math.round((stageWidth - defW) / 2) - 32 + cascadeOffset
          )
        );
        const baseY = Math.max(
          14,
          Math.min(
            stageHeight - defH - 14,
            Math.round((stageHeight - defH) / 2) - 20 + cascadeOffset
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
          pluginCode: app.pluginCode,
          subPath: subPath ?? null,
          builtinView: app.builtinView,
          rect: floatingRect,
          restoreRect: floatingRect,
          minimized: false,
          alwaysOnTop: false,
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

  /**
   * Synchronizes Web Mode internal hrefs (e.g. `/chat?path=/tenant/pl/123`,
   * `/plugins/hr-module`, `/approvals`, `/digital-twin`) to open directly as
   * native Windows 11 OS windows without leaving Desktop Mode!
   */
  const openHrefInDesktop = useCallback(
    (rawHref: string) => {
      if (!rawHref) return;
      try {
        const parsed = new URL(rawHref, "http://proteus.internal");
        const p = parsed.pathname;
        if (p.startsWith("/chat")) {
          openApp("mattermost", "none", parsed.searchParams.get("path"));
          return;
        }
        if (p.startsWith("/wiki")) {
          openApp("outline-wiki");
          return;
        }
        if (p.startsWith("/approvals")) {
          openApp("approvals");
          return;
        }
        if (p.startsWith("/digital-twin")) {
          openApp("digital-twin");
          return;
        }
        if (p.startsWith("/marketplace")) {
          openApp("marketplace");
          return;
        }
        if (p.startsWith("/settings")) {
          openApp("tenant-settings");
          return;
        }
        if (p.startsWith("/ai")) {
          setCopilotOpen(true);
          return;
        }
        if (p.startsWith("/launchpad")) {
          openApp("launchpad-overview");
          return;
        }
        if (p.startsWith("/plugins/")) {
          const slug = p.replace("/plugins/", "").split("/")[0];
          if (slug && appById.has(`plugin:${slug}`)) {
            openApp(`plugin:${slug}`);
            return;
          }
          router.push(rawHref);
          return;
        }
      } catch {
        // Fallback below
      }
      router.push(rawHref);
    },
    [openApp, appById, router]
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

  const toggleAlwaysOnTop = useCallback((instanceId: string) => {
    setWindows((prev) =>
      prev.map((w) =>
        w.instanceId === instanceId
          ? { ...w, alwaysOnTop: !w.alwaysOnTop }
          : w
      )
    );
  }, []);

  const snapWindow = useCallback(
    (instanceId: string, zone: SnapZone, triggerSnapAssist = true) => {
      const z = bumpZ();
      setWindows((prev) => {
        const next = prev.map((w) => {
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
        });

        if (triggerSnapAssist && viewport.w >= 900) {
          const comp = getComplementarySnapZone(zone);
          if (comp) {
            const alreadyOccupied = next.some(
              (w) =>
                w.desktopId === activeDesktop &&
                !w.minimized &&
                w.instanceId !== instanceId &&
                w.snapZone === comp
            );
            setSnapAssistZone(alreadyOccupied ? null : comp);
          } else {
            setSnapAssistZone(null);
          }
        } else {
          setSnapAssistZone(null);
        }

        return next;
      });
      setFocusedWindowId(instanceId);
    },
    [activeDesktop, viewport.w]
  );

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

  const runSplitScreenDemo = useCallback(() => {
    setSnapAssistZone(null);
    const visibleOnDesktop = windows
      .filter((w) => w.desktopId === activeDesktop && !w.minimized)
      .sort((a, b) => b.zIndex - a.zIndex);

    if (visibleOnDesktop.length >= 2) {
      snapWindow(visibleOnDesktop[0].instanceId, "left-half", false);
      snapWindow(visibleOnDesktop[1].instanceId, "right-half", false);
      return;
    }

    openApp("digital-twin", "left-half");
    setTimeout(() => {
      openApp("approvals", "right-half");
    }, 30);
  }, [windows, activeDesktop, snapWindow, openApp]);

  const toggleShowDesktop = useCallback(() => {
    setSnapAssistZone(null);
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
    setTimeout(() => setRefreshingIcons(false), 240);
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

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.key.toLowerCase() === "s") {
        e.preventDefault();
        setWidgetsOpen(false);
        setCommandOpen(false);
        setStartOpen((v) => !v);
      } else if (e.altKey && e.key.toLowerCase() === "w") {
        e.preventDefault();
        setStartOpen(false);
        setCommandOpen(false);
        setWidgetsOpen((v) => !v);
      } else if (
        (e.altKey && e.code === "Space") ||
        ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "k")
      ) {
        e.preventDefault();
        setStartOpen(false);
        setWidgetsOpen(false);
        setCommandOpen((v) => !v);
      } else if (e.altKey && e.key.toLowerCase() === "l") {
        e.preventDefault();
        setStartOpen(false);
        setWidgetsOpen(false);
        setCommandOpen(false);
        setLocked(true);
      } else if (e.key === "Escape") {
        setStartOpen(false);
        setWidgetsOpen(false);
        setCommandOpen(false);
        setContextMenu(null);
        setSnapAssistZone(null);
        setPropertiesAppId(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const handleStageMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    setContextMenu(null);
    if (e.button !== 0) return;
    if (e.target !== e.currentTarget) return;

    setSelectedDesktopAppId(null);
    setStartOpen(false);
    setWidgetsOpen(false);
    setSnapAssistZone(null);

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
    setWidgetsOpen(false);
    const menuW = 268;
    const menuH = 380;
    const x = Math.min(e.clientX, viewport.w - menuW - 12);
    const y = Math.min(e.clientY, stageHeight - menuH - 8);
    setContextMenu({ x: Math.max(8, x), y: Math.max(8, y) });
  };

  const handleIconContextMenu = (e: React.MouseEvent, appId: string) => {
    e.preventDefault();
    e.stopPropagation();
    setSelectedDesktopAppId(appId);
    setStartOpen(false);
    const menuW = 256;
    const menuH = 260;
    const x = Math.min(e.clientX, viewport.w - menuW - 12);
    const y = Math.min(e.clientY, stageHeight - menuH - 8);
    setContextMenu({ x: Math.max(8, x), y: Math.max(8, y), appId });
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

  const snapAssistBounds = useMemo(() => {
    if (!snapAssistZone || snapAssistZone === "none") return null;
    return computeSnapRect(snapAssistZone, stageWidth, stageHeight, {
      x: 0,
      y: 0,
      width: 400,
      height: 300,
    });
  }, [snapAssistZone, stageWidth, stageHeight]);

  const snapAssistCandidates = useMemo(() => {
    const focusedWin = windows.find((w) => w.instanceId === focusedWindowId);
    return apps.filter((a) => a.id !== focusedWin?.appId);
  }, [apps, windows, focusedWindowId]);

  const propertiesApp = propertiesAppId
    ? appById.get(propertiesAppId) ?? null
    : null;

  // Unified Window Content Renderer (100% Direct Native React Surfaces!)
  const renderBuiltinContent = (win: Win11WindowInstance) => {
    switch (win.builtinView) {
      case "explorer":
        return (
          <Win11ExplorerView
            apps={apps}
            onLaunchApp={(appId) => openApp(appId)}
            onRunSplitDemo={runSplitScreenDemo}
          />
        );
      case "plugins-hub":
        return (
          <Win11PluginsHubView
            pluginApps={pluginAppsOnly}
            onLaunchPlugin={(appId, snap) => openApp(appId, snap || "none")}
            onOpenMarketplace={() => openApp("marketplace")}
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
      case "terminal":
        return (
          <Win11TerminalView
            apps={apps}
            windows={windows}
            userName={currentUserName}
            onLaunchApp={(appId) => openApp(appId)}
            onRunSplitDemo={runSplitScreenDemo}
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
            nightLight={nightLight}
            onToggleNightLight={() => setNightLight((v) => !v)}
            brightness={brightness}
            onChangeBrightness={setBrightness}
            isFullscreen={isFullscreen}
            onToggleFullscreen={() => void toggleFullscreen()}
            onRunSplitDemo={runSplitScreenDemo}
            onSwitchToWebMode={switchToWebMode}
          />
        );
      case "metabase":
        return <Win11MetabaseView />;
      default:
        return (
          <Win11CoreNativeSurface
            win={win}
            onNavigateHref={openHrefInDesktop}
            onOpenMarketplace={() => openApp("marketplace")}
          />
        );
    }
  };

  return (
    <div className="fixed inset-0 overflow-hidden select-none">
      {/* ─── 3D Sculpted Windows 11 Bloom Wallpaper Layer ──────────────────── */}
      <Win11WallpaperCanvas
        preset={activeWallpaper}
        brightness={brightness}
        nightLight={nightLight}
      />

      {/* ─── Desktop Workspace Area (Above 48px Taskbar) ───────────────────── */}
      <div
        className="relative z-10 flex w-full"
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
          {/* ─── Clean Core OS Desktop Icons Grid (Properly Padded, Zero Clipping!) ─ */}
          {showDesktopIcons && (
            <div
              className={clsx(
                "p-4 h-full grid grid-flow-col content-start justify-start gap-2 pointer-events-none transition-opacity duration-150",
                refreshingIcons ? "opacity-0" : "opacity-100",
                iconSize === "sm"
                  ? "auto-cols-[80px] grid-rows-[repeat(auto-fill,80px)]"
                  : iconSize === "lg"
                    ? "auto-cols-[106px] grid-rows-[repeat(auto-fill,110px)]"
                    : "auto-cols-[92px] grid-rows-[repeat(auto-fill,96px)]"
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
                      setContextMenu(null);
                      setSelectedDesktopAppId(app.id);
                      if (viewport.w < 768) {
                        openApp(app.id);
                      }
                    }}
                    onDoubleClick={(e) => {
                      e.stopPropagation();
                      openApp(app.id);
                    }}
                    onContextMenu={(e) => handleIconContextMenu(e, app.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        openApp(app.id);
                      }
                    }}
                    title={`${app.title} (Nhấp đúp để mở · Chuột phải xem tùy chọn)`}
                    className={clsx(
                      "pointer-events-auto relative flex flex-col items-center justify-start pt-2 pb-1.5 px-1.5 gap-1.5 rounded-xl border transition-all cursor-pointer group",
                      isSelected
                        ? "bg-blue-500/28 border-blue-300/75 shadow-sm backdrop-blur-sm"
                        : "border-transparent hover:bg-white/15 dark:hover:bg-white/10"
                    )}
                  >
                    <Win11FluentAppBadge
                      app={app}
                      size={
                        iconSize === "sm"
                          ? "sm"
                          : iconSize === "lg"
                            ? "lg"
                            : "md"
                      }
                      className="transition-transform duration-150 group-hover:-translate-y-0.5"
                    />
                    <span
                      className={clsx(
                        "text-[11px] font-semibold text-center leading-tight line-clamp-2 w-full px-0.5",
                        isLightWallpaper
                          ? "text-slate-900 drop-shadow-[0_1px_1px_rgba(255,255,255,0.9)]"
                          : "text-white drop-shadow-[0_1px_3px_rgba(0,0,0,0.95)]"
                      )}
                    >
                      {app.shortTitle || app.title}
                    </span>
                    {typeof app.badgeCount === "number" &&
                      app.badgeCount > 0 && (
                        <span className="absolute top-1.5 right-2.5 min-w-[16px] h-4 px-1 rounded-full bg-amber-500 text-white text-[10px] font-bold flex items-center justify-center shadow">
                          {app.badgeCount > 99 ? "99+" : app.badgeCount}
                        </span>
                      )}
                  </button>
                );
              })}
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
              className="absolute z-[8] bg-blue-500/22 border border-blue-400/85 rounded-[3px] pointer-events-none"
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
              className="absolute z-[95] rounded-xl bg-blue-500/22 backdrop-blur-md border-2 border-blue-400/80 shadow-2xl pointer-events-none transition-all duration-100"
            />
          )}

          {/* ─── Windows 11 Snap Assist Overlay ──────────────────────────── */}
          {snapAssistZone && snapAssistBounds && (
            <Win11SnapAssistOverlay
              targetZone={snapAssistZone}
              bounds={snapAssistBounds}
              candidates={snapAssistCandidates}
              onPickApp={(appId, zone) => openApp(appId, zone)}
              onDismiss={() => setSnapAssistZone(null)}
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
              onSnap={(id, z) => snapWindow(id, z, true)}
              onToggleAlwaysOnTop={toggleAlwaysOnTop}
              onMoveResize={moveResizeWindow}
              onReload={reloadWindow}
              onOpenRouteFullPage={(route) => router.push(route)}
              renderBuiltinContent={renderBuiltinContent}
            />
          ))}

          {/* ─── Right-Click Context Menu (Icon-Specific OR Desktop) ──────── */}
          {contextMenu && (
            <div
              role="menu"
              aria-label="Desktop Context Menu"
              onMouseDown={(e) => e.stopPropagation()}
              style={{ left: contextMenu.x, top: contextMenu.y }}
              className="absolute z-[130] w-[264px] p-1.5 rounded-xl bg-white/94 dark:bg-slate-900/94 backdrop-blur-2xl border border-slate-300/80 dark:border-slate-700 shadow-2xl text-xs animate-scale-in"
            >
              {contextMenu.appId ? (
                (() => {
                  const targetApp = appById.get(contextMenu.appId);
                  if (!targetApp) return null;
                  const isPinned = pinnedIds.includes(targetApp.id);
                  return (
                    <>
                      <div className="px-3 py-1.5 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2">
                        <Win11FluentAppBadge app={targetApp} size="xs" />
                        <span className="font-bold text-ink truncate">
                          {targetApp.title}
                        </span>
                      </div>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          openApp(targetApp.id);
                          setContextMenu(null);
                        }}
                        className="w-full mt-1 px-3 py-2 rounded-lg text-ink font-semibold hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                      >
                        <ExternalLink className="w-3.5 h-3.5 text-blue-600" />
                        <span>Mở cửa sổ ứng dụng</span>
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          openApp(targetApp.id, "left-half");
                          setContextMenu(null);
                        }}
                        className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                      >
                        <SquareSplitHorizontal className="w-3.5 h-3.5 text-blue-600" />
                        <span>Mở ghép Nửa Trái (Snap 50%)</span>
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          openApp(targetApp.id, "right-half");
                          setContextMenu(null);
                        }}
                        className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                      >
                        <SquareSplitHorizontal className="w-3.5 h-3.5 text-cyan-600" />
                        <span>Mở ghép Nửa Phải (Snap 50%)</span>
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          togglePinApp(targetApp.id);
                          setContextMenu(null);
                        }}
                        className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                      >
                        {isPinned ? (
                          <PinOff className="w-3.5 h-3.5 text-amber-600" />
                        ) : (
                          <Pin className="w-3.5 h-3.5 text-blue-600" />
                        )}
                        <span>
                          {isPinned
                            ? "Bỏ ghim khỏi Taskbar"
                            : "Ghim vào Taskbar"}
                        </span>
                      </button>
                      <div className="my-1 h-px bg-slate-200 dark:bg-slate-800" />
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          setPropertiesAppId(targetApp.id);
                          setContextMenu(null);
                        }}
                        className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                      >
                        <Info className="w-3.5 h-3.5 text-dim" />
                        <span>Properties (Thuộc tính)</span>
                      </button>
                    </>
                  );
                })()
              ) : (
                <>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      triggerDesktopRefresh();
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                  >
                    <RefreshCw className="w-3.5 h-3.5 text-blue-600" />
                    <span>Làm mới màn hình (Refresh)</span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setSortOrder((cur) =>
                        cur === "default"
                          ? "name"
                          : cur === "name"
                            ? "category"
                            : "default"
                      );
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center justify-between cursor-pointer"
                  >
                    <span className="flex items-center gap-2.5">
                      <ArrowDownAZ className="w-3.5 h-3.5 text-blue-600" />
                      <span>Sắp xếp biểu tượng</span>
                    </span>
                    <span className="text-[10px] text-dim capitalize">
                      {sortOrder}
                    </span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setShowDesktopIcons((v) => !v);
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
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
                      openApp("plugins-hub");
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                  >
                    <Blocks className="w-3.5 h-3.5 text-amber-600" />
                    <span>Mở Kho Phân hệ Nghiệp vụ ({pluginAppsOnly.length})</span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      runSplitScreenDemo();
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                  >
                    <SquareSplitHorizontal className="w-3.5 h-3.5 text-blue-600" />
                    <span>Chia đôi 50/50 các cửa sổ (Snap)</span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      void toggleFullscreen();
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                  >
                    <Maximize2 className="w-3.5 h-3.5 text-indigo-600" />
                    <span>
                      {isFullscreen
                        ? "Thoát Toàn màn hình Hệ điều hành"
                        : "Toàn màn hình Hệ điều hành (F11)"}
                    </span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      openApp("win11-terminal");
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                  >
                    <Terminal className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Mở trong Windows Terminal</span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setCommandOpen(true);
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                  >
                    <Search className="w-3.5 h-3.5 text-blue-600" />
                    <span>PowerToys Run (Alt + Space)</span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      openApp("task-manager");
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
                  >
                    <Activity className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Task Manager (Tiến trình)</span>
                  </button>

                  <div className="my-1 h-px bg-slate-200 dark:bg-slate-800" />

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      openApp("win11-settings");
                      setContextMenu(null);
                    }}
                    className="w-full px-3 py-2 rounded-lg text-ink hover:bg-black/5 dark:hover:bg-white/10 flex items-center gap-2.5 cursor-pointer"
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
                </>
              )}
            </div>
          )}

          {/* ─── Windows 11 App Properties Modal ─────────────────────────── */}
          {propertiesApp && (
            <div className="fixed inset-x-0 top-[24vh] z-[145] flex justify-center px-4 pointer-events-none">
              <div
                role="dialog"
                aria-label={`Properties ${propertiesApp.title}`}
                onMouseDown={(e) => e.stopPropagation()}
                className="pointer-events-auto w-[360px] max-w-full rounded-2xl bg-white/95 dark:bg-slate-900/95 backdrop-blur-2xl border border-slate-300/80 dark:border-slate-700 shadow-2xl overflow-hidden animate-scale-in"
              >
                <div className="h-10 px-4 border-b border-line flex items-center justify-between bg-slate-100/80 dark:bg-slate-800/80">
                  <span className="text-xs font-bold text-ink truncate">
                    {propertiesApp.title} — Properties
                  </span>
                  <button
                    type="button"
                    onClick={() => setPropertiesAppId(null)}
                    className="w-6 h-6 rounded flex items-center justify-center text-dim hover:bg-[#E81123] hover:text-white cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
                <div className="p-4 space-y-3 text-xs">
                  <div className="flex items-center gap-3 pb-3 border-b border-line">
                    <Win11FluentAppBadge app={propertiesApp} size="lg" />
                    <div className="min-w-0">
                      <div className="font-bold text-sm text-ink truncate">
                        {propertiesApp.title}
                      </div>
                      <div className="text-dim truncate">
                        {propertiesApp.subtitle}
                      </div>
                    </div>
                  </div>
                  <div className="space-y-1.5">
                    <div className="flex justify-between">
                      <span className="text-dim">Phân loại:</span>
                      <span className="font-semibold text-ink uppercase">
                        {propertiesApp.category}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-dim">Định tuyến:</span>
                      <span className="font-mono text-ink">
                        {propertiesApp.route ||
                          `win11://${propertiesApp.builtinView}`}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-dim">Phiên bản:</span>
                      <span className="font-mono text-ink">
                        {propertiesApp.version || "1.3.2"}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-dim">Bảo mật:</span>
                      <span className="text-emerald-600 dark:text-emerald-400 font-semibold">
                        Keycloak SSO + PostgreSQL RLS
                      </span>
                    </div>
                  </div>
                  <div className="pt-2 flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        openApp(propertiesApp.id);
                        setPropertiesAppId(null);
                      }}
                      className="px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-semibold cursor-pointer"
                    >
                      Mở ứng dụng
                    </button>
                    <button
                      type="button"
                      onClick={() => setPropertiesAppId(null)}
                      className="px-3 py-1.5 rounded-lg bg-paper-subtle text-ink font-medium cursor-pointer"
                    >
                      Đóng
                    </button>
                  </div>
                </div>
              </div>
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
              viewport.w < 900 &&
                "absolute inset-y-0 right-0 max-w-md shadow-2xl"
            )}
          >
            <div className="h-10 px-3.5 border-b border-line flex items-center justify-between shrink-0 bg-gradient-to-r from-blue-600/10 to-violet-600/10">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                <span className="text-xs font-bold text-ink">
                  Proteus Copilot
                </span>
                <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-blue-600/15 text-blue-700 dark:text-blue-300">
                  Z3 + HITL
                </span>
              </div>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => openApp("mattermost")}
                  title="Mở cửa sổ Mattermost để phê duyệt lệnh HITL"
                  className="h-7 px-2 rounded-md text-[11px] font-semibold bg-blue-600/12 text-blue-700 dark:text-blue-300 hover:bg-blue-600 hover:text-white transition-colors cursor-pointer"
                >
                  Mattermost
                </button>
                <button
                  type="button"
                  onClick={() => setCopilotOpen(false)}
                  aria-label="Đóng Proteus Copilot"
                  className="w-7 h-7 rounded-md flex items-center justify-center text-dim hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="flex-1 min-h-0 overflow-hidden">
              <AIChatWidget mode="inline" />
            </div>
          </aside>
        )}
      </div>

      {/* ─── Windows 11 Left Slide-Out Widgets Board ───────────────────────── */}
      <Win11WidgetsBoard
        open={widgetsOpen}
        apps={apps}
        pendingApprovals={pendingCount}
        runningWindowsCount={windows.length}
        onClose={() => setWidgetsOpen(false)}
        onLaunchApp={(appId) => openApp(appId)}
        onOpenCopilot={() => setCopilotOpen(true)}
      />

      {/* ─── Floating PowerToys Run / Windows Search Launcher ──────────────── */}
      <Win11CommandPalette
        open={commandOpen}
        apps={apps}
        isFullscreen={isFullscreen}
        onClose={() => setCommandOpen(false)}
        onLaunchApp={(appId) => openApp(appId)}
        onRunSplitDemo={runSplitScreenDemo}
        onToggleFullscreen={() => void toggleFullscreen()}
        onToggleTheme={toggleTheme}
        onOpenCopilot={() => setCopilotOpen(true)}
        onLockScreen={() => setLocked(true)}
        onSwitchToWebMode={switchToWebMode}
      />

      {/* ─── Centered Windows 11 Start Menu ────────────────────────────────── */}
      <Win11StartMenu
        open={startOpen}
        alignment={alignment}
        apps={apps}
        pinnedIds={pinnedIds}
        recentIds={recentIds}
        userName={currentUserName}
        userEmail={currentUserEmail || ""}
        isFullscreen={isFullscreen}
        onClose={() => setStartOpen(false)}
        onLaunchApp={(appId) => openApp(appId)}
        onTogglePin={togglePinApp}
        onOpenCopilot={() => setCopilotOpen(true)}
        onRunSplitDemo={runSplitScreenDemo}
        onToggleFullscreen={() => void toggleFullscreen()}
        onLockScreen={() => setLocked(true)}
        onCloseAllWindows={() => {
          setWindows([]);
          setFocusedWindowId(null);
          setSnapAssistZone(null);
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
        widgetsOpen={widgetsOpen}
        commandOpen={commandOpen}
        copilotOpen={copilotOpen}
        isFullscreen={isFullscreen}
        nightLight={nightLight}
        brightness={brightness}
        wallpaperId={wallpaperId}
        bellUnreadCount={bellUnreadCount}
        currentUserId={currentUserId}
        currentUserEmail={currentUserEmail}
        onToggleStart={() => {
          setWidgetsOpen(false);
          setCommandOpen(false);
          setStartOpen((v) => !v);
        }}
        onToggleWidgets={() => {
          setStartOpen(false);
          setCommandOpen(false);
          setWidgetsOpen((v) => !v);
        }}
        onToggleCommandPalette={() => {
          setStartOpen(false);
          setWidgetsOpen(false);
          setCommandOpen((v) => !v);
        }}
        onLaunchOrToggleApp={launchOrToggleTaskbarApp}
        onFocusWindow={focusWindow}
        onCloseWindow={closeWindow}
        onSnapWindow={(id, z) => snapWindow(id, z, true)}
        onSwitchDesktop={(desk) => {
          setSnapAssistZone(null);
          setActiveDesktop(desk);
        }}
        onToggleCopilot={() => setCopilotOpen((v) => !v)}
        onToggleFullscreen={() => void toggleFullscreen()}
        onToggleNightLight={() => setNightLight((v) => !v)}
        onChangeBrightness={setBrightness}
        onChangeAlignment={setAlignment}
        onSelectWallpaper={setWallpaperId}
        onShowDesktopToggle={toggleShowDesktop}
        onRunSplitDemo={runSplitScreenDemo}
        onLockScreen={() => setLocked(true)}
        onOpenSettingsApp={() => openApp("win11-settings")}
        onSwitchToWebMode={switchToWebMode}
        onFetchNotifications={() => void fetchServerNotifications()}
        onNavigateHref={openHrefInDesktop}
      />

      {/* ─── Windows 11 Fluent Lock Screen Overlay ─────────────────────────── */}
      {locked && (
        <Win11LockScreen
          userName={currentUserName}
          userEmail={currentUserEmail || ""}
          preset={activeWallpaper}
          onUnlock={() => setLocked(false)}
        />
      )}
    </div>
  );
}

function Win11LockScreen({
  userName,
  userEmail,
  preset,
  onUnlock,
}: {
  userName: string;
  userEmail: string;
  preset: (typeof WIN11_WALLPAPERS)[number];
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
      className="fixed inset-0 z-[200] flex flex-col items-center justify-between py-16 px-6 text-white overflow-hidden"
    >
      <Win11WallpaperCanvas preset={preset} />
      <div className="absolute inset-0 bg-slate-950/50 backdrop-blur-2xl" />

      <div className="relative z-10 text-center mt-6">
        <div className="text-7xl sm:text-8xl font-bold tracking-tight tabular-nums drop-shadow-md">
          {timeText}
        </div>
        <div className="text-base sm:text-lg font-medium text-white/90 mt-2 capitalize">
          {dateText}
        </div>
      </div>

      <div className="relative z-10 flex flex-col items-center gap-3 mb-8">
        <div
          className="w-20 h-20 rounded-full border-2 border-white/60 shadow-2xl flex items-center justify-center text-2xl font-bold"
          style={{
            background: "linear-gradient(135deg, #3B82F6 0%, #1D4ED8 100%)",
          }}
        >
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

      <div className="relative z-10 text-[11px] text-white/75">
        ICTU Proteus OS · Bảo vệ bởi Keycloak OIDC SSO & PostgreSQL FORCE RLS
      </div>
    </div>
  );
}
