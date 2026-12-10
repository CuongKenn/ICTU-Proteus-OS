// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { render, screen, fireEvent, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { WindowsDesktopShell } from "./WindowsDesktopShell";
import {
  buildOsWindowSrc,
  classifyPluginDomain,
  computeSnapRect,
  getComplementarySnapZone,
} from "./win11Types";
import * as usePluginsModule from "@/hooks/usePlugins";

vi.mock("@/hooks/usePlugins", () => ({
  usePlugins: vi.fn(),
}));

vi.mock("@/hooks/useRBAC", () => ({
  useRBAC: () => ({
    isAdmin: true,
    isLoading: false,
    hasPermission: () => true,
    canAccessPlugin: () => true,
    canManagePlugin: () => true,
  }),
}));

vi.mock("@/hooks/useNotifications", () => ({
  useNotifications: vi.fn(),
}));

const mockFetchNotifications = vi.fn();
vi.mock("@/store/notificationStore", () => ({
  useNotificationStore: (selector?: (s: Record<string, unknown>) => unknown) => {
    const state = {
      pendingCount: 3,
      bellUnreadCount: 2,
      unreadCount: 3,
      notifications: [],
      serverNotifications: [],
      isLoadingServer: false,
      streamConnected: true,
      actingIds: {},
      fetchServerNotifications: mockFetchNotifications,
      markAllBellAsRead: vi.fn(),
      markServerRead: vi.fn(),
      markAllAsRead: vi.fn(),
      actOnNotification: vi.fn(),
      cancelAiCommand: vi.fn(),
      addToast: vi.fn(),
    };
    return typeof selector === "function" ? selector(state) : state;
  },
}));

const mockSetLang = vi.fn();
vi.mock("@/components/i18n/LanguageContext", () => ({
  useLang: () => ({ t: (k: string) => k, lang: "vi", setLang: mockSetLang }),
}));

const mockToggleTheme = vi.fn();
const mockSetTheme = vi.fn();
vi.mock("@/components/ui/ThemeToggleProvider", () => ({
  useTheme: () => ({
    theme: "dark",
    toggleTheme: mockToggleTheme,
    setTheme: mockSetTheme,
  }),
}));

vi.mock("@/components/AIChatWidget", () => ({
  AIChatWidget: ({
    mode,
    headerActions,
  }: {
    mode?: string;
    dockedFlat?: boolean;
    headerActions?: React.ReactNode;
  }) => (
    <div data-testid="mock-proteus-chat">
      <span>Proteus Inline ({mode})</span>
      {headerActions}
    </div>
  ),
}));

vi.mock("@/components/ui/SsoEmbed", () => ({
  SsoEmbed: ({
    title,
    baseUrl,
    initialPath,
  }: {
    title: string;
    baseUrl: string;
    initialPath?: string | null;
  }) => (
    <div data-testid={`sso-embed-${title}`}>
      SSO:{title}:{baseUrl}:{initialPath || "/"}
    </div>
  ),
}));

vi.mock("@/components/digital-twin/DigitalTwinClient", () => ({
  DigitalTwinClient: () => (
    <div data-testid="native-digital-twin">Native Digital Twin v6.0</div>
  ),
}));

vi.mock("@/components/approvals/ApprovalsCenterClient", () => ({
  ApprovalsCenterClient: ({
    onNavigateHref,
  }: {
    onNavigateHref?: (href: string) => void;
  }) => (
    <div data-testid="native-approvals">
      <span>Native Approvals Center</span>
      <button
        type="button"
        onClick={() => onNavigateHref?.("/chat?path=/ictu/pl/hitl-msg-99")}
      >
        Jump To Mattermost Thread
      </button>
    </div>
  ),
}));

vi.mock("@/app/marketplace/MarketplaceClient", () => ({
  MarketplaceClient: () => (
    <div data-testid="native-marketplace">Native Marketplace</div>
  ),
}));

vi.mock("@/app/settings/SettingsClient", () => ({
  SettingsClient: () => (
    <div data-testid="native-settings">Native Settings</div>
  ),
}));

