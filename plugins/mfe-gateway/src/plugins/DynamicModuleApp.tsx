// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Dynamic Module Renderer — Enterprise Swiss Slate MFE shell cho mọi Plugin do AI Plugin Studio sinh ra.
import React, { useCallback, useEffect, useMemo, useState } from 'react';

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

function formatCellValue(val: unknown, col: DynamicColumn): string {
  if (val === null || val === undefined || val === '') return '—';
  if (col.type === 'number') {
    const n = Number(val);
    return Number.isFinite(n) ? new Intl.NumberFormat('vi-VN').format(n) : String(val);
  }
  if (col.type === 'date') {
    const s = String(val);
    return s.length >= 10 ? s.slice(0, 10) : s;
  }
  return String(val);
}

function StatusBadge({ value, statuses }: { value: unknown; statuses: DynamicStatusOption[] }) {
  const key = String(value ?? 'ACTIVE');
  const found = statuses.find((s) => s.value === key);
  const color = found ? TONE_COLOR[found.tone] : 'var(--mfe-dim)';
  return (
    <span className="mfe-badge" style={{ color }}>
      <span className="mfe-badge-dot" />
      {found?.label || key}
    </span>
  );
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

  return (
    <div className="mfe-module-shell">
      <header className="mfe-module-header">
        <div className="mfe-module-header-top">
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
              <h2 className="mfe-module-title">{schema.display_name}</h2>
              <span className="mfe-badge" style={{ color: 'var(--mfe-accent)' }}>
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
            onClick={() => props.navigate('')}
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
                onClick={() => props.navigate(`/${tab.id}`)}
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
          onOpenTab={(tabId) => props.navigate(`/${tabId}`)}
        />
      )}

      {route !== '' && activeTab && (
        <DynamicTablePage codeName={props.codeName} tab={activeTab} />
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
  onOpenTab: (tabId: string) => void;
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
        <div className="mfe-skeleton" style={{ height: 112 }} />
        <div className="mfe-skeleton" style={{ height: 112 }} />
        <div className="mfe-skeleton" style={{ height: 112 }} />
        <div className="mfe-skeleton" style={{ height: 112 }} />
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
  const maxCount = Math.max(1, ...Object.values(statusCounts));

  const computeKpi = (kpi: DynamicKpi): string => {
    const tblRows = rowsByTable[kpi.table] || [];
    if (kpi.agg === 'count_status') {
      const targetTab = props.schema.tabs.find((t) => t.table === kpi.table);
      const stField = targetTab?.status_field || 'status';
      return String(tblRows.filter((r) => String(r[stField] ?? '') === (kpi.status || 'ACTIVE')).length);
    }
    if (kpi.agg === 'sum' && kpi.field) {
      const total = tblRows.reduce((sum, r) => sum + (Number(r[kpi.field!]) || 0), 0);
      return new Intl.NumberFormat('vi-VN').format(total);
    }
    return String(tblRows.length);
  };

  const previewCols = (primaryTab?.columns || []).filter((c) => c.key !== statusField).slice(0, 2);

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

      <div className="mfe-kpi-grid">
        {props.schema.kpis.map((kpi, idx) => (
          <div key={`${kpi.label}-${idx}`} className="mfe-stat">
            <div className="mfe-stat-label">{kpi.label}</div>
            <div className="mfe-stat-value">{computeKpi(kpi)}</div>
            {kpi.sub && <div className="mfe-stat-sub">{kpi.sub}</div>}
          </div>
        ))}
      </div>

      {primaryTab && (
        <div className="mfe-panel-grid">
          <div className="mfe-panel">
            <h4 className="mfe-panel-title">Phân bổ trạng thái — {primaryTab.label}</h4>
            {primaryTab.statuses.map((st) => {
              const count = statusCounts[st.value] ?? 0;
              return (
                <div key={st.value} className="mfe-bar-row">
                  <span style={{ width: 132, color: 'var(--mfe-muted)', fontSize: '0.82rem' }}>
                    {st.label}
                  </span>
                  <div className="mfe-bar-track">
                    <div
                      className="mfe-bar-fill"
                      style={{ width: `${((count / maxCount) * 100).toFixed(0)}%` }}
                    />
                  </div>
                  <span style={{ width: 32, textAlign: 'right', fontWeight: 600 }}>
                    {count}
                  </span>
                </div>
              );
            })}
            <p className="mfe-note">
              Số liệu trực tiếp từ schema tenant cô lập của phân hệ {props.schema.display_name}.
            </p>
          </div>

          <div className="mfe-panel">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.8rem' }}>
              <h4 className="mfe-panel-title" style={{ margin: 0, borderBottom: 'none', paddingBottom: 0 }}>
                Cập nhật gần đây
              </h4>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                <button
                  type="button"
                  className="mfe-btn mfe-btn--primary"
                  style={{ minHeight: 30, padding: '0.25rem 0.7rem', fontSize: '0.78rem' }}
                  onClick={() => setShowQuickCreate(true)}
                >
                  + Thêm {primaryTab.singular}
                </button>
                <button
                  type="button"
                  className="mfe-btn"
                  style={{ minHeight: 30, padding: '0.25rem 0.7rem', fontSize: '0.78rem' }}
                  onClick={() => props.onOpenTab(primaryTab.id)}
                >
                  Xem tất cả
                </button>
              </div>
            </div>
            <div className="mfe-table-wrap">
              <table className="mfe-table">
                <thead>
                  <tr>
                    {previewCols.map((c) => (
                      <th key={c.key}>{c.label}</th>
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
                          <td key={c.key}>{formatCellValue(row[c.key], c)}</td>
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

function DynamicTablePage(props: { codeName: string; tab: DynamicTab }) {
  const { codeName, tab } = props;
  const [rows, setRows] = useState<RecordRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<RecordRow | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<RecordRow | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [updatingStatusId, setUpdatingStatusId] = useState<string | null>(null);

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
    setStatusFilter('ALL');
    load();
  }, [load]);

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
    const prevStatus = row[tab.status_field];
    if (String(prevStatus ?? '') === nextStatus) return;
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
        >
          <option value="ALL">Mọi trạng thái</option>
          {tab.statuses.map((st) => (
            <option key={st.value} value={st.value}>
              {st.label}
            </option>
          ))}
        </select>

        <button type="button" className="mfe-btn" onClick={load}>
          Làm mới
        </button>

        <button
          type="button"
          className="mfe-btn"
          onClick={handleExportCsv}
          disabled={filtered.length === 0}
        >
          Xuất CSV
        </button>

        <button
          type="button"
          className="mfe-btn mfe-btn--primary"
          onClick={() => setShowCreate(true)}
        >
          + Thêm {tab.singular}
        </button>
      </div>

      <div className="mfe-table-wrap">
        <table className="mfe-table">
          <thead>
            <tr>
              {tab.columns.map((col) => (
                <th key={col.key}>{col.label}</th>
              ))}
              <th>Hành động</th>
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
              filtered.map((row) => (
                <tr key={row.id}>
                  {tab.columns.map((col) => (
                    <td key={col.key}>
                      {col.key === tab.status_field && tab.statuses.length > 0 ? (
                        <select
                          aria-label={`Đổi trạng thái ${String(row.name || row.id)}`}
                          value={String(row[col.key] ?? tab.statuses[0]?.value ?? 'ACTIVE')}
                          disabled={updatingStatusId === row.id}
                          onChange={(e) => handleQuickStatusChange(row, e.target.value)}
                          style={{
                            color:
                              TONE_COLOR[
                                tab.statuses.find((s) => s.value === String(row[col.key]))?.tone ||
                                  'muted'
                              ],
                            border: '1px solid currentColor',
                            borderRadius: 999,
                            padding: '0.16rem 0.55rem',
                            fontSize: '0.75rem',
                            fontWeight: 600,
                            background: 'transparent',
                            cursor: updatingStatusId === row.id ? 'wait' : 'pointer',
                          }}
                        >
                          {tab.statuses.map((st) => (
                            <option key={st.value} value={st.value} style={{ color: 'var(--mfe-text)' }}>
                              {st.label}
                            </option>
                          ))}
                        </select>
                      ) : (
                        formatCellValue(row[col.key], col)
                      )}
                    </td>
                  ))}
                  <td style={{ whiteSpace: 'nowrap' }}>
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
              ))
            )}
          </tbody>
        </table>
      </div>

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
                    color: '#fff',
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
