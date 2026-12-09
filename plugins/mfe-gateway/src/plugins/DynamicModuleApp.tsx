// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Dynamic Module Renderer — Enterprise Swiss Slate MFE shell cho mọi Plugin do AI Plugin Studio sinh ra.
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Clock,
  Columns3,
  Download,
  ExternalLink,
  Layers,
  Plus,
  RefreshCw,
  Table2,
  Wallet,
} from 'lucide-react';
import {
  ChartEmptyState,
  DeadlineBadge,
  DonutStatusChart,
  MetricKpiCard,
  ProgressCell,
  TrendBarAreaChart,
  evaluateDeadline,
  formatCompactNumber,
  resolveStatusColor,
  type DonutDatum,
  type KpiTone,
} from '@shared/charts';
import {
  evaluatePokaYoke,
  getValidTargetStates,
  usePokaYokeProcess,
} from '@shared/pokaYoke';

export interface DynamicStatusOption {
  value: string;
  label: string;
  tone: 'accent' | 'success' | 'warning' | 'danger' | 'muted';
}

export interface DynamicColumn {
  key: string;
  label: string;
  type: 'text' | 'number' | 'date' | 'select' | 'textarea';
  required?: boolean;
  placeholder?: string;
}

export interface DynamicTab {
  id: string;
  label: string;
  table: string;
  singular: string;
  search_placeholder?: string;
  status_field: string;
  statuses: DynamicStatusOption[];
  columns: DynamicColumn[];
}

export interface DynamicKpi {
  label: string;
  table: string;
  agg: 'count' | 'count_status' | 'sum';
  status?: string;
  field?: string;
  sub?: string;
}

export interface DynamicUISchema {
  code_name: string;
  display_name: string;
  description: string;
  source?: string;
  kpis: DynamicKpi[];
  tabs: DynamicTab[];
}

type RecordRow = Record<string, unknown> & { id: string };

const TONE_COLOR: Record<DynamicStatusOption['tone'], string> = {
  accent: 'var(--mfe-accent)',
  success: 'var(--mfe-success)',
  warning: 'var(--mfe-warning)',
  danger: 'var(--mfe-danger)',
  muted: 'var(--mfe-dim)',
};

function bffBase(): string {
  const { protocol, hostname, port } = window.location;
  const portSuffix = port ? `:${port}` : '';
  if (hostname.startsWith('plugins.')) {
    return `${protocol}//${hostname.slice('plugins.'.length)}${portSuffix}/api/proxy`;
  }
  if (hostname === 'localhost' || hostname === '127.0.0.1') {
    return `http://localhost:${port || '3000'}/api/proxy`;
  }
  return `${protocol}//${hostname}${portSuffix}/api/proxy`;
}

function trackBusy(delta: number): void {
  try {
    const w = window as unknown as { __mfeBusy?: number };
    const next = Math.max(0, (w.__mfeBusy ?? 0) + delta);
    w.__mfeBusy = next;
    window.dispatchEvent(new CustomEvent('mfe-busy', { detail: next }));
  } catch {
    /* ignore */
  }
}

async function apiRequest<T>(method: string, path: string, body?: unknown): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 30000);
  trackBusy(1);
  try {
    const res = await fetch(`${bffBase()}${path}`, {
      method,
      credentials: 'include',
      headers: {
        Accept: 'application/json',
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: ctrl.signal,
    });
    if (res.status === 204) return undefined as unknown as T;
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      const detail =
        (data && typeof data === 'object' && 'detail' in data && String(data.detail)) ||
        `Lỗi API (${res.status})`;
      throw new Error(detail);
    }
    return data as T;
  } finally {
    clearTimeout(timer);
    trackBusy(-1);
  }
}

const IconSearch = () => (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <circle cx="11" cy="11" r="8" />
    <path d="m21 21-4.3-4.3" />
  </svg>
);

const IconClose = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M18 6 6 18" />
    <path d="m6 6 12 12" />
  </svg>
);

const IconArrowLeft = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M19 12H5" />
    <path d="m12 19-7-7 7-7" />
  </svg>
);

/* ── Smart Column Semantic Detectors ─────────────────────── */
function isStatusCol(col: DynamicColumn, statusField: string): boolean {
  return (
    col.key === statusField ||
    col.key === 'status' ||
    col.key.endsWith('_status') ||
    col.key === 'trang_thai'
  );
}

function isProgressCol(col: DynamicColumn): boolean {
  return /^(progress|completion_rate|tien_do)$/i.test(col.key) || /_(pct|percent)$/i.test(col.key);
}

function isMoneyCol(col: DynamicColumn): boolean {
  if (col.type !== 'number' && !/amount|value|budget|price|cost|salary|gia_tri|ngan_sach|chi_phi|thanh_tien/i.test(col.key)) {
    return false;
  }
  if (/(_id|_count|_qty|quantity|days|hours|rating|pct|percent)$/i.test(col.key)) return false;
  return /amount|value|budget|price|cost|salary|contract_value|total_amount|estimated_cost|gia_tri|ngan_sach|chi_phi|thanh_tien/i.test(
    col.key,
  );
}

function isDeadlineCol(col: DynamicColumn): boolean {
  return /(expiry_date|due_date|end_date|deadline|next_due|ngay_het_han|han_hoan_thanh|han_xu_ly)/i.test(
    col.key,
  );
}

function isDateCol(col: DynamicColumn): boolean {
  return col.type === 'date' || /(_date|_at)$/i.test(col.key) || col.key.startsWith('ngay_');
}

function isCategoryCol(col: DynamicColumn, statusField: string): boolean {
  if (col.key === statusField || col.type === 'number' || col.type === 'date' || col.type === 'textarea') {
    return false;
  }
  return (
    col.type === 'select' ||
    /(type|category|partner_type|department|dept|priority|muc_do|loai|phong_ban|nhom)/i.test(col.key)
  );
}

