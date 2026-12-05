// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, CheckCircle2, RefreshCw, ShieldAlert, Timer } from "lucide-react";

export interface PluginSLABucket {
  plugin_code: string;
  display_name: string;
  business_hours_only: boolean;
  rules_count: number;
  on_track: number;
  warning: number;
  breached: number;
  resolved: number;
  total: number;
  compliance_pct: number;
}

export interface SLAComplianceData {
  tenant_id: string;
  overall_compliance_pct: number;
  totals: {
    tracked: number;
    on_track: number;
    warning: number;
    breached: number;
    resolved: number;
  };
  by_plugin: PluginSLABucket[];
}

interface SLAComplianceCardProps {
  isAdmin?: boolean;
}

export function SLAComplianceCard({ isAdmin = false }: SLAComplianceCardProps) {
  const router = useRouter();
  const [data, setData] = useState<SLAComplianceData | null>(null);
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);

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
      if (json && typeof json.overall_compliance_pct === "number") {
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
        if (json?.compliance) {
          setData(json.compliance);
        } else {
          await loadCompliance();
        }
      }
    } finally {
      setScanning(false);
    }
  };

  if (loading || !data) {
    return null;
  }

  const hasPlugins = data.by_plugin.length > 0;
  if (!hasPlugins && data.totals.tracked === 0) {
    return null;
  }

  return (
    <section className="space-y-3.5" aria-label="Giám sát tuân thủ SLA">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Timer className="w-4 h-4 text-accent" />
          <h2 className="text-sm font-heading font-semibold text-ink">
            Tuân thủ SLA (9/9 Plugin Watchdog)
          </h2>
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
        </div>

        <div className="flex items-center gap-3 text-xs">
          <span className="inline-flex items-center gap-1 text-muted tabular-nums">
            <CheckCircle2 className="w-3.5 h-3.5" style={{ color: "var(--emerald)" }} />
            Đúng hạn: <b>{data.totals.on_track + data.totals.resolved}</b>
          </span>
          <span className="inline-flex items-center gap-1 text-muted tabular-nums">
            <AlertTriangle className="w-3.5 h-3.5" style={{ color: "var(--amber)" }} />
            Cảnh báo: <b>{data.totals.warning}</b>
          </span>
          <span className="inline-flex items-center gap-1 text-muted tabular-nums">
            <ShieldAlert className="w-3.5 h-3.5" style={{ color: "var(--rose)" }} />
            Vi phạm: <b>{data.totals.breached}</b>
          </span>
          {isAdmin && (
            <button
              type="button"
              onClick={() => void handleScanNow()}
              disabled={scanning}
              className="btn-ghost btn-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${scanning ? "animate-spin" : ""}`} />
              {scanning ? "Đang quét..." : "Quét SLA"}
            </button>
          )}
        </div>
      </div>

      <div className="card p-4 space-y-1.5">
        {data.by_plugin.map((item) => {
          const total = Math.max(item.total, 1);
          const okPct = Math.round(((item.on_track + item.resolved) / total) * 100);
          const warnPct = Math.round((item.warning / total) * 100);
          const breachPct = Math.max(0, 100 - okPct - warnPct);

          return (
            <div key={item.plugin_code} className="space-y-1.5 p-2 rounded-xl hover:bg-paper-subtle/60 transition-colors">
              <div className="flex items-center justify-between text-xs gap-2">
                <button
                  type="button"
                  onClick={() => router.push(`/plugins/${item.plugin_code}`)}
                  className="font-medium text-ink hover:text-accent hover:underline cursor-pointer text-left"
                >
                  {item.display_name}
                </button>
                <div className="flex items-center gap-3 text-dim tabular-nums">
                  <span>
                    {item.total > 0
                      ? `${item.on_track + item.resolved}/${item.total} đạt · ${item.warning} cảnh báo · ${item.breached} vi phạm`
                      : `${item.rules_count} quy tắc SLA (chưa có hồ sơ mở)`}
                  </span>
                  <span className="font-semibold text-ink w-12 text-right">
                    {item.compliance_pct.toFixed(0)}%
                  </span>
                </div>
              </div>
              <div className="h-2.5 w-full rounded-full bg-paper-subtle overflow-hidden flex">
                {item.total === 0 ? (
                  <div
                    className="h-full transition-all"
                    style={{ width: "100%", background: "var(--emerald)", opacity: 0.35 }}
                  />
                ) : (
                  <>
                    {okPct > 0 && (
                      <div
                        className="h-full transition-all"
                        style={{ width: `${okPct}%`, background: "var(--emerald)" }}
                      />
                    )}
                    {warnPct > 0 && (
                      <div
                        className="h-full transition-all"
                        style={{ width: `${warnPct}%`, background: "var(--amber)" }}
                      />
                    )}
                    {breachPct > 0 && (
                      <div
                        className="h-full transition-all"
                        style={{ width: `${breachPct}%`, background: "var(--rose)" }}
                      />
                    )}
                  </>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
