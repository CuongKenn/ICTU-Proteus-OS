// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useState, useMemo, useEffect } from "react";
import { useSession } from "@/hooks/useSession";
import { useRBAC } from "@/hooks/useRBAC";
import { PluginCard, type PluginData, type PluginStatus } from "@/components/marketplace/PluginCard";
import { CategoryFilter } from "@/components/marketplace/CategoryFilter";
import { SkeletonCard } from "@/components/ui/SkeletonCard";
import { Modal } from "@/components/ui/Modal";
import { InstallPreviewDialog } from "./InstallPreviewDialog";
import { InstallProgressModal } from "@/components/marketplace/InstallProgressModal";
import { AIPluginStudioModal } from "@/components/marketplace/AIPluginStudioModal";
import { useMarketplace } from "@/hooks/useMarketplace";
import { usePlugins, notifyPluginsChanged } from "@/hooks/usePlugins";
import { PackageOpen, AlertTriangle, Sparkles, Store, CheckCircle2 } from "lucide-react";
import type { CredentialFieldSchema, CredentialInput } from "@/types";

const CATEGORIES = ["HR", "CRM", "Finance", "IT", "Operations", "Utilities", "Analytics", "Communication"];

export interface MarketplaceClientProps {
  /** Optional hook used by Windows 11 Desktop Mode to open plugins as OS popup windows */
  onOpenPlugin?: (codeName: string) => void;
}

