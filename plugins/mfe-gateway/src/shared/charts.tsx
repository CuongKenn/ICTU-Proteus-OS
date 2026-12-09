// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Shared interactive visualization & KPI components for all built-in and Studio MFE plugins.
// 100% CSS-variable driven (Light & Dark theme parity via --mfe-* tokens).
import React, { useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart3, CalendarClock, CheckCircle2, AlertTriangle } from 'lucide-react';

export type KpiTone = 'default' | 'accent' | 'success' | 'warning' | 'danger' | 'violet';

export const CHART_TONE_COLORS: Record<string, string> = {
  accent: 'var(--mfe-accent)',
  success: 'var(--mfe-success)',
  warning: 'var(--mfe-warning)',
  danger: 'var(--mfe-danger)',
  violet: 'var(--mfe-violet)',
  info: '#0ea5e9',
  muted: 'var(--mfe-muted)',
};

export const CHART_SERIES_PALETTE = [
  'var(--mfe-accent)',
  'var(--mfe-success)',
  'var(--mfe-warning)',
  'var(--mfe-violet)',
  'var(--mfe-danger)',
  '#0ea5e9',
  'var(--mfe-dim)',
];

/** Pick semantic theme color from status code/label. */
export function resolveStatusColor(status: string, index = 0): string {
  const norm = String(status || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toUpperCase()
    .trim();

  if (
    /REJECT|FAIL|OVERDUE|CANCEL|TERMINAT|EXPIRED|LOST|BREACH|QUA_HAN|TU_CHOI|HUY|THAT_LAC|CHAM_HAN/.test(
      norm,
    )
  ) {
    return CHART_TONE_COLORS.danger;
  }
  if (
    /PEND|WAIT|REVIEW|SUBMIT|DRAFT|MAINT|SOON|CHO_DUYET|NHAP|BAO_TRI|SAP_HET|TAM_DUNG|CANH_BAO/.test(
      norm,
    )
  ) {
    return CHART_TONE_COLORS.warning;
  }
  if (
    /DONE|COMPLET|APPROV|PAID|ACTIVE|OPEN|VALID|PUBLISH|AVAILABLE|HOAN_THANH|DA_DUYET|HIEU_LUC|DANG_MO|SAN_SANG|DA_THANH_TOAN|TOT/.test(
      norm,
    )
  ) {
    return CHART_TONE_COLORS.success;
  }
  if (/IN_PROGRESS|WORKING|PROCESSING|ASSIGN|ON_GOING|DANG_THUC_HIEN|DANG_XU_LY|DANG_TRIEN_KHAI/.test(norm)) {
    return CHART_TONE_COLORS.accent;
  }
  return CHART_SERIES_PALETTE[index % CHART_SERIES_PALETTE.length];
}

export function formatCompactNumber(value: number, currency = false): string {
  if (!Number.isFinite(value)) return '0';
  const abs = Math.abs(value);
  const sign = value < 0 ? '-' : '';
  const suffix = currency ? ' đ' : '';
  if (abs >= 1_000_000_000) {
    const n = (abs / 1_000_000_000).toFixed(abs >= 10_000_000_000 ? 1 : 2).replace(/\.0+$/, '');
    return `${sign}${n.replace('.', ',')} tỷ${suffix}`;
  }
  if (abs >= 1_000_000) {
    const n = (abs / 1_000_000).toFixed(abs >= 100_000_000 ? 0 : 1).replace(/\.0+$/, '');
    return `${sign}${n.replace('.', ',')} tr${suffix}`;
  }
  if (abs >= 10_000) {
    const n = Math.round(abs / 1_000);
    return `${sign}${n}k${suffix}`;
  }
  return `${new Intl.NumberFormat('vi-VN').format(Math.round(value))}${suffix}`;
}

export interface DonutDatum {
  key: string;
  label: string;
  value: number;
  color?: string;
}

export interface ComputedDonutDatum extends DonutDatum {
  percent: number;
  resolvedColor: string;
}

/**
 * Compute exact percentage against total sum (never against max item).
 */
export function computePercentages(items: DonutDatum[]): {
  total: number;
  items: ComputedDonutDatum[];
} {
  const cleaned = items.map((item, idx) => ({
    ...item,
    value: Number.isFinite(Number(item.value)) && Number(item.value) > 0 ? Number(item.value) : 0,
    resolvedColor: item.color || resolveStatusColor(item.key || item.label, idx),
  }));
  const total = cleaned.reduce((acc, item) => acc + item.value, 0);
  const withPct: ComputedDonutDatum[] = cleaned.map((item) => ({
    ...item,
    percent: total > 0 ? Math.round((item.value / total) * 100) : 0,
  }));
  return { total, items: withPct };
}

export interface ChartEmptyStateProps {
  icon?: React.ReactNode;
  title?: string;
  description?: string;
  compact?: boolean;
}

export function ChartEmptyState({
  icon,
  title = 'Chưa có dữ liệu biểu đồ',
  description,
  compact = false,
}: ChartEmptyStateProps) {
  return (
    <div className={`mfe-chart-empty ${compact ? 'mfe-chart-empty--compact' : ''}`}>
      <div className="mfe-chart-empty-icon">
        {icon || <BarChart3 size={18} strokeWidth={1.8} aria-hidden="true" />}
      </div>
      <div className="mfe-chart-empty-title">{title}</div>
      {description && <div className="mfe-chart-empty-desc">{description}</div>}
    </div>
  );
}

interface CustomTooltipPayloadItem {
  name?: string;
  value?: number | string;
  color?: string;
  payload?: Record<string, unknown>;
}

function ChartTooltipBox({
  active,
  payload,
  label,
  currency,
  isDonut,
}: {
  active?: boolean;
  payload?: CustomTooltipPayloadItem[];
  label?: string;
  currency?: boolean;
  isDonut?: boolean;
}) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="mfe-chart-tooltip">
      {!isDonut && label !== undefined && label !== '' && (
        <div className="mfe-chart-tooltip-title">{String(label)}</div>
      )}
      {payload.map((entry, idx) => {
        const rawVal = Number(entry.value ?? 0);
        const pct =
          isDonut && entry.payload && typeof entry.payload.percent === 'number'
            ? ` (${entry.payload.percent}%)`
            : '';
        const formatted = currency
          ? `${new Intl.NumberFormat('vi-VN').format(Math.round(rawVal))} đ`
          : new Intl.NumberFormat('vi-VN').format(rawVal);
        const dotColor = entry.color || (entry.payload?.resolvedColor as string) || 'var(--mfe-accent)';
        return (
          <div key={`${entry.name || idx}`} className="mfe-chart-tooltip-row">
            <span className="mfe-chart-tooltip-dot" style={{ background: dotColor }} />
            <span className="mfe-chart-tooltip-name">
              {String(entry.name || entry.payload?.label || '')}:
            </span>
            <strong className="mfe-chart-tooltip-val">
              {formatted}
              {pct}
            </strong>
          </div>
        );
      })}
    </div>
  );
}