vi.mock("@/app/launchpad/LaunchpadClient", () => ({
  LaunchpadClient: () => (
    <div data-testid="native-launchpad">Native Launchpad</div>
  ),
}));

vi.mock("@/components/NotificationPanel", () => ({
  NotificationPanel: ({
    onNavigateHref,
  }: {
    onNavigateHref?: (href: string) => void;
  }) => (
    <div data-testid="mock-notification-panel">
      <button
        type="button"
        onClick={() => onNavigateHref?.("/chat?path=/ictu/channels/town-square")}
      >
        Open Mattermost Mention
      </button>
    </div>
  ),
}));

const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
  }),
}));

vi.mock("next-auth/react", () => ({
  useSession: () => ({
    data: {
      user: {
        id: "u-admin-1",
        name: "CuongKenn Admin",
        email: "admin@ictu.edu.vn",
      },
    },
    status: "authenticated",
  }),
  signOut: vi.fn(),
}));

describe("Windows 11 Desktop Mode v3 — Geometry, Domain Grouping & Helpers", () => {
  it("computes Snap Layout bounds and classifies business plugin domains cleanly", () => {
    const fallback = { x: 40, y: 40, width: 800, height: 500 };
    const stageW = 1400;
    const stageH = 800;

    expect(computeSnapRect("maximized", stageW, stageH, fallback)).toEqual({
      x: 0,
      y: 0,
      width: 1400,
      height: 800,
    });
    expect(getComplementarySnapZone("left-half")).toBe("right-half");
    expect(classifyPluginDomain("finance-module")).toBe("finance");
    expect(classifyPluginDomain("hr-module")).toBe("hr");
    expect(classifyPluginDomain("asset-module")).toBe("it_asset");
    expect(classifyPluginDomain("maturity-assessment")).toBe("analytics");
    expect(buildOsWindowSrc("/digital-twin")).toBe("/digital-twin?osWindow=1");
  });
});

