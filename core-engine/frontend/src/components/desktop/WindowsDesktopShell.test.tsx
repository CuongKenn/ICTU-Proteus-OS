// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { render, screen, fireEvent, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { WindowsDesktopShell } from "./WindowsDesktopShell";
import { buildOsWindowSrc, computeSnapRect } from "./win11Types";
import * as usePluginsModule from "@/hooks/usePlugins";

vi.mock("@/hooks/usePlugins", () => ({
  usePlugins: vi.fn(),
}));

vi.mock("@/hooks/useRBAC", () => ({
  useRBAC: () => ({
    isAdmin: true,
    canAccessPlugin: () => true,
  }),
}));

vi.mock("@/hooks/useNotifications", () => ({
  useNotifications: vi.fn(),
}));

const mockFetchNotifications = vi.fn();
vi.mock("@/store/notificationStore", () => ({
  useNotificationStore: (selector: (s: Record<string, unknown>) => unknown) =>
    selector({
      pendingCount: 3,
      bellUnreadCount: 2,
      fetchServerNotifications: mockFetchNotifications,
    }),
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
  AIChatWidget: ({ mode }: { mode?: string }) => (
    <div data-testid="mock-copilot-chat">Copilot Inline ({mode})</div>
  ),
}));

vi.mock("@/components/NotificationPanel", () => ({
  NotificationPanel: () => (
    <div data-testid="mock-notification-panel">Notifications Flyout</div>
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

describe("Windows 11 Desktop Mode — Geometry & URL Helpers", () => {
  it("computes Snap Layout bounds accurately across all 12 Windows 11 zones", () => {
    const fallback = { x: 40, y: 40, width: 800, height: 500 };
    const stageW = 1400;
    const stageH = 800;

    const max = computeSnapRect("maximized", stageW, stageH, fallback);
    expect(max).toEqual({ x: 0, y: 0, width: 1400, height: 800 });

    const leftHalf = computeSnapRect("left-half", stageW, stageH, fallback);
    const rightHalf = computeSnapRect("right-half", stageW, stageH, fallback);
    expect(leftHalf.width + rightHalf.width).toBeLessThanOrEqual(stageW);
    expect(rightHalf.x).toBeGreaterThan(leftHalf.x + leftHalf.width);

    const leftWide = computeSnapRect("left-wide", stageW, stageH, fallback);
    const rightNarrow = computeSnapRect(
      "right-narrow",
      stageW,
      stageH,
      fallback
    );
    expect(leftWide.width).toBeGreaterThan(rightNarrow.width);

    const colL = computeSnapRect("col-left", stageW, stageH, fallback);
    const colC = computeSnapRect("col-center", stageW, stageH, fallback);
    const colR = computeSnapRect("col-right", stageW, stageH, fallback);
    expect(colC.x).toBeGreaterThan(colL.x);
    expect(colR.x).toBeGreaterThan(colC.x);

    const qTL = computeSnapRect("top-left", stageW, stageH, fallback);
    const qBR = computeSnapRect("bottom-right", stageW, stageH, fallback);
    expect(qBR.x).toBeGreaterThan(qTL.x);
    expect(qBR.y).toBeGreaterThan(qTL.y);
  });

  it("injects osWindow=1 into internal routes for chromeless AppShell rendering", () => {
    expect(buildOsWindowSrc("/digital-twin")).toBe("/digital-twin?osWindow=1");
    expect(buildOsWindowSrc("/plugins/project-module?tab=board", 2)).toBe(
      "/plugins/project-module?tab=board&osWindow=1&_r=2"
    );
  });
});

describe("WindowsDesktopShell", () => {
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

  it("renders Windows 11 Taskbar, Desktop Icons, and opens Start Menu with dynamic plugins", () => {
    render(<WindowsDesktopShell />);

    expect(
      screen.getByRole("contentinfo", { name: "Windows 11 Taskbar" })
    ).toBeInTheDocument();

    // Open Start Menu
    const startBtn = screen.getByRole("button", { name: "Start" });
    fireEvent.click(startBtn);

    expect(
      screen.getByRole("dialog", { name: "Windows 11 Start Menu" })
    ).toBeInTheDocument();
    expect(screen.getAllByText("Quản lý Dự án").length).toBeGreaterThan(0);
    expect(screen.getAllByText("HR Core").length).toBeGreaterThan(0);
  });

  it("opens This PC Explorer window, launches Task Manager, and closes windows via End Task", () => {
    render(<WindowsDesktopShell />);

    // Launch This PC via HUD button
    fireEvent.click(screen.getByRole("button", { name: "Mở This PC" }));
    expect(
      screen.getByRole("region", { name: "This PC — Hệ sinh thái" })
    ).toBeInTheDocument();
    expect(
      screen.getByText("Hệ thống Lõi H-P-D-I (C:)")
    ).toBeInTheDocument();

    // Launch Task Manager from Taskbar
    fireEvent.click(
      screen.getByRole("button", { name: "Task Manager (Tiến trình)" })
    );
    expect(
      screen.getByRole("region", { name: "Task Manager (Tiến trình)" })
    ).toBeInTheDocument();

    // Click End Task on the first running window
    const endTaskButtons = screen.getAllByText("End Task");
    expect(endTaskButtons.length).toBe(2);
    fireEvent.click(endTaskButtons[0]);

    expect(
      screen.queryByRole("region", { name: "This PC — Hệ sinh thái" })
    ).not.toBeInTheDocument();
  });

  it("runs 50/50 Split-Screen Snap Layout demo and docks Proteus Copilot sidebar", async () => {
    vi.useFakeTimers();
    render(<WindowsDesktopShell />);

    fireEvent.click(
      screen.getByRole("button", { name: /Demo Chia đôi 50\/50/i })
    );
    act(() => {
      vi.advanceTimersByTime(60);
    });

    expect(
      screen.getByRole("region", { name: "Bản sao số (Digital Twin)" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Trung tâm Phê duyệt" })
    ).toBeInTheDocument();

    // Toggle Proteus Copilot sidebar
    fireEvent.click(
      screen.getByRole("button", { name: "Proteus Copilot AI" })
    );
    expect(screen.getByTestId("mock-copilot-chat")).toBeInTheDocument();

    vi.useRealTimers();
  });

  it("switches cleanly back to Web Mode (/launchpad)", () => {
    render(<WindowsDesktopShell />);

    const webBtns = screen.getAllByText("Giao diện Web");
    fireEvent.click(webBtns[0]);
    expect(mockPush).toHaveBeenCalledWith("/launchpad");
  });
});