export interface DonutStatusChartProps {
  data: DonutDatum[];
  totalLabel?: string;
  selectedKey?: string | null;
  onSelectStatus?: (key: string) => void;
  emptyText?: string;
  height?: number;
}

export function DonutStatusChart({
  data,
  totalLabel = 'Tổng cộng',
  selectedKey,
  onSelectStatus,
  emptyText = 'Chưa có dữ liệu trạng thái',
  height = 220,
}: DonutStatusChartProps) {
  const [hoveredKey, setHoveredKey] = useState<string | null>(null);
  const { total, items } = useMemo(() => computePercentages(data), [data]);
  const nonZero = useMemo(() => items.filter((d) => d.value > 0), [items]);

  if (total === 0 || nonZero.length === 0) {
    return <ChartEmptyState title={emptyText} />;
  }

  return (
    <div className="mfe-donut-wrap">
      <div className="mfe-donut-canvas" style={{ height }}>
        <ResponsiveContainer width="100%" height={height}>
          <PieChart>
            <Pie
              data={nonZero}
              dataKey="value"
              nameKey="label"
              cx="50%"
              cy="50%"
              innerRadius="60%"
              outerRadius="86%"
              paddingAngle={nonZero.length > 1 ? 2.5 : 0}
              stroke="var(--mfe-panel)"
              strokeWidth={2}
              isAnimationActive
              onClick={(_, idx) => {
                const target = nonZero[idx];
                if (target && onSelectStatus) onSelectStatus(target.key);
              }}
              onMouseEnter={(_, idx) => {
                const target = nonZero[idx];
                if (target) setHoveredKey(target.key);
              }}
              onMouseLeave={() => setHoveredKey(null)}
              style={{ cursor: onSelectStatus ? 'pointer' : 'default' }}
            >
              {nonZero.map((entry) => {
                const isSelected = selectedKey === entry.key;
                const isHovered = hoveredKey === entry.key;
                const dimmed =
                  (selectedKey && !isSelected) || (!selectedKey && hoveredKey && !isHovered);
                return (
                  <Cell
                    key={entry.key}
                    fill={entry.resolvedColor}
                    fillOpacity={dimmed ? 0.38 : 1}
                  />
                );
              })}
            </Pie>
            <Tooltip content={<ChartTooltipBox isDonut />} />
          </PieChart>
        </ResponsiveContainer>
        <div className="mfe-donut-center" aria-hidden="true">
          <span className="mfe-donut-total">{new Intl.NumberFormat('vi-VN').format(total)}</span>
          <span className="mfe-donut-total-label">{totalLabel}</span>
        </div>
      </div>

      <div className="mfe-donut-legend" role="list">
        {items.map((item) => {
          const active = selectedKey === item.key || hoveredKey === item.key;
          return (
            <button
              key={item.key}
              type="button"
              role="listitem"
              disabled={!onSelectStatus}
              onClick={() => onSelectStatus?.(item.key)}
              onMouseEnter={() => setHoveredKey(item.key)}
              onMouseLeave={() => setHoveredKey(null)}
              className={`mfe-donut-legend-item ${active ? 'mfe-donut-legend-item--active' : ''} ${
                onSelectStatus ? 'mfe-donut-legend-item--clickable' : ''
              }`}
              title={
                onSelectStatus
                  ? `Lọc theo ${item.label}: ${item.value} (${item.percent}%)`
                  : `${item.label}: ${item.value} (${item.percent}%)`
              }
            >
              <span className="mfe-donut-legend-left">
                <span className="mfe-donut-dot" style={{ background: item.resolvedColor }} />
                <span className="mfe-donut-label">{item.label}</span>
              </span>
              <span className="mfe-donut-metrics">
                <strong>{new Intl.NumberFormat('vi-VN').format(item.value)}</strong>
                <span className="mfe-donut-pct">{item.percent}%</span>
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export interface SeriesDef {
  dataKey: string;
  label: string;
  color?: string;
}

export interface TrendBarAreaChartProps {
  data: Array<Record<string, string | number>>;
  xKey: string;
  series: SeriesDef[];
  variant?: 'bar' | 'area';
  currency?: boolean;
  height?: number;
  emptyText?: string;
  layout?: 'horizontal' | 'vertical';
}

export function TrendBarAreaChart({
  data,
  xKey,
  series,
  variant = 'bar',
  currency = false,
  height = 230,
  emptyText = 'Chưa có dữ liệu thống kê',
  layout = 'horizontal',
}: TrendBarAreaChartProps) {
  if (!data || data.length === 0 || !series || series.length === 0) {
    return <ChartEmptyState title={emptyText} />;
  }

  const isVertical = layout === 'vertical';

  return (
    <div className="mfe-trend-chart-wrap">
      {series.length > 1 && (
        <div className="mfe-trend-legend">
          {series.map((s, idx) => (
            <span key={s.dataKey} className="mfe-trend-legend-item">
              <span
                className="mfe-donut-dot"
                style={{ background: s.color || CHART_SERIES_PALETTE[idx % CHART_SERIES_PALETTE.length] }}
              />
              <span>{s.label}</span>
            </span>
          ))}
        </div>
      )}
      <div style={{ width: '100%', height }}>
        <ResponsiveContainer width="100%" height={height}>
          {variant === 'area' ? (
            <AreaChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
              <defs>
                {series.map((s, idx) => {
                  const stroke = s.color || CHART_SERIES_PALETTE[idx % CHART_SERIES_PALETTE.length];
                  const gradId = `mfe-grad-${s.dataKey.replace(/[^a-zA-Z0-9_-]/g, '')}-${idx}`;
                  return (
                    <linearGradient key={gradId} id={gradId} x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={stroke} stopOpacity={0.28} />
                      <stop offset="95%" stopColor={stroke} stopOpacity={0.02} />
                    </linearGradient>
                  );
                })}
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--mfe-line-soft)" vertical={false} />
              <XAxis
                dataKey={xKey}
                tick={{ fill: 'var(--mfe-muted)', fontSize: 11 }}
                axisLine={{ stroke: 'var(--mfe-line)' }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: 'var(--mfe-muted)', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                width={currency ? 66 : 42}
                tickFormatter={(v) => formatCompactNumber(Number(v), currency)}
              />
              <Tooltip content={<ChartTooltipBox currency={currency} />} />
              {series.map((s, idx) => {
                const stroke = s.color || CHART_SERIES_PALETTE[idx % CHART_SERIES_PALETTE.length];
                const gradId = `mfe-grad-${s.dataKey.replace(/[^a-zA-Z0-9_-]/g, '')}-${idx}`;
                return (
                  <Area
                    key={s.dataKey}
                    type="monotone"
                    dataKey={s.dataKey}
                    name={s.label}
                    stroke={stroke}
                    strokeWidth={2}
                    fill={`url(#${gradId})`}
                  />
                );
              })}
            </AreaChart>
          ) : (
            <BarChart
              data={data}
              layout={layout}
              margin={{ top: 8, right: 12, left: 0, bottom: 4 }}
              barGap={4}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke="var(--mfe-line-soft)"
                vertical={isVertical}
                horizontal={!isVertical}
              />
              {isVertical ? (
                <>
                  <XAxis
                    type="number"
                    tick={{ fill: 'var(--mfe-muted)', fontSize: 11 }}
                    axisLine={{ stroke: 'var(--mfe-line)' }}
                    tickLine={false}
                    tickFormatter={(v) => formatCompactNumber(Number(v), currency)}
                  />
                  <YAxis
                    type="category"
                    dataKey={xKey}
                    width={115}
                    tick={{ fill: 'var(--mfe-muted)', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                </>
              ) : (
                <>
                  <XAxis
                    dataKey={xKey}
                    tick={{ fill: 'var(--mfe-muted)', fontSize: 11 }}
                    axisLine={{ stroke: 'var(--mfe-line)' }}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fill: 'var(--mfe-muted)', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    width={currency ? 66 : 42}
                    tickFormatter={(v) => formatCompactNumber(Number(v), currency)}
                  />
                </>
              )}
              <Tooltip
                content={<ChartTooltipBox currency={currency} />}
                cursor={{ fill: 'var(--mfe-hover)', opacity: 0.55 }}
              />
              {series.map((s, idx) => (
                <Bar
                  key={s.dataKey}
                  dataKey={s.dataKey}
                  name={s.label}
                  fill={s.color || CHART_SERIES_PALETTE[idx % CHART_SERIES_PALETTE.length]}
                  radius={isVertical ? [0, 6, 6, 0] : [6, 6, 0, 0]}
                  maxBarSize={42}
                />
              ))}
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export interface MetricKpiCardProps {
  label: string;
  value: string | number;
  sub?: string;
  icon?: React.ReactNode;
  tone?: KpiTone;
  progressPct?: number;
  alert?: boolean;
  onClick?: () => void;
}

export function MetricKpiCard({
  label,
  value,
  sub,
  icon,
  tone = 'default',
  progressPct,
  alert = false,
  onClick,
}: MetricKpiCardProps) {
  const clampedPct =
    progressPct !== undefined && progressPct !== null && Number.isFinite(progressPct)
      ? Math.max(0, Math.min(100, Math.round(progressPct)))
      : null;

  const alertClass = alert
    ? tone === 'danger'
      ? 'mfe-kpi-v2--alert-danger'
      : 'mfe-kpi-v2--alert-warning'
    : '';

  const interactiveClass = onClick ? 'mfe-kpi-v2--clickable' : '';

  const content = (
    <>
      <div className="mfe-kpi-v2-head">
        <span className="mfe-kpi-v2-label">{label}</span>
        {icon && <span className={`mfe-kpi-icon-badge mfe-kpi-icon-badge--${tone}`}>{icon}</span>}
      </div>
      <div className="mfe-kpi-v2-value">{value}</div>
      {clampedPct !== null && (
        <div className="mfe-kpi-progress-wrap">
          <div className="mfe-kpi-progress-track">
            <div
              className={`mfe-kpi-progress-fill mfe-kpi-progress-fill--${tone}`}
              style={{ width: `${clampedPct}%` }}
            />
          </div>
          <span className="mfe-kpi-progress-pct">{clampedPct}%</span>
        </div>
      )}
      {sub && <div className="mfe-kpi-v2-sub">{sub}</div>}
    </>
  );

  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className={`mfe-kpi-v2 mfe-kpi-v2--tone-${tone} ${alertClass} ${interactiveClass}`}
      >
        {content}
      </button>
    );
  }

  return (
    <div className={`mfe-kpi-v2 mfe-kpi-v2--tone-${tone} ${alertClass}`}>{content}</div>
  );
}

export interface ProgressCellProps {
  value: number | string | null | undefined;
  showLabel?: boolean;
}

export function ProgressCell({ value, showLabel = true }: ProgressCellProps) {
  const num = Number(value);
  const pct = Number.isFinite(num) ? Math.max(0, Math.min(100, Math.round(num))) : 0;
  const barColor =
    pct >= 80
      ? 'var(--mfe-success)'
      : pct >= 40
        ? 'var(--mfe-accent)'
        : pct > 0
          ? 'var(--mfe-warning)'
          : 'var(--mfe-danger)';

  return (
    <div className="mfe-progress-cell" title={`${pct}%`}>
      <div className="mfe-progress-cell-track">
        <div
          className="mfe-progress-cell-fill"
          style={{ width: `${pct}%`, background: barColor }}
        />
      </div>
      {showLabel && <span className="mfe-progress-cell-label">{pct}%</span>}
    </div>
  );
}

export type DeadlineState = 'completed' | 'overdue' | 'soon' | 'upcoming' | 'invalid';

export interface DeadlineEvaluation {
  state: DeadlineState;
  daysDiff: number;
  label: string;
}

function toDayTimestamp(input: string | Date): number | null {
  if (input instanceof Date) {
    if (Number.isNaN(input.getTime())) return null;
    return Date.UTC(input.getFullYear(), input.getMonth(), input.getDate());
  }
  const str = String(input || '').trim();
  if (!str) return null;
  const ymd = /^(\d{4})-(\d{2})-(\d{2})/.exec(str);
  if (ymd) {
    return Date.UTC(Number(ymd[1]), Number(ymd[2]) - 1, Number(ymd[3]));
  }
  const dmy = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(str);
  if (dmy) {
    return Date.UTC(Number(dmy[3]), Number(dmy[2]) - 1, Number(dmy[1]));
  }
  const parsed = new Date(str);
  if (Number.isNaN(parsed.getTime())) return null;
  return Date.UTC(parsed.getUTCFullYear(), parsed.getUTCMonth(), parsed.getUTCDate());
}

export function evaluateDeadline(
  date: string | Date | null | undefined,
  opts?: { completed?: boolean; progressPct?: number | null; referenceDate?: Date },
): DeadlineEvaluation {
  if (opts?.completed || (opts?.progressPct !== undefined && opts.progressPct !== null && opts.progressPct >= 100)) {
    return { state: 'completed', daysDiff: 0, label: 'Hoàn tất' };
  }
  if (!date) {
    return { state: 'invalid', daysDiff: 0, label: '—' };
  }
  const targetDay = toDayTimestamp(date);
  if (targetDay === null) {
    return { state: 'invalid', daysDiff: 0, label: String(date) };
  }
  const ref = opts?.referenceDate ?? new Date();
  const refDay = Date.UTC(ref.getFullYear(), ref.getMonth(), ref.getDate());
  const daysDiff = Math.round((targetDay - refDay) / 86_400_000);

  if (daysDiff < 0) {
    return { state: 'overdue', daysDiff, label: `Quá hạn ${Math.abs(daysDiff)} ngày` };
  }
  if (daysDiff === 0) {
    return { state: 'soon', daysDiff: 0, label: 'Hôm nay' };
  }
  if (daysDiff <= 7) {
    return { state: 'soon', daysDiff, label: `Còn ${daysDiff} ngày` };
  }
  return { state: 'upcoming', daysDiff, label: `Còn ${daysDiff} ngày` };
}

export interface DeadlineBadgeProps {
  date: string | Date | null | undefined;
  completed?: boolean;
  progressPct?: number | null;
  referenceDate?: Date;
  showDate?: boolean;
}

export function DeadlineBadge({
  date,
  completed,
  progressPct,
  referenceDate,
  showDate = true,
}: DeadlineBadgeProps) {
  const res = evaluateDeadline(date, { completed, progressPct, referenceDate });
  const rawDate = date ? String(date).slice(0, 10) : '—';

  if (res.state === 'invalid') {
    return <span style={{ color: 'var(--mfe-dim)' }}>{rawDate}</span>;
  }

  return (
    <span className="mfe-deadline-wrap">
      {showDate && <span className="mfe-deadline-date">{rawDate}</span>}
      {res.state === 'overdue' && (
        <span className="mfe-deadline-badge mfe-deadline-badge--overdue">
          <AlertTriangle size={12} aria-hidden="true" />
          {res.label}
        </span>
      )}
      {res.state === 'soon' && (
        <span className="mfe-deadline-badge mfe-deadline-badge--soon">
          <CalendarClock size={12} aria-hidden="true" />
          {res.label}
        </span>
      )}
      {res.state === 'completed' && (
        <span className="mfe-deadline-badge mfe-deadline-badge--done">
          <CheckCircle2 size={12} aria-hidden="true" />
          {res.label}
        </span>
      )}
    </span>
  );
}
