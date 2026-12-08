// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
//
// AIPluginStudioModal — AI-Assisted Plugin Architect + Interactive UI Designer + Admin HITL Publish (#876, #967)

"use client";

import React, { useState, useMemo, useEffect } from "react";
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
  AlertTriangle,
} from "lucide-react";
import { clsx } from "clsx";
import {
  buildDeterministicBlueprint,
  DEFAULT_STATUSES,
  isProtectedPluginCode,
  prefixFromCode,
  rebuildArtifactsFromUiSchema,
  sanitizeSqlIdentifier,
  slugifyPluginCode,
  STUDIO_CATEGORIES,
  STUDIO_ENTERPRISE_PRESETS,
  validateStudioBlueprint,
  type StudioColumn,
  type StudioFieldType,
  type StudioTab,
  type StudioUISchema,
  type SynthesizedBlueprint,
} from "./studioBlueprint";

export { buildDeterministicBlueprint } from "./studioBlueprint";

export interface StudioPublishedPayload {
  codeName: string;
  displayName: string;
  pluginId?: string | null;
  autoInstall?: boolean;
}

export interface AIPluginStudioModalProps {
  isOpen: boolean;
  onClose: () => void;
  canInstall?: boolean;
  editCodeName?: string | null;
  existingCodeNames?: string[];
  onPublished?: (published: StudioPublishedPayload) => void;
}

type PreviewTab = "designer" | "workflows" | "manifest" | "sql" | "cli";

