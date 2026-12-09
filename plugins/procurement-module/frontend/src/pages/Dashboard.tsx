// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Procurement Module — Tổng quan: KPI + Donut đề xuất + Bar PO theo trạng thái + hợp đồng sắp hết hạn.
import React, { useEffect, useState } from 'react';
import { ClipboardList, FileWarning, ShoppingBag, Wallet } from 'lucide-react';
import {
  DeadlineBadge,
  DonutStatusChart,
  MetricKpiCard,
  TrendBarAreaChart,
  formatCompactNumber,
} from '@shared/charts';
import {
  PO_STATUS_LABEL,
  REQUEST_STATUS_LABEL,
  formatVND,
  type Contract,
  type PurchaseOrder,
  type PurchaseRequest,
  type Vendor,
} from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { Badge, C, DataSourceBar, EmptyRow, InlineError, LoadingSkeleton, TableWrap, td, th } from '../components/ui';

export function Dashboard(props?: { onNavigate?: (sub: string) => void }) {
  const { mode, store, reason, message } = useStore();
  const [requests, setRequests] = useState<PurchaseRequest[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [pos, setPOs] = useState<PurchaseOrder[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!store) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [rq, vd, ct, po] = await Promise.all([
          store.listRequests(),
          store.listVendors(),
          store.listContracts(),
          store.listPOs(),
        ]);
        if (!cancelled) {
          setRequests(rq);
          setVendors(vd);
          setContracts(ct);
          setPOs(po);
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

  const pendingReq = requests.filter((r) => r.status === 'submitted');
  const pendingPO = pos.filter((p) => p.status === 'pending');
  const approvedValue = pos
    .filter((p) => p.status === 'approved' || p.status === 'delivered')
    .reduce((s, p) => s + Number(p.total_amount || 0), 0);
  const now = new Date().toISOString().slice(0, 10);
  const soonEnd = (d: string) => d >= now && d <= addDays(now, 30);
  const expiring = contracts.filter((c) => c.status === 'active' && soonEnd(c.end_date));
  const vendorName = (id: string) => vendors.find((v) => v.id === id)?.name ?? '—';

  const reqStatusCounts = requests.reduce<Record<string, number>>((acc, r) => {
    acc[r.status] = (acc[r.status] ?? 0) + 1;
    return acc;
  }, {});
  const reqDonut = (Object.keys(REQUEST_STATUS_LABEL) as Array<keyof typeof REQUEST_STATUS_LABEL>).map(
    (st) => ({
      key: st,
      label: REQUEST_STATUS_LABEL[st],
      value: reqStatusCounts[st] ?? 0,
    }),
  );

  const poChart = (Object.keys(PO_STATUS_LABEL) as Array<keyof typeof PO_STATUS_LABEL>).map((st) => ({
    name: PO_STATUS_LABEL[st],
    amount: pos.filter((p) => p.status === st).reduce((s, p) => s + Number(p.total_amount || 0), 0),
  }));

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div className="mfe-kpi-grid">
        <MetricKpiCard
          label="Đề xuất chờ duyệt"
          value={pendingReq.length}
          sub={`Tổng ${requests.length} đề xuất`}
          tone="warning"
          alert={pendingReq.length > 0}
          icon={<ClipboardList size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/requests') : undefined}
        />
        <MetricKpiCard
          label="PO chờ duyệt"
          value={pendingPO.length}
          sub={`Tổng ${pos.length} đơn · ${vendors.length} NCC`}
          tone="accent"
          alert={pendingPO.length > 0}
          icon={<ShoppingBag size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/requests') : undefined}
        />
        <MetricKpiCard
          label="Giá trị PO đã duyệt"
          value={formatCompactNumber(approvedValue, true)}
          sub={formatVND(approvedValue)}
          tone="success"
          icon={<Wallet size={16} />}
        />
        <MetricKpiCard
          label="Hợp đồng sắp hết hạn"
          value={expiring.length}
          sub="Hết hạn trong 30 ngày"
          tone="danger"
          alert={expiring.length > 0}
          icon={<FileWarning size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/contracts') : undefined}
        />
      </div>

      <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Trạng thái đề xuất mua sắm</h4>
          <DonutStatusChart
            data={reqDonut}
            totalLabel="Đề xuất"
            onSelectStatus={props?.onNavigate ? () => props.onNavigate!('/requests') : undefined}
          />
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Giá trị đơn đặt hàng (PO) theo trạng thái</h4>
          <TrendBarAreaChart
            data={poChart}
            xKey="name"
            currency
            series={[{ dataKey: 'amount', label: 'Giá trị PO', color: 'var(--mfe-violet)' }]}
          />
        </div>
      </div>

      <div className="mfe-panel-grid">
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Đề xuất chờ duyệt</h4>
          <TableWrap>
            <thead>
              <tr>
                <th style={th}>Hạng mục</th>
                <th style={th}>Ước tính</th>
                <th style={th}>Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              {pendingReq.length === 0 ? (
                <EmptyRow colSpan={3} text="Không có đề xuất chờ duyệt." />
              ) : (
                pendingReq.slice(0, 5).map((r) => (
                  <tr key={r.id}>
                    <td style={td}>
                      <b>{r.item_name}</b>
                      <div style={{ color: C.muted, fontSize: '.78rem' }}>{r.requester_name}</div>
                    </td>
                    <td style={td}>{formatVND(r.estimated_cost)}</td>
                    <td style={td}><Badge text={REQUEST_STATUS_LABEL[r.status]} status={r.status} /></td>
                  </tr>
                ))
              )}
            </tbody>
          </TableWrap>
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Hợp đồng sắp hết hạn</h4>
          <TableWrap>
            <thead>
              <tr>
                <th style={th}>Nhà cung cấp</th>
                <th style={th}>Hết hạn</th>
                <th style={th}>Giá trị</th>
              </tr>
            </thead>
            <tbody>
              {expiring.length === 0 ? (
                <EmptyRow colSpan={3} text="Không có hợp đồng nào sắp hết hạn." />
              ) : (
                expiring.map((c) => (
                  <tr key={c.id}>
                    <td style={td}>{vendorName(c.vendor_id)}</td>
                    <td style={td}>
                      <DeadlineBadge date={c.end_date} completed={c.status !== 'active'} />
                    </td>
                    <td style={td}>{formatVND(c.value)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </TableWrap>
          <p className="mfe-note">
            Cảnh báo gia hạn hợp đồng được rà soát và gửi định kỳ vào thứ Hai hàng tuần.
          </p>
        </div>
      </div>
    </div>
  );
}

function addDays(iso: string, n: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
