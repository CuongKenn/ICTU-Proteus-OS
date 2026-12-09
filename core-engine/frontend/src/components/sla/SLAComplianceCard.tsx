// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  RefreshCw,
  ShieldAlert,
  Timer,
  X,
} from "lucide-react";

export interface PluginSLABucket {
  plugin_code: string;
  display_name: string;
  business_hours_only: boolean;
  rules_count: number;
  on_track: number;
  warning: number;
  breached: number;
  resolved: number;
  resolved_late?: number;
  total: number;
  compliance_pct: number | null;
}

export interface SLAAlertItem {
  id: string;
  plugin_code: string;
  plugin_display_name?: string;
  table_name: string;
  record_id: string;
  record_label?: string;
  priority: string | null;
  status: string;
  elapsed_hours: number;
  resolve_hours: number;
  pct: number;
  due_at: string | null;
  escalate_to_role?: string | null;
  business_hours_only?: boolean;
}

export interface SLAComplianceData {
  tenant_id: string;
  overall_compliance_pct: number | null;
  last_scanned_at?: string | null;
  totals: {
    tracked: number;
    on_track: number;
    warning: number;
    breached: number;
    resolved: number;
    resolved_late?: number;
  };
  by_plugin: PluginSLABucket[];
  recent_alerts?: SLAAlertItem[];
}

export interface SLAScanSummary {
  plugins_scanned: number;
  checked: number;
  on_track: number;
  warnings: number;
  breached: number;
  resolved: number;
  resolved_late?: number;
  pruned?: number;
  alerts_sent: number;
  scanned_at?: string;
}

interface SLAComplianceCardProps {
  isAdmin?: boolean;
}

function formatViDateTime(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  const timePart = d.toLocaleTimeString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  const datePart = d.toLocaleDateString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
  });
  return `${timePart} ${datePart}`;
}

