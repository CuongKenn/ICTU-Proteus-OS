// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Project Module — Dự án: search/filter + CRUD + đổi trạng thái.
import React, { useCallback, useEffect, useState } from 'react';
import { formatVND, PROJECT_STATUS_LABEL, type DirectoryMember, type Project, type ProjectStatus, type ProjectTask } from '../types';
import { bffBase } from '../lib/api';
import { errText, reasonText, useStore } from '../lib/useStore';
import { Badge, Btn, C, DataSourceBar, InlineError, Input, Modal, Select, TableWrap, Toolbar, td, th } from '../components/ui';

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

interface ProcessTransitionRule {
  from: string;
  to: string;
  required_fields?: string[];
  guard?: {
    required_fields?: string[];
    non_empty_fields?: string[];
    no_open_children?: { table: string; closed_states: string[] }[];
    error_message?: string;
  } | null;
}

const DEFAULT_PROJECT_TRANSITIONS: ProcessTransitionRule[] = [
  {
    from: 'PLANNING',
    to: 'ACTIVE',
    required_fields: ['manager_id', 'start_date', 'end_date'],
    guard: { error_message: 'Phải có quản lý dự án và thời gian thực hiện (start_date, end_date) trước khi kích hoạt.' },
  },
  { from: 'ACTIVE', to: 'ON_HOLD' },
  { from: 'ON_HOLD', to: 'ACTIVE' },
  {
    from: 'ACTIVE',
    to: 'COMPLETED',
    required_fields: ['manager_id', 'acceptance_report_url'],
    guard: {
      no_open_children: [{ table: 'project_tasks', closed_states: ['DONE'] }],
      error_message: 'Không thể đóng dự án (COMPLETED) khi thiếu báo cáo nghiệm thu hoặc còn công việc chưa DONE.',
    },
  },
  {
    from: '*',
    to: 'CANCELLED',
    required_fields: ['cancel_reason'],
    guard: { error_message: 'Phải ghi rõ lý do hủy dự án (cancel_reason).' },
  },
];

const ALL = 'ALL';

