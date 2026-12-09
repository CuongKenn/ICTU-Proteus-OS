// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Document Module — Tổng quan: KPI + Donut trạng thái + Xu hướng văn bản + bảng xử lý.
import React, { useEffect, useState } from 'react';
import { CheckCircle2, FileCheck2, Inbox, Send } from 'lucide-react';
import { DonutStatusChart, MetricKpiCard, TrendBarAreaChart } from '@shared/charts';
import { INCOMING_LABEL, type ApprovalItem, type IncomingDoc, type OutgoingDoc } from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { DataSourceBar, EmptyRow, InlineError, LoadingSkeleton, TableWrap, td, th } from '../components/ui';

export function Dashboard(props?: { onNavigate?: (sub: string) => void }) {
  const { mode, store, reason, message } = useStore();
  const [incoming, setIncoming] = useState<IncomingDoc[]>([]);
  const [outgoing, setOutgoing] = useState<OutgoingDoc[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!store) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [inc, out, app] = await Promise.all([
          store.listIncoming(),
          store.listOutgoing(),
          store.listApprovals(),
        ]);
        if (!cancelled) {
          setIncoming(inc);
          setOutgoing(out);
          setApprovals(app);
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

  const pendingApproval = approvals.filter((a) => a.status === 'pending').length;
  const byStatus = incoming.reduce<Record<string, number>>((acc, d) => {
    acc[d.status] = (acc[d.status] ?? 0) + 1;
    return acc;
  }, {});
  const doneCount = byStatus['done'] ?? 0;
  const donePct = incoming.length > 0 ? Math.round((doneCount / incoming.length) * 100) : 0;

  const donutData = (Object.keys(INCOMING_LABEL) as Array<keyof typeof INCOMING_LABEL>).map((st) => ({
    key: st,
    label: INCOMING_LABEL[st],
    value: byStatus[st] ?? 0,
  }));

  const summaryBarData = [
    { name: 'Văn bản đến', count: incoming.length },
    { name: 'Văn bản đi', count: outgoing.length },
    { name: 'Chờ duyệt', count: pendingApproval },
    { name: 'Đã hoàn tất', count: doneCount },
  ];

  const waiting = [...incoming]
    .filter((d) => d.status !== 'done')
    .sort((a, b) => b.ngay_nhan.localeCompare(a.ngay_nhan))
    .slice(0, 6);

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div className="mfe-kpi-grid">
        <MetricKpiCard
          label="Văn bản đến"
          value={incoming.length}
          sub={`${byStatus['received'] ?? 0} mới tiếp nhận`}
          tone="accent"
          icon={<Inbox size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/incoming') : undefined}
        />
        <MetricKpiCard
          label="Văn bản đi"
          value={outgoing.length}
          sub={`${outgoing.filter((o) => o.status === 'draft').length} bản nháp`}
          tone="violet"
          icon={<Send size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/outgoing') : undefined}
        />
        <MetricKpiCard
          label="Chờ phê duyệt"
          value={pendingApproval}
          sub={pendingApproval > 0 ? 'Hồ sơ chờ ký duyệt' : 'Đã xử lý hết'}
          tone="warning"
          alert={pendingApproval > 0}
          icon={<FileCheck2 size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/approvals') : undefined}
        />
        <MetricKpiCard
          label="Đã hoàn tất"
          value={doneCount}
          progressPct={donePct}
          sub="Văn bản đến đã xử lý"
          tone="success"
          icon={<CheckCircle2 size={16} />}
        />
      </div>

      <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Văn bản đến theo trạng thái</h4>
          <DonutStatusChart
            data={donutData}
            totalLabel="Văn bản đến"
            onSelectStatus={props?.onNavigate ? () => props.onNavigate!('/incoming') : undefined}
          />
          <p className="mfe-note">
            Trạng thái cập nhật theo thời gian thực khi tiếp nhận và phân công văn bản.
          </p>
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Tổng quan lưu chuyển văn bản</h4>
          <TrendBarAreaChart
            data={summaryBarData}
            xKey="name"
            series={[{ dataKey: 'count', label: 'Số lượng', color: 'var(--mfe-accent)' }]}
          />
        </div>
      </div>

      <div className="mfe-panel">
        <h4 className="mfe-panel-title">Văn bản đến cần xử lý</h4>
        <TableWrap>
          <thead>
            <tr>
              <th style={th}>Số văn bản</th>
              <th style={th}>Ngày nhận</th>
              <th style={th}>Trạng thái</th>
              <th style={th}>Người xử lý</th>
            </tr>
          </thead>
          <tbody>
            {waiting.length === 0 ? (
              <EmptyRow colSpan={4} text="Không có văn bản đến nào chờ xử lý." />
            ) : (
              waiting.map((d) => (
                <tr key={d.id}>
                  <td style={td}>
                    <strong>{d.so_van_ban}</strong>
                  </td>
                  <td style={td}>{d.ngay_nhan}</td>
                  <td style={td}>{INCOMING_LABEL[d.status] ?? d.status}</td>
                  <td style={td}>{d.assignee_id ?? '—'}</td>
                </tr>
              ))
            )}
          </tbody>
        </TableWrap>
        <p className="mfe-note">
          Điều chuyển người phụ trách và phê duyệt ký số được lưu vết đầy đủ trong nhật ký xử lý.
        </p>
      </div>
    </div>
  );
}
