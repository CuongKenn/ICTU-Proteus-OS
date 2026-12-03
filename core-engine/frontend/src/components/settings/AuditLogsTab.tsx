// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  ScrollText,
  Download,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  Copy,
  Check,
  Search,
} from "lucide-react";
import api, { extractErrorMessage } from "@/lib/api";
import { Button } from "@/components/ui/Button";

export interface AuditLogEntry {
  id: string | null;
  tenant_id: string | null;
  user_id: string | null;
  actor_type: string | null;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  payload: Record<string, unknown> | null;
  result: Record<string, unknown> | null;
  status: string | null;
  ip_address: string | null;
  created_at: string | null;
}

interface ExportEnvelope {
  filename: string;
  format: "json" | "csv";
  record_count: number;
  sha256: string;
  generated_at: string;
  content: string;
}

const ACTION_CHIPS = [
  { label: "Tất cả", value: "" },
  { label: "OFFBOARD", value: "OFFBOARD" },
  { label: "DSAR", value: "DSAR" },
  { label: "POKA_YOKE", value: "POKA_YOKE" },
  { label: "EXPORT", value: "EXPORT" },
];

export const AuditLogsTab: React.FC = () => {
  const [items, setItems] = useState<AuditLogEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [actionFilter, setActionFilter] = useState("");
  const [actorId, setActorId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [selectedEntry, setSelectedEntry] = useState<AuditLogEntry | null>(null);

  const [exporting, setExporting] = useState(false);
  const [exportResult, setExportResult] = useState<ExportEnvelope | null>(null);
  const [copiedSha, setCopiedSha] = useState(false);

  const buildQueryParams = useCallback(
    (extra?: Record<string, string>) => {
      const params: Record<string, string> = {};
      if (actionFilter.trim()) params.action = actionFilter.trim();
      if (actorId.trim()) params.actor_id = actorId.trim();
      if (statusFilter.trim()) params.status = statusFilter.trim();
      if (dateFrom.trim()) params.date_from = dateFrom.trim();
      if (dateTo.trim()) params.date_to = dateTo.trim();
      return { ...params, ...(extra || {}) };
    },
    [actionFilter, actorId, statusFilter, dateFrom, dateTo]
  );

  const loadLogs = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.get<{
        items: AuditLogEntry[];
        total: number;
      }>("/v1/audit-logs", { params: buildQueryParams({ limit: "50", offset: "0" }) });
      setItems(Array.isArray(res.data?.items) ? res.data.items : []);
      setTotal(Number(res.data?.total || 0));
    } catch (err) {
      setError(extractErrorMessage(err, "Không thể tải nhật ký kiểm toán."));
    } finally {
      setLoading(false);
    }
  }, [buildQueryParams]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  const handleExport = async (format: "json" | "csv") => {
    try {
      setExporting(true);
      setError(null);
      const res = await api.get<ExportEnvelope>("/v1/audit-logs/export", {
        params: buildQueryParams({ format, envelope: "true", limit: "1000" }),
      });
      const env = res.data;
      setExportResult(env);
      if (typeof window !== "undefined" && typeof URL.createObjectURL === "function") {
        const blob = new Blob([env.content], {
          type: format === "csv" ? "text/csv;charset=utf-8" : "application/json",
        });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = env.filename;
        a.click();
        URL.revokeObjectURL(url);
      }
    } catch (err) {
      setError(extractErrorMessage(err, "Không thể xuất biên bản kiểm toán."));
    } finally {
      setExporting(false);
    }
  };

  const handleCopySha = async () => {
    if (!exportResult?.sha256 || typeof navigator === "undefined" || !navigator.clipboard) {
      return;
    }
    await navigator.clipboard.writeText(exportResult.sha256);
    setCopiedSha(true);
    setTimeout(() => setCopiedSha(false), 2000);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-4">
        <div>
          <h2 className="text-lg font-heading font-semibold text-ink flex items-center gap-2">
            <ScrollText className="w-5 h-5 text-accent" />
            Nhật ký Kiểm toán &amp; Biên bản Tuân thủ (SHA-256)
          </h2>
          <p className="text-sm text-muted mt-1">
            Tra cứu dấu vết thao tác quan trọng (Cắt quyền 1 chạm, DSAR NĐ 13/2023, Poka-Yoke, Export) và xuất biên bản có chữ ký băm toàn vẹn.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            onClick={() => handleExport("csv")}
            disabled={exporting}
          >
            <Download className="w-4 h-4 mr-1.5" />
            Xuất CSV (SHA-256)
          </Button>
          <Button
            type="button"
            onClick={() => handleExport("json")}
            disabled={exporting}
          >
            <Download className="w-4 h-4 mr-1.5" />
            Xuất JSON (SHA-256)
          </Button>
        </div>
      </div>

      {exportResult && (
        <div
          data-testid="audit-export-checksum"
          className="rounded-xl border border-success/30 bg-success/10 p-4 space-y-2"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-success">
              <CheckCircle2 className="w-4 h-4" />
              Đã tạo biên bản kiểm toán ({exportResult.record_count} bản ghi)
            </span>
            <span className="font-mono text-xs text-muted">{exportResult.filename}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-ink">SHA-256:</span>
            <code className="rounded bg-paper px-2 py-1 font-mono text-ink border border-line break-all">
              {exportResult.sha256}
            </code>
            <button
              type="button"
              onClick={handleCopySha}
              className="inline-flex items-center gap-1 rounded border border-line bg-paper px-2 py-1 text-ink hover:border-line-hi cursor-pointer"
            >
              {copiedSha ? <Check className="w-3.5 h-3.5 text-success" /> : <Copy className="w-3.5 h-3.5" />}
              {copiedSha ? "Đã chép" : "Chép SHA-256"}
            </button>
          </div>
        </div>
      )}

      <div className="space-y-3 rounded-xl border border-line bg-paper p-4">
        <div className="flex flex-wrap items-center gap-1.5">
          {ACTION_CHIPS.map((chip) => {
            const active = actionFilter === chip.value;
            return (
              <button
                key={chip.label}
                type="button"
                onClick={() => setActionFilter(chip.value)}
                className={`rounded-full px-3 py-1 text-xs font-medium border cursor-pointer transition-colors ${
                  active
                    ? "bg-accent text-white border-accent"
                    : "bg-panel text-muted border-line hover:text-ink"
                }`}
              >
                {chip.label}
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-dim absolute left-2.5 top-2.5" />
            <input
              type="text"
              placeholder="Tìm hành động..."
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              className="w-full rounded-lg border border-line bg-panel pl-8 pr-2.5 py-1.5 text-xs text-ink"
            />
          </div>
          <input
            type="text"
            placeholder="Actor UUID (tùy chọn)"
            value={actorId}
            onChange={(e) => setActorId(e.target.value)}
            className="w-full rounded-lg border border-line bg-panel px-2.5 py-1.5 text-xs font-mono text-ink"
          />
          <select
            aria-label="Trạng thái"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="w-full rounded-lg border border-line bg-panel px-2.5 py-1.5 text-xs text-ink"
          >
            <option value="">Mọi trạng thái</option>
            <option value="success">success</option>
            <option value="error">error</option>
            <option value="denied">denied</option>
          </select>
          <input
            type="date"
            aria-label="Từ ngày"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="w-full rounded-lg border border-line bg-panel px-2.5 py-1.5 text-xs text-ink"
          />
          <div className="flex gap-2">
            <input
              type="date"
              aria-label="Đến ngày"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="w-full rounded-lg border border-line bg-panel px-2.5 py-1.5 text-xs text-ink"
            />
            <Button type="button" variant="secondary" onClick={loadLogs} title="Làm mới">
              <RefreshCw className="w-3.5 h-3.5" />
            </Button>
          </div>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-error/30 bg-error/10 p-3 text-sm text-error">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="rounded-xl border border-line overflow-hidden">
        <div className="px-4 py-2.5 bg-paper border-b border-line flex items-center justify-between text-xs text-muted">
          <span>
            Tổng bản ghi khớp bộ lọc: <strong className="text-ink">{total}</strong>
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-paper border-b border-line text-dim">
              <tr>
                <th className="py-2.5 px-3">Thời gian</th>
                <th className="py-2.5 px-3">Hành động</th>
                <th className="py-2.5 px-3">Tác nhân</th>
                <th className="py-2.5 px-3">Tài nguyên</th>
                <th className="py-2.5 px-3">Trạng thái</th>
                <th className="py-2.5 px-3">IP</th>
                <th className="py-2.5 px-3 text-right">Chi tiết</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line-soft">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-muted">
                    Đang tải nhật ký kiểm toán...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-muted">
                    Chưa có bản ghi Audit Log phù hợp điều kiện lọc.
                  </td>
                </tr>
              ) : (
                items.map((item, idx) => (
                  <tr key={item.id || `${item.action}-${idx}`} className="hover:bg-paper/60">
                    <td className="py-2 px-3 whitespace-nowrap font-mono text-[11px] text-muted">
                      {item.created_at ? new Date(item.created_at).toLocaleString("vi-VN") : "—"}
                    </td>
                    <td className="py-2 px-3 font-mono font-semibold text-ink">
                      {item.action}
                    </td>
                    <td className="py-2 px-3 text-muted">
                      <span className="font-medium text-ink">{item.actor_type || "user"}</span>
                      {item.user_id && (
                        <div className="font-mono text-[10px] text-dim">
                          {item.user_id.slice(0, 8)}…
                        </div>
                      )}
                    </td>
                    <td className="py-2 px-3 font-mono text-[11px] text-muted">
                      {item.resource_type || "—"}
                    </td>
                    <td className="py-2 px-3">
                      <span
                        className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          item.status === "success"
                            ? "bg-success/10 text-success"
                            : "bg-error/10 text-error"
                        }`}
                      >
                        {item.status || "success"}
                      </span>
                    </td>
                    <td className="py-2 px-3 font-mono text-[11px] text-dim">
                      {item.ip_address || "—"}
                    </td>
                    <td className="py-2 px-3 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedEntry(item)}
                        className="text-accent hover:underline cursor-pointer"
                      >
                        Xem JSON
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selectedEntry && (
        <div className="rounded-xl border border-line bg-paper p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-ink font-mono">
              Chi tiết Audit Log: {selectedEntry.action}
            </span>
            <button
              type="button"
              onClick={() => setSelectedEntry(null)}
              className="text-xs text-muted hover:text-ink cursor-pointer"
            >
              Đóng
            </button>
          </div>
          <pre className="max-h-56 overflow-auto rounded-lg border border-line bg-panel p-3 text-[11px] font-mono text-ink">
            {JSON.stringify(
              { payload: selectedEntry.payload, result: selectedEntry.result },
              null,
              2
            )}
          </pre>
        </div>
      )}
    </div>
  );
};
