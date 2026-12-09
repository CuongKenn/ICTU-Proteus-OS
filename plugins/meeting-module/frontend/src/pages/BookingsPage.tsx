// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Meeting Module — Đặt phòng: search/filter + đặt mới + hủy.
// Tạo mới: check trùng giờ phía client rồi gọi dispatcher wf_meeting_booking.
import React, { useCallback, useEffect, useState } from 'react';
import { BOOKING_LABEL, fmtTime, type Booking, type BookingStatus, type MeetingRoom } from '../types';
import { bffBase } from '../lib/api';
import { errText, reasonText, useStore } from '../lib/useStore';
import { Badge, Btn, C, DataSourceBar, InlineError, Input, Modal, Select, TableWrap, Toolbar, td, th } from '../components/ui';
import { PokaYokeTransitionModal, usePokaYokeProcess, type ProcessTransitionRule } from '@shared/pokaYoke';

const FALLBACK_BOOKING_TRANSITIONS: ProcessTransitionRule[] = [
  {
    from: 'SCHEDULED',
    to: 'IN_PROGRESS',
    required_fields: ['room_id', 'organizer_id', 'start_time', 'end_time'],
    guard: { error_message: 'Cần đủ phòng họp, người tổ chức và thời gian bắt đầu/kết thúc.' },
  },
  {
    from: 'IN_PROGRESS',
    to: 'COMPLETED',
    required_fields: ['minutes_summary'],
    guard: { error_message: 'Phải có tóm tắt biên bản cuộc họp (minutes_summary) khi hoàn tất.' },
  },
  {
    from: '*',
    to: 'CANCELLED',
    required_fields: ['cancel_reason'],
    guard: { error_message: 'Phải ghi rõ lý do hủy lịch họp (cancel_reason).' },
  },
  { from: 'SCHEDULED', to: 'NO_SHOW' },
];

const BOOKING_FIELD_CONFIGS = {
  room_id: { label: 'Mã phòng họp (room_id)' },
  organizer_id: { label: 'Người tổ chức (organizer_id)' },
  start_time: { label: 'Thời gian bắt đầu (start_time)' },
  end_time: { label: 'Thời gian kết thúc (end_time)' },
  minutes_summary: { label: 'Tóm tắt biên bản cuộc họp (minutes_summary)' },
  cancel_reason: { label: 'Lý do hủy cuộc họp (cancel_reason)' },
};

const ALL = 'ALL';

const colorOf = (s: Booking['status']) =>
  s === 'CANCELLED' ? C.muted : s === 'COMPLETED' ? C.green : s === 'SCHEDULED' ? C.accent : C.amber;

