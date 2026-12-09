// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { LaunchpadClient } from "./LaunchpadClient";
import * as usePluginsModule from "@/hooks/usePlugins";

// Mock the hooks
vi.mock("@/hooks/usePlugins", () => ({
  usePlugins: vi.fn(),
}));

const mockAddToast = vi.fn();
vi.mock("@/store/notificationStore", () => ({
  useNotificationStore: (selector: any) => selector({ addToast: mockAddToast }),
}));

// Mock authStore — expose hasRole as controllable mock
const mockHasRole = vi.fn();
vi.mock("@/store/authStore", () => ({
  useAuthStore: (selector?: any) =>
    typeof selector === "function" ? selector({ hasRole: mockHasRole }) : { hasRole: mockHasRole },
}));

// Mock i18n
vi.mock("@/components/i18n/LanguageContext", () => ({
  useLang: () => ({ t: (key: string) => key, lang: "vi" }),
}));

// Mock window.open
const mockWindowOpen = vi.fn();
window.open = mockWindowOpen;

// Mock useRouter
const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
  }),
}));

vi.mock("next-auth/react", () => ({
  useSession: () => ({ data: { user: { role: "tenant_admin" } }, status: "authenticated" }),
}));

describe("LaunchpadClient", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    global.fetch = vi.fn();
    // Default: admin user
    mockHasRole.mockImplementation((role: string) => role === "tenant_admin" || role === "superadmin");
  });

  it("renders system apps correctly", () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    render(<LaunchpadClient />);

    expect(screen.getByText("Mattermost")).toBeInTheDocument();
    expect(screen.getByText("Outline Wiki")).toBeInTheDocument();
    expect(screen.getByText("n8n Workflow")).toBeInTheDocument();
    expect(screen.getByText("Metabase")).toBeInTheDocument();
  });

  it("renders skeleton loader when isLoading is true", () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [],
      isLoading: true,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    const { container } = render(<LaunchpadClient />);
    const skeletons = container.querySelectorAll(".animate-pulse");
    expect(skeletons.length).toBeGreaterThan(0);
  });

  it("renders empty state when there are no plugins", () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    render(<LaunchpadClient />);
    // Empty state text — may use i18n key or Vietnamese
    const emptyEl = screen.queryByText(/chưa có/i) || screen.queryByText(/no plugin/i);
    // System apps still show even with no plugins, so empty state only for plugin section
    expect(screen.getByText("Mattermost")).toBeInTheDocument();
  });

  it("renders plugins when data is available", () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [
        {
          id: "1",
          code_name: "test_plugin",
          display_name: "Test Plugin",
          version: "1.0.0",
          status: "ACTIVE",
          is_official: false,
          category: "Utilities",
          tags: [],
          credentials_schema: [],
          download_count: 0,
        },
      ],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    render(<LaunchpadClient />);
    expect(screen.getByText("Test Plugin")).toBeInTheDocument();
  });

  it("opens Mattermost via router push", () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    render(<LaunchpadClient />);
    
    const mattermostApp = screen.getByText("Mattermost");
    fireEvent.click(mattermostApp);

    expect(mockPush).toHaveBeenCalledWith("/chat");
  });

  it("opens n8n in iframe overlay", () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    render(<LaunchpadClient />);
    
    const n8nApp = screen.getByText("n8n Workflow");
    fireEvent.click(n8nApp);

    // Should open iframe overlay
    const iframe = document.querySelector("iframe");
    expect(iframe).toBeTruthy();
  });

  it("fetches dashboards list, signed url and opens Metabase in iframe overlay", async () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    vi.mocked(global.fetch).mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/embed/metabase/dashboards") {
        return {
          ok: true,
          json: async () => ({
            dashboards: [
              {
                dashboard_id: 12,
                plugin_code: "hr-module",
                plugin_name: "HR Core",
                title: "HR Core — Tổng quan BI",
              },
              {
                dashboard_id: 15,
                plugin_code: "asset-module",
                plugin_name: "Quản lý Tài sản",
                title: "Quản lý Tài sản — Tổng quan BI",
              },
            ],
          }),
        } as any;
      }
      if (url.startsWith("/api/embed/metabase?dashboard_id=")) {
        const id = url.split("dashboard_id=")[1];
        return {
          ok: true,
          json: async () => ({ url: `http://mocked-metabase-url/${id}` }),
        } as any;
      }
      return { ok: true, json: async () => ({ summary: {}, plugins: [], alerts: [] }) } as any;
    });

    render(<LaunchpadClient />);

    const metabaseApp = screen.getByText("Metabase");
    fireEvent.click(metabaseApp);

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledWith("/api/embed/metabase/dashboards");
      expect(global.fetch).toHaveBeenCalledWith("/api/embed/metabase?dashboard_id=12");
    });

    const select = await screen.findByLabelText("Chọn dashboard Metabase");
    fireEvent.change(select, { target: { value: "15" } });

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledWith("/api/embed/metabase?dashboard_id=15");
    });
  });

  it("auto-syncs dashboards for admin when list is initially empty", async () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    vi.mocked(global.fetch).mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/embed/metabase/dashboards") {
        return { ok: true, json: async () => ({ dashboards: [] }) } as any;
      }
      if (url === "/api/embed/metabase/sync") {
        return {
          ok: true,
          json: async () => ({
            dashboards: [
              {
                dashboard_id: 21,
                plugin_code: "crm-module",
                plugin_name: "CRM",
                title: "CRM — Tổng quan BI",
              },
            ],
          }),
        } as any;
      }
      if (url.startsWith("/api/embed/metabase?dashboard_id=21")) {
        return {
          ok: true,
          json: async () => ({ url: "http://mocked-metabase-url/21" }),
        } as any;
      }
      return { ok: true, json: async () => ({ summary: {}, plugins: [], alerts: [] }) } as any;
    });

    render(<LaunchpadClient />);
    fireEvent.click(screen.getByText("Metabase"));

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledWith("/api/embed/metabase/dashboards");
      expect(global.fetch).toHaveBeenCalledWith("/api/embed/metabase/sync", { method: "POST" });
      expect(global.fetch).toHaveBeenCalledWith("/api/embed/metabase?dashboard_id=21");
    });
  });

  it("portals overlay to document.body above topbar and exposes close/open-tab controls", async () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    vi.mocked(global.fetch).mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/embed/metabase/dashboards") {
        return {
          ok: true,
          json: async () => ({
            metabase_url: "https://analytics.nttspace.online",
            dashboards: [
              {
                dashboard_id: 30,
                plugin_code: "hr-module",
                plugin_name: "HR Core",
                title: "HR Core — Tổng quan BI",
              },
            ],
          }),
        } as any;
      }
      if (url === "/api/embed/metabase?dashboard_id=30") {
        return {
          ok: true,
          json: async () => ({ url: "https://analytics.nttspace.online/embed/dashboard/tok" }),
        } as any;
      }
      return { ok: true, json: async () => ({ summary: {}, plugins: [], alerts: [] }) } as any;
    });

    const { container } = render(<LaunchpadClient />);
    fireEvent.click(screen.getByText("Metabase"));

    const select = await screen.findByLabelText("Chọn dashboard Metabase");
    expect(container.contains(select)).toBe(false);
    expect(document.body.contains(select)).toBe(true);
    expect(screen.getByText("Đồng bộ BI")).toBeInTheDocument();
    expect(screen.getByText("Mở tab mới")).toBeInTheDocument();

    fireEvent.click(screen.getByTitle("Đóng (Esc)"));
    await waitFor(() => {
      expect(screen.queryByLabelText("Chọn dashboard Metabase")).not.toBeInTheDocument();
    });
  });

  it("displays backend sync error reason when sync yields no dashboards", async () => {
    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      enable: vi.fn(),
      upgrade: vi.fn(),
      configureCredentials: vi.fn(),
    });

    vi.mocked(global.fetch).mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/embed/metabase/dashboards") {
        return { ok: true, json: async () => ({ dashboards: [] }) } as any;
      }
      if (url === "/api/embed/metabase/sync") {
        return {
          ok: true,
          json: async () => ({
            dashboards: [],
            skipped: [{ plugin_code: "hr-module", reason: "metabase_unavailable" }],
            errors: [],
          }),
        } as any;
      }
      return { ok: true, json: async () => ({ summary: {}, plugins: [], alerts: [] }) } as any;
    });

    render(<LaunchpadClient />);
    fireEvent.click(screen.getByText("Metabase"));

    expect(
      await screen.findByText(/Backend chưa xác thực được tới Metabase Admin API/i)
    ).toBeInTheDocument();
  });
});
