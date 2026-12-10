// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";
import { LaunchpadClient } from "@/app/launchpad/LaunchpadClient";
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

vi.mock("@/store/notificationStore", () => ({
  useNotificationStore: (selector: (s: Record<string, unknown>) => unknown) =>
    selector({
      addToast: vi.fn(),
      pendingCount: 3,
      bellUnreadCount: 2,
      fetchServerNotifications: vi.fn(),
    }),
}));

vi.mock("@/store/authStore", () => ({
  useAuthStore: (selector?: (s: Record<string, unknown>) => unknown) => {
    const slice = { hasRole: () => true };
    return typeof selector === "function" ? selector(slice) : slice;
  },
}));

vi.mock("@/components/i18n/LanguageContext", () => ({
  useLang: () => ({ t: (key: string) => key, lang: "vi" }),
}));

vi.mock("@/components/i18n/LanguageToggle", () => ({
  LanguageToggle: () => <div data-testid="lang-toggle" />,
}));

vi.mock("@/components/ui/ThemeToggle", () => ({
  ThemeToggle: () => <div data-testid="theme-toggle" />,
}));

const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  usePathname: () => "/launchpad",
  useRouter: () => ({ push: mockPush }),
}));

vi.mock("next-auth/react", () => ({
  useSession: () => ({
    data: {
      user: {
        name: "Hoàng Mạnh Cường",
        email: "dtc235210009@ictu.edu.vn",
        role: "tenant_admin",
      },
    },
    status: "authenticated",
  }),
  signOut: vi.fn(),
}));

const FIVE_ACTIVE_PLUGINS = [
  {
    id: "1",
    code_name: "hr-module",
    display_name: "HR Core",
    version: "1.2.0",
    status: "ACTIVE",
    is_official: true,
    category: "hr",
    tags: [],
    credentials_schema: [],
    download_count: 10,
  },
  {
    id: "2",
    code_name: "finance-module",
    display_name: "Tài chính Kế toán",
    version: "1.1.0",
    status: "ACTIVE",
    is_official: true,
    category: "finance",
    tags: [],
    credentials_schema: [],
    download_count: 10,
  },
  {
    id: "3",
    code_name: "asset-module",
    display_name: "Quản lý Tài sản Thiết bị",
    version: "1.0.0",
    status: "ACTIVE",
    is_official: true,
    category: "asset",
    tags: [],
    credentials_schema: [],
    download_count: 10,
  },
  {
    id: "4",
    code_name: "project-module",
    display_name: "Quản lý Dự án Công việc",
    version: "1.0.0",
    status: "ACTIVE",
    is_official: true,
    category: "operations",
    tags: [],
    credentials_schema: [],
    download_count: 10,
  },
  {
    id: "5",
    code_name: "maturity-assessment",
    display_name: "Đánh giá Độ chín Số (HPDI)",
    version: "2.0.0",
    status: "ACTIVE",
    is_official: true,
    category: "analytics",
    tags: [],
    credentials_schema: [],
    download_count: 10,
  },
];

describe("Web Workspace UI Upgrade", { timeout: 15000 }, () => {
  beforeEach(() => {
    vi.clearAllMocks();
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        tenant_id: "t-1",
        overall_compliance_pct: null,
        totals: { tracked: 0, on_track: 0, warning: 0, breached: 0, resolved: 0 },
        by_plugin: [],
      }),
    }) as unknown as typeof fetch;

    vi.mocked(usePluginsModule.usePlugins).mockReturnValue({
      plugins: FIVE_ACTIVE_PLUGINS as never,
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
  });

  it("renders upgraded Sidebar with ICTU emblem, Proteus OS entry, and searchable plugins", () => {
    render(<Sidebar />);

    expect(screen.getByAltText("ICTU Proteus OS")).toBeInTheDocument();
    expect(screen.getAllByText("Proteus OS").length).toBeGreaterThan(0);
    expect(screen.queryByText(/Windows 11/i)).not.toBeInTheDocument();

    const searchInput = screen.getByLabelText("Lọc nhanh phân hệ");
    fireEvent.change(searchInput, { target: { value: "HPDI" } });

    expect(screen.getByText("Đánh giá Độ chín Số (HPDI)")).toBeInTheDocument();
    expect(screen.queryByText("HR Core")).not.toBeInTheDocument();
  });

  it("renders upgraded Topbar with H-P-D-I capability pill and RLS Protected badge", () => {
    render(<Topbar />);

    expect(screen.getByText("Dashboard Điều hành")).toBeInTheDocument();
    expect(screen.getByText("H-P-D-I Workspace")).toBeInTheDocument();
    expect(screen.getByText("RLS Protected")).toBeInTheDocument();
    expect(screen.getByText("Proteus OS")).toBeInTheDocument();
    expect(screen.queryByText(/Windows 11/i)).not.toBeInTheDocument();
  });

  it("renders Web Launchpad Command Deck with H-P-D-I pillars and filters business plugins by domain & search", () => {
    render(<LaunchpadClient />);

    expect(screen.getByText(/Human · SSO & HITL/i)).toBeInTheDocument();
    expect(screen.getByText(/Intelligence · Z3/i)).toBeInTheDocument();

    const financeFilter = screen.getByRole("button", {
      name: /Tài chính & Kế toán \(1\)/i,
    });
    fireEvent.click(financeFilter);

    expect(screen.getByText("Tài chính Kế toán")).toBeInTheDocument();
    expect(screen.queryByText("HR Core")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Tất cả \(5\)/i }));
    const searchInput = screen.getByLabelText("Tìm nhanh phân hệ nghiệp vụ");
    fireEvent.change(searchInput, { target: { value: "Tài sản" } });

    expect(screen.getByText("Quản lý Tài sản Thiết bị")).toBeInTheDocument();
    expect(screen.queryByText("Tài chính Kế toán")).not.toBeInTheDocument();
  });
});