describe("WindowsDesktopShell v3", { timeout: 15000 }, () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    Object.defineProperty(window, "innerWidth", {
      writable: true,
      configurable: true,
      value: 1440,
    });
    Object.defineProperty(window, "innerHeight", {
      writable: true,
      configurable: true,
      value: 900,
    });

    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [
        {
          id: "p-1",
          code_name: "project-module",
          display_name: "Quản lý Dự án",
          status: "ACTIVE",
          category: "operations",
        } as never,
        {
          id: "p-2",
          code_name: "hr-module",
          display_name: "HR Core",
          status: "ACTIVE",
          category: "hr",
        } as never,
      ],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
    } as never);
  });

  it("removes floating promo HUD box, renders ICTU transparent emblem wallpaper, and separates Core OS from Plugins", () => {
    render(<WindowsDesktopShell />);

    // Floating HUD promo box from Screenshot 1 must NOT exist
    expect(
      screen.queryByText(/Windows 11 Enterprise Mode/i)
    ).not.toBeInTheDocument();

    // Default wallpaper renders transparent ICTU Emblem (/ictu-emblem.png)
    const ictuImg = screen.getByAltText("ICTU Emblem") as HTMLImageElement;
    expect(ictuImg).toBeInTheDocument();
    expect(ictuImg.getAttribute("src")).toBe("/ictu-emblem.png");

    // Taskbar uses "Proteus" (never "Copilot")
    expect(screen.queryByText(/Copilot/i)).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Proteus AI" })
    ).toBeInTheDocument();

    // Individual plugins must NOT clutter Desktop wallpaper before Start/Folder is opened
    expect(screen.queryByText("Quản lý Dự án")).not.toBeInTheDocument();
    expect(screen.queryByText("HR Core")).not.toBeInTheDocument();

    // Dedicated "Kho Phân hệ" folder shortcut IS on Desktop & Taskbar
    expect(screen.getAllByText("Kho Phân hệ").length).toBeGreaterThan(0);

    // Open Start Menu -> centered wrapper without -translate-x-1/2 conflict
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    const startDialog = screen.getByRole("dialog", {
      name: "Proteus OS Start Menu",
    });
    expect(startDialog).toBeInTheDocument();
    expect(startDialog.className).not.toContain("-translate-x-1/2");
    expect(screen.queryByText(/Windows 11/i)).not.toBeInTheDocument();

    // Tab 1 shows Core Platform ONLY (no plugins mixed in!)
    expect(screen.queryByText("Quản lý Dự án")).not.toBeInTheDocument();

    // Switch to Tab 2: "Phân hệ Nghiệp vụ (2)" -> plugins appear cleanly grouped!
    fireEvent.click(
      screen.getByRole("button", { name: /Phân hệ Nghiệp vụ \(2\)/i })
    );
    expect(screen.getByText("Quản lý Dự án")).toBeInTheDocument();
    expect(screen.getByText("HR Core")).toBeInTheDocument();
  });

  it("renders redesigned unified Notification & Calendar Center and syncs Mattermost deep-link", () => {
    render(<WindowsDesktopShell />);

    // Open redesigned unified Notification & Calendar Center from Clock/Bell
    fireEvent.click(
      screen.getByRole("button", { name: "Thông báo và Ngày giờ" })
    );
    expect(
      screen.getByRole("dialog", {
        name: "Trung tâm Thông báo và Lịch Điều hành",
      })
    ).toBeInTheDocument();
    expect(screen.getByText(/Lịch trình Điều hành/i)).toBeInTheDocument();

    // Click 1-click Mattermost demo button inside Notification Center
    const mmButtons = screen.getAllByRole("button", { name: "Mattermost" });
    fireEvent.click(mmButtons[mmButtons.length - 1]);

    // Mattermost window opens directly inside Desktop (not kicking out to Web router!)
    expect(mockPush).not.toHaveBeenCalled();
    expect(
      screen.getByRole("region", { name: "Mattermost Chat" })
    ).toBeInTheDocument();
    expect(
      screen.getByTestId("sso-embed-Mattermost Chat")
    ).toBeInTheDocument();
  });

  it("opens Kho Phân hệ Nghiệp vụ folder window and launches plugins cleanly", () => {
    render(<WindowsDesktopShell />);

    fireEvent.click(
      screen.getByRole("button", { name: "Kho Phân hệ Nghiệp vụ" })
    );
    expect(
      screen.getByRole("region", { name: "Kho Phân hệ Nghiệp vụ" })
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Kho Phân hệ Nghiệp vụ Đã Cài Đặt \(2\)/i)
    ).toBeInTheDocument();
  });

  it("opens Proteus Terminal and executes neofetch and z3-proof CLI commands", () => {
    render(<WindowsDesktopShell />);

    fireEvent.click(
      screen.getByRole("button", { name: "Proteus Terminal (Kernel CLI)" })
    );
    expect(
      screen.getByRole("region", { name: "Proteus Terminal (Kernel CLI)" })
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "neofetch" }));
    expect(
      screen.getByText(/4-Space H-P-D-I \+ Layer 3 Live Digital Twin/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "z3-proof" }));
    expect(screen.getByText(/VERIFIED \[SAT/i)).toBeInTheDocument();
  });

  it("mounts native Digital Twin & Approvals in 50/50 Split-Screen and syncs Approval -> Mattermost jump", () => {
    vi.useFakeTimers();
    render(<WindowsDesktopShell />);

    // Trigger 50/50 split demo from Start Menu
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    fireEvent.click(
      screen.getByText(/Chia đôi 50\/50: Bản sao số \+ Phê duyệt/i)
    );
    act(() => {
      vi.advanceTimersByTime(60);
    });

    expect(screen.getByTestId("native-digital-twin")).toBeInTheDocument();
    expect(screen.getByTestId("native-approvals")).toBeInTheDocument();

    // Jumping from Approvals to Mattermost thread opens Mattermost OS window natively
    fireEvent.click(screen.getByText("Jump To Mattermost Thread"));
    expect(screen.getByTestId("sso-embed-Mattermost Chat")).toHaveTextContent(
      "/ictu/pl/hitl-msg-99"
    );

    // Toggle Proteus AI right sidebar
    fireEvent.click(screen.getByRole("button", { name: "Proteus AI" }));
    expect(screen.getByTestId("mock-proteus-chat")).toBeInTheDocument();

    vi.useRealTimers();
  });
});
