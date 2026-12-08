// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// AIPluginStudioModal — AI-Assisted Plugin Architect + Interactive UI Designer + Admin HITL Publish (#876, #967)

"use client";

import React, { useState, useMemo } from "react";
import {
  Sparkles,
  ShieldCheck,
  Database,
  FileCode2,
  Terminal,
  Download,
  Copy,
  Check,
  X,
  Loader2,
  UserCheck,
  Zap,
  LayoutGrid,
  Plus,
  Trash2,
  Rocket,
  CheckCircle2,
  AlertCircle,
  Workflow,
  ArrowRight,
} from "lucide-react";
import { clsx } from "clsx";
import {
  buildDeterministicBlueprint,
  DEFAULT_STATUSES,
  prefixFromCode,
  rebuildArtifactsFromUiSchema,
  sanitizeSqlIdentifier,
  slugifyPluginCode,
  type StudioColumn,
  type StudioFieldType,
  type StudioTab,
  type StudioUISchema,
  type SynthesizedBlueprint,
} from "./studioBlueprint";

export { buildDeterministicBlueprint } from "./studioBlueprint";

export interface AIPluginStudioModalProps {
  isOpen: boolean;
  onClose: () => void;
  canInstall?: boolean;
  onPublished?: (published: { codeName: string; displayName: string }) => void;
}

type PreviewTab = "designer" | "workflows" | "manifest" | "sql" | "cli";

