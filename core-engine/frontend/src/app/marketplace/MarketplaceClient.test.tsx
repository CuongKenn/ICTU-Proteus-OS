// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MarketplaceClient } from "./MarketplaceClient";
import { useSession } from "@/hooks/useSession";
import { useMarketplace } from "@/hooks/useMarketplace";
import { usePlugins } from "@/hooks/usePlugins";
import { useRBAC } from "@/hooks/useRBAC";

// Mock hooks
vi.mock("@/hooks/useSession");
vi.mock("@/hooks/useMarketplace");
vi.mock("@/hooks/usePlugins");
vi.mock("@/hooks/useRBAC");

describe("MarketplaceClient", () => {
  const mockInstallPlugin = vi.fn();
  const mockUninstallPlugin = vi.fn();
  const mockDeleteStudioPlugin = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();

    (useSession as any).mockReturnValue({
      user: { name: "Admin", roles: ["tenant_admin"] },
      status: "authenticated",
      isLoading: false,
      hasRole: (role: string) => role === "tenant_admin",
    });

    (useRBAC as any).mockReturnValue({
      hasPermission: () => true,
    });

    (useMarketplace as any).mockReturnValue({
      plugins: [
        {
          id: "crm-module",
          code_name: "crm-module",
          display_name: "CRM Tối giản",
          description: "CRM desc",
          version: "1.0.0",
          author: "ICTU Team",
          is_official: true,
          download_count: 85,
          category: "CRM",
          tags: ["crm"],
          credentials_schema: [],
        },
      ],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      installingId: null,
      installingName: null,
      installProgress: 0,
      installSteps: [],
      installStatus: null,
      installPlugin: mockInstallPlugin,
      uninstallPlugin: mockUninstallPlugin,
      deleteStudioPlugin: mockDeleteStudioPlugin,
      closeProgress: vi.fn(),
    });

    (usePlugins as any).mockReturnValue({
      plugins: [
        {
          id: "1",
          code_name: "hr-module",
          display_name: "HR Pro",
          version: "2.1.0",
          is_official: true,
          status: "active",
        },
      ],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      install: vi.fn(),
      uninstall: vi.fn(),
      disable: vi.fn(),
      upgrade: vi.fn(),
    });
  });

  it("renders both installed and available plugins", () => {
    render(<MarketplaceClient />);
    expect(screen.getByText("HR Pro")).toBeInTheDocument();
    expect(screen.getByText("CRM Tối giản")).toBeInTheDocument();
  });

  it("opens install preview dialog when Nhận is clicked", async () => {
    render(<MarketplaceClient />);
    const installBtn = screen.getByText("Nhận");
    fireEvent.click(installBtn);

    expect(screen.getByText("Xác nhận cài đặt Plugin")).toBeInTheDocument();
    expect(screen.getByText(/Bạn đang chuẩn bị cài đặt/)).toBeInTheDocument();
  });

  it("calls installPlugin when confirmed", async () => {
    render(<MarketplaceClient />);
    fireEvent.click(screen.getByText("Nhận"));

    const confirmBtn = screen.getByRole("button", { name: "Cài đặt" });
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(mockInstallPlugin).toHaveBeenCalledWith("crm-module", []);
    });
  });

  it("opens uninstall confirm modal and requires typing name", async () => {
    render(<MarketplaceClient />);

    const uninstallBtn = screen.getByTitle("Gỡ cài đặt");
    fireEvent.click(uninstallBtn);

    expect(screen.getByText("Gỡ cài đặt Plugin")).toBeInTheDocument();
    expect(screen.getByText(/Bạn có chắc chắn muốn gỡ cài đặt/)).toBeInTheDocument();

    const confirmBtn = screen.getAllByText("Gỡ cài đặt").find(el => el.closest("button.btn-danger")) as HTMLElement;
    expect(confirmBtn?.closest("button")).toBeDisabled();

    // confirmKeyword uses codeName (hr-module) not display_name
    const input = screen.getByPlaceholderText("hr-module");
    fireEvent.change(input, { target: { value: "hr-module" } });

    expect(confirmBtn?.closest("button")).not.toBeDisabled();

    fireEvent.click(confirmBtn?.closest("button") as HTMLElement);
    await waitFor(() => {
      expect(mockUninstallPlugin).toHaveBeenCalledWith("1", "hr-module");
    });
  });

  it("disables install/uninstall actions if not tenant_admin", () => {
    (useSession as any).mockReturnValue({
      user: { name: "User", roles: ["hr_manager"] },
      status: "authenticated",
      isLoading: false,
      hasRole: (_role: string) => false,
    });
    (useRBAC as any).mockReturnValue({
      hasPermission: () => false,
      isLoading: false,
    });
    render(<MarketplaceClient />);

    // Install button renders but is disabled when user lacks permissions
    const installBtn = screen.queryByText("Nhận");
    if (installBtn) {
      expect(installBtn.closest("button")).toBeDisabled();
    }
  });

  it("hides AI Plugin Studio button and Studio edit/delete controls for regular employees", () => {
    (useSession as any).mockReturnValue({
      user: { name: "Staff", roles: ["staff"] },
      status: "authenticated",
      isLoading: false,
      hasRole: () => false,
    });
    (useRBAC as any).mockReturnValue({
      isAdmin: false,
      hasPermission: () => false,
      canUsePluginStudio: false,
      canAccessPlugin: () => true,
      canManagePlugin: () => false,
      isLoading: false,
    });
    (useMarketplace as any).mockReturnValue({
      plugins: [
        {
          id: "studio-1",
          code_name: "kho-test-module",
          display_name: "Kho Vật Tư Studio",
          description: "Custom studio plugin",
          version: "1.0.0",
          author: "Proteus AI Studio",
          is_official: false,
          download_count: 0,
          category: "Operations",
          tags: ["ai-synthesized"],
          credentials_schema: [],
        },
      ],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      installingId: null,
      installingName: null,
      installProgress: 0,
      installSteps: [],
      installStatus: null,
      installPlugin: mockInstallPlugin,
      uninstallPlugin: mockUninstallPlugin,
      deleteStudioPlugin: mockDeleteStudioPlugin,
      closeProgress: vi.fn(),
    });

    render(<MarketplaceClient />);

    expect(screen.queryByText("AI Plugin Studio")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Chỉnh sửa Kho Vật Tư Studio trong AI Studio")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Xóa Kho Vật Tư Studio khỏi Marketplace")).not.toBeInTheDocument();
  });

  it("hides AI Plugin Studio button for non-admin user who only has plugins:install", () => {
    (useSession as any).mockReturnValue({
      user: { name: "IT Support", roles: ["it_support"] },
      status: "authenticated",
      isLoading: false,
      hasRole: () => false,
    });
    (useRBAC as any).mockReturnValue({
      isAdmin: false,
      hasPermission: (perm: string) => perm === "plugins:install",
      canUsePluginStudio: false,
      canAccessPlugin: () => true,
      canManagePlugin: () => true,
      isLoading: false,
    });

    render(<MarketplaceClient />);

    expect(screen.queryByText("AI Plugin Studio")).not.toBeInTheDocument();
  });

  it("allows picking an enterprise preset and 1-click Publish & Install Now", async () => {
    const fetchSpy = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        status: "published",
        code_name: "dao-tao-noi-bo-module",
        display_name: "Đào tạo Nội bộ",
        plugin_id: "studio-uuid-999",
        workflows_count: 6,
        message: "Published OK",
      }),
    });
    global.fetch = fetchSpy;

    render(<MarketplaceClient />);
    fireEvent.click(screen.getByText("AI Plugin Studio"));

    fireEvent.click(screen.getByRole("button", { name: "Đào tạo Nội bộ" }));
    expect(screen.getByDisplayValue("Đào tạo Nội bộ")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText(/Chế độ sinh mẫu Offline tức thì/i));
    fireEvent.click(screen.getByRole("button", { name: /Tổng hợp Blueprint Plugin/i }));

    const reviewCheckbox = await screen.findByLabelText(/Xác nhận kiểm duyệt/i);
    fireEvent.click(reviewCheckbox);

    fireEvent.click(screen.getByRole("button", { name: /Xuất bản & Cài đặt ngay/i }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        "/api/proxy/v1/plugins/studio/publish",
        expect.objectContaining({ method: "POST" })
      );
      expect(mockInstallPlugin).toHaveBeenCalledWith("studio-uuid-999", []);
    });
  });

  it("opens confirm dialog and deletes uninstalled Studio plugin for Director / SuperAdmin", async () => {
    (useSession as any).mockReturnValue({
      user: { name: "Giám đốc", roles: ["general_manager"] },
      status: "authenticated",
      isLoading: false,
      hasRole: (role: string) => role === "general_manager",
    });
    (useRBAC as any).mockReturnValue({
      isAdmin: true,
      isSuperAdmin: true,
      hasPermission: () => true,
      canUsePluginStudio: true,
      canDeleteStudioPlugin: true,
      canAccessPlugin: () => true,
      canManagePlugin: () => true,
      isLoading: false,
    });
    (useMarketplace as any).mockReturnValue({
      plugins: [
        {
          id: "studio-1",
          code_name: "kho-test-module",
          display_name: "Kho Vật Tư Studio",
          description: "Custom studio plugin",
          version: "1.0.0",
          author: "Proteus AI Studio",
          is_official: false,
          download_count: 0,
          category: "Operations",
          tags: ["kho", "ai-synthesized"],
          credentials_schema: [],
        },
      ],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      installingId: null,
      installProgress: 0,
      installSteps: [],
      installStatus: null,
      installPlugin: mockInstallPlugin,
      uninstallPlugin: mockUninstallPlugin,
      deleteStudioPlugin: mockDeleteStudioPlugin,
      closeProgress: vi.fn(),
    });
    mockDeleteStudioPlugin.mockResolvedValue({ message: "Deleted" });

    render(<MarketplaceClient />);
    fireEvent.click(screen.getByLabelText("Xóa Kho Vật Tư Studio khỏi Marketplace"));

    expect(screen.getByText("Xóa phân hệ tùy chỉnh khỏi Marketplace")).toBeInTheDocument();
    const confirmDeleteBtn = screen.getByRole("button", { name: "Xóa khỏi Marketplace" });
    fireEvent.click(confirmDeleteBtn);

    await waitFor(() => {
      expect(mockDeleteStudioPlugin).toHaveBeenCalledWith("kho-test-module");
    });
  });

  it("hides Studio delete button for tenant_admin while keeping Studio edit access", () => {
    (useSession as any).mockReturnValue({
      user: { name: "Tenant Admin", roles: ["tenant_admin"] },
      status: "authenticated",
      isLoading: false,
      hasRole: (role: string) => role === "tenant_admin",
    });
    (useRBAC as any).mockReturnValue({
      isAdmin: true,
      isSuperAdmin: false,
      hasPermission: () => true,
      canUsePluginStudio: true,
      canDeleteStudioPlugin: false,
      canAccessPlugin: () => true,
      canManagePlugin: () => true,
      isLoading: false,
    });
    (useMarketplace as any).mockReturnValue({
      plugins: [
        {
          id: "studio-1",
          code_name: "kho-test-module",
          display_name: "Kho Vật Tư Studio",
          description: "Custom studio plugin",
          version: "1.0.0",
          author: "Proteus AI Studio",
          is_official: false,
          download_count: 0,
          category: "Operations",
          tags: ["kho", "ai-synthesized"],
          credentials_schema: [],
        },
      ],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
      installingId: null,
      installProgress: 0,
      installSteps: [],
      installStatus: null,
      installPlugin: mockInstallPlugin,
      uninstallPlugin: mockUninstallPlugin,
      deleteStudioPlugin: mockDeleteStudioPlugin,
      closeProgress: vi.fn(),
    });

    render(<MarketplaceClient />);

    expect(screen.getByLabelText("Chỉnh sửa Kho Vật Tư Studio trong AI Studio")).toBeInTheDocument();
    expect(screen.queryByLabelText("Xóa Kho Vật Tư Studio khỏi Marketplace")).not.toBeInTheDocument();
  });

  it("normalizes LLM abbreviated table prefixes to §3.2 expected prefix in Studio artifacts", async () => {
    const { buildDeterministicBlueprint } = await import(
      "@/components/marketplace/studioBlueprint"
    );
    const bp = buildDeterministicBlueprint(
      "Quản lý Hợp đồng",
      "Theo dõi hợp đồng và gia hạn",
      "contract-management-module",
      undefined,
      "backend_ai",
      {
        display_name: "Quản lý Hợp đồng",
        description: "Theo dõi hợp đồng",
        kpis: [{ label: "Tổng hợp đồng", table: "cm_contracts", agg: "count" }],
        tabs: [
          {
            id: "contracts",
            label: "Hợp đồng",
            table: "cm_contracts",
            singular: "Hợp đồng",
            status_field: "status",
            statuses: [{ value: "ACTIVE", label: "Hiệu lực", tone: "success" }],
            columns: [
              { key: "name", label: "Tên HĐ", type: "text", required: true },
              { key: "status", label: "Trạng thái", type: "select", required: true },
            ],
          },
          {
            id: "renewals",
            label: "Gia hạn",
            table: "cm_renewals",
            singular: "Gia hạn",
            status_field: "status",
            statuses: [{ value: "PENDING", label: "Chờ", tone: "warning" }],
            columns: [
              { key: "name", label: "Đề nghị gia hạn", type: "text", required: true },
              { key: "status", label: "Trạng thái", type: "select", required: true },
            ],
          },
        ],
      },
      "CRM",
      {
        cm_contracts: [{ name: "Hợp đồng Mẫu ICTU", status: "ACTIVE" }],
      }
    );

    expect(bp.uiSchema.tabs.map((t) => t.table)).toEqual([
      "contract_contracts",
      "contract_renewals",
    ]);
    expect(bp.uiSchema.kpis[0].table).toBe("contract_contracts");
    expect(bp.manifestYaml).toContain("contract_contracts");
    expect(bp.manifestYaml).not.toContain("cm_contracts");
    expect(bp.seedSql).toContain("Hợp đồng Mẫu ICTU");
  });

  it("blocks installing or opening unrelated plugins when user lacks matching plugin role/permissions", () => {
    (useSession as any).mockReturnValue({
      user: { name: "HR User", roles: ["hr_manager"] },
      status: "authenticated",
      isLoading: false,
      hasRole: (role: string) => role === "hr_manager",
    });
    (useRBAC as any).mockReturnValue({
      hasPermission: (p: string) => p === "plugins:install",
      canAccessPlugin: (plugin: { codeName?: string; code_name?: string }) =>
        (plugin.codeName || plugin.code_name) === "hr-module",
      canManagePlugin: (plugin: { codeName?: string; code_name?: string }) =>
        (plugin.codeName || plugin.code_name) === "hr-module",
      isLoading: false,
    });

    render(<MarketplaceClient />);

    // HR Pro đã cài và thuộc phạm vi -> mở được
    expect(screen.getByRole("button", { name: "Mở" })).not.toBeDisabled();
    // CRM Tối giản chưa cài, không thuộc phạm vi -> nút Nhận bị khóa
    expect(screen.getByRole("button", { name: "Nhận" })).toBeDisabled();
  });
});
