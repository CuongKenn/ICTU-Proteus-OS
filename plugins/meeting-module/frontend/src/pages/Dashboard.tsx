// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Meeting Module — Tổng quan: KPI + Donut Action Items + Bar đặt phòng + lịch sắp tới & quá hạn.
import React, { useEffect, useState } from 'react';
import { AlertTriangle, Calendar, DoorOpen, ListTodo } from 'lucide-react';
import { DeadlineBadge, DonutStatusChart, MetricKpiCard, TrendBarAreaChart } from '@shared/charts';
import { fmtTime, type ActionItem, type Booking, type MeetingRoom } from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { DataSourceBar, EmptyRow, InlineError, LoadingSkeleton, TableWrap, td, th } from '../components/ui';

const ACTION_LABELS: Record<string, string> = {
  PENDING: 'Chờ làm',
  IN_PROGRESS: 'Đang thực hiện',
  COMPLETED: 'Hoàn thành',
  CANCELLED: 'Đã hủy',
};

export function Dashboard(props?: { onNavigate?: (sub: string) => void }) {
  const { mode, store, reason, message } = useStore();
  const [rooms, setRooms] = useState<MeetingRoom[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [actions, setActions] = useState<ActionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!store) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [rm, bk, ac] = await Promise.all([
          store.listRooms(),
          store.listBookings(),
          store.listActions(),
        ]);
        if (!cancelled) {
          setRooms(rm);
          setBookings(bk);
          setActions(ac);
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

  const today = new Date().toISOString().slice(0, 10);
  const upcoming = [...bookings]
    .filter((b) => b.status === 'SCHEDULED')
    .sort((a, b) => a.start_time.localeCompare(b.start_time))
    .slice(0, 5);
  const overdue = actions.filter(
    (a) => a.status !== 'COMPLETED' && a.status !== 'CANCELLED' && a.due_date && a.due_date < today,
  );
  const openActions = actions.filter((a) => a.status === 'PENDING' || a.status === 'IN_PROGRESS');
  const roomName = (id: string) => rooms.find((r) => r.id === id)?.name ?? '—';

  const actionByStatus = actions.reduce<Record<string, number>>((acc, a) => {
    acc[a.status] = (acc[a.status] ?? 0) + 1;
    return acc;
  }, {});
  const actionDonut = Object.entries(ACTION_LABELS).map(([k, label]) => ({
    key: k,
    label,
    value: actionByStatus[k] ?? 0,
  }));

  const bookingsByRoom = rooms.map((r) => ({
    name: r.name,
    count: bookings.filter((b) => b.room_id === r.id).length,
  }));

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div className="mfe-kpi-grid">
        <MetricKpiCard
          label="Phòng họp"
          value={rooms.filter((r) => r.is_active).length}
          sub={`Tổng ${rooms.length} phòng`}
          tone="accent"
          icon={<DoorOpen size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/rooms') : undefined}
        />
        <MetricKpiCard
          label="Lịch đã đặt"
          value={bookings.filter((b) => b.status === 'SCHEDULED').length}
          sub="Cuộc họp sắp diễn ra"
          tone="success"
          icon={<Calendar size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/bookings') : undefined}
        />
        <MetricKpiCard
          label="Việc cần làm"
          value={openActions.length}
          sub={`Tổng ${actions.length} đầu việc sau họp`}
          tone="violet"
          icon={<ListTodo size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/actions') : undefined}
        />
        <MetricKpiCard
          label="Quá hạn"
          value={overdue.length}
          sub={overdue.length > 0 ? 'Đầu việc trễ hạn' : 'Đúng tiến độ'}
          tone="danger"
          alert={overdue.length > 0}
          icon={<AlertTriangle size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/actions') : undefined}
        />
      </div>

      <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Trạng thái đầu việc sau cuộc họp</h4>
          <DonutStatusChart
            data={actionDonut}
            totalLabel="Đầu việc"
            onSelectStatus={props?.onNavigate ? () => props.onNavigate!('/actions') : undefined}
          />
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Tần suất đặt theo phòng họp</h4>
          <TrendBarAreaChart
            data={bookingsByRoom}
            xKey="name"
            series={[{ dataKey: 'count', label: 'Số lượt đặt', color: 'var(--mfe-accent)' }]}
            emptyText="Chưa có dữ liệu đặt phòng họp."
          />
        </div>
      </div>

      <div className="mfe-panel-grid">
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Lịch họp sắp tới</h4>
          <TableWrap>
            <thead>
              <tr>
                <th style={th}>Cuộc họp</th>
                <th style={th}>Phòng</th>
                <th style={th}>Bắt đầu</th>
              </tr>
            </thead>
            <tbody>
              {upcoming.length === 0 ? (
                <EmptyRow colSpan={3} text="Chưa có lịch họp sắp tới." />
              ) : (
                upcoming.map((b) => (
                  <tr key={b.id}>
                    <td style={td}>{b.title}</td>
                    <td style={td}>{roomName(b.room_id)}</td>
                    <td style={td}>{fmtTime(b.start_time)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </TableWrap>
          <p className="mfe-note">
            Lịch họp tự động gửi thư mời và thông báo nhắc lịch trước giờ bắt đầu.
          </p>
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Đầu việc quá hạn</h4>
          <TableWrap>
            <thead>
              <tr>
                <th style={th}>Công việc</th>
                <th style={th}>Người phụ trách</th>
                <th style={th}>Hạn</th>
              </tr>
            </thead>
            <tbody>
              {overdue.length === 0 ? (
                <EmptyRow colSpan={3} text="Không có đầu việc quá hạn." />
              ) : (
                overdue.slice(0, 5).map((a) => (
                  <tr key={a.id}>
                    <td style={td}>{a.task_desc}</td>
                    <td style={td}>{a.owner_id}</td>
                    <td style={td}>
                      <DeadlineBadge
                        date={a.due_date}
                        completed={a.status === 'COMPLETED' || a.status === 'CANCELLED'}
                      />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </TableWrap>
          <p className="mfe-note">
            Hệ thống tự động nhắc nhở định kỳ đối với các đầu việc sau cuộc họp sắp đến hạn.
          </p>
        </div>
      </div>
    </div>
  );
}
