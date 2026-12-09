// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// CRM Dashboard: KPI pipeline + Donut Ticket/Lead + Bar Pipeline cơ hội theo giai đoạn.
import React, { useEffect, useState } from 'react';
import { AlertTriangle, Award, Target, UserPlus } from 'lucide-react';
import {
  DonutStatusChart,
  MetricKpiCard,
  TrendBarAreaChart,
  formatCompactNumber,
} from '@shared/charts';
import type { Lead, Opportunity, Ticket } from '../types';
import { formatVND } from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { DataSourceBar, InlineError, LoadingSkeleton } from '../components/ui';

const OPEN_STAGES = ['PROSPECTING', 'QUALIFICATION', 'PROPOSAL', 'NEGOTIATION'];
const STAGE_LABELS: Record<string, string> = {
  PROSPECTING: 'Tiếp cận',
  QUALIFICATION: 'Đánh giá',
  PROPOSAL: 'Đề xuất',
  NEGOTIATION: 'Thương lượng',
};

export function Dashboard(props?: { onNavigate?: (sub: string) => void }) {
  const { mode, store, reason, message } = useStore();
  const [opps, setOpps] = useState<Opportunity[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!store) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [o, l, t] = await Promise.all([
          store.listOpportunities(),
          store.listLeads(),
          store.listTickets(),
        ]);
        if (!cancelled) {
          setOpps(o);
          setLeads(l);
          setTickets(t);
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

  const open = opps.filter((o) => OPEN_STAGES.includes(o.stage));
  const weighted = open.reduce((s, o) => s + (o.value * o.probability_pct) / 100, 0);
  const won = opps.filter((o) => o.stage === 'CLOSED_WON').reduce((s, o) => s + o.value, 0);
  const newLeads = leads.filter((l) => l.stage === 'NEW').length;
  const breached = tickets.filter(
    (t) => t.sla_deadline < new Date().toISOString() && !['RESOLVED', 'CLOSED'].includes(t.status),
  ).length;

  const pipelineChart = OPEN_STAGES.map((st) => {
    const rows = open.filter((o) => o.stage === st);
    return {
      stage: STAGE_LABELS[st] || st,
      value: rows.reduce((s, o) => s + Number(o.value || 0), 0),
    };
  });

  const bySource = leads.reduce<Record<string, number>>((a, l) => {
    const src = l.source || 'Khác';
    a[src] = (a[src] ?? 0) + 1;
    return a;
  }, {});
  const sourceDonut = Object.entries(bySource).map(([k, v]) => ({
    key: k,
    label: k,
    value: v,
  }));

  const byTicketStatus = tickets.reduce<Record<string, number>>((a, t) => {
    a[t.status] = (a[t.status] ?? 0) + 1;
    return a;
  }, {});
  const ticketDonut = Object.entries(byTicketStatus).map(([k, v]) => ({
    key: k,
    label: k,
    value: v,
  }));

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div className="mfe-kpi-grid">
        <MetricKpiCard
          label="Giá trị kỳ vọng"
          value={formatCompactNumber(weighted, true)}
          sub={`${open.length} cơ hội · ${formatVND(weighted)}`}
          tone="accent"
          icon={<Target size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/opportunities') : undefined}
        />
        <MetricKpiCard
          label="Đã chốt thành công"
          value={formatCompactNumber(won, true)}
          sub={formatVND(won)}
          tone="success"
          icon={<Award size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/opportunities') : undefined}
        />
        <MetricKpiCard
          label="Lead mới"
          value={newLeads}
          sub={`Tổng ${leads.length} khách tiềm năng`}
          progressPct={leads.length > 0 ? Math.round((newLeads / leads.length) * 100) : 0}
          tone="violet"
          icon={<UserPlus size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/leads') : undefined}
        />
        <MetricKpiCard
          label="Ticket quá SLA"
          value={breached}
          sub={`Tổng ${tickets.length} yêu cầu hỗ trợ`}
          tone="danger"
          alert={breached > 0}
          icon={<AlertTriangle size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/tickets') : undefined}
        />
      </div>

      <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Pipeline cơ hội bán hàng</h4>
          <TrendBarAreaChart
            data={pipelineChart}
            xKey="stage"
            currency
            series={[{ dataKey: 'value', label: 'Giá trị cơ hội', color: 'var(--mfe-accent)' }]}
          />
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">
            {tickets.length > 0 ? 'Trạng thái Ticket hỗ trợ' : 'Khách hàng tiềm năng theo nguồn'}
          </h4>
          <DonutStatusChart
            data={tickets.length > 0 ? ticketDonut : sourceDonut}
            totalLabel={tickets.length > 0 ? 'Tickets' : 'Leads'}
            onSelectStatus={
              props?.onNavigate
                ? () => props.onNavigate!(tickets.length > 0 ? '/tickets' : '/leads')
                : undefined
            }
          />
          <p className="mfe-note">
            Dữ liệu đồng bộ tự động từ kênh tiếp nhận khách hàng tiềm năng và phễu bán hàng.
          </p>
        </div>
      </div>

      {tickets.length > 0 && sourceDonut.length > 0 && (
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Nguồn khách hàng tiềm năng (Leads)</h4>
          <TrendBarAreaChart
            data={sourceDonut.map((s) => ({ name: s.label, count: s.value }))}
            xKey="name"
            series={[{ dataKey: 'count', label: 'Số Lead', color: 'var(--mfe-violet)' }]}
            height={190}
          />
        </div>
      )}
    </div>
  );
}