function toLocalInput(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

export function BookingsPage() {
  const { mode, store, reason, message } = useStore();
  const [rows, setRows] = useState<Booking[]>([]);
  const [rooms, setRooms] = useState<MeetingRoom[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [room, setRoom] = useState<string>(ALL);
  const [showCreate, setShowCreate] = useState(false);
  const [transitioning, setTransitioning] = useState<{ booking: Booking; target?: BookingStatus } | null>(null);
  const transitions = usePokaYokeProcess('meeting-module', 'meeting_bookings', FALLBACK_BOOKING_TRANSITIONS, bffBase());

  const load = useCallback(async () => {
    if (!store) return;
    setLoading(true);
    setError(null);
    try {
      const [bk, rm] = await Promise.all([store.listBookings(), store.listRooms()]);
      setRows(bk);
      setRooms(rm);
    } catch (e) {
      setError(errText(e));
    } finally {
      setLoading(false);
    }
  }, [store]);

  useEffect(() => {
    load();
  }, [load]);

  const mutate = async (fn: () => Promise<unknown>, rethrow = false) => {
    if (!store) return;
    setError(null);
    try {
      await fn();
      await load();
    } catch (e) {
      setError(errText(e));
      if (rethrow) throw e;
    }
  };

  const roomName = (id: string) => rooms.find((r) => r.id === id)?.name ?? '—';
  const filtered = rows.filter((b) => {
    const q = search.trim().toLowerCase();
    const hit = !q || b.title.toLowerCase().includes(q) || roomName(b.room_id).toLowerCase().includes(q);
    return hit && (room === ALL || b.room_id === room);
  });

  if (!store || loading) return <p style={{ color: C.muted }}>Đang tải...</p>;

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <Toolbar search={search} onSearch={setSearch} placeholder="Tìm theo tên cuộc họp, phòng...">
        <Select value={room} onChange={(e) => setRoom(e.target.value)}>
          <option value={ALL}>Mọi phòng</option>
          {rooms.map((r) => (
            <option key={r.id} value={r.id}>{r.name}</option>
          ))}
        </Select>
        <Btn primary onClick={() => setShowCreate(true)}>+ Đặt phòng</Btn>
      </Toolbar>

      <TableWrap>
        <thead>
          <tr>
            <th style={th}>Cuộc họp / Người đặt</th>
            <th style={th}>Phòng</th>
            <th style={th}>Thời gian</th>
            <th style={th}>Trạng thái</th>
            <th style={th}>Hành động</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((b) => (
            <tr key={b.id}>
              <td style={td}>
                <b style={{ color: C.text }}>{b.title}</b>
                <div style={{ color: C.muted, fontSize: '.78rem' }}>{b.organizer_id}</div>
                {b.description && <div style={{ fontSize: '.82rem' }}>{b.description}</div>}
              </td>
              <td style={td}>{roomName(b.room_id)}</td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>
                {fmtTime(b.start_time)}
                <div style={{ color: C.muted }}>→ {fmtTime(b.end_time)}</div>
              </td>
              <td style={td}><Badge text={BOOKING_LABEL[b.status]} color={colorOf(b.status)} /></td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>
                {(b.status === 'SCHEDULED' || b.status === 'IN_PROGRESS') ? (
                  <>
                    <button
                      onClick={() =>
                        setTransitioning({
                          booking: b,
                          target: b.status === 'SCHEDULED' ? 'IN_PROGRESS' : 'COMPLETED',
                        })
                      }
                      style={{ background: 'none', border: 'none', color: 'var(--mfe-accent)', cursor: 'pointer', padding: 0, fontSize: '.85rem' }}
                    >
                      Cập nhật
                    </button>{' '}
                    <button
                      onClick={() => setTransitioning({ booking: b, target: 'CANCELLED' })}
                      style={{ background: 'none', border: 'none', color: C.red, cursor: 'pointer', padding: 0, fontSize: '.85rem' }}
                    >
                      Hủy
                    </button>
                  </>
                ) : (
                  <span style={{ color: C.muted }}>—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      {filtered.length === 0 && <p style={{ color: C.muted }}>Không có lịch phù hợp.</p>}
      {mode === 'live' && (
        <p className="mfe-note">
          Hệ thống tự động kiểm tra trùng lịch phòng họp và gửi thư mời tới các thành viên tham gia.
        </p>
      )}

      {showCreate && (
        <BookingForm
          rooms={rooms.filter((r) => r.is_active)}
          onClose={() => setShowCreate(false)}
          onSubmit={(v) => mutate(async () => { await store!.createBooking(v); setShowCreate(false); }, true)}
        />
      )}
      {transitioning && (
        <PokaYokeTransitionModal
          title={`Cập nhật lịch họp — ${transitioning.booking.title}`}
          pluginCode="meeting-module"
          table="meeting_bookings"
          recordId={transitioning.booking.id}
          mode={mode}
          bffBaseUrl={bffBase()}
          currentState={transitioning.booking.status}
          initialTargetState={transitioning.target}
          transitions={transitions}
          initialValues={{
            room_id: transitioning.booking.room_id,
            organizer_id: transitioning.booking.organizer_id,
            start_time: transitioning.booking.start_time,
            end_time: transitioning.booking.end_time,
          }}
          stateLabels={BOOKING_LABEL}
          fieldConfigs={BOOKING_FIELD_CONFIGS}
          onClose={() => setTransitioning(null)}
          onConfirm={async (targetState, vals) => {
            await mutate(async () => {
              await store!.transitionBooking(
                transitioning.booking.id,
                targetState as BookingStatus,
                vals,
              );
              setTransitioning(null);
            }, true);
          }}
        />
      )}
    </div>
  );
}

function BookingForm(props: {
  rooms: MeetingRoom[];
  onClose: () => void;
  onSubmit: (v: Omit<Booking, 'id' | 'status'>) => Promise<void>;
}) {
  const [title, setTitle] = useState('');
  const [room_id, setRoomId] = useState(props.rooms[0]?.id ?? '');
  const [organizer_id, setOrg] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [description, setDesc] = useState('');
  const [saving, setSaving] = useState(false);
  const [formErr, setFormErr] = useState<string | null>(null);
  const submit = async () => {
    if (saving || !title.trim() || !room_id || !start || !end) return;
    setSaving(true);
    setFormErr(null);
    try {
      await props.onSubmit({
        title: title.trim(),
        room_id,
        organizer_id: organizer_id.trim() || '—',
        start_time: new Date(start).toISOString(),
        end_time: new Date(end).toISOString(),
        description: description.trim(),
      });
    } catch (e) {
      setFormErr(errText(e));
    } finally {
      setSaving(false);
    }
  };
  return (
    <Modal title="Đặt phòng họp" onClose={props.onClose}>
      <div style={{ display: 'grid', gap: '.6rem' }}>
        <InlineError text={formErr} onClose={() => setFormErr(null)} />
        <Input placeholder="Tên cuộc họp" value={title} onChange={(e) => setTitle(e.target.value)} />
        <Select value={room_id} onChange={(e) => setRoomId(e.target.value)}>
          {props.rooms.map((r) => <option key={r.id} value={r.id}>{r.name} ({r.capacity} chỗ)</option>)}
        </Select>
        <Input placeholder="Người đặt / Đơn vị" value={organizer_id} onChange={(e) => setOrg(e.target.value)} />
        <label style={{ color: C.muted, fontSize: '.82rem' }}>Bắt đầu
          <Input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} />
        </label>
        <label style={{ color: C.muted, fontSize: '.82rem' }}>Kết thúc
          <Input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} />
        </label>
        <Input placeholder="Nội dung / ghi chú" value={description} onChange={(e) => setDesc(e.target.value)} />
        <Btn
          primary
          disabled={!title.trim() || !room_id || !start || !end || saving}
          onClick={submit}
        >
          {saving ? 'Đang đặt...' : 'Đặt phòng'}
        </Btn>
      </div>
    </Modal>
  );
}