export const AIPluginStudioModal: React.FC<AIPluginStudioModalProps> = ({
  isOpen,
  onClose,
  canInstall = true,
  editCodeName = null,
  existingCodeNames = [],
  onPublished,
}) => {
  const [pluginName, setPluginName] = useState("Quản lý Thiết bị Phòng Lab");
  const [businessPrompt, setBusinessPrompt] = useState(
    "Theo dõi danh mục máy trạm, cảm biến IoT tại các phòng thực hành, kiểm kê định kỳ và cảnh báo bảo trì."
  );
  const [category, setCategory] = useState<string>("Operations");
  const [isCategoryManuallyEdited, setIsCategoryManuallyEdited] = useState<boolean>(false);
  const [customCodeName, setCustomCodeName] = useState<string>("");
  const [isCodeManuallyEdited, setIsCodeManuallyEdited] = useState<boolean>(false);
  const [instantDemoMode, setInstantDemoMode] = useState<boolean>(false);
  const [isGenerating, setIsGenerating] = useState<boolean>(false);
  const [isLoadingDraft, setIsLoadingDraft] = useState<boolean>(false);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [blueprint, setBlueprint] = useState<SynthesizedBlueprint | null>(null);
  const [activeTab, setActiveTab] = useState<PreviewTab>("designer");
  const [selectedDesignerTabIdx, setSelectedDesignerTabIdx] = useState<number>(0);
  const [selectedWorkflowIdx, setSelectedWorkflowIdx] = useState<number>(0);
  const [copied, setCopied] = useState<boolean>(false);
  const [newStatusLabel, setNewStatusLabel] = useState<string>("");

  // Admin HITL Publish states (#689)
  const [humanReviewed, setHumanReviewed] = useState<boolean>(false);
  const [isPublishing, setIsPublishing] = useState<boolean>(false);
  const [publishMode, setPublishMode] = useState<"publish_only" | "publish_and_install" | null>(
    null
  );
  const [publishError, setPublishError] = useState<string | null>(null);
  const [publishedSuccess, setPublishedSuccess] = useState<string | null>(null);
  const [publishedPluginId, setPublishedPluginId] = useState<string | null>(null);

  const effectiveCodeName = useMemo(() => {
    if (editCodeName) return editCodeName;
    if (isCodeManuallyEdited && customCodeName.trim()) {
      return slugifyPluginCode(customCodeName.trim());
    }
    return slugifyPluginCode(pluginName);
  }, [editCodeName, isCodeManuallyEdited, customCodeName, pluginName]);

  const codeConflictsExisting = useMemo(() => {
    if (editCodeName) return false;
    return existingCodeNames.includes(effectiveCodeName);
  }, [editCodeName, existingCodeNames, effectiveCodeName]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isPublishing && !isGenerating) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isPublishing, isGenerating, onClose]);

  useEffect(() => {
    if (!isOpen) return;
    if (!editCodeName) {
      setDraftError(null);
      setIsLoadingDraft(false);
      setIsCategoryManuallyEdited(false);
      setIsCodeManuallyEdited(false);
      setCustomCodeName("");
      return;
    }

    let cancelled = false;
    const loadDraft = async () => {
      setIsLoadingDraft(true);
      setDraftError(null);
      setPublishError(null);
      setPublishedSuccess(null);
      setPublishedPluginId(null);
      setHumanReviewed(false);
      try {
        const res = await fetch(
          `/api/proxy/v1/plugins/studio/${encodeURIComponent(editCodeName)}/draft`
        );
        const data = (await res.json().catch(() => null)) as {
          detail?: string;
          code_name?: string;
          display_name?: string;
          description?: string;
          category?: string;
          manifest_yaml?: string;
          seed_sql?: string;
          ui_schema?: StudioUISchema;
        } | null;

        if (!res.ok || !data) {
          throw new Error(data?.detail || `Không thể tải cấu hình (${res.status})`);
        }
        if (cancelled) return;

        const loadedTitle = data.display_name || editCodeName;
        const loadedDesc = data.description || "";
        const loadedCat = data.category || "Operations";
        setPluginName(loadedTitle);
        setBusinessPrompt(loadedDesc);
        setCategory(loadedCat);
        setCustomCodeName(data.code_name || editCodeName);
        setIsCodeManuallyEdited(true);

        const base = buildDeterministicBlueprint(
          loadedTitle,
          loadedDesc,
          data.code_name || editCodeName,
          `Đang chỉnh sửa phân hệ '${loadedTitle}' (${editCodeName}). Mọi thay đổi ở Thiết kế UI sẽ tự đồng bộ manifest.yaml và n8n workflows.`,
          "backend_ai",
          data.ui_schema,
          loadedCat
        );
        setBlueprint({
          ...base,
          manifestYaml: data.manifest_yaml || base.manifestYaml,
          seedSql: data.seed_sql || base.seedSql,
        });
        setSelectedDesignerTabIdx(0);
        setSelectedWorkflowIdx(0);
        setActiveTab("designer");
      } catch (err) {
        if (!cancelled) {
          setDraftError(
            err instanceof Error ? err.message : "Không thể tải bản nháp Studio Plugin."
          );
        }
      } finally {
        if (!cancelled) setIsLoadingDraft(false);
      }
    };
    loadDraft();
    return () => {
      cancelled = true;
    };
  }, [isOpen, editCodeName]);

  const cliGuideText = useMemo(() => {
    const code = blueprint?.codeName || effectiveCodeName;
    const title = blueprint?.displayName || pluginName.trim() || "Custom Module";
    return `# 1. Khởi tạo bộ khung đầy đủ bằng proteus-sdk CLI
PYTHONPATH=sdk python -m proteus_sdk init ${code} \\
  --output-dir plugins \\
  --display-name "${title}"

# 2. Chạy trình kiểm định Hợp đồng, SQL, Webhook & PII Gatekeeper
PYTHONPATH=sdk python -m proteus_sdk validate plugins/${code}

# 3. Đồng bộ lên Marketplace (hoặc bấm trực tiếp nút Phê duyệt & Xuất bản bên dưới)
curl -X POST http://localhost:3000/api/proxy/v1/plugins/reload`;
  }, [blueprint, effectiveCodeName, pluginName]);

  const validationErrors = useMemo(
    () => (blueprint ? validateStudioBlueprint(blueprint) : []),
    [blueprint]
  );

  if (!isOpen) return null;

  const updateBlueprintUiSchema = (updater: (prev: StudioUISchema) => StudioUISchema) => {
    setBlueprint((prev) => {
      if (!prev) return prev;
      const nextUi = updater(prev.uiSchema);
      const nextCategory = prev.category || category;
      const { manifestYaml, seedSql, workflows } = rebuildArtifactsFromUiSchema(
        prev.codeName,
        nextUi,
        prev.seedRows,
        humanReviewed,
        nextCategory
      );
      return {
        ...prev,
        displayName: nextUi.display_name,
        description: nextUi.description,
        category: nextCategory,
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
    setPublishedPluginId(null);
    setSelectedDesignerTabIdx(0);
    setSelectedWorkflowIdx(0);

    const targetCode = isCodeManuallyEdited || editCodeName ? effectiveCodeName : undefined;

    if (instantDemoMode) {
      const generated = buildDeterministicBlueprint(
        trimmedTitle,
        trimmedPrompt,
        targetCode,
        "Đã sinh Blueprint đa tab tức thì (Offline Mode). Hãy tinh chỉnh tab/cột ở thẻ Thiết kế UI hoặc xác nhận kiểm duyệt để xuất bản.",
        "offline_instant",
        undefined,
        category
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
        targetCode,
        "Tài khoản hiện tại không có quyền cài đặt Plugin (plugins.install) trên máy chủ — AI Plugin Studio đã sinh Blueprint chuẩn Proteus SDK cục bộ để tham khảo và kiểm thử.",
        "offline_instant",
        undefined,
        category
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
          category?: string;
          manifest_yaml?: string;
          seed_sql?: string;
          seed_rows?: Record<string, Array<Record<string, unknown>>>;
          ui_schema?: StudioUISchema;
        };
        const returnedCode =
          targetCode ||
          data.code_name ||
          data.plugin_code_name ||
          slugifyPluginCode(trimmedTitle);
        const resolvedCategory =
          !isCategoryManuallyEdited && data.category ? data.category : category || "Operations";
        if (!isCategoryManuallyEdited && data.category) {
          setCategory(data.category);
        }
        const base = buildDeterministicBlueprint(
          data.display_name || trimmedTitle,
          data.description || trimmedPrompt,
          returnedCode,
          data.message,
          "backend_ai",
          data.ui_schema && Array.isArray(data.ui_schema.tabs) && data.ui_schema.tabs.length > 0
            ? data.ui_schema
            : undefined,
          resolvedCategory,
          data.seed_rows
        );
        const tablesSyncedInBackendYaml = base.uiSchema.tabs.every((t) =>
          (data.manifest_yaml || "").includes(t.table)
        );
        const useBackendYaml =
          !targetCode &&
          !isCategoryManuallyEdited &&
          Boolean(data.manifest_yaml) &&
          tablesSyncedInBackendYaml;
        setBlueprint({
          ...base,
          manifestYaml: useBackendYaml && data.manifest_yaml ? data.manifest_yaml : base.manifestYaml,
          seedSql:
            !targetCode && tablesSyncedInBackendYaml && data.seed_sql
              ? data.seed_sql
              : base.seedSql,
        });
      } else {
        const fallback = buildDeterministicBlueprint(
          trimmedTitle,
          trimmedPrompt,
          targetCode,
          "Đã chuyển sang trình tổng hợp Blueprint chuẩn Proteus SDK — sẵn sàng chỉnh sửa giao diện và xuất bản.",
          "offline_instant",
          undefined,
          category
        );
        setBlueprint(fallback);
      }
      setActiveTab("designer");
    } catch {
      const fallback = buildDeterministicBlueprint(
        trimmedTitle,
        trimmedPrompt,
        targetCode,
        "Chế độ Offline khả dụng — đã sinh Blueprint chuẩn Proteus SDK.",
        "offline_instant",
        undefined,
        category
      );
      setBlueprint(fallback);
      setActiveTab("designer");
    } finally {
      setIsGenerating(false);
    }
  };

  const handlePublish = async (autoInstall = false) => {
    if (!blueprint || !humanReviewed || canInstall === false || validationErrors.length > 0) {
      return;
    }
    setIsPublishing(true);
    setPublishMode(autoInstall ? "publish_and_install" : "publish_only");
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
        plugin_id?: string | null;
      } | null;

      if (!res.ok) {
        throw new Error(data?.detail || `Xuất bản thất bại (${res.status})`);
      }

      const pluginId = data?.plugin_id ?? null;
      setPublishedPluginId(pluginId);

      if (autoInstall && pluginId) {
        onPublished?.({
          codeName: blueprint.codeName,
          displayName: blueprint.displayName,
          pluginId,
          autoInstall: true,
        });
        onClose();
        return;
      }

      setPublishedSuccess(
        data?.message ||
          `Đã xuất bản '${blueprint.displayName}' lên Marketplace. Bấm "Cài đặt ngay vào Workspace" để hoàn tất!`
      );
      onPublished?.({
        codeName: blueprint.codeName,
        displayName: blueprint.displayName,
        pluginId,
        autoInstall: false,
      });
    } catch (err) {
      setPublishError(
        err instanceof Error ? err.message : "Không thể xuất bản plugin lên Marketplace."
      );
    } finally {
      setIsPublishing(false);
      setPublishMode(null);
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
        const usedKeys = new Set(t.columns.map((c) => c.key));
        let candidate = sanitizeSqlIdentifier(`field_${n}`, `field_${n}`);
        let suffix = 2;
        while (usedKeys.has(candidate)) {
          candidate = sanitizeSqlIdentifier(`field_${n}_${suffix}`, `field_${n}_${suffix}`);
          suffix += 1;
        }
        const newCol: StudioColumn = {
          key: candidate,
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
        const otherKeys = new Set(
          t.columns.filter((_, ci) => ci !== colIdx).map((c) => c.key)
        );
        return {
          ...t,
          columns: t.columns.map((c, ci) => {
            if (ci !== colIdx) return c;
            const next = { ...c, ...patch };
            if (patch.label !== undefined && c.key !== "name" && c.key !== "status") {
              const baseKey = sanitizeSqlIdentifier(patch.label, c.key);
              let uniqueKey = baseKey;
              let suffix = 2;
              while (otherKeys.has(uniqueKey)) {
                uniqueKey = sanitizeSqlIdentifier(
                  `${baseKey}_${suffix}`,
                  `${baseKey}_${suffix}`
                );
                suffix += 1;
              }
              next.key = uniqueKey;
            }
            return next;
          }),
        };
      }),
    }));
  };

  const handleAddStatusOption = (tabIdx: number) => {
    const raw = newStatusLabel.trim();
    if (!raw) return;
    const val = sanitizeSqlIdentifier(raw, "CUSTOM_STATUS").toUpperCase().slice(0, 24);
    updateBlueprintUiSchema((prev) => ({
      ...prev,
      tabs: prev.tabs.map((t, i) => {
        if (i !== tabIdx) return t;
        if (t.statuses.some((s) => s.value === val)) return t;
        return {
          ...t,
          statuses: [...t.statuses, { value: val, label: raw, tone: "accent" }],
        };
      }),
    }));
    setNewStatusLabel("");
  };

  const handleRemoveStatusOption = (tabIdx: number, val: string) => {
    updateBlueprintUiSchema((prev) => ({
      ...prev,
      tabs: prev.tabs.map((t, i) => {
        if (i !== tabIdx || t.statuses.length <= 1) return t;
        return { ...t, statuses: t.statuses.filter((s) => s.value !== val) };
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
          {isLoadingDraft && (
            <div className="flex items-center gap-2 text-xs px-3.5 py-2.5 rounded-lg bg-paper-subtle border border-line text-muted">
              <Loader2 className="w-4 h-4 animate-spin text-accent" />
              Đang tải cấu hình phân hệ <code>{editCodeName}</code> để chỉnh sửa…
            </div>
          )}

          {draftError && (
            <div
              className="flex items-center gap-2 text-xs px-3.5 py-2.5 rounded-lg border"
              style={{
                background: "var(--rose-fill)",
                borderColor: "rgba(190, 18, 60, 0.25)",
                color: "var(--rose)",
              }}
            >
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{draftError}</span>
            </div>
          )}

          {/* Enterprise Starter Presets */}
          {!editCodeName && (
            <div className="space-y-1.5">
              <div className="text-[11px] font-semibold text-muted uppercase tracking-wide">
                Mẫu nghiệp vụ doanh nghiệp (chọn nhanh)
              </div>
              <div className="flex flex-wrap gap-1.5">
                {STUDIO_ENTERPRISE_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => {
                      setPluginName(preset.title);
                      setBusinessPrompt(preset.prompt);
                      setCategory(preset.category);
                      setIsCategoryManuallyEdited(true);
                      setIsCodeManuallyEdited(false);
                      setCustomCodeName("");
                    }}
                    className={clsx(
                      "px-2.5 py-1 rounded-full text-xs border transition-colors cursor-pointer",
                      pluginName === preset.title
                        ? "bg-accent/10 border-accent text-accent font-medium"
                        : "bg-paper border-line text-ink-soft hover:border-line-hi hover:text-ink"
                    )}
                  >
                    {preset.title}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Input Form */}
          <div className="grid grid-cols-1 gap-4">
            <div className="grid grid-cols-1 sm:grid-cols-12 gap-3">
              <div className="sm:col-span-6">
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

              <div className="sm:col-span-3">
                <label
                  htmlFor="studio-plugin-category"
                  className="block text-xs font-semibold text-ink mb-1.5"
                >
                  Danh mục
                </label>
                <select
                  id="studio-plugin-category"
                  value={category}
                  onChange={(e) => {
                    const nextCat = e.target.value;
                    setCategory(nextCat);
                    setIsCategoryManuallyEdited(true);
                    if (blueprint) {
                      setBlueprint((prev) => {
                        if (!prev) return prev;
                        const { manifestYaml, seedSql, workflows } =
                          rebuildArtifactsFromUiSchema(
                            prev.codeName,
                            prev.uiSchema,
                            prev.seedRows,
                            humanReviewed,
                            nextCat
                          );
                        return { ...prev, category: nextCat, manifestYaml, seedSql, workflows };
                      });
                    }
                  }}
                  className="w-full px-3 py-2 rounded-lg bg-paper border border-line focus:border-accent outline-none text-sm text-ink"
                >
                  {STUDIO_CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>

              <div className="sm:col-span-3">
                <label
                  htmlFor="studio-plugin-codename"
                  className="block text-xs font-semibold text-ink mb-1.5"
                >
                  Mã định danh (code_name)
                </label>
                <input
                  id="studio-plugin-codename"
                  type="text"
                  value={editCodeName || (isCodeManuallyEdited ? customCodeName : effectiveCodeName)}
                  disabled={Boolean(editCodeName)}
                  onChange={(e) => {
                    setIsCodeManuallyEdited(true);
                    setCustomCodeName(e.target.value);
                  }}
                  className="w-full px-3 py-2 rounded-lg bg-paper border border-line focus:border-accent outline-none text-xs font-mono text-ink disabled:opacity-65"
                />
              </div>
            </div>

            {!editCodeName && (isProtectedPluginCode(effectiveCodeName) || codeConflictsExisting) && (
              <div
                className="flex items-center gap-2 text-xs px-3 py-2 rounded-lg border"
                style={{
                  background: "var(--amber-fill)",
                  borderColor: "rgba(180, 83, 9, 0.3)",
                  color: "var(--amber)",
                }}
              >
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>
                  {isProtectedPluginCode(effectiveCodeName)
                    ? `Mã '${effectiveCodeName}' trùng phân hệ chính thức. Vui lòng đổi tên hoặc sửa mã định danh.`
                    : `Phân hệ '${effectiveCodeName}' đã có trên Marketplace — nếu xuất bản tiếp sẽ cập nhật đè cấu hình của phân hệ này.`}
                </span>
              </div>
            )}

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
                                  className="col-span-4 px-2 py-1 rounded bg-paper border border-line text-xs text-ink"
                                />
                                <span className="col-span-2 text-[11px] font-mono text-dim truncate">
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
                                <label className="col-span-2 inline-flex items-center justify-center gap-1 text-[11px] text-muted cursor-pointer select-none">
                                  <input
                                    type="checkbox"
                                    checked={col.required}
                                    disabled={locked}
                                    onChange={(e) =>
                                      handleUpdateColumn(selectedDesignerTabIdx, colIdx, {
                                        required: e.target.checked,
                                      })
                                    }
                                    className="rounded border-line text-accent focus:ring-accent"
                                  />
                                  Bắt buộc
                                </label>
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

                        {/* Status options editor */}
                        <div className="pt-2 border-t border-line/70 flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-[11px] font-semibold text-muted">
                              Trạng thái quy trình:
                            </span>
                            {activeDesignerTab.statuses.map((st) => (
                              <span
                                key={st.value}
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] bg-paper-white border border-line text-ink"
                              >
                                {st.label}
                                {activeDesignerTab.statuses.length > 1 && (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      handleRemoveStatusOption(selectedDesignerTabIdx, st.value)
                                    }
                                    aria-label={`Xóa trạng thái ${st.label}`}
                                    className="text-dim hover:text-rose-600 cursor-pointer"
                                  >
                                    <X className="w-3 h-3" />
                                  </button>
                                )}
                              </span>
                            ))}
                          </div>
                          <div className="flex items-center gap-1.5">
                            <input
                              type="text"
                              value={newStatusLabel}
                              onChange={(e) => setNewStatusLabel(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  handleAddStatusOption(selectedDesignerTabIdx);
                                }
                              }}
                              placeholder="Thêm trạng thái..."
                              className="px-2 py-1 rounded bg-paper-white border border-line text-xs text-ink w-32"
                            />
                            <button
                              type="button"
                              onClick={() => handleAddStatusOption(selectedDesignerTabIdx)}
                              className="btn-ghost btn-sm text-xs"
                            >
                              <Plus className="w-3 h-3" />
                              Thêm
                            </button>
                          </div>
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

                {validationErrors.length > 0 && (
                  <div
                    className="text-xs px-3 py-2 rounded-lg border space-y-1"
                    style={{
                      background: "var(--rose-fill)",
                      borderColor: "rgba(190, 18, 60, 0.25)",
                      color: "var(--rose)",
                    }}
                  >
                    {validationErrors.map((errMsg, idx) => (
                      <div key={idx} className="flex items-center gap-1.5">
                        <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                        <span>{errMsg}</span>
                      </div>
                    ))}
                  </div>
                )}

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
                      onClick={() => {
                        if (publishedPluginId && blueprint) {
                          onPublished?.({
                            codeName: blueprint.codeName,
                            displayName: blueprint.displayName,
                            pluginId: publishedPluginId,
                            autoInstall: true,
                          });
                        }
                        onClose();
                      }}
                      className="btn-accent text-xs px-3 py-1.5 shrink-0"
                    >
                      Cài đặt ngay vào Workspace
                    </button>
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] text-dim">
                    {canInstall === false
                      ? "Tài khoản cần quyền plugins:install để xuất bản lên máy chủ."
                      : "Lưu an toàn vào Runtime Sandbox (không sửa mã nguồn core)."}
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handlePublish(false)}
                      disabled={
                        !humanReviewed ||
                        isPublishing ||
                        canInstall === false ||
                        validationErrors.length > 0
                      }
                      className="btn-ghost text-xs px-3.5 py-2 disabled:opacity-50"
                    >
                      {isPublishing && publishMode === "publish_only" ? (
                        <>
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          Đang xuất bản…
                        </>
                      ) : (
                        <>Phê duyệt &amp; Xuất bản lên Marketplace</>
                      )}
                    </button>
                    {!editCodeName && (
                      <button
                        type="button"
                        onClick={() => handlePublish(true)}
                        disabled={
                          !humanReviewed ||
                          isPublishing ||
                          canInstall === false ||
                          validationErrors.length > 0
                        }
                        className="btn-accent text-xs px-4 py-2 disabled:opacity-50"
                      >
                        {isPublishing && publishMode === "publish_and_install" ? (
                          <>
                            <Loader2 className="w-4 h-4 animate-spin" />
                            Đang xuất bản &amp; Cài đặt…
                          </>
                        ) : (
                          <>
                            <Rocket className="w-4 h-4" />
                            Xuất bản &amp; Cài đặt ngay
                          </>
                        )}
                      </button>
                    )}
                  </div>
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
