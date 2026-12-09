// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Project Tasks kanban: TODO → IN_PROGRESS → REVIEW → DONE.
// Tạo task ở live mode đi qua workflow wf_task_assignment (ghi DB + nhắn người được giao).
import React, { useCallback, useEffect, useState } from 'react';
import { PRIORITY_LABEL, TASK_STAGES, TASK_STATUS_LABEL, type DirectoryMember, type Project, type ProjectTask, type TaskStatus } from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { Btn, C, DataSourceBar, InlineError, Input, Modal, Select, SimpleBadge } from '../components/ui';

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function TasksPage() {
  const { mode, store, reason, message } = useStore();
  const [tasks, setTasks] = useState<ProjectTask[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [members, setMembers] = useState<DirectoryMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [projectFilter, setProjectFilter] = useState('ALL');
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<ProjectTask | null>(null);

  const load = useCallback(async () => {
    if (!store) return;
    setLoading(true);
    setError(null);
    try {
      const [t, p, m] = await Promise.all([
        store.listTasks(),
        store.listProjects(),
        store.listMembers().catch(() => [] as DirectoryMember[]),
      ]);
      setTasks(t);
      setProjects(p);
      setMembers(m);
    } catch (e) {
      setError(errText(e));
    } finally {
      setLoading(false);
    }
  }, [store]);

  useEffect(() => {
    load();
  }, [load]);

  const mutate = async (fn: () => Promise<unknown>) => {
    if (!store) return;
    setError(null);
    try {
      await fn();
      await load();
    } catch (e) {
      setError(errText(e));
    }
  };

  const visible = projectFilter === 'ALL' ? tasks : tasks.filter((t) => t.project_id === projectFilter);
  const projCode = (id: string) => projects.find((p) => p.id === id)?.code ?? '—';
  const assigneeLabel = (t: ProjectTask) =>
    members.find((m) => m.id === t.assignee_id)?.name ||
    (t.assignee_name && !UUID_RE.test(t.assignee_name) ? t.assignee_name : t.assignee_id || 'chưa giao');

  if (!store || loading) return <p style={{ color: C.muted }}>Đang tải...</p>;

  const nextOf: Record<TaskStatus, TaskStatus | null> = {
    TODO: 'IN_PROGRESS',
    IN_PROGRESS: 'REVIEW',
    REVIEW: 'DONE',
    DONE: null,
  };
  const nextLabel: Record<TaskStatus, string> = {
    TODO: 'Bắt đầu',
    IN_PROGRESS: 'Gửi duyệt',
    REVIEW: 'Hoàn thành',
    DONE: '',
  };

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div style={{ display: 'flex', gap: '.75rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
        <Select value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)}>
          <option value="ALL">Mọi dự án</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>{p.code} — {p.name}</option>
          ))}
        </Select>
        <Btn primary onClick={() => setShowCreate(true)}>+ Thêm công việc</Btn>
      </div>
      {mode === 'live' && (
        <p className="mfe-note">
          Khi tạo công việc mới, hệ thống tự động lưu phân công và gửi thông báo tới nhân sự thực hiện.
        </p>
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '.75rem' }}>
        {TASK_STAGES.map((st) => {
          const rows = visible.filter((t) => t.status === st);
          return (
            <div key={st} style={{ background: C.panel, border: `1px solid ${C.line}`, borderRadius: 12, padding: '.75rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '.5rem' }}>
                <b style={{ color: C.text }}>{TASK_STATUS_LABEL[st]}</b>
                <SimpleBadge text={String(rows.length)} color={C.muted} />
              </div>
              {rows.map((t) => (
                <TaskCard
                  key={t.id}
                  title={t.title}
                  sub={`${projCode(t.project_id)} · ${assigneeLabel(t)} · hạn ${t.due_date || '—'}`}
                  priority={`${PRIORITY_LABEL[t.priority]}${t.description ? ` — ${t.description}` : ''}`}
                  actions={
                    <>
                      <MiniBtn onClick={() => setEditing(t)}>Sửa</MiniBtn>
                      {nextOf[st] && (
                        <MiniBtn onClick={() => mutate(() => store!.moveTask(t.id, nextOf[st]!))}>
                          {nextLabel[st]} →
                        </MiniBtn>
                      )}
                      <MiniBtn
                        danger
                        onClick={() => {
                          if (confirm(`Xóa task "${t.title}"?`)) mutate(() => store!.removeTask(t.id));
                        }}
                      >
                        Xóa
                      </MiniBtn>
                    </>
                  }
                />
              ))}
              {rows.length === 0 && <div style={{ color: C.muted, fontSize: '.8rem' }}>—</div>}
            </div>
          );
        })}
      </div>
      {showCreate && (
        <TaskFormModal
          modalTitle="Thêm công việc"
          projects={projects}
          members={members}
          defaultProject={projectFilter !== 'ALL' ? projectFilter : undefined}
          onClose={() => setShowCreate(false)}
          onSubmit={(v) =>
            mutate(async () => {
              await store!.createTask(v);
              setShowCreate(false);
            })
          }
        />
      )}
      {editing && (
        <TaskFormModal
          modalTitle={`Sửa công việc`}
          initial={editing}
          projects={projects}
          members={members}
          onClose={() => setEditing(null)}
          onSubmit={(v) =>
            mutate(async () => {
              await store!.updateTask(editing.id, v);
              setEditing(null);
            })
          }
        />
      )}
    </div>
  );
}

