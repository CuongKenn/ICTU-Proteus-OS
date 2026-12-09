// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// HR Core — Tổng quan: KPI headcount + Donut phòng ban + Bar đơn nghỉ phép + đơn gần đây.
import React, { useEffect, useState } from 'react';
import { Building2, CalendarClock, Users, Wallet } from 'lucide-react';
import {
  DonutStatusChart,
  MetricKpiCard,
  TrendBarAreaChart,
  formatCompactNumber,
} from '@shared/charts';
import {
  LEAVE_STATUS_COLOR,
  LEAVE_STATUS_LABEL,
  formatVND,
  isPendingLeave,
  type Department,
  type Employee,
  type LeaveRequest,
  type PayrollRecord,
} from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { DataSourceBar, EmptyRow, InlineError, LoadingSkeleton, SimpleBadge, TableWrap, td, th } from '../components/ui';

export function Dashboard(props?: { onNavigate?: (sub: string) => void }) {
  const { mode, store, reason, message } = useStore();
  const [depts, setDepts] = useState<Department[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [leaves, setLeaves] = useState<LeaveRequest[]>([]);
  const [payroll, setPayroll] = useState<PayrollRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!store) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [dp, em, lv, pr] = await Promise.all([
          store.listDepartments(),
          store.listEmployees(),
          store.listLeaveRequests(),
          store.listPayroll().catch(() => [] as PayrollRecord[]),
        ]);
        if (!cancelled) {
          setDepts(dp);
          setEmployees(em);
          setLeaves(lv);
          setPayroll(pr);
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

  const active = employees.filter((e) => e.status === 'active').length;
  const activePct = employees.length > 0 ? Math.round((active / employees.length) * 100) : 0;
  const pending = leaves.filter((l) => isPendingLeave(l.status)).length;
  const totalPayroll = payroll.reduce((s, p) => s + Number(p.amount ?? 0), 0);
  const nameOf = (id: string) => employees.find((e) => e.id === id)?.full_name ?? '—';

  const deptDonutData = depts.map((d) => ({
    key: d.id,
    label: d.name,
    value: employees.filter((e) => e.department_id === d.id && e.status === 'active').length,
  }));

  const leaveStatusChart = (Object.keys(LEAVE_STATUS_LABEL) as Array<keyof typeof LEAVE_STATUS_LABEL>)
    .map((st) => {
      const matched = leaves.filter((l) => l.status === st);
      return {
        name: LEAVE_STATUS_LABEL[st],
        count: matched.length,
        days: matched.reduce((s, l) => s + Number(l.duration_days || 0), 0),
      };
    })
    .filter((x) => x.count > 0 || x.days > 0);

  const recent = [...leaves]
    .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))
    .slice(0, 5);

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div className="mfe-kpi-grid">
        <MetricKpiCard
          label="Tổng nhân viên"
          value={employees.length}
          sub={`${active} đang làm việc`}
          progressPct={activePct}
          tone="accent"
          icon={<Users size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/employees') : undefined}
        />
        <MetricKpiCard
          label="Phòng ban"
          value={depts.length}
          sub="Cơ cấu tổ chức hiện hành"
          tone="success"
          icon={<Building2 size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/departments') : undefined}
        />
        <MetricKpiCard
          label="Đơn chờ duyệt"
          value={pending}
          sub={pending > 0 ? 'Đơn nghỉ phép chờ xử lý' : 'Không có đơn tồn'}
          tone="warning"
          alert={pending > 0}
          icon={<CalendarClock size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/leaves') : undefined}
        />
        <MetricKpiCard
          label="Tổng lương kỳ này"
          value={formatCompactNumber(totalPayroll, true)}
          sub={totalPayroll > 0 ? `${payroll.length} phiếu · ${formatVND(totalPayroll)}` : 'Chưa phát sinh kỳ lương'}
          tone="violet"
          icon={<Wallet size={16} />}
        />
      </div>

      <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Nhân sự theo phòng ban</h4>
          <DonutStatusChart
            data={deptDonutData}
            totalLabel="Đang làm việc"
            onSelectStatus={props?.onNavigate ? () => props.onNavigate!('/employees') : undefined}
            emptyText="Chưa có nhân sự đang làm việc theo phòng ban."
          />
          <p className="mfe-note">
            Thống kê tính nhân sự đang trong trạng thái làm việc chính thức.
          </p>
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Tình hình nghỉ phép theo trạng thái</h4>
          <TrendBarAreaChart
            data={leaveStatusChart}
            xKey="name"
            series={[
              { dataKey: 'count', label: 'Số đơn', color: 'var(--mfe-accent)' },
              { dataKey: 'days', label: 'Tổng ngày nghỉ', color: 'var(--mfe-warning)' },
            ]}
            emptyText="Chưa có dữ liệu đơn nghỉ phép."
          />
        </div>
      </div>

      <div className="mfe-panel">
        <h4 className="mfe-panel-title">Đơn nghỉ gần đây</h4>
        <TableWrap>
          <thead>
            <tr>
              <th style={th}>Nhân viên</th>
              <th style={th}>Khoảng nghỉ</th>
              <th style={th}>Trạng thái</th>
            </tr>
          </thead>
          <tbody>
            {recent.length === 0 ? (
              <EmptyRow colSpan={3} text="Chưa có đơn nghỉ phép gần đây." />
            ) : (
              recent.map((l) => (
                <tr key={l.id}>
                  <td style={td}>{nameOf(l.employee_id)}</td>
                  <td style={td}>
                    {l.start_date} → {l.end_date} ({l.duration_days} ngày)
                  </td>
                  <td style={td}>
                    <SimpleBadge text={LEAVE_STATUS_LABEL[l.status]} color={LEAVE_STATUS_COLOR[l.status]} />
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </TableWrap>
        <p className="mfe-note">
          Đơn nghỉ phép tự động gửi yêu cầu phê duyệt tới quản lý trực tiếp.
        </p>
      </div>
    </div>
  );
}
