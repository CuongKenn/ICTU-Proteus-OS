// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useCallback, useEffect, useState } from "react";
import { clsx } from "clsx";
import { Bot, Check, Pencil, Plus, RefreshCw, ShieldCheck, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/Button";
import api, { extractErrorMessage } from "@/lib/api";

export const ACTIVE_AI_TEMPLATE_STORAGE_KEY = "proteus.activeAiTemplateId";

export interface AIAgentTemplateItem {
  id: string;
  tenant_id: string;
  slug: string;
  name: string;
  description?: string | null;
  system_prompt: string;
  collection_ids: string[];
  allowed_actions: string[];
  is_default: boolean;
  is_active: boolean;
}

interface TemplateFormState {
  slug: string;
  name: string;
  description: string;
  system_prompt: string;
  allowed_actions: string;
  collection_ids: string;
  is_default: boolean;
}

const EMPTY_FORM: TemplateFormState = {
  slug: "",
  name: "",
  description: "",
  system_prompt: "",
  allowed_actions: "core.chat.reply, core.knowledge.search",
  collection_ids: "",
  is_default: false,
};

function parseCsvList(raw: string): string[] {
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export const AITemplatesTab: React.FC = () => {
  const [templates, setTemplates] = useState<AIAgentTemplateItem[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [showForm, setShowForm] = useState<boolean>(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<TemplateFormState>(EMPTY_FORM);

  const readStoredActiveId = (): string | null => {
    if (typeof window === "undefined") return null;
    try {
      return window.localStorage.getItem(ACTIVE_AI_TEMPLATE_STORAGE_KEY);
    } catch {
      return null;
    }
  };

  const persistActiveId = (id: string) => {
    setActiveId(id);
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(ACTIVE_AI_TEMPLATE_STORAGE_KEY, id);
      } catch {
        // Bỏ qua nếu trình duyệt chặn localStorage
      }
    }
    setNotice("Đã lưu lựa chọn trợ lý AI mặc định cho phiên làm việc.");
  };

  const loadTemplates = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get<AIAgentTemplateItem[]>("/v1/ai/templates");
      const list = Array.isArray(res.data) ? res.data : [];
      setTemplates(list);

      const stored = readStoredActiveId();
      if (stored && list.some((t) => t.id === stored)) {
        setActiveId(stored);
      } else {
        const defaultItem = list.find((t) => t.is_default) ?? list[0] ?? null;
        if (defaultItem) {
          setActiveId(defaultItem.id);
        }
      }
    } catch (err) {
      setError(extractErrorMessage(err, "Không thể tải danh sách AI Agent Templates."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadTemplates();
  }, [loadTemplates]);

  const openCreateForm = () => {
    setEditingId(null);
    setForm(EMPTY_FORM);
    setShowForm(true);
    setError(null);
    setNotice(null);
  };

  const openEditForm = (item: AIAgentTemplateItem) => {
    setEditingId(item.id);
    setForm({
      slug: item.slug,
      name: item.name,
      description: item.description ?? "",
      system_prompt: item.system_prompt,
      allowed_actions: (item.allowed_actions || []).join(", "),
      collection_ids: (item.collection_ids || []).join(", "),
      is_default: Boolean(item.is_default),
    });
    setShowForm(true);
    setError(null);
    setNotice(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);

    const payload = {
      slug: form.slug.trim().toLowerCase(),
      name: form.name.trim(),
      description: form.description.trim() || null,
      system_prompt: form.system_prompt.trim(),
      allowed_actions: parseCsvList(form.allowed_actions),
      collection_ids: parseCsvList(form.collection_ids),
      is_default: form.is_default,
    };

    try {
      if (editingId) {
        const res = await api.patch<AIAgentTemplateItem>(`/v1/ai/templates/${editingId}`, payload);
        setTemplates((prev) => prev.map((t) => (t.id === editingId ? res.data : t)));
        setNotice(`Đã cập nhật template "${res.data.name}".`);
      } else {
        const res = await api.post<AIAgentTemplateItem>("/v1/ai/templates", payload);
        setTemplates((prev) => [...prev, res.data]);
        setNotice(`Đã tạo template "${res.data.name}".`);
      }
      setShowForm(false);
      setEditingId(null);
      setForm(EMPTY_FORM);
    } catch (err) {
      setError(extractErrorMessage(err, "Lưu AI Agent Template thất bại."));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (item: AIAgentTemplateItem) => {
    setError(null);
    setNotice(null);
    try {
      await api.delete(`/v1/ai/templates/${item.id}`);
      setTemplates((prev) => prev.filter((t) => t.id !== item.id));
      if (activeId === item.id) {
        setActiveId(null);
        if (typeof window !== "undefined") {
          try {
            window.localStorage.removeItem(ACTIVE_AI_TEMPLATE_STORAGE_KEY);
          } catch {
            // ignore
          }
        }
      }
      setNotice(`Đã xóa template "${item.name}".`);
    } catch (err) {
      setError(extractErrorMessage(err, "Không thể xóa AI Agent Template."));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-lg font-heading font-semibold text-ink flex items-center gap-2">
            <Bot className="w-5 h-5 text-accent" />
            Trợ lý AI theo Vai trò (Gems / Templates)
          </h2>
          <p className="text-sm text-muted mt-1">
            Đóng gói system prompt, nguồn tri thức RAG và giới hạn action DX-DSL cho từng nhóm
            nghiệp vụ.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            onClick={() => void loadTemplates()}
            disabled={loading}
          >
            <RefreshCw className={clsx("w-4 h-4 mr-1.5", loading && "animate-spin")} />
            Tải lại
          </Button>
          <Button type="button" variant="accent" onClick={openCreateForm}>
            <Plus className="w-4 h-4 mr-1.5" />
            Tạo template
          </Button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-400"
        >
          {error}
        </div>
      )}

      {notice && (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-400"
        >
          {notice}
        </div>
      )}

      {showForm && (
        <form
          onSubmit={handleSubmit}
          className="rounded-xl border border-line-hi bg-surface-2/60 p-5 space-y-4"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-ink">
              {editingId ? "Chỉnh sửa AI Template" : "Tạo AI Template mới"}
            </h3>
            <button
              type="button"
              aria-label="Đóng biểu mẫu"
              onClick={() => setShowForm(false)}
              className="text-muted hover:text-ink"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <label className="block space-y-1 text-xs">
              <span className="font-medium text-muted">Tên template</span>
              <input
                required
                type="text"
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                placeholder="VD: Trợ lý CSKH Pro"
                className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
              />
            </label>
            <label className="block space-y-1 text-xs">
              <span className="font-medium text-muted">Slug định danh</span>
              <input
                required
                type="text"
                value={form.slug}
                onChange={(e) => setForm((f) => ({ ...f, slug: e.target.value }))}
                placeholder="vd: cskh-pro"
                className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
              />
            </label>
          </div>

          <label className="block space-y-1 text-xs">
            <span className="font-medium text-muted">Mô tả ngắn</span>
            <input
              type="text"
              value={form.description}
              onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
              placeholder="Vai trò và phạm vi hỗ trợ của trợ lý"
              className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
            />
          </label>

          <label className="block space-y-1 text-xs">
            <span className="font-medium text-muted">System Prompt</span>
            <textarea
              required
              rows={3}
              value={form.system_prompt}
              onChange={(e) => setForm((f) => ({ ...f, system_prompt: e.target.value }))}
              placeholder="Nhập chỉ dẫn hành vi & nguyên tắc trả lời cho trợ lý..."
              className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
            />
          </label>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <label className="block space-y-1 text-xs">
              <span className="font-medium text-muted">Allowed Actions (cách nhau dấu phẩy)</span>
              <input
                type="text"
                value={form.allowed_actions}
                onChange={(e) => setForm((f) => ({ ...f, allowed_actions: e.target.value }))}
                placeholder="core.chat.reply, core.knowledge.search"
                className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
              />
            </label>
            <label className="block space-y-1 text-xs">
              <span className="font-medium text-muted">RAG Collection IDs (tùy chọn)</span>
              <input
                type="text"
                value={form.collection_ids}
                onChange={(e) => setForm((f) => ({ ...f, collection_ids: e.target.value }))}
                placeholder="col-cskh, col-faq"
                className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
              />
            </label>
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setShowForm(false)}>
              Hủy
            </Button>
            <Button type="submit" variant="accent" isLoading={saving}>
              {editingId ? "Cập nhật" : "Lưu template"}
            </Button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="py-12 text-center text-sm text-muted">Đang tải AI Agent Templates...</div>
      ) : templates.length === 0 ? (
        <div className="py-12 text-center text-sm text-muted border border-dashed border-line rounded-xl">
          Chưa có AI Template nào cho tổ chức này.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {templates.map((tpl) => {
            const isSelected = activeId === tpl.id;
            return (
              <div
                key={tpl.id}
                className={clsx(
                  "rounded-xl border p-4 transition-colors",
                  isSelected
                    ? "border-accent bg-accent/5"
                    : "border-line bg-surface-2/40 hover:border-line-hi"
                )}
              >
                <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-semibold text-ink">{tpl.name}</h3>
                      <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-surface border border-line text-muted">
                        {tpl.slug}
                      </span>
                      {tpl.is_default && (
                        <span className="text-[11px] px-2 py-0.5 rounded bg-sky-500/10 text-sky-400 border border-sky-500/20">
                          Mặc định hệ thống
                        </span>
                      )}
                      {isSelected && (
                        <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                          <Check className="w-3 h-3" /> Đang chọn
                        </span>
                      )}
                    </div>
                    {tpl.description && <p className="text-xs text-muted">{tpl.description}</p>}
                    <p className="text-xs text-dim line-clamp-2 italic">“{tpl.system_prompt}”</p>
                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      <ShieldCheck className="w-3.5 h-3.5 text-muted" />
                      {(tpl.allowed_actions || []).map((act) => (
                        <span
                          key={act}
                          className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-surface text-muted border border-line"
                        >
                          {act}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      type="button"
                      variant={isSelected ? "secondary" : "primary"}
                      onClick={() => persistActiveId(tpl.id)}
                    >
                      {isSelected ? "Đang sử dụng" : "Chọn dùng"}
                    </Button>
                    <button
                      type="button"
                      aria-label={`Sửa ${tpl.name}`}
                      onClick={() => openEditForm(tpl)}
                      className="p-2 rounded-lg border border-line hover:bg-surface text-muted hover:text-ink"
                    >
                      <Pencil className="w-4 h-4" />
                    </button>
                    <button
                      type="button"
                      aria-label={`Xóa ${tpl.name}`}
                      onClick={() => void handleDelete(tpl)}
                      className="p-2 rounded-lg border border-line hover:bg-red-500/10 text-muted hover:text-red-400"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
