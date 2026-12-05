// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// IT Helpdesk Module — Tổng quan: KPI + SLA vi phạm + tickets mới + top tri thức.
import React, { useEffect, useState } from 'react';
import type { ItTicket, KnowledgeArticle } from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { C, DataSourceBar, EmptyRow, InlineError, LoadingSkeleton, SimpleBadge, StatCard, TableWrap, td, th } from '../components/ui';

export function Dashboard() {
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
  const rated = tickets.filter((t) => t.feedback_rating != null);
  const avgRating = rated.length
    ? (rated.reduce((s, t) => s + (t.feedback_rating ?? 0), 0) / rated.length).toFixed(1)
    : '—';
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
        <StatCard label="Tickets đang mở" value={String(open.length)} sub={`Tổng ${tickets.length} yêu cầu`} />
        <StatCard label="Vi phạm SLA" value={String(breached.length)} sub="Quá hạn chưa đóng" />
        <StatCard label="Đã giải quyết" value={String(done.length)} sub="Đã xử lý và đóng" />
        <StatCard label="Hài lòng trung bình" value={`${avgRating}/5`} sub={`${rated.length} lượt đánh giá`} />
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