export function ProjectsPage() {
  const { mode, store, reason, message } = useStore();
  const [rows, setRows] = useState<Project[]>([]);
  const [tasks, setTasks] = useState<ProjectTask[]>([]);
  const [members, setMembers] = useState<DirectoryMember[]>([]);
  const [transitions, setTransitions] = useState<ProcessTransitionRule[]>(DEFAULT_PROJECT_TRANSITIONS);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [status, setStatus] = useState<string>(ALL);
  const [editing, setEditing] = useState<Project | null>(null);
  const [showCreate, setShowCreate] = useState(false);

  const load = useCallback(async () => {
    if (!store) return;
    setLoading(true);
    setError(null);
    try {
      const [projList, taskList, memberList] = await Promise.all([
        store.listProjects(),
        store.listTasks().catch(() => [] as ProjectTask[]),
        store.listMembers().catch(() => [] as DirectoryMember[]),
      ]);
      setRows(projList);
      setTasks(taskList);
      setMembers(memberList);
    } catch (e) {
      setError(errText(e));
    } finally {
      setLoading(false);
    }
  }, [store]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    let active = true;
    fetch(`${bffBase()}/v1/plugins/project-module/process`, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!active || !data?.process?.entities) return;
        const ent = data.process.entities.find((e: { table: string }) => e.table === 'project_projects');
        if (ent?.transitions?.length) {
          setTransitions(ent.transitions);
        }
      })
      .catch(() => {
        /* fallback dùng DEFAULT_PROJECT_TRANSITIONS */
      });
    return () => {
      active = false;
    };
  }, []);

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

  const memberLabel = (id: string | null, fallbackName: string) =>
    members.find((m) => m.id === id)?.name ||
    (fallbackName && !UUID_RE.test(fallbackName) ? fallbackName : id || '—');

  const filtered = rows.filter((p) => {
    const q = search.trim().toLowerCase();
    const hit =
      !q ||
      p.code.toLowerCase().includes(q) ||
      p.name.toLowerCase().includes(q) ||
      p.manager_name.toLowerCase().includes(q) ||
      memberLabel(p.manager_id, p.manager_name).toLowerCase().includes(q);
    return hit && (status === ALL || p.status === status);
  });

  if (!store || loading) return <p style={{ color: C.muted }}>Đang tải...</p>;

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <Toolbar search={search} onSearch={setSearch} placeholder="Tìm theo mã, tên, quản lý...">
        <Select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value={ALL}>Mọi trạng thái</option>
          <option value="PLANNING">Chuẩn bị</option>
          <option value="ACTIVE">Đang triển khai</option>
          <option value="ON_HOLD">Tạm dừng</option>
          <option value="COMPLETED">Hoàn thành</option>
          <option value="CANCELLED">Đã hủy</option>
        </Select>
        <Btn primary onClick={() => setShowCreate(true)}>+ Thêm dự án</Btn>
      </Toolbar>

      <TableWrap>
        <thead>
          <tr>
            <th style={th}>Mã / Tên</th>
            <th style={th}>Quản lý / Thời gian</th>
            <th style={th}>Ngân sách</th>
            <th style={th}>Trạng thái</th>
            <th style={th}>Hành động</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((p) => (
            <tr key={p.id}>
              <td style={td}>
                <b style={{ color: C.text }}>{p.code}</b>
                <div>{p.name}</div>
              </td>
              <td style={td}>
                {memberLabel(p.manager_id, p.manager_name)}
                <div style={{ color: C.muted, fontSize: '.78rem' }}>{p.start_date} → {p.end_date}</div>
              </td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>{formatVND(p.budget)}</td>
              <td style={td}><Badge status={p.status} /></td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>
                <button onClick={() => setEditing(p)} style={link}>Sửa</button>{' '}
                {p.status === 'PLANNING' && (
                  <button onClick={() => mutate(() => store!.setProjectStatus(p.id, 'ACTIVE'))} style={link}>
                    Khởi động
                  </button>
                )}{' '}
                {p.status === 'ACTIVE' && (
                  <button onClick={() => mutate(() => store!.setProjectStatus(p.id, 'COMPLETED'))} style={link}>
                    Hoàn thành
                  </button>
                )}{' '}
                <button
                  onClick={() => {
                    if (confirm(`Xóa ${p.code}? (xóa cả milestone + task liên quan)`)) {
                      mutate(() => store!.removeProject(p.id));
                    }
                  }}
                  style={{ ...link, color: C.red }}
                >
                  Xóa
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      {filtered.length === 0 && <p style={{ color: C.muted }}>Không có dự án phù hợp.</p>}

      {showCreate && (
        <ProjectForm
          title="Thêm dự án"
          members={members}
          transitions={transitions}
          openTaskCount={0}
          onClose={() => setShowCreate(false)}
          onSubmit={(v) => mutate(async () => { await store!.createProject(v); setShowCreate(false); }, true)}
        />
      )}
      {editing && (
        <ProjectForm
          title={`Sửa ${editing.code}`}
          initial={editing}
          members={members}
          transitions={transitions}
          openTaskCount={tasks.filter((t) => t.project_id === editing.id && t.status !== 'DONE').length}
          onClose={() => setEditing(null)}
          onSubmit={(v) => mutate(async () => { await store!.updateProject(editing.id, v); setEditing(null); }, true)}
        />
      )}
    </div>
  );
}

const link: React.CSSProperties = {
  background: 'none',
  border: 'none',
  color: 'var(--mfe-accent)',
  cursor: 'pointer',
  padding: 0,
  fontSize: '.85rem',
};