function TaskCard(props: { title: string; sub: string; priority: string; actions: React.ReactNode }) {
  return (
    <div style={{ background: 'var(--mfe-panel-2)', border: '1px solid var(--mfe-line)', borderRadius: 10, padding: '.6rem .7rem', marginBottom: '.5rem' }}>
      <b style={{ color: 'var(--mfe-text)', fontSize: '.88rem' }}>{props.title}</b>
      <div style={{ color: 'var(--mfe-muted)', fontSize: '.78rem' }}>{props.sub}</div>
      <div style={{ color: 'var(--mfe-accent)', fontWeight: 700, margin: '.25rem 0', fontSize: '.8rem' }}>{props.priority}</div>
      <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>{props.actions}</div>
    </div>
  );
}

function MiniBtn(props: { children: React.ReactNode; onClick: () => void; danger?: boolean }) {
  return (
    <button
      onClick={props.onClick}
      style={{
        background: 'none', border: `1px solid ${props.danger ? 'var(--mfe-danger)' : 'var(--mfe-accent)'}`,
        color: props.danger ? 'var(--mfe-danger)' : 'var(--mfe-accent)', borderRadius: 6,
        padding: '.2rem .5rem', cursor: 'pointer', fontSize: '.75rem',
      }}
    >
      {props.children}
    </button>
  );
}

function TaskFormModal(props: {
  modalTitle: string;
  initial?: ProjectTask;
  projects: Project[];
  members: DirectoryMember[];
  defaultProject?: string;
  onClose: () => void;
  onSubmit: (v: {
    project_id: string;
    milestone_id: string | null;
    title: string;
    description: string;
    assignee_id: string | null;
    assignee_name: string;
    due_date: string;
    priority: ProjectTask['priority'];
    status: TaskStatus;
    completion_summary?: string | null;
  }) => Promise<void>;
}) {
  const [project_id, setProject] = useState(props.initial?.project_id ?? props.defaultProject ?? props.projects[0]?.id ?? '');
  const [title, setTitle] = useState(props.initial?.title ?? '');
  const [description, setDesc] = useState(props.initial?.description ?? '');
  const [assignee_id, setAssigneeId] = useState<string>(() => {
    const initId = props.initial?.assignee_id ?? '';
    if (initId) return initId;
    const initName = (props.initial?.assignee_name ?? '').trim().toLowerCase();
    if (initName) {
      const hit = props.members.find((m) => m.name.trim().toLowerCase() === initName);
      if (hit) return hit.id;
    }
    return '';
  });
  const [due_date, setDue] = useState(props.initial?.due_date ?? '');
  const [priority, setPriority] = useState<ProjectTask['priority']>(props.initial?.priority ?? 'MEDIUM');
  const [status, setStatus] = useState<TaskStatus>(props.initial?.status ?? 'TODO');
  const [completionSummary, setCompletionSummary] = useState(props.initial?.completion_summary ?? '');
  const selectedMember = props.members.find((m) => m.id === assignee_id);
  return (
    <Modal title={props.modalTitle} onClose={props.onClose}>
      <div style={{ display: 'grid', gap: '.6rem' }}>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Dự án
          <Select value={project_id} onChange={(e) => setProject(e.target.value)} disabled={!!props.initial}>
            {props.projects.map((p) => <option key={p.id} value={p.id}>{p.code} — {p.name}</option>)}
          </Select>
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Tiêu đề công việc
          <Input placeholder="Tiêu đề task" value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Mô tả
          <Input placeholder="Mô tả" value={description} onChange={(e) => setDesc(e.target.value)} />
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Người phụ trách (assignee_id)
          <Select value={assignee_id} onChange={(e) => setAssigneeId(e.target.value)}>
            <option value="">-- Chọn người phụ trách --</option>
            {props.initial?.assignee_id &&
              !props.members.some((m) => m.id === props.initial?.assignee_id) && (
                <option value={props.initial.assignee_id}>
                  {props.initial.assignee_name && !UUID_RE.test(props.initial.assignee_name)
                    ? props.initial.assignee_name
                    : props.initial.assignee_id}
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
          Hạn hoàn thành
          <Input type="date" value={due_date} onChange={(e) => setDue(e.target.value)} />
        </label>
        <label style={{ color: C.muted, fontSize: '.8rem' }}>
          Mức độ ưu tiên
          <Select value={priority} onChange={(e) => setPriority(e.target.value as ProjectTask['priority'])}>
            <option value="LOW">Thấp</option>
            <option value="MEDIUM">Trung bình</option>
            <option value="HIGH">Cao</option>
            <option value="URGENT">Khẩn cấp</option>
          </Select>
        </label>
        {props.initial && (
          <label style={{ color: C.muted, fontSize: '.8rem' }}>
            Trạng thái
            <Select value={status} onChange={(e) => setStatus(e.target.value as TaskStatus)}>
              {TASK_STAGES.map((st) => (
                <option key={st} value={st}>{TASK_STATUS_LABEL[st]} ({st})</option>
              ))}
            </Select>
          </label>
        )}
        {(status === 'DONE' || status === 'REVIEW' || !!completionSummary) && (
          <label style={{ color: C.muted, fontSize: '.8rem' }}>
            Báo cáo kết quả hoàn thành
            <Input
              placeholder="Tóm tắt kết quả công việc..."
              value={completionSummary}
              onChange={(e) => setCompletionSummary(e.target.value)}
            />
          </label>
        )}
        <Btn
          primary
          disabled={!title.trim() || !project_id}
          onClick={() =>
            props.onSubmit({
              project_id,
              milestone_id: props.initial?.milestone_id ?? null,
              title: title.trim(),
              description,
              assignee_id: assignee_id.trim() || null,
              assignee_name:
                selectedMember?.name ||
                (assignee_id && assignee_id === props.initial?.assignee_id ? (props.initial?.assignee_name ?? '') : ''),
              due_date,
              priority,
              status,
              ...(completionSummary.trim() ? { completion_summary: completionSummary.trim() } : {}),
            })
          }
        >
          Lưu
        </Btn>
      </div>
    </Modal>
  );
}
