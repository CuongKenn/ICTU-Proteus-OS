// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Project Module — Tổng quan: KPI dự án/task + Donut trạng thái + Bar ngân sách + bảng cột mốc trực quan.
import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckSquare, FolderKanban, Wallet } from 'lucide-react';
import {
  DeadlineBadge,
  DonutStatusChart,
  MetricKpiCard,
  ProgressCell,
  TrendBarAreaChart,
  formatCompactNumber,
} from '@shared/charts';
import { PROJECT_STATUS_LABEL, formatVND, type Milestone, type Project, type ProjectTask } from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { DataSourceBar, EmptyRow, InlineError, LoadingSkeleton, TableWrap, td, th } from '../components/ui';

export function Dashboard(props?: { onNavigate?: (sub: string) => void }) {
  const { mode, store, reason, message } = useStore();
  const [projects, setProjects] = useState<Project[]>([]);
  const [tasks, setTasks] = useState<ProjectTask[]>([]);
  const [milestones, setMilestones] = useState<Milestone[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!store) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [p, t, m] = await Promise.all([
          store.listProjects(),
          store.listTasks(),
          store.listMilestones(),
        ]);
        if (!cancelled) {
          setProjects(p);
          setTasks(t);
          setMilestones(m);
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

  const active = projects.filter((p) => p.status === 'ACTIVE').length;
  const doneTasks = tasks.filter((t) => t.status === 'DONE').length;
  const doneTaskPct = tasks.length > 0 ? Math.round((doneTasks / tasks.length) * 100) : 0;
  const today = new Date().toISOString().slice(0, 10);
  const overdue = tasks.filter((t) => t.status !== 'DONE' && t.due_date && t.due_date < today);
  const totalBudget = projects
    .filter((p) => p.status !== 'CANCELLED')
    .reduce((s, p) => s + Number(p.budget || 0), 0);

  const byStatus = projects.reduce<Record<string, number>>((acc, p) => {
    acc[p.status] = (acc[p.status] ?? 0) + 1;
    return acc;
  }, {});

  const donutData = (Object.keys(PROJECT_STATUS_LABEL) as Array<keyof typeof PROJECT_STATUS_LABEL>).map(
    (st) => ({
      key: st,
      label: PROJECT_STATUS_LABEL[st],
      value: byStatus[st] ?? 0,
    }),
  );

  const budgetChartData = [...projects]
    .filter((p) => p.status !== 'CANCELLED')
    .sort((a, b) => Number(b.budget || 0) - Number(a.budget || 0))
    .slice(0, 6)
    .map((p) => ({
      name: p.code || p.name,
      budget: Number(p.budget || 0),
    }));

  const upcomingMilestones = [...milestones].sort((a, b) => a.due_date.localeCompare(b.due_date)).slice(0, 6);
  const projName = (id: string) => projects.find((p) => p.id === id)?.code ?? '—';

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div className="mfe-kpi-grid">
        <MetricKpiCard
          label="Tổng dự án"
          value={projects.length}
          sub={`${active} đang triển khai`}
          tone="accent"
          icon={<FolderKanban size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/projects') : undefined}
        />
        <MetricKpiCard
          label="Tổng ngân sách"
          value={formatCompactNumber(totalBudget, true)}
          sub={formatVND(totalBudget)}
          tone="violet"
          icon={<Wallet size={16} />}
        />
        <MetricKpiCard
          label="Công việc hoàn thành"
          value={`${doneTasks}/${tasks.length}`}
          progressPct={doneTaskPct}
          tone="success"
          icon={<CheckSquare size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/tasks') : undefined}
        />
        <MetricKpiCard
          label="Công việc quá hạn"
          value={overdue.length}
          sub={overdue.length > 0 ? 'Chưa hoàn thành trễ hạn' : 'Đúng tiến độ'}
          tone="danger"
          alert={overdue.length > 0}
          icon={<AlertTriangle size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/tasks') : undefined}
        />
      </div>

      <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Phân bổ trạng thái dự án</h4>
          <DonutStatusChart
            data={donutData}
            totalLabel="Dự án"
            onSelectStatus={props?.onNavigate ? () => props.onNavigate!('/projects') : undefined}
          />
          <p className="mfe-note">
            Tỷ lệ phần trăm tính trực tiếp trên tổng số dự án hiện có. Bấm vào trạng thái để xem danh sách.
          </p>
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Ngân sách theo dự án</h4>
          <TrendBarAreaChart
            data={budgetChartData}
            xKey="name"
            currency
            series={[{ dataKey: 'budget', label: 'Ngân sách', color: 'var(--mfe-violet)' }]}
            emptyText="Chưa có dữ liệu ngân sách dự án."
          />
        </div>
      </div>

      <div className="mfe-panel">
        <h4 className="mfe-panel-title">Cột mốc sắp tới &amp; Cảnh báo hạn</h4>
        <TableWrap>
          <thead>
            <tr>
              <th style={th}>Dự án</th>
              <th style={th}>Cột mốc</th>
              <th style={th}>Thời hạn</th>
              <th style={th}>Tiến độ</th>
            </tr>
          </thead>
          <tbody>
            {upcomingMilestones.length === 0 ? (
              <EmptyRow colSpan={4} text="Chưa có cột mốc dự án sắp tới." />
            ) : (
              upcomingMilestones.map((m) => (
                <tr key={m.id}>
                  <td style={td}>
                    <strong>{projName(m.project_id)}</strong>
                  </td>
                  <td style={td}>{m.name}</td>
                  <td style={td}>
                    <DeadlineBadge date={m.due_date} progressPct={m.completion_pct} />
                  </td>
                  <td style={td}>
                    <ProgressCell value={m.completion_pct} />
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </TableWrap>
        <p className="mfe-note">
          Hệ thống tự động gửi nhắc nhở trước thời hạn của từng cột mốc dự án.
        </p>
      </div>
    </div>
  );
}