function isCompletedStatus(statusVal: unknown): boolean {
  const s = String(statusVal ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toUpperCase()
    .trim();
  return /^(DONE|COMPLETED|CLOSED|PAID|APPROVED|FINISHED|HOAN_THANH|DA_DUYET|DA_THANH_TOAN|DA_HOAN_THANH)$/.test(
    s,
  );
}

function formatCellValue(val: unknown, col: DynamicColumn): string {
  if (val === null || val === undefined || val === '') return '—';
  if (isMoneyCol(col)) {
    const n = Number(val);
    return Number.isFinite(n) ? `${new Intl.NumberFormat('vi-VN').format(Math.round(n))} đ` : String(val);
  }
  if (col.type === 'number') {
    const n = Number(val);
    return Number.isFinite(n) ? new Intl.NumberFormat('vi-VN').format(n) : String(val);
  }
  if (isDateCol(col)) {
    const s = String(val);
    return s.length >= 10 ? s.slice(0, 10) : s;
  }
  return String(val);
}

function renderSmartCell(
  row: RecordRow,
  col: DynamicColumn,
  tab: DynamicTab,
): React.ReactNode {
  const val = row[col.key];
  if (isProgressCol(col)) {
    return <ProgressCell value={val as number | string | null | undefined} />;
  }
  if (isDeadlineCol(col)) {
    return (
      <DeadlineBadge
        date={val as string | null | undefined}
        completed={isCompletedStatus(row[tab.status_field])}
      />
    );
  }
  if (isMoneyCol(col)) {
    const num = Number(val);
    if (!Number.isFinite(num)) return formatCellValue(val, col);
    return (
      <span style={{ fontVariantNumeric: 'tabular-nums', fontWeight: 600 }}>
        {new Intl.NumberFormat('vi-VN').format(Math.round(num))} đ
      </span>
    );
  }
  return formatCellValue(val, col);
}

function StatusBadge({ value, statuses }: { value: unknown; statuses: DynamicStatusOption[] }) {
  const key = String(value ?? 'ACTIVE');
  const found = statuses.find((s) => s.value === key);
  const color = found ? TONE_COLOR[found.tone] : resolveStatusColor(key);
  return (
    <span className="mfe-badge mfe-pill-nowrap" style={{ color }}>
      <span className="mfe-badge-dot" />
      {found?.label || key}
    </span>
  );
}

function inferKpiVisual(
  label: string,
  idx: number,
  numericValue: number,
  agg?: DynamicKpi['agg'],
): { icon: React.ReactNode; tone: KpiTone; alert: boolean } {
  const norm = label.toLowerCase();
  if (agg === 'sum' || /giá trị|doanh thu|ngân sách|chi phí|tổng tiền/.test(norm)) {
    return { icon: <Wallet size={16} />, tone: 'violet', alert: false };
  }
  if (/quá hạn|hết hạn|rủi ro|cảnh báo|vi phạm|từ chối/.test(norm)) {
    return { icon: <AlertTriangle size={16} />, tone: 'danger', alert: numericValue > 0 };
  }
  if (/chờ|đang xử lý|bảo trì|sắp/.test(norm)) {
    return { icon: <Clock size={16} />, tone: 'warning', alert: numericValue > 0 };
  }
  if (/hoàn thành|đã duyệt|hiệu lực|hoạt động|đang mở|sẵn sàng/.test(norm)) {
    return { icon: <CheckCircle2 size={16} />, tone: 'success', alert: false };
  }
  const cycleTones: KpiTone[] = ['accent', 'success', 'warning', 'violet'];
  const tone = cycleTones[idx % cycleTones.length];
  return {
    icon: idx === 0 ? <Layers size={16} /> : <Activity size={16} />,
    tone,
    alert: false,
  };
}

export function DynamicModuleApp(props: {
  codeName: string;
  subPath: string;
  navigate: (sub: string) => void;
  onBack: () => void;
}) {
  const [schema, setSchema] = useState<DynamicUISchema | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusFilterHint, setStatusFilterHint] = useState<{ tabId: string; status: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    apiRequest<DynamicUISchema>('GET', `/v1/plugins/${encodeURIComponent(props.codeName)}/ui-schema`)
      .then((res) => {
        if (!cancelled) setSchema(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Không tải được giao diện phân hệ.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [props.codeName]);

  const route = (props.subPath || '').replace(/^\/+|\/+$/g, '');

  const handleOpenTab = useCallback(
    (tabId: string, statusKey?: string) => {
      if (statusKey) {
        setStatusFilterHint({ tabId, status: statusKey });
      } else {
        setStatusFilterHint(null);
      }
      props.navigate(`/${tabId}`);
    },
    [props],
  );

  if (loading) {
    return (
      <div className="mfe-module-shell">
        <div className="mfe-skeleton" style={{ height: 112, marginBottom: '1.25rem' }} />
        <div className="mfe-kpi-grid">
          <div className="mfe-skeleton" style={{ height: 112 }} />
          <div className="mfe-skeleton" style={{ height: 112 }} />
          <div className="mfe-skeleton" style={{ height: 112 }} />
          <div className="mfe-skeleton" style={{ height: 112 }} />
        </div>
      </div>
    );
  }

  if (error || !schema) {
    return (
      <div style={{ padding: '4rem 1.25rem', textAlign: 'center', color: 'var(--mfe-text)' }}>
        <h2 style={{ fontFamily: 'var(--mfe-font-heading)' }}>
          Chưa tìm thấy phân hệ: {props.codeName}
        </h2>
        <p style={{ color: 'var(--mfe-muted)', fontSize: '0.88rem' }}>
          {error || 'Phân hệ chưa được cài đặt hoặc chưa đồng bộ cấu hình UI.'}
        </p>
        <button type="button" onClick={props.onBack} className="mfe-btn" style={{ marginTop: '0.75rem' }}>
          <IconArrowLeft /> Về danh mục phân hệ
        </button>
      </div>
    );
  }

  const activeTab = schema.tabs.find((t) => t.id === route) || null;
  const activeHintStatus =
    activeTab && statusFilterHint?.tabId === activeTab.id ? statusFilterHint.status : undefined;

  return (
    <div className="mfe-module-shell">
      <header className="mfe-module-header">
        <div className="mfe-module-header-top">
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
              <h2 className="mfe-module-title">{schema.display_name}</h2>
              <span className="mfe-badge mfe-pill-nowrap" style={{ color: 'var(--mfe-accent)' }}>
                <span className="mfe-badge-dot" />
                Phân hệ tùy chỉnh
              </span>
            </div>
            <p className="mfe-module-desc">{schema.description}</p>
          </div>
        </div>
        <nav className="mfe-tabs" aria-label={schema.display_name}>
          <button
            type="button"
            onClick={() => {
              setStatusFilterHint(null);
              props.navigate('');
            }}
            className={route === '' ? 'mfe-tab mfe-tab--active' : 'mfe-tab'}
            aria-current={route === '' ? 'page' : undefined}
          >
            Tổng quan
          </button>
          {schema.tabs.map((tab) => {
            const active = route === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setStatusFilterHint(null);
                  props.navigate(`/${tab.id}`);
                }}
                className={active ? 'mfe-tab mfe-tab--active' : 'mfe-tab'}
                aria-current={active ? 'page' : undefined}
              >
                {tab.label}
              </button>
            );
          })}
        </nav>
      </header>

      {route === '' && (
        <DynamicDashboard
          codeName={props.codeName}
          schema={schema}
          onOpenTab={handleOpenTab}
        />
      )}

      {route !== '' && activeTab && (
        <DynamicTablePage
          codeName={props.codeName}
          tab={activeTab}
          initialStatusFilter={activeHintStatus}
        />
      )}

      {route !== '' && !activeTab && (
        <div className="mfe-panel">
          <p style={{ color: 'var(--mfe-muted)', margin: 0 }}>
            Trang không tồn tại: /{route}.{' '}
            <button
              type="button"
              onClick={() => props.navigate('')}
              className="mfe-btn"
              style={{ marginLeft: '0.5rem' }}
            >
              Về Tổng quan
            </button>
          </p>
        </div>
      )}
    </div>
  );
}