function ProjectForm(props: {
  title: string;
  initial?: Project;
  members: DirectoryMember[];
  transitions: ProcessTransitionRule[];
  openTaskCount: number;
  onClose: () => void;
  onSubmit: (v: Omit<Project, 'id'>) => Promise<void>;
}) {
  const [code, setCode] = useState(props.initial?.code ?? '');
  const [name, setName] = useState(props.initial?.name ?? '');
  const [manager_id, setManagerId] = useState<string>(() => {
    const initId = props.initial?.manager_id ?? '';
    if (initId) return initId;
    const initName = (props.initial?.manager_name ?? '').trim().toLowerCase();
    if (initName) {
      const hit = props.members.find((m) => m.name.trim().toLowerCase() === initName);
      if (hit) return hit.id;
    }
    return '';
  });
  const [start_date, setStart] = useState(props.initial?.start_date ?? new Date().toISOString().slice(0, 10));
  const [end_date, setEnd] = useState(props.initial?.end_date ?? '');
  const [budget, setBudget] = useState(String(props.initial?.budget ?? 0));
  const [acceptanceReportUrl, setAcceptanceReportUrl] = useState(props.initial?.acceptance_report_url ?? '');
  const [cancelReason, setCancelReason] = useState(props.initial?.cancel_reason ?? '');
  const currentStatus: ProjectStatus = props.initial?.status ?? 'PLANNING';
  const [status, setStatus] = useState<ProjectStatus>(currentStatus);

  // Poka-Yoke: chỉ hiển thị trạng thái hiện tại + các trạng thái đích hợp lệ từ state machine
  const allowedStates: ProjectStatus[] = props.initial
    ? (Array.from(
        new Set<ProjectStatus>([
          currentStatus,
          ...props.transitions
            .filter((t) => t.from === currentStatus || t.from === '*')
            .map((t) => t.to as ProjectStatus),
        ]),
      ))
    : ['PLANNING'];

  const isTransitioning = !!props.initial && status !== currentStatus;
  const activeTransition = isTransitioning
    ? props.transitions.find((t) => t.from === currentStatus && t.to === status) ||
      props.transitions.find((t) => t.from === '*' && t.to === status)
    : undefined;

  const requiredFields = Array.from(
    new Set([
      ...(activeTransition?.required_fields ?? []),
      ...(activeTransition?.guard?.required_fields ?? []),
      ...(activeTransition?.guard?.non_empty_fields ?? []),
    ]),
  );

  const hasManager = Boolean(manager_id.trim());
  const missingFields = requiredFields.filter((f) => {
    if (f === 'manager_id') return !hasManager;
    if (f === 'start_date') return !start_date.trim();
    if (f === 'end_date') return !end_date.trim();
    if (f === 'acceptance_report_url') return !acceptanceReportUrl.trim();
    if (f === 'cancel_reason') return !cancelReason.trim();
    return false;
  });

  const blocksByOpenChildren =
    isTransitioning &&
    (activeTransition?.guard?.no_open_children?.length ?? 0) > 0 &&
    props.openTaskCount > 0;

  const pokaYokeBlocked = isTransitioning && (missingFields.length > 0 || blocksByOpenChildren);
  const [saving, setSaving] = useState(false);
  const [formErr, setFormErr] = useState<string | null>(null);

  const submit = async () => {
    if (saving || pokaYokeBlocked) return;
    setSaving(true);
    setFormErr(null);
    try {
      const selectedMember = props.members.find((m) => m.id === manager_id);
      await props.onSubmit({
        code: code.trim() || `PRJ-${Date.now() % 10000}`,
        name: name.trim() || 'Dự án mới',
        manager_id: manager_id.trim() || null,
        manager_name:
          selectedMember?.name ||
          (manager_id && manager_id === props.initial?.manager_id ? (props.initial?.manager_name ?? '') : ''),
        start_date,
        end_date,
        budget: Number(budget) || 0,
        status,
        acceptance_report_url: acceptanceReportUrl.trim() || null,
        cancel_reason: cancelReason.trim() || null,
      });
    } catch (e) {
      setFormErr(errText(e));
    } finally {
      setSaving(false);
    }
  };

  const reqMark = (field: string) =>
    requiredFields.includes(field) ? <span style={{ color: 'var(--mfe-danger)' }}> *</span> : null;

  return (
    <Modal title={props.title} onClose={props.onClose}>
      <div style={{ display: 'grid', gap: '.6rem' }}>
        <InlineError text={formErr} onClose={() => setFormErr(null)} />
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Mã dự án
          <Input placeholder="Mã (VD PRJ-006)" value={code} onChange={(e) => setCode(e.target.value)} />
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Tên dự án
          <Input placeholder="Tên dự án" value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Quản lý dự án{reqMark('manager_id')}
          <Select value={manager_id} onChange={(e) => setManagerId(e.target.value)}>
            <option value="">-- Chọn quản lý dự án --</option>
            {props.initial?.manager_id &&
              !props.members.some((m) => m.id === props.initial?.manager_id) && (
                <option value={props.initial.manager_id}>
                  {props.initial.manager_name && !UUID_RE.test(props.initial.manager_name)
                    ? props.initial.manager_name
                    : props.initial.manager_id}
                </option>
              )}
            {props.members.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}{m.email ? ` (${m.email})` : ''}
              </option>
            ))}
          </Select>
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Bắt đầu{reqMark('start_date')}
          <Input type="date" value={start_date} onChange={(e) => setStart(e.target.value)} />
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Kết thúc{reqMark('end_date')}
          <Input type="date" value={end_date} onChange={(e) => setEnd(e.target.value)} />
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Ngân sách (VND)
          <Input placeholder="Ngân sách (VND)" value={budget} onChange={(e) => setBudget(e.target.value)} />
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Trạng thái (đã lọc theo Poka-Yoke)
          <Select value={status} onChange={(e) => setStatus(e.target.value as ProjectStatus)}>
            {allowedStates.map((st) => (
              <option key={st} value={st}>
                {PROJECT_STATUS_LABEL[st] ?? st} ({st})
              </option>
            ))}
          </Select>
        </label>
        {(requiredFields.includes('acceptance_report_url') || status === 'COMPLETED') && (
          <label style={{ color: C.muted, fontSize: '.8rem' }}>
            Báo cáo nghiệm thu (URL){reqMark('acceptance_report_url')}
            <Input
              placeholder="https://wiki.proteus.local/doc/bbnt-01.pdf"
              value={acceptanceReportUrl}
              onChange={(e) => setAcceptanceReportUrl(e.target.value)}
            />
          </label>
        )}
        {(requiredFields.includes('cancel_reason') || status === 'CANCELLED') && (
          <label style={{ color: C.muted, fontSize: '.8rem' }}>
            Lý do hủy dự án{reqMark('cancel_reason')}
            <Input
              placeholder="Nhập lý do hủy dự án..."
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
            />
          </label>
        )}

        {pokaYokeBlocked && (
          <div
            role="alert"
            style={{
              background: 'rgba(239, 68, 68, 0.08)',
              border: '1px solid var(--mfe-danger)',
              color: 'var(--mfe-danger)',
              borderRadius: 8,
              padding: '.6rem .75rem',
              fontSize: '.8rem',
              lineHeight: 1.45,
            }}
          >
            <strong>Rào chắn Poka-Yoke:</strong>{' '}
            {blocksByOpenChildren && (
              <div>Còn {props.openTaskCount} công việc chưa ở trạng thái DONE — không thể đóng dự án.</div>
            )}
            {missingFields.length > 0 && (
              <div>Thiếu trường bắt buộc: {missingFields.join(', ')}.</div>
            )}
          </div>
        )}

        <Btn
          primary
          disabled={pokaYokeBlocked || saving}
          onClick={submit}
        >
          {saving ? 'Đang lưu...' : 'Lưu'}
        </Btn>
      </div>
    </Modal>
  );
}