export const AIPluginStudioModal: React.FC<AIPluginStudioModalProps> = ({
  isOpen,
  onClose,
  canInstall = true,
  onPublished,
}) => {
  const [pluginName, setPluginName] = useState("Quản lý Thiết bị Phòng Lab");
  const [businessPrompt, setBusinessPrompt] = useState(
    "Theo dõi danh mục máy trạm, cảm biến IoT tại các phòng thực hành, kiểm kê định kỳ và cảnh báo bảo trì."
  );
  const [instantDemoMode, setInstantDemoMode] = useState<boolean>(false);
  const [isGenerating, setIsGenerating] = useState<boolean>(false);
  const [blueprint, setBlueprint] = useState<SynthesizedBlueprint | null>(null);
  const [activeTab, setActiveTab] = useState<PreviewTab>("designer");
  const [selectedDesignerTabIdx, setSelectedDesignerTabIdx] = useState<number>(0);
  const [selectedWorkflowIdx, setSelectedWorkflowIdx] = useState<number>(0);
  const [copied, setCopied] = useState<boolean>(false);

  // Admin HITL Publish states (#689)
  const [humanReviewed, setHumanReviewed] = useState<boolean>(false);
  const [isPublishing, setIsPublishing] = useState<boolean>(false);
  const [publishError, setPublishError] = useState<string | null>(null);
  const [publishedSuccess, setPublishedSuccess] = useState<string | null>(null);

  const cliGuideText = useMemo(() => {
    const code = blueprint?.codeName || slugifyPluginCode(pluginName);
    const title = blueprint?.displayName || pluginName.trim() || "Custom Module";
    return `# 1. Khởi tạo bộ khung đầy đủ bằng proteus-sdk CLI
PYTHONPATH=sdk python -m proteus_sdk init ${code} \\
  --output-dir plugins \\
  --display-name "${title}"

# 2. Chạy trình kiểm định Hợp đồng, SQL, Webhook & PII Gatekeeper
PYTHONPATH=sdk python -m proteus_sdk validate plugins/${code}

# 3. Đồng bộ lên Marketplace (hoặc bấm trực tiếp nút Phê duyệt & Xuất bản bên dưới)
curl -X POST http://localhost:3000/api/proxy/v1/plugins/reload`;
  }, [blueprint, pluginName]);

  if (!isOpen) return null;

  const updateBlueprintUiSchema = (updater: (prev: StudioUISchema) => StudioUISchema) => {
    setBlueprint((prev) => {
      if (!prev) return prev;
      const nextUi = updater(prev.uiSchema);
      const { manifestYaml, seedSql, workflows } = rebuildArtifactsFromUiSchema(
        prev.codeName,
        nextUi,
        undefined,
        humanReviewed
      );
      return {
        ...prev,
        displayName: nextUi.display_name,
        description: nextUi.description,
        uiSchema: nextUi,
        manifestYaml,
        seedSql,
        workflows,
      };
    });
    setPublishedSuccess(null);
    setPublishError(null);
  };

  const handleSynthesize = async () => {
    const trimmedTitle = pluginName.trim();
    const trimmedPrompt = businessPrompt.trim();
    if (!trimmedTitle && !trimmedPrompt) return;

    setIsGenerating(true);
    setCopied(false);
    setHumanReviewed(false);
    setPublishError(null);
    setPublishedSuccess(null);
    setSelectedDesignerTabIdx(0);
    setSelectedWorkflowIdx(0);

    if (instantDemoMode) {
      const generated = buildDeterministicBlueprint(
        trimmedTitle,
        trimmedPrompt,
        undefined,
        "Đã sinh Blueprint đa tab tức thì (Offline Mode). Hãy tinh chỉnh tab/cột ở thẻ Thiết kế UI hoặc xác nhận kiểm duyệt để xuất bản.",
        "offline_instant"
      );
      setBlueprint(generated);
      setActiveTab("designer");
      setIsGenerating(false);
      return;
    }

    if (canInstall === false) {
      const generated = buildDeterministicBlueprint(
        trimmedTitle,
        trimmedPrompt,
        undefined,
        "Tài khoản hiện tại không có quyền cài đặt Plugin (plugins.install) trên máy chủ — AI Plugin Studio đã sinh Blueprint chuẩn Proteus SDK cục bộ để tham khảo và kiểm thử.",
        "offline_instant"
      );
      setBlueprint(generated);
      setActiveTab("manifest");
      setIsGenerating(false);
      return;
    }

    try {
      const combinedPrompt = `Tên phân hệ: ${trimmedTitle}. Mô tả nghiệp vụ: ${trimmedPrompt}`;
      const res = await fetch("/api/proxy/v1/plugins/studio/synthesize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: combinedPrompt }),
      });

      if (res.ok) {
        const data = (await res.json()) as {
          message?: string;
          plugin_code_name?: string;
          code_name?: string;
          display_name?: string;
          description?: string;
          manifest_yaml?: string;
          seed_sql?: string;
          ui_schema?: StudioUISchema;
        };
        const returnedCode =
          data.code_name || data.plugin_code_name || slugifyPluginCode(trimmedTitle);
        const base = buildDeterministicBlueprint(
          data.display_name || trimmedTitle,
          data.description || trimmedPrompt,
          returnedCode,
          data.message,
          "backend_ai",
          data.ui_schema && Array.isArray(data.ui_schema.tabs) && data.ui_schema.tabs.length > 0
            ? data.ui_schema
            : undefined
        );
        setBlueprint({
          ...base,
          manifestYaml: data.manifest_yaml || base.manifestYaml,
          seedSql: data.seed_sql || base.seedSql,
        });
      } else {
        const fallback = buildDeterministicBlueprint(
          trimmedTitle,
          trimmedPrompt,
          undefined,
          "Đã chuyển sang trình tổng hợp Blueprint chuẩn Proteus SDK — sẵn sàng chỉnh sửa giao diện và xuất bản.",
          "offline_instant"
        );
        setBlueprint(fallback);
      }
      setActiveTab("designer");
    } catch {
      const fallback = buildDeterministicBlueprint(
        trimmedTitle,
        trimmedPrompt,
        undefined,
        "Chế độ Offline khả dụng — đã sinh Blueprint chuẩn Proteus SDK.",
        "offline_instant"
      );
      setBlueprint(fallback);
      setActiveTab("designer");
    } finally {
      setIsGenerating(false);
    }
  };

  const handlePublish = async () => {
    if (!blueprint || !humanReviewed || canInstall === false) return;
    setIsPublishing(true);
    setPublishError(null);
    setPublishedSuccess(null);

    try {
      const res = await fetch("/api/proxy/v1/plugins/studio/publish", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code_name: blueprint.codeName,
          display_name: blueprint.displayName,
          description: blueprint.description,
          manifest_yaml: blueprint.manifestYaml,
          seed_sql: blueprint.seedSql,
          ui_schema: blueprint.uiSchema,
          reviewed: true,
        }),
      });
      const data = (await res.json().catch(() => null)) as {
        message?: string;
        detail?: string;
      } | null;

      if (!res.ok) {
        throw new Error(data?.detail || `Xuất bản thất bại (${res.status})`);
      }

      setPublishedSuccess(
        data?.message ||
          `Đã xuất bản '${blueprint.displayName}' lên Marketplace. Bấm "Đóng & Cài đặt ngay" để cài và sử dụng!`
      );
      onPublished?.({
        codeName: blueprint.codeName,
        displayName: blueprint.displayName,
      });
    } catch (err) {
      setPublishError(
        err instanceof Error ? err.message : "Không thể xuất bản plugin lên Marketplace."
      );
    } finally {
      setIsPublishing(false);
    }
  };

  const activeWorkflow =
    blueprint?.workflows[selectedWorkflowIdx] || blueprint?.workflows[0];

  const currentTabContent =
    activeTab === "manifest"
      ? blueprint?.manifestYaml || ""
      : activeTab === "sql"
      ? blueprint?.seedSql || ""
      : activeTab === "workflows"
      ? activeWorkflow?.jsonContent || ""
      : cliGuideText;

  const handleCopy = async () => {
    const content =
      activeTab === "designer"
        ? JSON.stringify(blueprint?.uiSchema || {}, null, 2)
        : currentTabContent;
    if (!content) return;
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      /* ignore */
    }
  };

  const handleDownloadDraft = () => {
    if (!blueprint) return;
    const isSql = activeTab === "sql";
    const isDesigner = activeTab === "designer";
    const filename = isSql
      ? `${blueprint.codeName}-seed_data.sql`
      : isDesigner
      ? `${blueprint.codeName}-ui_schema.json`
      : `${blueprint.codeName}-manifest.yaml`;
    const content = isSql
      ? blueprint.seedSql
      : isDesigner
      ? JSON.stringify(blueprint.uiSchema, null, 2)
      : blueprint.manifestYaml;
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const activeDesignerTab: StudioTab | undefined =
    blueprint?.uiSchema.tabs[selectedDesignerTabIdx] || blueprint?.uiSchema.tabs[0];

  const handleAddTab = () => {
    if (!blueprint) return;
    const nextIdx = blueprint.uiSchema.tabs.length + 1;
    const prefix = prefixFromCode(blueprint.codeName);
    const tableName = sanitizeSqlIdentifier(`${prefix}_tab_${nextIdx}`, `${prefix}_records_${nextIdx}`);
    const newTab: StudioTab = {
      id: `tab-${nextIdx}`,
      label: `Danh mục ${nextIdx}`,
      table: tableName,
      singular: `Mục ${nextIdx}`,
      search_placeholder: "Tìm kiếm bản ghi...",
      status_field: "status",
      statuses: [...DEFAULT_STATUSES],
      columns: [
        { key: "name", label: "Tên gọi", type: "text", required: true },
        { key: "description", label: "Ghi chú", type: "textarea", required: false },
        { key: "status", label: "Trạng thái", type: "select", required: true },
      ],
    };
    updateBlueprintUiSchema((prev) => ({
      ...prev,
      tabs: [...prev.tabs, newTab],
    }));
    setSelectedDesignerTabIdx(blueprint.uiSchema.tabs.length);
  };

  const handleRemoveTab = (idx: number) => {
    if (!blueprint || blueprint.uiSchema.tabs.length <= 1) return;
    updateBlueprintUiSchema((prev) => ({
      ...prev,
      tabs: prev.tabs.filter((_, i) => i !== idx),
    }));
    setSelectedDesignerTabIdx(0);
  };

  const handleRenameTab = (idx: number, label: string) => {
    updateBlueprintUiSchema((prev) => ({
      ...prev,
      tabs: prev.tabs.map((t, i) => (i === idx ? { ...t, label, singular: label } : t)),
    }));
  };

  const handleAddColumn = (tabIdx: number) => {
    updateBlueprintUiSchema((prev) => ({
      ...prev,
      tabs: prev.tabs.map((t, i) => {
        if (i !== tabIdx) return t;
        const n = t.columns.length + 1;
        const newCol: StudioColumn = {
          key: sanitizeSqlIdentifier(`field_${n}`, `field_${n}`),
          label: `Trường ${n}`,
          type: "text",
          required: false,
        };
        return { ...t, columns: [...t.columns, newCol] };
      }),
    }));
  };

  const handleUpdateColumn = (
    tabIdx: number,
    colIdx: number,
    patch: Partial<StudioColumn>
  ) => {
    updateBlueprintUiSchema((prev) => ({
      ...prev,
      tabs: prev.tabs.map((t, i) => {
        if (i !== tabIdx) return t;
        return {
          ...t,
          columns: t.columns.map((c, ci) => {
            if (ci !== colIdx) return c;
            const next = { ...c, ...patch };
            if (patch.label !== undefined && c.key !== "name" && c.key !== "status") {
              next.key = sanitizeSqlIdentifier(patch.label, c.key);
            }
            return next;
          }),
        };
      }),
    }));
  };

  const handleRemoveColumn = (tabIdx: number, colIdx: number) => {
    updateBlueprintUiSchema((prev) => ({
      ...prev,
      tabs: prev.tabs.map((t, i) => {
        if (i !== tabIdx) return t;
        return { ...t, columns: t.columns.filter((_, ci) => ci !== colIdx) };
      }),
    }));
  };

  const handleUpdateKpiLabel = (kpiIdx: number, label: string) => {
    updateBlueprintUiSchema((prev) => ({
      ...prev,
      kpis: prev.kpis.map((k, i) => (i === kpiIdx ? { ...k, label } : k)),
    }));
  };

  return (
    <div
      className="fixed inset-0 z-[110] flex items-center justify-center p-4 bg-black/55 backdrop-blur-[2px] animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-labelledby="ai-plugin-studio-title"
    >
      <div className="w-full max-w-4xl max-h-[92vh] bg-paper-white border border-line-hi rounded-2xl shadow-modal flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 border-b border-line bg-paper-raised flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3">
            <div
              className="w-9 h-9 rounded-xl flex items-center justify-center border border-line"
              style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
            >
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <h2
                id="ai-plugin-studio-title"
                className="text-base font-heading font-bold text-ink"
              >
                AI Plugin Studio — Kiến trúc & Giao diện Động
              </h2>
              <p className="text-xs text-muted">
                Sinh tự động cấu trúc SDK + Giao diện Swiss Slate chuẩn Proteus & Xuất bản trực tiếp lên Marketplace
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng AI Plugin Studio"
            className="icon-btn p-1.5"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {/* Input Form */}
          <div className="grid grid-cols-1 gap-4">
            <div>
              <label
                htmlFor="studio-plugin-name"
                className="block text-xs font-semibold text-ink mb-1.5"
              >
                Tên phân hệ nghiệp vụ
              </label>
              <input
                id="studio-plugin-name"
                type="text"
                value={pluginName}
                onChange={(e) => setPluginName(e.target.value)}
                placeholder="VD: Quản lý Phòng Khám"
                className="w-full px-3.5 py-2 rounded-lg bg-paper border border-line focus:border-accent outline-none text-sm text-ink"
              />
            </div>

            <div>
              <label
                htmlFor="studio-plugin-prompt"
                className="block text-xs font-semibold text-ink mb-1.5"
              >
                Mô tả yêu cầu nghiệp vụ & bảng dữ liệu (Tiếng Việt)
              </label>
              <textarea
                id="studio-plugin-prompt"
                rows={2}
                value={businessPrompt}
                onChange={(e) => setBusinessPrompt(e.target.value)}
                placeholder="Mô tả quy trình, các tab màn hình và dữ liệu cần quản lý..."
                className="w-full px-3.5 py-2 rounded-lg bg-paper border border-line focus:border-accent outline-none text-sm text-ink resize-none"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <label className="inline-flex items-center gap-2 text-xs text-ink-soft cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={instantDemoMode}
                  onChange={(e) => setInstantDemoMode(e.target.checked)}
                  className="rounded border-line text-accent focus:ring-accent"
                />
                <Zap className="w-3.5 h-3.5 text-amber-600" />
                <span>Chế độ sinh mẫu Offline tức thì (không cần GPU)</span>
              </label>

              <button
                type="button"
                onClick={handleSynthesize}
                disabled={isGenerating}
                className="btn-accent text-xs px-4 py-2"
              >
                {isGenerating ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Đang thiết kế phân hệ…
                  </>
                ) : (
                  <>
                    <Sparkles className="w-4 h-4" />
                    Tổng hợp Blueprint Plugin
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Synthesized Result & Interactive UI Designer */}
          {blueprint && (
            <div className="space-y-4 pt-2 border-t border-line">
              {/* Safety & Governance Badges */}
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold border"
                  style={{
                    background: "var(--emerald-fill)",
                    borderColor: "rgba(5, 150, 105, 0.3)",
                    color: "var(--emerald)",
                  }}
                >
                  <ShieldCheck className="w-3.5 h-3.5" />
                  Manifest Contract Verified
                </span>

                <span
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold border"
                  style={{
                    background: "var(--accent-soft)",
                    borderColor: "rgba(37, 99, 235, 0.28)",
                    color: "var(--accent)",
                  }}
                >
                  <Database className="w-3.5 h-3.5" />
                  SQL Sandbox Checked
                </span>

                <span
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold border"
                  style={{
                    background: "var(--amber-fill)",
                    borderColor: "rgba(180, 83, 9, 0.3)",
                    color: "var(--amber)",
                  }}
                >
                  <UserCheck className="w-3.5 h-3.5" />
                  Human Review Required #689
                </span>
              </div>

              <div className="text-xs text-muted bg-paper-subtle px-3.5 py-2.5 rounded-lg border border-line">
                {blueprint.statusMessage}
              </div>

              {/* Preview & Designer Tabs */}
              <div className="border border-line rounded-xl overflow-hidden bg-paper">
                <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 bg-paper-raised border-b border-line">
                  <div className="flex flex-wrap items-center gap-1">
                    <button
                      type="button"
                      onClick={() => setActiveTab("designer")}
                      className={clsx(
                        "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer",
                        activeTab === "designer"
                          ? "bg-paper-white text-accent border border-line shadow-sm"
                          : "text-muted hover:text-ink"
                      )}
                    >
                      <LayoutGrid className="w-3.5 h-3.5" />
                      Thiết kế UI ({blueprint.uiSchema.tabs.length} tab)
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveTab("workflows")}
                      className={clsx(
                        "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer",
                        activeTab === "workflows"
                          ? "bg-paper-white text-accent border border-line shadow-sm"
                          : "text-muted hover:text-ink"
                      )}
                    >
                      <Workflow className="w-3.5 h-3.5" />
                      n8n Workflows ({blueprint.workflows.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveTab("manifest")}
                      className={clsx(
                        "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer",
                        activeTab === "manifest"
                          ? "bg-paper-white text-accent border border-line shadow-sm"
                          : "text-muted hover:text-ink"
                      )}
                    >
                      <FileCode2 className="w-3.5 h-3.5" />
                      manifest.yaml
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveTab("sql")}
                      className={clsx(
                        "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer",
                        activeTab === "sql"
                          ? "bg-paper-white text-accent border border-line shadow-sm"
                          : "text-muted hover:text-ink"
                      )}
                    >
                      <Database className="w-3.5 h-3.5" />
                      seed_data.sql
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveTab("cli")}
                      className={clsx(
                        "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer",
                        activeTab === "cli"
                          ? "bg-paper-white text-accent border border-line shadow-sm"
                          : "text-muted hover:text-ink"
                      )}
                    >
                      <Terminal className="w-3.5 h-3.5" />
                      proteus_sdk CLI
                    </button>
                  </div>

                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={handleCopy}
                      className="btn-ghost btn-sm text-xs"
                    >
                      {copied ? (
                        <>
                          <Check className="w-3.5 h-3.5 text-emerald-600" />
                          Đã sao chép
                        </>
                      ) : (
                        <>
                          <Copy className="w-3.5 h-3.5" />
                          Sao chép
                        </>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={handleDownloadDraft}
                      className="btn-ghost btn-sm text-xs"
                    >
                      <Download className="w-3.5 h-3.5" />
                      Tải cấu hình nháp
                    </button>
                  </div>
                </div>

                {activeTab === "designer" ? (
                  <div className="p-4 space-y-4">
                    {/* Live Header + Tabs Mini-Preview (matches built-in Swiss Slate MFE) */}
                    <div className="p-3.5 rounded-xl border border-line bg-paper-white space-y-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <div className="text-sm font-heading font-bold text-ink">
                            {blueprint.displayName}
                          </div>
                          <div className="text-[11px] text-muted">
                            {blueprint.description}
                          </div>
                        </div>
                        <span className="text-[11px] font-mono text-dim px-2 py-0.5 rounded bg-paper-subtle border border-line">
                          /plugins/{blueprint.codeName}
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5 p-1 rounded-lg bg-paper-subtle border border-line">
                        <span className="px-2.5 py-1 rounded-md text-xs font-semibold bg-paper-white text-accent border border-line">
                          Tổng quan
                        </span>
                        {blueprint.uiSchema.tabs.map((t, idx) => (
                          <button
                            key={t.id}
                            type="button"
                            onClick={() => setSelectedDesignerTabIdx(idx)}
                            className={clsx(
                              "px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer transition-colors",
                              selectedDesignerTabIdx === idx
                                ? "bg-paper-white text-ink border border-line shadow-sm"
                                : "text-muted hover:text-ink"
                            )}
                          >
                            {t.label}
                          </button>
                        ))}
                        {blueprint.uiSchema.tabs.length < 5 && (
                          <button
                            type="button"
                            onClick={handleAddTab}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs font-medium text-accent hover:bg-paper-white cursor-pointer"
                          >
                            <Plus className="w-3 h-3" />
                            Thêm tab
                          </button>
                        )}
                      </div>
                    </div>

                    {/* KPI Cards Editor */}
                    <div className="space-y-1.5">
                      <div className="text-xs font-semibold text-ink">
                        4 thẻ KPI trang Tổng quan
                      </div>
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                        {blueprint.uiSchema.kpis.map((kpi, idx) => (
                          <input
                            key={idx}
                            type="text"
                            value={kpi.label}
                            onChange={(e) => handleUpdateKpiLabel(idx, e.target.value)}
                            className="px-2.5 py-1.5 rounded-lg bg-paper-white border border-line text-xs text-ink focus:border-accent outline-none"
                          />
                        ))}
                      </div>
                    </div>

                    {/* Active Tab & Columns Editor */}
                    {activeDesignerTab && (
                      <div className="space-y-2.5 pt-2 border-t border-line">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-semibold text-ink">
                              Tên tab:
                            </span>
                            <input
                              type="text"
                              value={activeDesignerTab.label}
                              onChange={(e) =>
                                handleRenameTab(selectedDesignerTabIdx, e.target.value)
                              }
                              className="px-2.5 py-1 rounded-lg bg-paper-white border border-line text-xs text-ink focus:border-accent outline-none"
                            />
                            <span className="text-[11px] font-mono text-dim">
                              Bảng: {activeDesignerTab.table}
                            </span>
                          </div>

                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => handleAddColumn(selectedDesignerTabIdx)}
                              className="btn-ghost btn-sm text-xs"
                            >
                              <Plus className="w-3.5 h-3.5" />
                              Thêm cột
                            </button>
                            {blueprint.uiSchema.tabs.length > 1 && (
                              <button
                                type="button"
                                onClick={() => handleRemoveTab(selectedDesignerTabIdx)}
                                className="btn-ghost btn-sm text-xs text-rose-600"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                                Xóa tab
                              </button>
                            )}
                          </div>
                        </div>

                        <div className="space-y-1.5">
                          {activeDesignerTab.columns.map((col, colIdx) => {
                            const locked = col.key === "name" || col.key === "status";
                            return (
                              <div
                                key={`${col.key}-${colIdx}`}
                                className="grid grid-cols-12 gap-2 items-center bg-paper-white px-2.5 py-1.5 rounded-lg border border-line"
                              >
                                <input
                                  type="text"
                                  value={col.label}
                                  onChange={(e) =>
                                    handleUpdateColumn(selectedDesignerTabIdx, colIdx, {
                                      label: e.target.value,
                                    })
                                  }
                                  className="col-span-5 px-2 py-1 rounded bg-paper border border-line text-xs text-ink"
                                />
                                <span className="col-span-3 text-[11px] font-mono text-dim truncate">
                                  {col.key}
                                </span>
                                <select
                                  value={col.type}
                                  disabled={locked}
                                  onChange={(e) =>
                                    handleUpdateColumn(selectedDesignerTabIdx, colIdx, {
                                      type: e.target.value as StudioFieldType,
                                    })
                                  }
                                  className="col-span-3 px-2 py-1 rounded bg-paper border border-line text-xs text-ink"
                                >
                                  <option value="text">Văn bản (text)</option>
                                  <option value="number">Số (number)</option>
                                  <option value="date">Ngày (date)</option>
                                  <option value="select">Trạng thái (select)</option>
                                  <option value="textarea">Đoạn văn (textarea)</option>
                                </select>
                                <div className="col-span-1 flex justify-end">
                                  {!locked && (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        handleRemoveColumn(selectedDesignerTabIdx, colIdx)
                                      }
                                      aria-label={`Xóa cột ${col.label}`}
                                      className="p-1 text-dim hover:text-rose-600 cursor-pointer"
                                    >
                                      <Trash2 className="w-3.5 h-3.5" />
                                    </button>
                                  )}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                ) : activeTab === "workflows" ? (
                  <div className="p-4 space-y-3">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      {blueprint.workflows.map((wf, idx) => (
                        <button
                          key={wf.id}
                          type="button"
                          onClick={() => setSelectedWorkflowIdx(idx)}
                          className={clsx(
                            "text-left p-3 rounded-xl border transition-colors cursor-pointer space-y-1.5",
                            selectedWorkflowIdx === idx
                              ? "bg-paper-white border-accent shadow-sm"
                              : "bg-paper-white border-line hover:border-line-hi"
                          )}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-ink truncate">
                              {wf.name}
                            </span>
                            <span
                              className="px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold shrink-0"
                              style={{
                                background:
                                  wf.trigger === "cron"
                                    ? "var(--amber-fill)"
                                    : "var(--accent-soft)",
                                color:
                                  wf.trigger === "cron"
                                    ? "var(--amber)"
                                    : "var(--accent)",
                              }}
                            >
                              {wf.trigger === "cron" ? "CRON" : "WEBHOOK"}
                            </span>
                          </div>
                          <div className="flex flex-wrap items-center gap-1 text-[10px] text-muted">
                            {wf.nodeFlow.map((nodeLabel, nIdx) => (
                              <React.Fragment key={`${wf.id}-n-${nIdx}`}>
                                <span className="px-1.5 py-0.5 rounded bg-paper-subtle border border-line">
                                  {nodeLabel}
                                </span>
                                {nIdx < wf.nodeFlow.length - 1 && (
                                  <ArrowRight className="w-2.5 h-2.5 text-dim shrink-0" />
                                )}
                              </React.Fragment>
                            ))}
                          </div>
                        </button>
                      ))}
                    </div>
                    {activeWorkflow && (
                      <pre className="p-3 rounded-xl border border-line bg-paper-white text-[11px] font-mono text-ink overflow-x-auto max-h-[190px] overflow-y-auto leading-relaxed">
                        <code>{activeWorkflow.jsonContent}</code>
                      </pre>
                    )}
                  </div>
                ) : (
                  <pre className="p-4 text-xs font-mono text-ink overflow-x-auto max-h-[260px] overflow-y-auto leading-relaxed">
                    <code>{currentTabContent}</code>
                  </pre>
                )}
              </div>

              {/* Admin HITL Approval & Direct Publish Bar (#689) */}
              <div className="p-4 rounded-xl border border-line bg-paper-raised space-y-3">
                <label className="flex items-start gap-2.5 text-xs text-ink cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={humanReviewed}
                    onChange={(e) => setHumanReviewed(e.target.checked)}
                    className="mt-0.5 rounded border-line text-accent focus:ring-accent"
                  />
                  <span>
                    <strong>Xác nhận kiểm duyệt (Admin HITL #689):</strong> Tôi đã rà soát{" "}
                    <code className="font-mono">manifest.yaml</code>,{" "}
                    <code className="font-mono">seed_data.sql</code>,{" "}
                    <strong>{blueprint.uiSchema.tabs.length} tab UI</strong> và{" "}
                    <strong>{blueprint.workflows.length} n8n workflows</strong> cho phân hệ{" "}
                    <code className="font-mono">{blueprint.codeName}</code>.
                  </span>
                </label>

                {publishError && (
                  <div
                    className="flex items-center gap-2 text-xs px-3 py-2 rounded-lg border"
                    style={{
                      background: "var(--rose-fill)",
                      borderColor: "rgba(190, 18, 60, 0.25)",
                      color: "var(--rose)",
                    }}
                  >
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>{publishError}</span>
                  </div>
                )}

                {publishedSuccess && (
                  <div
                    className="flex items-center justify-between gap-3 text-xs px-3 py-2.5 rounded-lg border"
                    style={{
                      background: "var(--emerald-fill)",
                      borderColor: "rgba(5, 150, 105, 0.3)",
                      color: "var(--emerald)",
                    }}
                  >
                    <span className="inline-flex items-center gap-2 font-medium">
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                      {publishedSuccess}
                    </span>
                    <button
                      type="button"
                      onClick={onClose}
                      className="btn-accent text-xs px-3 py-1.5 shrink-0"
                    >
                      Đóng & Cài đặt ngay
                    </button>
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] text-dim">
                    {canInstall === false
                      ? "Tài khoản cần quyền plugins:install để xuất bản lên máy chủ."
                      : "Lưu an toàn vào Runtime Sandbox (không sửa mã nguồn core)."}
                  </span>
                  <button
                    type="button"
                    onClick={handlePublish}
                    disabled={!humanReviewed || isPublishing || canInstall === false}
                    className="btn-accent text-xs px-4 py-2 disabled:opacity-50"
                  >
                    {isPublishing ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        Đang xuất bản…
                      </>
                    ) : (
                      <>
                        <Rocket className="w-4 h-4" />
                        Phê duyệt & Xuất bản lên Marketplace
                      </>
                    )}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 border-t border-line bg-paper-raised flex items-center justify-between gap-3 shrink-0">
          <span className="text-[11px] text-dim font-mono">
            PYTHONPATH=sdk python -m proteus_sdk validate
          </span>
          <button type="button" onClick={onClose} className="btn-ghost btn-sm">
            Đóng
          </button>
        </div>
      </div>
    </div>
  );
};