function DynamicDashboard(props: {
  codeName: string;
  schema: DynamicUISchema;
  onOpenTab: (tabId: string, statusKey?: string) => void;
}) {
  const [rowsByTable, setRowsByTable] = useState<Record<string, RecordRow[]>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showQuickCreate, setShowQuickCreate] = useState(false);

  const loadDashboard = useCallback(async () => {
    const uniqueTables = Array.from(new Set(props.schema.tabs.map((t) => t.table)));
    setLoading(true);
    setError(null);
    try {
      const entries = await Promise.all(
        uniqueTables.map(async (tbl) => {
          const res = await apiRequest<{ rows: RecordRow[]; total: number }>(
            'GET',
            `/v1/plugins/${encodeURIComponent(props.codeName)}/records/${encodeURIComponent(tbl)}?limit=100`
          );
          return [tbl, res.rows || []] as const;
        })
      );
      setRowsByTable(Object.fromEntries(entries));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không tải được dữ liệu tổng quan.');
    } finally {
      setLoading(false);
    }
  }, [props.codeName, props.schema]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  if (loading) {
    return (
      <div className="mfe-kpi-grid">
        <div className="mfe-skeleton" style={{ height: 118 }} />
        <div className="mfe-skeleton" style={{ height: 118 }} />
        <div className="mfe-skeleton" style={{ height: 118 }} />
        <div className="mfe-skeleton" style={{ height: 118 }} />
      </div>
    );
  }

  const primaryTab = props.schema.tabs[0];
  const primaryRows = primaryTab ? rowsByTable[primaryTab.table] || [] : [];
  const statusField = primaryTab?.status_field || 'status';

  const statusCounts = primaryRows.reduce<Record<string, number>>((acc, row) => {
    const key = String(row[statusField] ?? 'ACTIVE');
    acc[key] = (acc[key] ?? 0) + 1;
    return acc;
  }, {});

  // Build Donut data from declared statuses + any extra values observed in DB rows
  const donutData: DonutDatum[] = [];
  const seenKeys = new Set<string>();
  for (const st of primaryTab?.statuses || []) {
    seenKeys.add(st.value);
    donutData.push({
      key: st.value,
      label: st.label,
      value: statusCounts[st.value] ?? 0,
      color: TONE_COLOR[st.tone],
    });
  }
  for (const [k, cnt] of Object.entries(statusCounts)) {
    if (!seenKeys.has(k)) {
      donutData.push({ key: k, label: k, value: cnt });
    }
  }

  // Detect money, category, deadline & date columns for smart KPI & 2nd chart
  const moneyCol = primaryTab?.columns.find((c) => isMoneyCol(c));
  const categoryCol = primaryTab?.columns.find((c) => isCategoryCol(c, statusField));
  const deadlineCol = primaryTab?.columns.find((c) => isDeadlineCol(c));
  const dateCol = primaryTab?.columns.find((c) => isDateCol(c));
  const titleCol =
    primaryTab?.columns.find(
      (c) =>
        !isStatusCol(c, statusField) &&
        !isMoneyCol(c) &&
        !isProgressCol(c) &&
        !isDateCol(c) &&
        c.type !== 'textarea',
    ) || primaryTab?.columns[0];

  const totalPrimary = primaryRows.length;

  // Smart urgent deadline records (overdue or due <= 7 days)
  const deadlineAlerts = deadlineCol
    ? primaryRows
        .map((row) => ({
          row,
          eval: evaluateDeadline(row[deadlineCol.key] as string, {
            completed: isCompletedStatus(row[statusField]),
          }),
        }))
        .filter((x) => x.eval.state === 'overdue' || x.eval.state === 'soon')
        .sort((a, b) => a.eval.daysDiff - b.eval.daysDiff)
    : [];

  // Build KPI card list (respect schema.kpis, enrich up to 4 cards)
  const renderedKpis = (() => {
    const base = props.schema.kpis.map((kpi, idx) => {
      const tblRows = rowsByTable[kpi.table] || [];
      let rawNum = tblRows.length;
      let displayVal: string = String(rawNum);
      let pct: number | undefined;
      if (kpi.agg === 'count_status') {
        const targetTab = props.schema.tabs.find((t) => t.table === kpi.table);
        const stField = targetTab?.status_field || 'status';
        rawNum = tblRows.filter((r) => String(r[stField] ?? '') === (kpi.status || 'ACTIVE')).length;
        displayVal = new Intl.NumberFormat('vi-VN').format(rawNum);
        pct = tblRows.length > 0 ? Math.round((rawNum / tblRows.length) * 100) : 0;
      } else if (kpi.agg === 'sum' && kpi.field) {
        rawNum = tblRows.reduce((sum, r) => sum + (Number(r[kpi.field!]) || 0), 0);
        displayVal = formatCompactNumber(rawNum, /amount|value|budget|price|cost|gia_tri|ngan_sach/.test(kpi.field));
      } else {
        displayVal = new Intl.NumberFormat('vi-VN').format(rawNum);
      }
      const vis = inferKpiVisual(kpi.label, idx, rawNum, kpi.agg);
      return {
        label: kpi.label,
        value: displayVal,
        sub: kpi.sub,
        progressPct: pct,
        ...vis,
      };
    });

    if (base.length < 4 && primaryTab) {
      if (moneyCol && !base.some((k) => k.tone === 'violet')) {
        const sumVal = primaryRows.reduce((acc, r) => acc + (Number(r[moneyCol.key]) || 0), 0);
        base.push({
          label: `Tổng ${moneyCol.label}`,
          value: formatCompactNumber(sumVal, true),
          sub: `${totalPrimary} bản ghi`,
          progressPct: undefined,
          icon: <Wallet size={16} />,
          tone: 'violet',
          alert: false,
        });
      }
      if (deadlineCol && base.length < 4) {
        base.push({
          label: 'Sắp hết hạn / Quá hạn',
          value: String(deadlineAlerts.length),
          sub: deadlineAlerts.length > 0 ? 'Cần ưu tiên xử lý' : 'Trong hạn an toàn',
          progressPct: totalPrimary > 0 ? Math.round((deadlineAlerts.length / totalPrimary) * 100) : 0,
          icon: <AlertTriangle size={16} />,
          tone: 'danger',
          alert: deadlineAlerts.length > 0,
        });
      }
    }
    return base.slice(0, 4);
  })();

  // Build smart 2nd chart dataset
  const secondChart = (() => {
    if (moneyCol && (categoryCol || (primaryTab && primaryTab.statuses.length > 0))) {
      const groupKey = categoryCol ? categoryCol.key : statusField;
      const grouped = new Map<string, number>();
      for (const r of primaryRows) {
        const rawG = String(r[groupKey] ?? 'Khác') || 'Khác';
        const stMatch =
          groupKey === statusField
            ? primaryTab?.statuses.find((s) => s.value === rawG)?.label || rawG
            : rawG;
        grouped.set(stMatch, (grouped.get(stMatch) ?? 0) + (Number(r[moneyCol.key]) || 0));
      }
      const chartData = Array.from(grouped.entries()).map(([name, total]) => ({ name, total }));
      if (chartData.length > 0) {
        return {
          kind: 'chart' as const,
          title: `${moneyCol.label} theo ${categoryCol ? categoryCol.label : 'Trạng thái'}`,
          variant: 'bar' as const,
          currency: true,
          seriesLabel: moneyCol.label,
          data: chartData,
        };
      }
    }

    if (deadlineCol && deadlineAlerts.length > 0) {
      return {
        kind: 'deadlines' as const,
        title: `Sắp đến hạn / Quá hạn (${deadlineAlerts.length})`,
      };
    }

    if (dateCol && primaryRows.length > 0) {
      const byMonth = new Map<string, number>();
      for (const r of primaryRows) {
        const raw = String(r[dateCol.key] ?? '').slice(0, 7);
        if (/^\d{4}-\d{2}$/.test(raw)) {
          byMonth.set(raw, (byMonth.get(raw) ?? 0) + 1);
        }
      }
      const chartData = Array.from(byMonth.entries())
        .sort((a, b) => a[0].localeCompare(b[0]))
        .slice(-8)
        .map(([name, total]) => ({ name, total }));
      if (chartData.length > 0) {
        return {
          kind: 'chart' as const,
          title: `Xu hướng ${primaryTab?.label || ''} theo tháng`,
          variant: 'area' as const,
          currency: false,
          seriesLabel: 'Số bản ghi',
          data: chartData,
        };
      }
    }

    if (categoryCol && primaryRows.length > 0) {
      const grouped = new Map<string, number>();
      for (const r of primaryRows) {
        const g = String(r[categoryCol.key] ?? 'Khác') || 'Khác';
        grouped.set(g, (grouped.get(g) ?? 0) + 1);
      }
      const chartData = Array.from(grouped.entries()).map(([name, total]) => ({ name, total }));
      return {
        kind: 'chart' as const,
        title: `Phân bổ theo ${categoryCol.label}`,
        variant: 'bar' as const,
        currency: false,
        seriesLabel: 'Số lượng',
        data: chartData,
      };
    }

    // Multi-table summary chart fallback
    const tabChartData = props.schema.tabs.map((t) => ({
      name: t.label,
      total: (rowsByTable[t.table] || []).length,
    }));
    return {
      kind: 'chart' as const,
      title: 'Tổng hợp dữ liệu theo danh mục',
      variant: 'bar' as const,
      currency: false,
      seriesLabel: 'Số bản ghi',
      data: tabChartData,
    };
  })();

  const previewCols = (primaryTab?.columns || []).filter((c) => c.key !== statusField).slice(0, 3);
  const biHref = `/launchpad?open=metabase&plugin=${encodeURIComponent(props.codeName)}`;

  return (
    <div>
      {error && (
        <div className="mfe-alert-error">
          <span>{error}</span>
          <button type="button" className="mfe-btn" onClick={() => setError(null)}>
            Đóng
          </button>
        </div>
      )}

      {/* Quick Overview Toolbar */}
      <div className="mfe-dashboard-toolbar">
        <div className="mfe-dashboard-toolbar-meta">
          <Layers size={15} aria-hidden="true" />
          <span>
            Dữ liệu trực tiếp schema tenant ·{' '}
            <strong style={{ color: 'var(--mfe-text)' }}>{totalPrimary}</strong> bản ghi chính
          </span>
        </div>
        <div className="mfe-dashboard-toolbar-actions">
          <a
            href={biHref}
            target="_top"
            className="mfe-btn"
            style={{ textDecoration: 'none' }}
          >
            <ExternalLink size={14} aria-hidden="true" />
            Mở báo cáo BI chuyên sâu (Metabase)
          </a>
          {primaryTab && (
            <button
              type="button"
              className="mfe-btn mfe-btn--primary"
              onClick={() => setShowQuickCreate(true)}
            >
              <Plus size={15} aria-hidden="true" />
              Thêm {primaryTab.singular}
            </button>
          )}
        </div>
      </div>

      {/* Row 1: 4 Metric KPI Cards */}
      <div className="mfe-kpi-grid">
        {renderedKpis.map((kpi, idx) => (
          <MetricKpiCard
            key={`${kpi.label}-${idx}`}
            label={kpi.label}
            value={kpi.value}
            sub={kpi.sub}
            icon={kpi.icon}
            tone={kpi.tone}
            progressPct={kpi.progressPct}
            alert={kpi.alert}
          />
        ))}
      </div>

      {/* Row 2: Balanced 2-Column Charts Grid */}
      {primaryTab && (
        <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
          <div className="mfe-panel">
            <h4 className="mfe-panel-title">Phân bổ trạng thái — {primaryTab.label}</h4>
            <DonutStatusChart
              data={donutData}
              totalLabel={primaryTab.label}
              onSelectStatus={(statusKey) => props.onOpenTab(primaryTab.id, statusKey)}
            />
            <p className="mfe-note">
              Bấm vào từng trạng thái trên biểu đồ để mở danh sách và lọc nhanh.
            </p>
          </div>

          <div className="mfe-panel">
            <h4 className="mfe-panel-title">{secondChart.title}</h4>
            {secondChart.kind === 'deadlines' ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                {deadlineAlerts.slice(0, 6).map(({ row }) => (
                  <button
                    key={row.id}
                    type="button"
                    className="mfe-donut-legend-item mfe-donut-legend-item--clickable"
                    onClick={() => props.onOpenTab(primaryTab.id)}
                  >
                    <span className="mfe-donut-legend-left">
                      <CalendarClock size={14} style={{ color: 'var(--mfe-warning)', flexShrink: 0 }} />
                      <span className="mfe-donut-label">
                        {String((titleCol && row[titleCol.key]) || row.name || row.id)}
                      </span>
                    </span>
                    <DeadlineBadge
                      date={row[deadlineCol!.key] as string}
                      completed={isCompletedStatus(row[statusField])}
                      showDate={false}
                    />
                  </button>
                ))}
              </div>
            ) : (
              <TrendBarAreaChart
                data={secondChart.data}
                xKey="name"
                variant={secondChart.variant}
                currency={secondChart.currency}
                series={[
                  {
                    dataKey: 'total',
                    label: secondChart.seriesLabel,
                    color: secondChart.currency ? 'var(--mfe-violet)' : 'var(--mfe-accent)',
                  },
                ]}
              />
            )}
          </div>
        </div>
      )}

      {/* Row 3: Recent Records + Deadline Watchlist (if 2nd panel showed money bar chart) */}
      {primaryTab && (
        <div className="mfe-panel">
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '0.5rem',
              flexWrap: 'wrap',
              marginBottom: '0.8rem',
            }}
          >
            <h4 className="mfe-panel-title" style={{ margin: 0, borderBottom: 'none', paddingBottom: 0 }}>
              Cập nhật gần đây — {primaryTab.label}
            </h4>
            <button
              type="button"
              className="mfe-btn"
              style={{ minHeight: 32, padding: '0.28rem 0.75rem', fontSize: '0.78rem' }}
              onClick={() => props.onOpenTab(primaryTab.id)}
            >
              Xem tất cả ({totalPrimary})
            </button>
          </div>
          <div className="mfe-table-wrap">
            <table className="mfe-table">
              <thead>
                <tr>
                  {previewCols.map((c) => (
                    <th key={c.key} style={isMoneyCol(c) ? { textAlign: 'right' } : undefined}>
                      {c.label}
                    </th>
                  ))}
                  <th>Trạng thái</th>
                </tr>
              </thead>
              <tbody>
                {primaryRows.length === 0 ? (
                  <tr className="mfe-empty-row">
                    <td colSpan={previewCols.length + 1} className="mfe-empty-cell">
                      Chưa có bản ghi nào.
                    </td>
                  </tr>
                ) : (
                  primaryRows.slice(0, 5).map((row) => (
                    <tr key={row.id}>
                      {previewCols.map((c) => (
                        <td key={c.key} style={isMoneyCol(c) ? { textAlign: 'right' } : undefined}>
                          {renderSmartCell(row, c, primaryTab)}
                        </td>
                      ))}
                      <td>
                        <StatusBadge value={row[statusField]} statuses={primaryTab.statuses} />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showQuickCreate && primaryTab && (
        <RecordFormModal
          title={`Thêm ${primaryTab.singular}`}
          tab={primaryTab}
          onClose={() => setShowQuickCreate(false)}
          onSubmit={async (values) => {
            await apiRequest(
              'POST',
              `/v1/plugins/${encodeURIComponent(props.codeName)}/records/${encodeURIComponent(primaryTab.table)}`,
              values
            );
            setShowQuickCreate(false);
            await loadDashboard();
          }}
        />
      )}
    </div>
  );
}

function DynamicTablePage(props: {
  codeName: string;
  tab: DynamicTab;
  initialStatusFilter?: string;
}) {
  const { codeName, tab, initialStatusFilter } = props;
  const [rows, setRows] = useState<RecordRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState(initialStatusFilter || 'ALL');
  const [viewMode, setViewMode] = useState<'table' | 'kanban'>('table');
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<RecordRow | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<RecordRow | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [updatingStatusId, setUpdatingStatusId] = useState<string | null>(null);

  const transitions = usePokaYokeProcess(codeName, tab.table, [], bffBase());
  const hasStatusColumn = tab.columns.some((c) => c.key === tab.status_field) && tab.statuses.length > 0;
  const useStickyWide = tab.columns.length > 6;

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<{ rows: RecordRow[]; total: number }>(
        'GET',
        `/v1/plugins/${encodeURIComponent(codeName)}/records/${encodeURIComponent(tab.table)}?limit=100`
      );
      setRows(res.rows || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không tải được danh sách bản ghi.');
    } finally {
      setLoading(false);
    }
  }, [codeName, tab.table]);

  useEffect(() => {
    setSearch('');
    setStatusFilter(initialStatusFilter || 'ALL');
    load();
  }, [load, initialStatusFilter]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rows.filter((row) => {
      if (statusFilter !== 'ALL' && String(row[tab.status_field] ?? '') !== statusFilter) {
        return false;
      }
      if (!q) return true;
      return tab.columns.some((col) =>
        String(row[col.key] ?? '').toLowerCase().includes(q)
      );
    });
  }, [rows, search, statusFilter, tab]);

  const handleSave = async (payload: Record<string, unknown>, recordId?: string) => {
    setError(null);
    if (recordId) {
      await apiRequest(
        'PATCH',
        `/v1/plugins/${encodeURIComponent(codeName)}/records/${encodeURIComponent(tab.table)}/${encodeURIComponent(recordId)}`,
        payload
      );
    } else {
      await apiRequest(
        'POST',
        `/v1/plugins/${encodeURIComponent(codeName)}/records/${encodeURIComponent(tab.table)}`,
        payload
      );
    }
    setShowCreate(false);
    setEditing(null);
    await load();
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setError(null);
    try {
      await apiRequest(
        'DELETE',
        `/v1/plugins/${encodeURIComponent(codeName)}/records/${encodeURIComponent(tab.table)}/${encodeURIComponent(deleteTarget.id)}`
      );
      setDeleteTarget(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể xóa bản ghi.');
    } finally {
      setDeleting(false);
    }
  };

  const handleQuickStatusChange = async (row: RecordRow, nextStatus: string) => {
    const prevStatus = String(row[tab.status_field] ?? '');
    if (prevStatus === nextStatus) return;

    // Enforce Poka-Yoke state transition & required fields when process rules are configured
    if (transitions.length > 0) {
      const check = evaluatePokaYoke(transitions, prevStatus, nextStatus, row);
      if (!check.transitionAllowed) {
        setError(check.errorMessage || `Chuyển trạng thái '${prevStatus}' → '${nextStatus}' không hợp lệ.`);
        return;
      }
      if (!check.valid) {
        setError(
          check.errorMessage ||
            `Thiếu trường bắt buộc trước khi chuyển sang '${nextStatus}': ${check.missingFields.join(', ')}.`,
        );
        setEditing({ ...row, [tab.status_field]: nextStatus });
        return;
      }
    }

    setUpdatingStatusId(row.id);
    setError(null);
    setRows((prev) =>
      prev.map((r) => (r.id === row.id ? { ...r, [tab.status_field]: nextStatus } : r))
    );
    try {
      await apiRequest(
        'PATCH',
        `/v1/plugins/${encodeURIComponent(codeName)}/records/${encodeURIComponent(tab.table)}/${encodeURIComponent(row.id)}`,
        { [tab.status_field]: nextStatus }
      );
    } catch (err) {
      setRows((prev) =>
        prev.map((r) => (r.id === row.id ? { ...r, [tab.status_field]: prevStatus } : r))
      );
      setError(err instanceof Error ? err.message : 'Không thể cập nhật trạng thái bản ghi.');
    } finally {
      setUpdatingStatusId(null);
    }
  };

  const handleExportCsv = () => {
    if (filtered.length === 0) return;
    const escapeCell = (raw: unknown) => {
      const s = raw === null || raw === undefined ? '' : String(raw);
      return `"${s.replace(/"/g, '""')}"`;
    };
    const header = tab.columns.map((c) => escapeCell(c.label)).join(',');
    const body = filtered
      .map((row) => tab.columns.map((c) => escapeCell(formatCellValue(row[c.key], c))).join(','))
      .join('\r\n');
    const csv = `\uFEFF${header}\r\n${body}\r\n`;
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${codeName}-${tab.table}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return <div className="mfe-skeleton" style={{ height: 260 }} />;
  }

  const titleCol =
    tab.columns.find(
      (c) =>
        c.key !== tab.status_field &&
        !isMoneyCol(c) &&
        !isProgressCol(c) &&
        !isDateCol(c) &&
        c.type !== 'textarea',
    ) || tab.columns[0];
  const metaCols = tab.columns
    .filter((c) => c.key !== tab.status_field && c.key !== titleCol?.key)
    .slice(0, 3);

  // Build Kanban status columns
  const kanbanStatuses: DynamicStatusOption[] = [...tab.statuses];
  for (const r of filtered) {
    const val = String(r[tab.status_field] ?? '');
    if (val && !kanbanStatuses.some((s) => s.value === val)) {
      kanbanStatuses.push({ value: val, label: val, tone: 'muted' });
    }
  }

  return (
    <div>
      {error && (
        <div className="mfe-alert-error">
          <span>{error}</span>
          <button type="button" className="mfe-btn" onClick={() => setError(null)}>
            Đóng
          </button>
        </div>
      )}

      <div className="mfe-toolbar">
        <div className="mfe-search-wrap">
          <span className="mfe-search-icon">
            <IconSearch />
          </span>
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={tab.search_placeholder || `Tìm kiếm ${tab.singular.toLowerCase()}...`}
            className="mfe-input mfe-input--search"
          />
        </div>

        <select
          className="mfe-select"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Lọc theo trạng thái"
        >
          <option value="ALL">Mọi trạng thái</option>
          {tab.statuses.map((st) => (
            <option key={st.value} value={st.value}>
              {st.label}
            </option>
          ))}
        </select>

        {hasStatusColumn && (
          <div className="mfe-view-toggle" role="group" aria-label="Chế độ xem">
            <button
              type="button"
              className={`mfe-view-toggle-btn ${viewMode === 'table' ? 'mfe-view-toggle-btn--active' : ''}`}
              onClick={() => setViewMode('table')}
              aria-pressed={viewMode === 'table'}
            >
              <Table2 size={14} aria-hidden="true" />
              Bảng
            </button>
            <button
              type="button"
              className={`mfe-view-toggle-btn ${viewMode === 'kanban' ? 'mfe-view-toggle-btn--active' : ''}`}
              onClick={() => setViewMode('kanban')}
              aria-pressed={viewMode === 'kanban'}
            >
              <Columns3 size={14} aria-hidden="true" />
              Kanban
            </button>
          </div>
        )}

        <button type="button" className="mfe-btn" onClick={load}>
          <RefreshCw size={14} aria-hidden="true" />
          Làm mới
        </button>

        <button
          type="button"
          className="mfe-btn"
          onClick={handleExportCsv}
          disabled={filtered.length === 0}
        >
          <Download size={14} aria-hidden="true" />
          Xuất CSV
        </button>

        <button
          type="button"
          className="mfe-btn mfe-btn--primary"
          onClick={() => setShowCreate(true)}
        >
          <Plus size={15} aria-hidden="true" />
          Thêm {tab.singular}
        </button>
      </div>

      {viewMode === 'kanban' && hasStatusColumn ? (
        filtered.length === 0 ? (
          <div className="mfe-panel">
            <ChartEmptyState title="Không có bản ghi phù hợp." />
          </div>
        ) : (
          <div className="mfe-kanban-board">
            {kanbanStatuses.map((st) => {
              const colRows = filtered.filter((r) => String(r[tab.status_field] ?? '') === st.value);
              return (
                <div key={st.value} className="mfe-kanban-col">
                  <div className="mfe-kanban-col-head">
                    <span
                      className="mfe-badge mfe-pill-nowrap"
                      style={{ color: TONE_COLOR[st.tone] || resolveStatusColor(st.value) }}
                    >
                      <span className="mfe-badge-dot" />
                      {st.label}
                    </span>
                    <span className="mfe-kanban-count">{colRows.length}</span>
                  </div>
                  {colRows.length === 0 ? (
                    <div style={{ fontSize: '0.78rem', color: 'var(--mfe-dim)', padding: '0.6rem 0.25rem' }}>
                      Không có bản ghi
                    </div>
                  ) : (
                    colRows.map((row) => {
                      const validTargets =
                        transitions.length > 0
                          ? new Set([st.value, ...getValidTargetStates(transitions, st.value)])
                          : null;
                      return (
                        <div key={row.id} className="mfe-kanban-card">
                          <div className="mfe-kanban-card-title">
                            {String((titleCol && row[titleCol.key]) || row.name || row.id)}
                          </div>
                          <div className="mfe-kanban-card-meta">
                            {metaCols.map((mc) => (
                              <div key={mc.key} style={{ display: 'flex', justifyContent: 'space-between', gap: '0.4rem', alignItems: 'center' }}>
                                <span>{mc.label}:</span>
                                <span>{renderSmartCell(row, mc, tab)}</span>
                              </div>
                            ))}
                          </div>
                          <div className="mfe-kanban-card-foot">
                            <select
                              aria-label={`Chuyển trạng thái ${String((titleCol && row[titleCol.key]) || row.id)}`}
                              value={st.value}
                              disabled={updatingStatusId === row.id}
                              onChange={(e) => handleQuickStatusChange(row, e.target.value)}
                              className="mfe-select"
                              style={{ height: 28, fontSize: '0.75rem', padding: '0 1.65rem 0 0.55rem' }}
                            >
                              {tab.statuses
                                .filter((opt) => !validTargets || validTargets.has(opt.value))
                                .map((opt) => (
                                  <option key={opt.value} value={opt.value}>
                                    {opt.label}
                                  </option>
                                ))}
                            </select>
                            <button
                              type="button"
                              className="mfe-btn"
                              style={{ minHeight: 28, padding: '0.2rem 0.6rem', fontSize: '0.75rem' }}
                              onClick={() => setEditing(row)}
                            >
                              Sửa
                            </button>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              );
            })}
          </div>
        )
      ) : (
        <div className="mfe-table-wrap">
          <table className="mfe-table">
            <thead>
              <tr>
                {tab.columns.map((col) => {
                  const isStatus = col.key === tab.status_field;
                  return (
                    <th
                      key={col.key}
                      className={useStickyWide && isStatus ? 'mfe-col-sticky-status' : undefined}
                      style={isMoneyCol(col) ? { textAlign: 'right' } : undefined}
                    >
                      {col.label}
                    </th>
                  );
                })}
                <th className={useStickyWide ? 'mfe-col-sticky-actions' : undefined}>Hành động</th>
              </tr>
            </thead>
            <tbody>
              {filtered.length === 0 ? (
                <tr className="mfe-empty-row">
                  <td colSpan={tab.columns.length + 1} className="mfe-empty-cell">
                    Không có bản ghi phù hợp.
                  </td>
                </tr>
              ) : (
                filtered.map((row) => {
                  const curStatus = String(row[tab.status_field] ?? tab.statuses[0]?.value ?? 'ACTIVE');
                  const validTargets =
                    transitions.length > 0
                      ? new Set([curStatus, ...getValidTargetStates(transitions, curStatus)])
                      : null;
                  return (
                    <tr key={row.id}>
                      {tab.columns.map((col) => {
                        const isStatus = col.key === tab.status_field && tab.statuses.length > 0;
                        return (
                          <td
                            key={col.key}
                            className={useStickyWide && col.key === tab.status_field ? 'mfe-col-sticky-status' : undefined}
                            style={isMoneyCol(col) ? { textAlign: 'right' } : undefined}
                          >
                            {isStatus ? (
                              <select
                                aria-label={`Đổi trạng thái ${String(row.name || row.id)}`}
                                className="mfe-pill-nowrap"
                                value={curStatus}
                                disabled={updatingStatusId === row.id}
                                onChange={(e) => handleQuickStatusChange(row, e.target.value)}
                                style={{
                                  color:
                                    TONE_COLOR[
                                      tab.statuses.find((s) => s.value === curStatus)?.tone || 'muted'
                                    ],
                                  border: '1px solid currentColor',
                                  borderRadius: 999,
                                  padding: '0.18rem 0.6rem',
                                  fontSize: '0.75rem',
                                  fontWeight: 600,
                                  background: 'var(--mfe-panel)',
                                  cursor: updatingStatusId === row.id ? 'wait' : 'pointer',
                                }}
                              >
                                {tab.statuses
                                  .filter((opt) => !validTargets || validTargets.has(opt.value))
                                  .map((st) => (
                                    <option
                                      key={st.value}
                                      value={st.value}
                                      style={{ color: 'var(--mfe-text)', background: 'var(--mfe-panel)' }}
                                    >
                                      {st.label}
                                    </option>
                                  ))}
                              </select>
                            ) : (
                              renderSmartCell(row, col, tab)
                            )}
                          </td>
                        );
                      })}
                      <td
                        className={useStickyWide ? 'mfe-col-sticky-actions' : undefined}
                        style={{ whiteSpace: 'nowrap' }}
                      >
                        <button
                          type="button"
                          onClick={() => setEditing(row)}
                          style={{ color: 'var(--mfe-accent)', cursor: 'pointer', marginRight: '0.6rem' }}
                        >
                          Sửa
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteTarget(row)}
                          style={{ color: 'var(--mfe-danger)', cursor: 'pointer' }}
                        >
                          Xóa
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      )}

      {showCreate && (
        <RecordFormModal
          title={`Thêm ${tab.singular}`}
          tab={tab}
          onClose={() => setShowCreate(false)}
          onSubmit={(values) => handleSave(values)}
        />
      )}

      {editing && (
        <RecordFormModal
          title={`Chỉnh sửa ${tab.singular}`}
          tab={tab}
          initial={editing}
          onClose={() => setEditing(null)}
          onSubmit={(values) => handleSave(values, editing.id)}
        />
      )}

      {deleteTarget && (
        <div
          className="mfe-modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-label={`Xác nhận xóa ${tab.singular}`}
          onClick={() => {
            if (!deleting) setDeleteTarget(null);
          }}
        >
          <div className="mfe-modal" style={{ maxWidth: 420 }} onClick={(e) => e.stopPropagation()}>
            <div className="mfe-modal-header">
              <h3 className="mfe-modal-title">Xác nhận xóa {tab.singular}</h3>
              <button
                type="button"
                onClick={() => !deleting && setDeleteTarget(null)}
                className="mfe-modal-close"
                aria-label="Đóng"
              >
                <IconClose />
              </button>
            </div>
            <div className="mfe-modal-body" style={{ display: 'grid', gap: '1rem' }}>
              <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--mfe-text)', lineHeight: 1.5 }}>
                Bạn có chắc chắn muốn xóa bản ghi{' '}
                <strong>{String(deleteTarget.name || deleteTarget.id)}</strong>? Hành động này không thể hoàn tác.
              </p>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
                <button
                  type="button"
                  className="mfe-btn"
                  disabled={deleting}
                  onClick={() => setDeleteTarget(null)}
                >
                  Hủy
                </button>
                <button
                  type="button"
                  className="mfe-btn"
                  disabled={deleting}
                  onClick={handleConfirmDelete}
                  style={{
                    background: 'var(--mfe-danger)',
                    color: 'var(--mfe-on-accent)',
                    borderColor: 'var(--mfe-danger)',
                  }}
                >
                  {deleting ? 'Đang xóa...' : 'Xác nhận xóa'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function RecordFormModal(props: {
  title: string;
  tab: DynamicTab;
  initial?: RecordRow;
  onClose: () => void;
  onSubmit: (values: Record<string, unknown>) => Promise<void>;
}) {
  const [formValues, setFormValues] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {};
    for (const col of props.tab.columns) {
      const raw = props.initial?.[col.key];
      if (col.key === props.tab.status_field) {
        init[col.key] = String(raw || props.tab.statuses[0]?.value || 'ACTIVE');
      } else if (col.type === 'date' && typeof raw === 'string' && raw.length >= 10) {
        init[col.key] = raw.slice(0, 10);
      } else {
        init[col.key] = raw !== undefined && raw !== null ? String(raw) : '';
      }
    }
    return init;
  });
  const [submitting, setSubmitting] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') props.onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [props]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    for (const col of props.tab.columns) {
      if (col.required && !formValues[col.key]?.trim()) {
        setErrMsg(`Vui lòng nhập trường "${col.label}".`);
        return;
      }
      if (col.type === 'number' && formValues[col.key]?.trim()) {
        const num = Number(formValues[col.key]);
        if (!Number.isFinite(num)) {
          setErrMsg(`Trường "${col.label}" phải là số hợp lệ.`);
          return;
        }
        const isPct =
          col.key.endsWith('_pct') ||
          col.key.endsWith('_percent') ||
          col.key === 'progress' ||
          col.key === 'completion_rate';
        const isStrictPos = [
          'duration_days',
          'days',
          'attendees',
          'participant_count',
          'passengers',
          'requested_qty',
          'borrow_qty',
          'order_qty',
          'copies_requested',
        ].includes(col.key);
        if (isPct && (num < 0 || num > 100)) {
          setErrMsg(`Trường "${col.label}" phải nằm trong khoảng từ 0 đến 100.`);
          return;
        }
        if (isStrictPos && num <= 0) {
          setErrMsg(`Trường "${col.label}" phải lớn hơn 0.`);
          return;
        }
        if (num < 0) {
          setErrMsg(`Trường "${col.label}" không được nhỏ hơn 0.`);
          return;
        }
      }
    }
    const datePairs: Array<[string, string]> = [
      ['start_date', 'end_date'],
      ['from_date', 'to_date'],
      ['issue_date', 'due_date'],
      ['borrow_date', 'due_date'],
      ['check_in_date', 'check_out_date'],
      ['effective_date', 'expiry_date'],
    ];
    for (const [sKey, eKey] of datePairs) {
      const sVal = formValues[sKey]?.trim();
      const eVal = formValues[eKey]?.trim();
      if (sVal && eVal && eVal < sVal) {
        setErrMsg(`Ngày kết thúc (${eVal}) không được nhỏ hơn ngày bắt đầu (${sVal}).`);
        return;
      }
    }
    const payload: Record<string, unknown> = {};
    for (const col of props.tab.columns) {
      const val = formValues[col.key] ?? '';
      if (col.type === 'number') {
        payload[col.key] = val.trim() === '' ? 0 : Number(val);
      } else {
        payload[col.key] = val.trim() === '' ? null : val.trim();
      }
    }
    setSubmitting(true);
    setErrMsg(null);
    try {
      await props.onSubmit(payload);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : 'Không thể lưu bản ghi.');
      setSubmitting(false);
    }
  };

  return (
    <div
      className="mfe-modal-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={props.title}
      onClick={props.onClose}
    >
      <div className="mfe-modal" onClick={(e) => e.stopPropagation()}>
        <div className="mfe-modal-header">
          <h3 className="mfe-modal-title">{props.title}</h3>
          <button
            type="button"
            onClick={props.onClose}
            className="mfe-modal-close"
            aria-label="Đóng"
          >
            <IconClose />
          </button>
        </div>
        <form onSubmit={handleSubmit} className="mfe-modal-body" style={{ display: 'grid', gap: '0.85rem' }}>
          {errMsg && <div className="mfe-alert-error">{errMsg}</div>}
          {props.tab.columns.map((col) => (
            <label key={col.key} style={{ display: 'grid', gap: '0.3rem', fontSize: '0.82rem', fontWeight: 500 }}>
              <span>
                {col.label}
                {col.required && <span style={{ color: 'var(--mfe-danger)' }}> *</span>}
              </span>
              {col.key === props.tab.status_field || col.type === 'select' ? (
                <select
                  className="mfe-select"
                  value={formValues[col.key] ?? ''}
                  onChange={(e) =>
                    setFormValues((prev) => ({ ...prev, [col.key]: e.target.value }))
                  }
                >
                  {props.tab.statuses.map((st) => (
                    <option key={st.value} value={st.value}>
                      {st.label}
                    </option>
                  ))}
                </select>
              ) : col.type === 'textarea' ? (
                <textarea
                  className="mfe-input"
                  style={{ height: 'auto', minHeight: 82, paddingTop: '0.55rem', paddingBottom: '0.55rem' }}
                  placeholder={col.placeholder || `Nhập ${col.label.toLowerCase()}...`}
                  value={formValues[col.key] ?? ''}
                  onChange={(e) =>
                    setFormValues((prev) => ({ ...prev, [col.key]: e.target.value }))
                  }
                />
              ) : (
                <input
                  type={col.type === 'number' ? 'number' : col.type === 'date' ? 'date' : 'text'}
                  min={col.type === 'number' ? 0 : undefined}
                  max={
                    col.type === 'number' &&
                    (col.key.endsWith('_pct') ||
                      col.key.endsWith('_percent') ||
                      col.key === 'progress' ||
                      col.key === 'completion_rate')
                      ? 100
                      : undefined
                  }
                  className="mfe-input"
                  placeholder={col.placeholder || `Nhập ${col.label.toLowerCase()}...`}
                  value={formValues[col.key] ?? ''}
                  onChange={(e) =>
                    setFormValues((prev) => ({ ...prev, [col.key]: e.target.value }))
                  }
                />
              )}
            </label>
          ))}
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem', paddingTop: '0.35rem' }}>
            <button type="button" className="mfe-btn" onClick={props.onClose}>
              Hủy
            </button>
            <button type="submit" className="mfe-btn mfe-btn--primary" disabled={submitting}>
              {submitting ? 'Đang lưu...' : 'Lưu bản ghi'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default DynamicModuleApp;