export const MarketplaceClient: React.FC<MarketplaceClientProps> = ({
  onOpenPlugin,
} = {}) => {
  useSession();
  const {
    isAdmin,
    isSuperAdmin,
    hasPermission,
    canAccessPlugin,
    canManagePlugin,
    canUsePluginStudio,
    canDeleteStudioPlugin,
  } = useRBAC();
  const canInstall = hasPermission("plugins:install");
  const canUseStudio =
    typeof canUsePluginStudio === "boolean"
      ? canUsePluginStudio
      : Boolean(isAdmin) || hasPermission("plugins.studio");
  const canDeleteStudio =
    typeof canDeleteStudioPlugin === "boolean"
      ? canDeleteStudioPlugin
      : Boolean(isSuperAdmin);

  const canManageForPlugin = (plugin: PluginData) =>
    typeof canManagePlugin === "function" ? canManagePlugin(plugin) : canInstall;

  const canOpenForPlugin = (plugin: PluginData) =>
    typeof canAccessPlugin === "function" ? canAccessPlugin(plugin) : true;

  const {
    plugins: installedPlugins,
    isLoading: isLoadingInstalled,
    refetch: refetchInstalled,
    enable,
    upgrade,
  } = usePlugins({ includeInactive: true });
  const {
    plugins: availablePlugins,
    isLoading: isLoadingAvailable,
    refetch: refetchMarketplace,
    installingId,
    installProgress,
    installStatus,
    installSteps,
    installPlugin,
    uninstallPlugin,
    deleteStudioPlugin,
    closeProgress,
  } = useMarketplace(refetchInstalled);

  const [previewPlugin, setPreviewPlugin] = useState<PluginData | null>(null);
  const [previewCredSchema, setPreviewCredSchema] = useState<CredentialFieldSchema[]>([]);
  const [isInstallPreviewOpen, setIsInstallPreviewOpen] = useState(false);
  const [isProgressModalHidden, setIsProgressModalHidden] = useState(false);
  const [isStudioOpen, setIsStudioOpen] = useState(false);
  const [editingStudioCode, setEditingStudioCode] = useState<string | null>(null);

  const [deleteStudioTarget, setDeleteStudioTarget] = useState<PluginData | null>(null);
  const [isDeletingStudio, setIsDeletingStudio] = useState(false);

  const [uninstallPluginData, setUninstallPluginData] = useState<{ id: string; name: string } | null>(null);
  const [isUninstallConfirmOpen, setIsUninstallConfirmOpen] = useState(false);
  const [isUninstalling, setIsUninstalling] = useState(false);

  useEffect(() => {
    if (installingId) {
      setIsProgressModalHidden(false);
    }
  }, [installingId]);

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("All");

  const allPlugins = useMemo(() => {
    const list: Array<{
      data: PluginData;
      credSchema: CredentialFieldSchema[];
      status: PluginStatus;
      isInstalled: boolean;
    }> = [];

    installedPlugins.forEach((p) => {
      if (p.status === "DELETED") return;
      let uiStatus: PluginStatus = "active";
      if (p.status === "FAILED_DIRTY") uiStatus = "failed";
      else if (p.status === "DISABLED") uiStatus = "disabled";
      else if (p.status === "INSTALLING" || p.status === "UPGRADING") uiStatus = "installing";
      else if (p.status === "UNINSTALLING") uiStatus = "uninstalling";
      else if (p.status === "PENDING_CREDENTIALS") uiStatus = "failed";
      else if (p.status === "ACTIVE" && p.installed_version && p.version && p.installed_version !== p.version) {
        uiStatus = "update_available";
      }

      list.push({
        data: {
          id: p.id,
          codeName: p.code_name,
          name: p.display_name,
          version: p.version,
          description: p.description || "Không có mô tả cho ứng dụng này.",
          tablesCount: p.tables_count ?? 0,
          workflowsCount: p.workflows_count ?? 0,
          requiredRoles: p.roles ?? [],
          isOfficial: p.is_official,
          category: p.category || "Utilities",
          author: p.author ?? undefined,
          tags: p.tags ?? [],
          iconUrl: p.icon_url ?? undefined,
        },
        credSchema: p.credentials_schema ?? [],
        status: uiStatus,
        isInstalled: true,
      });
    });

    availablePlugins.forEach((p) => {
      if (!installedPlugins.find((ip) => ip.code_name === p.code_name)) {
        list.push({
          data: {
            id: p.id,
            codeName: p.code_name,
            name: p.display_name,
            version: p.version,
            description: p.description || "Không có mô tả cho ứng dụng này.",
            tablesCount: p.tables_count ?? 0,
            workflowsCount: p.workflows_count ?? 0,
            requiredRoles: p.roles ?? [],
            isOfficial: p.is_official,
            category: p.category || "Utilities",
            author: p.author ?? undefined,
            tags: p.tags ?? [],
            iconUrl: p.icon_url ?? undefined,
          },
          credSchema: p.credentials_schema ?? [],
          status: "available",
          isInstalled: false,
        });
      }
    });

    return list;
  }, [availablePlugins, installedPlugins]);

  const [statusFilter, setStatusFilter] = useState<"all" | "installed" | "available">("all");

  const filteredPlugins = useMemo(() => {
    return allPlugins.filter((p) => {
      if (statusFilter === "installed" && !p.isInstalled) return false;
      if (statusFilter === "available" && p.isInstalled) return false;
      const matchCategory = selectedCategory === "All" || p.data.category === selectedCategory;
      const searchLower = searchQuery.toLowerCase();
      const matchSearch =
        p.data.name.toLowerCase().includes(searchLower) ||
        p.data.description.toLowerCase().includes(searchLower) ||
        p.data.tags?.some((tag) => tag.toLowerCase().includes(searchLower));
      return matchCategory && matchSearch;
    });
  }, [allPlugins, searchQuery, selectedCategory, statusFilter]);

  const isLoading = isLoadingAvailable || isLoadingInstalled;

  const handleInstallClick = (id: string) => {
    const found = allPlugins.find((p) => p.data.id === id);
    if (!found || !canManageForPlugin(found.data)) return;
    setPreviewPlugin(found.data);
    setPreviewCredSchema(found.credSchema);
    setIsInstallPreviewOpen(true);
  };

  const handleConfirmInstall = async (credentials: CredentialInput[]) => {
    if (previewPlugin && canManageForPlugin(previewPlugin)) {
      setIsInstallPreviewOpen(false);
      await installPlugin(previewPlugin.id || "", credentials);
    }
  };

  const handleUninstallClick = (id: string) => {
    const plugin = allPlugins.find((p) => p.data.id === id)?.data;
    if (!plugin || !canManageForPlugin(plugin)) return;
    setUninstallPluginData({ id: plugin.id || "", name: plugin.codeName || plugin.name });
    setIsUninstallConfirmOpen(true);
  };

  const handleOpenClick = (id: string) => {
    const plugin = allPlugins.find((p) => p.data.id === id)?.data;
    if (plugin && canOpenForPlugin(plugin)) {
      const targetCode = plugin.codeName || plugin.id;
      if (onOpenPlugin) {
        onOpenPlugin(targetCode);
      } else {
        window.location.href = `/plugins/${targetCode}`;
      }
    }
  };

  const handleRetryClick = (id: string) => {
    handleInstallClick(id);
  };

  const handleEnableClick = async (id: string) => {
    const plugin = allPlugins.find((p) => p.data.id === id)?.data;
    if (!plugin || !canManageForPlugin(plugin)) return;
    try {
      await enable(id);
      refetchInstalled();
    } catch {
      // handled in hook toast
    }
  };

  const handleUpdateClick = async (id: string) => {
    const plugin = allPlugins.find((p) => p.data.id === id)?.data;
    if (!plugin || !canManageForPlugin(plugin)) return;
    try {
      await upgrade(id);
      refetchInstalled();
    } catch {
      // handled in hook toast
    }
  };

  const handleConfirmUninstall = async () => {
    if (!uninstallPluginData || !canInstall) return;
    setIsUninstalling(true);
    try {
      await uninstallPlugin(uninstallPluginData.id, uninstallPluginData.name);
      setIsUninstallConfirmOpen(false);
      setUninstallPluginData(null);
      refetchInstalled();
    } catch {
      // Toast thông báo lỗi đã hiển thị trong hook; giữ modal ổn định không kẹt loading
    } finally {
      setIsUninstalling(false);
    }
  };

  const handleConfirmDeleteStudio = async () => {
    if (!canDeleteStudio || !deleteStudioTarget?.codeName) return;
    setIsDeletingStudio(true);
    try {
      await deleteStudioPlugin(deleteStudioTarget.codeName);
      setDeleteStudioTarget(null);
      refetchMarketplace();
      refetchInstalled();
    } catch {
      // Toast error handled in useMarketplace.deleteStudioPlugin
    } finally {
      setIsDeletingStudio(false);
    }
  };

  const handleCloseProgressModal = () => {
    setIsProgressModalHidden(true);
    closeProgress?.();
  };

  return (
    <div className="flex flex-col gap-5 pb-16 w-full max-w-[1240px] mx-auto px-4 sm:px-6 pt-5 md:pt-6">
      {/* Modern Fluent App Store Header Panel */}
      <div className="card relative overflow-hidden p-5 md:p-6 border border-line-hi shadow-card">
        <div
          className="absolute inset-x-0 top-0 h-1"
          style={{
            background: "linear-gradient(90deg, #2563EB 0%, #7C3AED 50%, #06B6D4 100%)",
          }}
        />
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-line">
          <div className="flex items-start gap-3.5 max-w-2xl">
            <div
              className="w-11 h-11 rounded-2xl text-white flex items-center justify-center shrink-0 shadow-md"
              style={{
                background: "linear-gradient(135deg, #7C3AED 0%, #2563EB 100%)",
              }}
            >
              <Store className="w-5 h-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl md:text-2xl font-heading font-bold tracking-tight text-ink">
                  Khám phá Ứng dụng
                </h1>
                <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-accent-soft text-accent">
                  Micro-Frontend Store
                </span>
              </div>
              <p className="text-xs sm:text-sm text-muted mt-1 leading-relaxed">
                Mở rộng năng lực quản trị tổ chức với các phân hệ nghiệp vụ tiêu chuẩn, tự động khởi tạo bảng dữ liệu RLS, quy trình n8n và báo cáo BI.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            {!isLoading && (
              <div className="flex items-center gap-2 text-xs tabular-nums">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-emerald-700 dark:text-emerald-300">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <strong className="font-bold">{installedPlugins.length}</strong> đã cài
                </span>
                <span className="px-2.5 py-1.5 rounded-xl bg-paper-subtle border border-line text-muted">
                  <strong className="text-ink font-bold">{allPlugins.length}</strong> tổng phân hệ
                </span>
              </div>
            )}
            {canUseStudio && (
              <button
                id="marketplace-ai-plugin-studio-btn"
                type="button"
                onClick={() => {
                  setEditingStudioCode(null);
                  setIsStudioOpen(true);
                }}
                className="btn-accent text-xs px-3.5 py-2 shadow-sm"
              >
                <Sparkles className="w-3.5 h-3.5" />
                AI Plugin Studio
              </button>
            )}
          </div>
        </div>

        <div className="pt-4 flex flex-col gap-3 w-full">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex items-center p-1 rounded-xl bg-paper-subtle border border-line">
              {(
                [
                  ["all", `Tất cả (${allPlugins.length})`],
                  ["installed", `Đã cài đặt (${installedPlugins.length})`],
                  [
                    "available",
                    `Chưa cài (${Math.max(0, allPlugins.length - installedPlugins.length)})`,
                  ],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setStatusFilter(key)}
                  className={`px-3 py-1 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                    statusFilter === key
                      ? "bg-paper-white text-accent shadow-sm"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <CategoryFilter
            categories={CATEGORIES}
            selectedCategory={selectedCategory}
            onSelectCategory={setSelectedCategory}
            searchQuery={searchQuery}
            onSearchChange={setSearchQuery}
          />
        </div>
      </div>

      {/* Main Grid */}
      <div className="flex flex-col gap-5">
        {isLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </div>
        ) : allPlugins.length === 0 ? (
          <div className="card p-16 items-center text-center border-dashed">
            <div className="w-12 h-12 rounded-xl flex items-center justify-center mb-4 bg-paper-subtle border border-line">
              <PackageOpen className="w-6 h-6 text-dim" />
            </div>
            <h3 className="text-base font-heading font-semibold text-ink mb-1.5">
              Chưa có Plugin nào trên Marketplace
            </h3>
            <p className="text-sm text-muted max-w-md">
              Hệ thống hiện chưa có ứng dụng nào được phát hành. Vui lòng quay lại sau.
            </p>
          </div>
        ) : filteredPlugins.length === 0 ? (
          <div className="card p-16 items-center text-center border-dashed">
            <div className="w-12 h-12 rounded-xl flex items-center justify-center mb-4 bg-paper-subtle border border-line">
              <PackageOpen className="w-6 h-6 text-dim" />
            </div>
            <h3 className="text-base font-heading font-semibold text-ink mb-1.5">
              Không tìm thấy ứng dụng phù hợp
            </h3>
            <p className="text-sm text-muted max-w-md">
              {searchQuery
                ? `Không có kết quả nào khớp với "${searchQuery}". Hãy thử từ khóa khác.`
                : "Marketplace hiện chưa có ứng dụng nào trong danh mục này."}
            </p>
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="btn-ghost mt-5"
              >
                Xóa bộ lọc tìm kiếm
              </button>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4 auto-rows-fr">
            {filteredPlugins.map(({ data, status }) => {
              const currentStatus = installingId === data.id ? installStatus || status : status;
              return (
                <PluginCard
                  key={data.id}
                  plugin={data}
                  status={currentStatus as PluginStatus}
                  installProgress={installingId === data.id ? installProgress : 0}
                  canInstall={canManageForPlugin(data)}
                  canOpen={canOpenForPlugin(data)}
                  onInstall={handleInstallClick}
                  onUninstall={handleUninstallClick}
                  onOpen={handleOpenClick}
                  onRetry={handleRetryClick}
                  onEnable={handleEnableClick}
                  onUpdate={handleUpdateClick}
                  onEditStudio={
                    canUseStudio
                      ? (code) => {
                          setEditingStudioCode(code);
                          setIsStudioOpen(true);
                        }
                      : undefined
                  }
                  onDeleteStudio={
                    canDeleteStudio ? (target) => setDeleteStudioTarget(target) : undefined
                  }
                />
              );
            })}
          </div>
        )}
      </div>

      {/* Install Preview Dialog */}
      <InstallPreviewDialog
        isOpen={isInstallPreviewOpen}
        plugin={previewPlugin}
        credentialsSchema={previewCredSchema}
        onClose={() => setIsInstallPreviewOpen(false)}
        onConfirm={handleConfirmInstall}
      />

      {/* Install Progress Modal */}
      <InstallProgressModal
        isOpen={Boolean(installingId) && !isProgressModalHidden}
        pluginName={allPlugins.find((p) => p.data.id === installingId)?.data.name}
        steps={installSteps || []}
        overallProgress={installProgress}
        status={installStatus}
        onClose={handleCloseProgressModal}
      />

      {/* Uninstall Confirm Modal */}
      <Modal
        isOpen={isUninstallConfirmOpen}
        title="Gỡ cài đặt Plugin"
        onClose={() => {
          setIsUninstallConfirmOpen(false);
          setUninstallPluginData(null);
        }}
        confirmKeyword={uninstallPluginData?.name}
        onConfirm={handleConfirmUninstall}
        confirmLabel="Gỡ cài đặt"
        confirmVariant="danger"
        isConfirmLoading={isUninstalling}
      >
        <div className="flex flex-col gap-4">
          <p className="text-sm text-ink-soft">
            Bạn có chắc chắn muốn gỡ cài đặt ứng dụng{" "}
            <strong className="text-ink font-semibold">{uninstallPluginData?.name}</strong>?
          </p>
          <div
            className="text-sm p-3.5 rounded-lg flex items-start gap-2.5 border"
            style={{
              background: "var(--rose-fill)",
              borderColor: "rgba(190, 18, 60, 0.25)",
              color: "var(--rose)",
            }}
          >
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <p className="text-xs leading-relaxed">
              <strong>Cảnh báo:</strong> Hành động này không thể hoàn tác. Toàn bộ dữ liệu nghiệp vụ, bảng dữ liệu và workflows liên quan đến ứng dụng này sẽ bị xóa vĩnh viễn khỏi hệ thống.
            </p>
          </div>
        </div>
      </Modal>
      {/* Delete Studio Plugin Confirm Modal */}
      <Modal
        isOpen={Boolean(deleteStudioTarget)}
        title="Xóa phân hệ tùy chỉnh khỏi Marketplace"
        onClose={() => {
          if (!isDeletingStudio) setDeleteStudioTarget(null);
        }}
        onConfirm={handleConfirmDeleteStudio}
        confirmLabel="Xóa khỏi Marketplace"
        confirmVariant="danger"
        isConfirmLoading={isDeletingStudio}
      >
        <div className="flex flex-col gap-3">
          <p className="text-sm text-ink-soft">
            Bạn có chắc chắn muốn xóa hoàn toàn phân hệ{" "}
            <strong className="text-ink font-semibold">{deleteStudioTarget?.name}</strong> (
            <code className="font-mono text-xs">{deleteStudioTarget?.codeName}</code>) khỏi Marketplace?
          </p>
          <p className="text-xs text-muted">
            Toàn bộ cấu hình manifest, UI schema và workflow n8n nháp trong thư mục Runtime của phân hệ này sẽ bị xóa vĩnh viễn.
          </p>
        </div>
      </Modal>

      {/* AI Plugin Studio Modal (#876) */}
      {canUseStudio && (
        <AIPluginStudioModal
          isOpen={isStudioOpen}
          onClose={() => {
            setIsStudioOpen(false);
            setEditingStudioCode(null);
          }}
          canInstall={canUseStudio && canInstall}
          editCodeName={editingStudioCode}
          existingCodeNames={allPlugins
            .map((p) => p.data.codeName)
            .filter((c): c is string => Boolean(c))}
          onPublished={async ({ displayName, pluginId, autoInstall }) => {
            refetchMarketplace();
            refetchInstalled();
            notifyPluginsChanged?.();
            setSelectedCategory("All");
            setSearchQuery(displayName);
            if (autoInstall && pluginId) {
              await installPlugin(pluginId, []);
            }
          }}
        />
      )}
    </div>
  );
};
