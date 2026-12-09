// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Asset Module — Dashboard: KPI + Donut phân bổ trạng thái + Bar theo danh mục + bảo trì sắp tới.
import React, { useEffect, useState } from 'react';
import { Archive, Box, PackageCheck, Trash2 } from 'lucide-react';
import {
  DeadlineBadge,
  DonutStatusChart,
  MetricKpiCard,
  TrendBarAreaChart,
  formatCompactNumber,
} from '@shared/charts';
import { STATUS_LABEL, formatVND, type AssetItem, type DisposalRequest, type MaintenanceLog } from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { DataSourceBar, EmptyRow, InlineError, LoadingSkeleton, TableWrap, td, th } from '../components/ui';

export function Dashboard(props?: { onNavigate?: (sub: string) => void }) {
  const { mode, store, reason, message } = useStore();
  const [items, setItems] = useState<AssetItem[]>([]);
  const [maintenance, setMaintenance] = useState<MaintenanceLog[]>([]);
  const [disposals, setDisposals] = useState<DisposalRequest[]>([]);
  const [cats, setCats] = useState<{ id: string; name: string; code: string }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!store) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [it, mt, dp, ct] = await Promise.all([
          store.listItems(),
          store.listMaintenance(),
          store.listDisposals(),
          store.listCategories(),
        ]);
        if (!cancelled) {
          setItems(it);
          setMaintenance(mt);
          setDisposals(dp);
          setCats(ct);
        }
      } catch (e) {
        if (!cancelled) setError(errText(e));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [store]);

  if (!store || loading) return <LoadingSkeleton />;

  const totalValue = items
    .filter((i) => i.status !== 'DISPOSED')
    .reduce((s, i) => s + Number(i.book_value_remaining || 0), 0);
  const byStatus = items.reduce<Record<string, number>>((acc, i) => {
    acc[i.status] = (acc[i.status] ?? 0) + 1;
    return acc;
  }, {});
  const assignedCount = byStatus['ASSIGNED'] ?? 0;
  const assignedPct = items.length > 0 ? Math.round((assignedCount / items.length) * 100) : 0;
  const upcoming = [...maintenance]
    .sort((a, b) => (a.next_due || '').localeCompare(b.next_due || ''))
    .slice(0, 6);
  const pendingDisposals = disposals.filter((d) => d.status === 'PENDING').length;

  const donutData = (Object.keys(STATUS_LABEL) as Array<keyof typeof STATUS_LABEL>).map((st) => ({
    key: st,
    label: STATUS_LABEL[st],
    value: byStatus[st] ?? 0,
  }));

  const categoryChart = cats
    .map((c) => ({
      name: c.code || c.name,
      count: items.filter((i) => i.category_id === c.id).length,
    }))
    .filter((c) => c.count > 0 || cats.length <= 6);

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div className="mfe-kpi-grid">
        <MetricKpiCard
          label="Tổng tài sản"
          value={items.length}
          sub={`${byStatus['AVAILABLE'] ?? 0} sẵn sàng`}
          tone="accent"
          icon={<Box size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/assets') : undefined}
        />
        <MetricKpiCard
          label="Giá trị còn lại"
          value={formatCompactNumber(totalValue, true)}
          sub={formatVND(totalValue)}
          tone="violet"
          icon={<Archive size={16} />}
        />
        <MetricKpiCard
          label="Đang cấp phát"
          value={assignedCount}
          progressPct={assignedPct}
          tone="success"
          icon={<PackageCheck size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/assets') : undefined}
        />
        <MetricKpiCard
          label="Chờ thanh lý"
          value={pendingDisposals}
          sub={pendingDisposals > 0 ? 'Đề xuất chờ duyệt' : 'Không có đề xuất tồn'}
          tone="warning"
          alert={pendingDisposals > 0}
          icon={<Trash2 size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/disposals') : undefined}
        />
      </div>

      <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Phân bổ trạng thái tài sản</h4>
          <DonutStatusChart
            data={donutData}
            totalLabel="Tài sản"
            onSelectStatus={props?.onNavigate ? () => props.onNavigate!('/assets') : undefined}
          />
          <p className="mfe-note">
            Giá trị còn lại được tính theo phương pháp khấu hao đường thẳng định kỳ.
          </p>
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Tài sản theo danh mục</h4>
          <TrendBarAreaChart
            data={categoryChart}
            xKey="name"
            series={[{ dataKey: 'count', label: 'Số lượng tài sản', color: 'var(--mfe-accent)' }]}
            emptyText="Chưa có dữ liệu theo danh mục."
          />
        </div>
      </div>

      <div className="mfe-panel">
        <h4 className="mfe-panel-title">Lịch bảo trì sắp tới</h4>
        <TableWrap>
          <thead>
            <tr>
              <th style={th}>Mã tài sản</th>
              <th style={th}>Hạn bảo trì</th>
              <th style={th}>Loại</th>
            </tr>
          </thead>
          <tbody>
            {upcoming.length === 0 ? (
              <EmptyRow colSpan={3} text="Chưa có lịch bảo trì sắp tới." />
            ) : (
              upcoming.map((m) => {
                const item = items.find((i) => i.id === m.asset_id);
                return (
                  <tr key={m.id}>
                    <td style={td}>
                      <strong>{item?.code ?? '—'}</strong>
                    </td>
                    <td style={td}>
                      <DeadlineBadge date={m.next_due} />
                    </td>
                    <td style={td}>{m.type}</td>
                  </tr>
                );
              })
            )}
          </tbody>
        </TableWrap>
        <p className="mfe-note">
          Hệ thống tự động gửi thông báo nhắc lịch khi tài sản sắp đến kỳ bảo trì.
        </p>
      </div>
    </div>
  );
}