export function SLAComplianceCard({ isAdmin = false }: SLAComplianceCardProps) {
  const router = useRouter();
  const [data, setData] = useState<SLAComplianceData | null>(null);
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [lastScanBanner, setLastScanBanner] = useState<SLAScanSummary | null>(null);
  const [showIdlePlugins, setShowIdlePlugins] = useState(false);

  const loadCompliance = useCallback(async () => {
    if (typeof fetch !== "function") {
      setLoading(false);
      return;
    }
    try {
      const res = await fetch("/api/proxy/v1/sla/compliance", {
        credentials: "include",
      });
      if (!res || !res.ok) return;
      const json = (await res.json()) as SLAComplianceData;
      if (json && json.totals && Array.isArray(json.by_plugin)) {
        setData(json);
      }
    } catch {
      // ignore in offline/test
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCompliance();
  }, [loadCompliance]);

  useEffect(() => {
    if (!lastScanBanner) return;
    const timer = window.setTimeout(() => {
      setLastScanBanner(null);
    }, 8000);
    return () => window.clearTimeout(timer);
  }, [lastScanBanner]);

  const handleScanNow = async () => {
    if (typeof fetch !== "function" || scanning) return;
    setScanning(true);
    try {
      const res = await fetch("/api/proxy/v1/sla/scan", {
        method: "POST",
        credentials: "include",
      });
      if (res && res.ok) {
        const json = await res.json();
        if (json?.scan) {
          setLastScanBanner(json.scan as SLAScanSummary);
        }
        if (json?.compliance) {
          setData(json.compliance as SLAComplianceData);
        } else {
          await loadCompliance();
        }
      }
    } finally {
      setScanning(false);
    }
  };

  const recentAlerts = useMemo(() => {
    const items = [...(data?.recent_alerts ?? [])];
    items.sort((a, b) => {
      const rankA = a.status.toUpperCase() === "BREACHED" ? 0 : 1;
      const rankB = b.status.toUpperCase() === "BREACHED" ? 0 : 1;
      if (rankA !== rankB) return rankA - rankB;
      if (b.pct !== a.pct) return b.pct - a.pct;
      return b.elapsed_hours - a.elapsed_hours;
    });
    return items;
  }, [data?.recent_alerts]);

  const { activePlugins, idlePlugins } = useMemo(() => {
    const buckets = data?.by_plugin ?? [];
    const active: PluginSLABucket[] = [];
    const idle: PluginSLABucket[] = [];
    for (const item of buckets) {
      if (item.total > 0) active.push(item);
      else idle.push(item);
    }
    active.sort((a, b) => {
      const violA = a.breached + (a.resolved_late ?? 0);
      const violB = b.breached + (b.resolved_late ?? 0);
      if (violB !== violA) return violB - violA;
      if (b.warning !== a.warning) return b.warning - a.warning;
      if (b.total !== a.total) return b.total - a.total;
      return a.display_name.localeCompare(b.display_name, "vi");
    });
    idle.sort((a, b) => a.display_name.localeCompare(b.display_name, "vi"));
    return { activePlugins: active, idlePlugins: idle };
  }, [data?.by_plugin]);

  if (loading || !data) {
    return null;
  }

  const hasPlugins = data.by_plugin.length > 0;
  if (!hasPlugins && data.totals.tracked === 0) {
    return null;
  }

  const hasTrackedRecords =
    data.overall_compliance_pct !== null && data.totals.tracked > 0;
  const resolvedLateCount = data.totals.resolved_late ?? 0;
  const okTotal = data.totals.on_track + data.totals.resolved;
  const violationTotal = data.totals.breached + resolvedLateCount;
  const lastScannedLabel = formatViDateTime(data.last_scanned_at);

  return (
    <section className="space-y-3.5" aria-label="Giám sát tuân thủ SLA">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Timer className="w-4 h-4 text-accent" />
          <h2 className="text-sm font-heading font-semibold text-ink">
            Giám sát SLA
          </h2>
          <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-paper-subtle border border-line text-muted tabular-nums">
            {data.by_plugin.length} phân hệ
          </span>
          {hasTrackedRecords && data.overall_compliance_pct !== null ? (
            <span
              className="px-2 py-0.5 rounded-full text-xs font-semibold tabular-nums"
              style={{
                background:
                  data.overall_compliance_pct >= 90
                    ? "rgba(16, 185, 129, 0.14)"
                    : data.overall_compliance_pct >= 75
                    ? "rgba(245, 158, 11, 0.14)"
                    : "rgba(239, 68, 68, 0.14)",
                color:
                  data.overall_compliance_pct >= 90
                    ? "var(--emerald)"
                    : data.overall_compliance_pct >= 75
                    ? "var(--amber)"
                    : "var(--rose)",
              }}
            >
              {data.overall_compliance_pct.toFixed(1)}% Đúng hạn
            </span>
          ) : (
            <span className="px-2 py-0.5 rounded-full text-xs font-medium bg-paper-subtle text-dim border border-line">
              Chưa có dữ liệu
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <span className="inline-flex items-center gap-1 text-dim tabular-nums">
            <Clock className="w-3.5 h-3.5" />
            Quét lần cuối: {lastScannedLabel ?? "Chưa quét"}
          </span>
          {isAdmin && (
            <button
              type="button"
              onClick={() => void handleScanNow()}
              disabled={scanning}
              className="btn-ghost btn-sm"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${scanning ? "animate-spin" : ""}`}
              />
              {scanning ? "Đang quét..." : "Quét SLA"}
            </button>
          )}
        </div>
      </div>

      {/* Scan Result Banner */}
      {lastScanBanner && (
        <div
          role="status"
          className="flex items-center justify-between gap-2 rounded-xl border border-line bg-paper-subtle px-3.5 py-2 text-xs text-ink"
        >
          <span className="tabular-nums">
            Đã quét <b>{lastScanBanner.plugins_scanned}</b> phân hệ ·{" "}
            <b>{lastScanBanner.checked}</b> hồ sơ mở ·{" "}
            <b>{lastScanBanner.warnings}</b> cảnh báo ·{" "}
            <b>{lastScanBanner.breached}</b> vi phạm
            {(lastScanBanner.pruned ?? 0) > 0
              ? ` · dọn ${lastScanBanner.pruned} bản ghi cũ`
              : ""}
          </span>
          <button
            type="button"
            onClick={() => setLastScanBanner(null)}
            aria-label="Đóng thông báo quét SLA"
            className="text-dim hover:text-ink p-0.5 rounded cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      <div className="card relative overflow-hidden p-5 space-y-4">
        {/* Top Semantic Health Bar */}
        <div
          className="absolute inset-x-0 top-0 h-1"
          style={{
            background: !hasTrackedRecords
              ? "linear-gradient(90deg, #2563eb 0%, #06b6d4 100%)"
              : (data.overall_compliance_pct ?? 0) >= 90
              ? "linear-gradient(90deg, #10b981 0%, #06b6d4 100%)"
              : (data.overall_compliance_pct ?? 0) >= 75
              ? "linear-gradient(90deg, #f59e0b 0%, #10b981 100%)"
              : "linear-gradient(90deg, #ef4444 0%, #f59e0b 100%)",
          }}
        />

        {/* Overall SLA Health Distribution Bar */}
        {hasTrackedRecords && data.totals.tracked > 0 && (
          <div className="rounded-xl border border-line bg-paper-subtle/60 px-3.5 py-2.5 space-y-1.5">
            <div className="flex items-center justify-between text-[11.5px]">
              <span className="font-semibold text-ink-soft">
                Phân bổ sức khỏe SLA toàn hệ thống
              </span>
              <span className="text-dim tabular-nums">
                {okTotal} đạt chuẩn / {data.totals.tracked} hồ sơ giám sát
              </span>
            </div>
            <div className="h-2 w-full rounded-full bg-paper overflow-hidden flex border border-line/60">
              {okTotal > 0 && (
                <div
                  className="h-full transition-all"
                  style={{
                    width: `${(okTotal / Math.max(data.totals.tracked, 1)) * 100}%`,
                    background: "var(--emerald)",
                  }}
                />
              )}
              {data.totals.warning > 0 && (
                <div
                  className="h-full transition-all"
                  style={{
                    width: `${(data.totals.warning / Math.max(data.totals.tracked, 1)) * 100}%`,
                    background: "var(--amber)",
                  }}
                />
              )}
              {violationTotal > 0 && (
                <div
                  className="h-full transition-all"
                  style={{
                    width: `${(violationTotal / Math.max(data.totals.tracked, 1)) * 100}%`,
                    background: "var(--rose)",
                  }}
                />
              )}
            </div>
          </div>
        )}

        {/* Elevated 4-item KPI Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-3.5 py-3 flex items-center justify-between gap-2">
            <div>
              <div className="text-[11.5px] font-medium text-muted">Trong hạn</div>
              <div
                className="text-xl font-heading font-bold tabular-nums mt-0.5"
                style={{ color: "var(--emerald)" }}
              >
                {okTotal}
              </div>
            </div>
            <div className="w-9 h-9 rounded-xl bg-emerald-500/15 flex items-center justify-center shrink-0">
              <CheckCircle2
                className="w-4 h-4"
                style={{ color: "var(--emerald)" }}
              />
            </div>
          </div>

          <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 px-3.5 py-3 flex items-center justify-between gap-2">
            <div>
              <div className="text-[11.5px] font-medium text-muted">Sắp hết hạn</div>
              <div
                className="text-xl font-heading font-bold tabular-nums mt-0.5"
                style={{ color: "var(--amber)" }}
              >
                {data.totals.warning}
              </div>
            </div>
            <div className="w-9 h-9 rounded-xl bg-amber-500/15 flex items-center justify-center shrink-0">
              <AlertTriangle
                className="w-4 h-4"
                style={{ color: "var(--amber)" }}
              />
            </div>
          </div>

          <div className="rounded-xl border border-rose-500/20 bg-rose-500/5 px-3.5 py-3 flex items-center justify-between gap-2">
            <div>
              <div className="text-[11.5px] font-medium text-muted">Vi phạm / Trễ hạn</div>
              <div
                className="text-xl font-heading font-bold tabular-nums mt-0.5"
                style={{ color: "var(--rose)" }}
              >
                {violationTotal}
              </div>
            </div>
            <div className="w-9 h-9 rounded-xl bg-rose-500/15 flex items-center justify-center shrink-0">
              <ShieldAlert
                className="w-4 h-4"
                style={{ color: "var(--rose)" }}
              />
            </div>
          </div>

          <div className="rounded-xl border border-line bg-paper-subtle/70 px-3.5 py-3 flex items-center justify-between gap-2">
            <div>
              <div className="text-[11.5px] font-medium text-muted">Tổng theo dõi</div>
              <div className="text-xl font-heading font-bold text-ink tabular-nums mt-0.5">
                {data.totals.tracked}
              </div>
            </div>
            <div className="w-9 h-9 rounded-xl bg-accent-soft flex items-center justify-center shrink-0">
              <Timer className="w-4 h-4 text-accent" />
            </div>
          </div>
        </div>

        {/* Actionable "Cần xử lý ngay" Block */}
        {recentAlerts.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-ink flex items-center gap-1.5">
                <AlertTriangle
                  className="w-3.5 h-3.5"
                  style={{ color: "var(--rose)" }}
                />
                Cần xử lý ngay ({recentAlerts.length})
              </span>
              <span className="text-[11px] text-dim">
                Ưu tiên hồ sơ quá hạn &amp; sắp chạm hạn
              </span>
            </div>

            <div className="divide-y divide-line rounded-xl border border-line bg-paper overflow-hidden">
              {recentAlerts.map((alert) => {
                const isBreached = alert.status.toUpperCase() === "BREACHED";
                const accentColor = isBreached
                  ? "var(--rose)"
                  : "var(--amber)";
                const barBg = isBreached
                  ? "rgba(239, 68, 68, 0.12)"
                  : "rgba(245, 158, 11, 0.14)";
                const progressPct = Math.max(0, Math.min(100, alert.pct));
                const dueLabel = formatViDateTime(alert.due_at);
                const recordTitle =
                  alert.record_label || `#${alert.record_id.slice(0, 8)}`;

                return (
                  <div
                    key={alert.id}
                    className="p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-paper-subtle/50 transition-colors"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className="px-2 py-0.5 rounded-full text-[11px] font-semibold"
                          style={{ background: barBg, color: accentColor }}
                        >
                          {isBreached ? "Quá hạn" : "Sắp hạn"}
                        </span>
                        {alert.priority && (
                          <span className="px-1.5 py-0.5 rounded text-[11px] font-mono font-medium bg-paper-subtle border border-line text-muted">
                            {alert.priority}
                          </span>
                        )}
                        <span className="text-xs font-medium text-ink truncate">
                          {recordTitle}
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-dim tabular-nums">
                        <span>
                          {alert.plugin_display_name || alert.plugin_code}
                        </span>
                        <span>
                          {alert.elapsed_hours.toFixed(1)}h /{" "}
                          {alert.resolve_hours}h · {alert.pct}%
                        </span>
                        {dueLabel && <span>Hạn: {dueLabel}</span>}
                      </div>

                      <div className="h-1.5 w-full max-w-md rounded-full bg-paper-subtle overflow-hidden">
                        <div
                          className="h-full rounded-full transition-all"
                          style={{
                            width: `${progressPct}%`,
                            background: accentColor,
                          }}
                        />
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() =>
                        router.push(`/plugins/${alert.plugin_code}`)
                      }
                      className="btn-ghost btn-sm shrink-0 self-start sm:self-center"
                    >
                      <span>Xử lý</span>
                      <ArrowUpRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Prioritized Active Plugins */}
        {activePlugins.length > 0 && (
          <div className="space-y-1.5">
            {activePlugins.map((item) => {
              const total = Math.max(item.total, 1);
              const okCount = item.on_track + item.resolved;
              const violCount = item.breached + (item.resolved_late ?? 0);
              const okWidth = (okCount / total) * 100;
              const warnWidth = (item.warning / total) * 100;
              const breachWidth = Math.max(0, 100 - okWidth - warnWidth);

              return (
                <div
                  key={item.plugin_code}
                  className="space-y-1.5 p-2 rounded-xl hover:bg-paper-subtle/60 transition-colors"
                >
                  <div className="flex flex-wrap items-center justify-between text-xs gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        router.push(`/plugins/${item.plugin_code}`)
                      }
                      className="font-medium text-ink hover:text-accent hover:underline cursor-pointer text-left"
                    >
                      {item.display_name}
                    </button>
                    <div className="flex items-center gap-3 text-dim tabular-nums">
                      <span>
                        {okCount} trong hạn · {item.warning} sắp hạn ·{" "}
                        {violCount} vi phạm
                      </span>
                      <span className="font-semibold text-ink text-right">
                        {item.compliance_pct !== null
                          ? `${item.compliance_pct.toFixed(0)}% đúng hạn`
                          : "—"}
                      </span>
                    </div>
                  </div>

                  <div className="h-2.5 w-full rounded-full bg-paper-subtle overflow-hidden flex">
                    {okWidth > 0 && (
                      <div
                        className="h-full transition-all"
                        style={{
                          width: `${okWidth}%`,
                          background: "var(--emerald)",
                        }}
                      />
                    )}
                    {warnWidth > 0 && (
                      <div
                        className="h-full transition-all"
                        style={{
                          width: `${warnWidth}%`,
                          background: "var(--amber)",
                        }}
                      />
                    )}
                    {breachWidth > 0 && (
                      <div
                        className="h-full transition-all"
                        style={{
                          width: `${breachWidth}%`,
                          background: "var(--rose)",
                        }}
                      />
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Collapsible Idle Plugins */}
        {idlePlugins.length > 0 && (
          <div className="border-t border-line pt-2.5">
            <button
              type="button"
              onClick={() => setShowIdlePlugins((prev) => !prev)}
              className="w-full flex items-center justify-between text-xs text-muted hover:text-ink py-1 px-2 rounded-lg hover:bg-paper-subtle/60 transition-colors cursor-pointer"
            >
              <span>{idlePlugins.length} phân hệ chưa có hồ sơ mở</span>
              {showIdlePlugins ? (
                <ChevronUp className="w-3.5 h-3.5" />
              ) : (
                <ChevronDown className="w-3.5 h-3.5" />
              )}
            </button>

            {showIdlePlugins && (
              <div className="mt-1.5 space-y-1 pl-2">
                {idlePlugins.map((item) => (
                  <div
                    key={item.plugin_code}
                    className="flex items-center justify-between text-xs py-1 px-2 rounded-lg hover:bg-paper-subtle/50"
                  >
                    <button
                      type="button"
                      onClick={() =>
                        router.push(`/plugins/${item.plugin_code}`)
                      }
                      className="text-muted hover:text-ink hover:underline cursor-pointer text-left"
                    >
                      {item.display_name}
                    </button>
                    <div className="flex items-center gap-3 text-[11px] text-dim tabular-nums">
                      <span>
                        {item.rules_count} quy tắc ·{" "}
                        {item.business_hours_only ? "Giờ hành chính" : "24/7"}
                      </span>
                      <span className="font-medium text-dim w-6 text-right">
                        —
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
