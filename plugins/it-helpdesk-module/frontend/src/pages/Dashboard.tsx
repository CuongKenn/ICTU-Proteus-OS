// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// IT Helpdesk Module — Tổng quan: KPI + Donut trạng thái Ticket + Bar mức độ ưu tiên + bảng mới nhất.
import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, LifeBuoy, Star } from 'lucide-react';
import { DonutStatusChart, MetricKpiCard, TrendBarAreaChart } from '@shared/charts';
import type { ItTicket, KnowledgeArticle } from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { C, DataSourceBar, EmptyRow, InlineError, LoadingSkeleton, SimpleBadge, TableWrap, td, th } from '../components/ui';

export function Dashboard(props?: { onNavigate?: (sub: string) => void }) {
  const { mode, store, reason, message } = useStore();
  const [tickets, setTickets] = useState<ItTicket[]>([]);
  const [knowledge, setKnowledge] = useState<KnowledgeArticle[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!store) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [t, k] = await Promise.all([store.listTickets(), store.listKnowledge()]);
        if (!cancelled) {
          setTickets(t);
          setKnowledge(k);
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

  const open = tickets.filter((t) => !['RESOLVED', 'CLOSED'].includes(t.status));
  const breached = open.filter((t) => t.sla_deadline && new Date(t.sla_deadline).getTime() < Date.now());
  const done = tickets.filter((t) => ['RESOLVED', 'CLOSED'].includes(t.status));
  const donePct = tickets.length > 0 ? Math.round((done.length / tickets.length) * 100) : 0;
  const rated = tickets.filter((t) => t.feedback_rating != null);
  const avgRating = rated.length
    ? (rated.reduce((s, t) => s + (t.feedback_rating ?? 0), 0) / rated.length).toFixed(1)
    : '—';

  const statusCounts = tickets.reduce<Record<string, number>>((acc, t) => {
    acc[t.status] = (acc[t.status] ?? 0) + 1;
    return acc;
  }, {});
  const ticketDonut = Object.entries(statusCounts).map(([k, v]) => ({
    key: k,
    label: k,
    value: v,
  }));

  const priorityCounts = tickets.reduce<Record<string, number>>((acc, t) => {
    const p = t.priority || 'P3';
    acc[p] = (acc[p] ?? 0) + 1;
    return acc;
  }, {});
  const priorityChart = Object.entries(priorityCounts)
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([priority, count]) => ({ priority, count }));

  const newest = [...tickets]
    .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))
    .slice(0, 5);
  const topKb = [...knowledge]
    .filter((k) => k.is_published)
    .sort((a, b) => b.view_count - a.view_count)
    .slice(0, 5);

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div className="mfe-kpi-grid">
        <MetricKpiCard
          label="Tickets đang mở"
          value={open.length}
          sub={`Tổng ${tickets.length} yêu cầu`}
          tone="accent"
          icon={<LifeBuoy size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/tickets') : undefined}
        />
        <MetricKpiCard
          label="Vi phạm SLA"
          value={breached.length}
          sub={breached.length > 0 ? 'Quá hạn chưa đóng' : 'Đạt chuẩn SLA'}
          tone="danger"
          alert={breached.length > 0}
          icon={<AlertTriangle size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/sla') : undefined}
        />
        <MetricKpiCard
          label="Đã giải quyết"
          value={done.length}
          sub="Đã xử lý và đóng"
          progressPct={donePct}
          tone="success"
          icon={<CheckCircle2 size={16} />}
        />
        <MetricKpiCard
          label="Hài lòng trung bình"
          value={`${avgRating}/5`}
          sub={`${rated.length} lượt đánh giá · ${topKb.length} KB`}
          tone="violet"
          icon={<Star size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/knowledge') : undefined}
        />
      </div>

      <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Ticket theo trạng thái</h4>
          <DonutStatusChart
            data={ticketDonut}
            totalLabel="Tickets"
            onSelectStatus={props?.onNavigate ? () => props.onNavigate!('/tickets') : undefined}
          />
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Phân bổ mức độ ưu tiên</h4>
          <TrendBarAreaChart
            data={priorityChart}
            xKey="priority"
            series={[{ dataKey: 'count', label: 'Số Ticket', color: 'var(--mfe-warning)' }]}
          />
        </div>
      </div>

      <div className="mfe-panel-grid">
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Yêu cầu mới nhất</h4>
          <TableWrap>
            <thead>
              <tr>
                <th style={th}>Tiêu đề</th>
                <th style={th}>Ưu tiên</th>
                <th style={th}>Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              {newest.length === 0 ? (
                <EmptyRow colSpan={3} text="Chưa có yêu cầu hỗ trợ nào." />
              ) : (
                newest.map((t) => (
                  <tr key={t.id}>
                    <td style={td}>
                      <b>{t.title}</b>
                      <div style={{ color: C.muted, fontSize: '.78rem' }}>{t.requester_name}</div>
                    </td>
                    <td style={td}>
                      <SimpleBadge text={t.priority} color={pColor(t.priority)} />
                    </td>
                    <td style={td}>{t.status}</td>
                  </tr>
                ))
              )}
            </tbody>
          </TableWrap>
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Bài viết được xem nhiều</h4>
          <TableWrap>
            <thead>
              <tr>
                <th style={th}>Bài viết</th>
                <th style={th}>Lượt xem</th>
              </tr>
            </thead>
            <tbody>
              {topKb.length === 0 ? (
                <EmptyRow colSpan={2} text="Chưa có bài viết hướng dẫn nào." />
              ) : (
                topKb.map((k) => (
                  <tr key={k.id}>
                    <td style={td}>{k.title}</td>
                    <td style={td}>{k.view_count}</td>
                  </tr>
                ))
              )}
            </tbody>
          </TableWrap>
          <p className="mfe-note">
            Thời hạn xử lý được tính tự động theo chính sách SLA và cảnh báo leo thang mỗi 30 phút.
          </p>
        </div>
      </div>
    </div>
  );
}

function pColor(p: string): string {
  return p === 'P1' ? 'var(--mfe-danger)' : p === 'P2' ? 'var(--mfe-warning)' : 'var(--mfe-accent)';
}
