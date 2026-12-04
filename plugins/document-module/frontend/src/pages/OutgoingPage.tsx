// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Document Module — Văn bản đi: search/filter + soạn thảo + chuyển ký/ban hành.
// CRUD qua records; ký duyệt thực hiện ở trang Phê duyệt (wf_document_approval).
import React, { useCallback, useEffect, useState } from 'react';
import { OUTGOING_LABEL, type DocumentCategory, type OutgoingDoc } from '../types';
import { bffBase } from '../lib/api';
import { errText, reasonText, useStore } from '../lib/useStore';
import { Badge, Btn, C, DataSourceBar, InlineError, Input, Modal, Select, TableWrap, Toolbar, td, th } from '../components/ui';
import { PokaYokeTransitionModal, usePokaYokeProcess, type ProcessTransitionRule } from '@shared/pokaYoke';

const FALLBACK_OUTGOING_TRANSITIONS: ProcessTransitionRule[] = [
  {
    from: 'draft',
    to: 'pending_approval',
    required_fields: ['trich_yeu', 'file_url'],
    guard: { error_message: 'Cần có trích yếu (trich_yeu) và đường dẫn tệp (file_url) trước khi trình ký.' },
  },
  {
    from: 'pending_approval',
    to: 'approved',
    required_fields: ['nguoi_ky'],
    guard: { error_message: 'Phải chỉ định người ký (nguoi_ky) trước khi duyệt.' },
  },
  {
    from: 'approved',
    to: 'published',
    required_fields: ['so_van_ban', 'ngay_phat_hanh', 'nguoi_ky', 'file_url'],
    guard: { error_message: 'Thiếu số văn bản, ngày phát hành, người ký hoặc tệp đính kèm để ban hành.' },
  },
  {
    from: 'pending_approval',
    to: 'rejected',
    required_fields: ['rejection_reason'],
    guard: { error_message: 'Phải ghi rõ lý do trả lại/từ chối (rejection_reason).' },
  },
  { from: 'rejected', to: 'draft' },
  { from: 'published', to: 'archived' },
];

const OUTGOING_FIELD_CONFIGS = {
  trich_yeu: { label: 'Trích yếu nội dung (trich_yeu)' },
  file_url: { label: 'Đường dẫn tệp văn bản (file_url)', placeholder: 'https://files.proteus.local/doc.pdf' },
  nguoi_ky: { label: 'Người ký (nguoi_ky)' },
  so_van_ban: { label: 'Số văn bản (so_van_ban)', placeholder: 'VD: 123/QD-ICTU' },
  ngay_phat_hanh: { label: 'Ngày phát hành (ngay_phat_hanh)', type: 'date' as const },
  rejection_reason: { label: 'Lý do từ chối (rejection_reason)' },
};

function toManifestDocStatus(st: OutgoingDoc['status']): string {
  if (st === 'pending') return 'pending_approval';
  if (st === 'signed') return 'approved';
  return st;
}

const ALL = 'ALL';

const colorOf = (s: OutgoingDoc['status']) =>
  s === 'published' ? C.green : s === 'signed' ? C.accent : s === 'pending' ? C.amber : C.muted;

export function OutgoingPage() {
  const { mode, store, reason, message } = useStore();
  const [rows, setRows] = useState<OutgoingDoc[]>([]);
  const [cats, setCats] = useState<DocumentCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [status, setStatus] = useState<string>(ALL);
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<OutgoingDoc | null>(null);
  const [transitioning, setTransitioning] = useState<{ doc: OutgoingDoc; target?: string } | null>(null);
  const transitions = usePokaYokeProcess('document-module', 'document_outgoing', FALLBACK_OUTGOING_TRANSITIONS, bffBase());

  const load = useCallback(async () => {
    if (!store) return;
    setLoading(true);
    setError(null);
    try {
      const [out, ct] = await Promise.all([store.listOutgoing(), store.listCategories()]);
      setRows(out);
      setCats(ct);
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

  const catName = (id: string) => cats.find((c) => c.id === id)?.name ?? '—';
  const filtered = rows.filter((d) => {
    const q = search.trim().toLowerCase();
    const hit =
      !q ||
      d.so_van_ban.toLowerCase().includes(q) ||
      (d.tieu_de ?? '').toLowerCase().includes(q);
    return hit && (status === ALL || d.status === status);
  });

  if (!store || loading) return <p style={{ color: C.muted }}>Đang tải...</p>;

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <Toolbar search={search} onSearch={setSearch} placeholder="Tìm theo số VB, tiêu đề...">
        <Select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value={ALL}>Mọi trạng thái</option>
          <option value="draft">Nháp</option>
          <option value="pending">Chờ ký</option>
          <option value="signed">Đã ký</option>
          <option value="published">Đã ban hành</option>
        </Select>
        <Btn primary onClick={() => setShowCreate(true)}>+ Soạn văn bản</Btn>
      </Toolbar>

      <TableWrap>
        <thead>
          <tr>
            <th style={th}>Số VB / Loại</th>
            <th style={th}>Tiêu đề / Người ký</th>
            <th style={th}>Ngày ban hành</th>
            <th style={th}>Trạng thái</th>
            <th style={th}>Hành động</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((d) => (
            <tr key={d.id}>
              <td style={td}>
                <b style={{ color: C.text }}>{d.so_van_ban || '(chưa cấp số)'}</b>
                <div style={{ color: C.muted, fontSize: '.78rem' }}>{catName(d.loai_vb)}</div>
              </td>
              <td style={td}>
                {d.tieu_de ?? '—'}
                <div style={{ color: C.muted, fontSize: '.78rem' }}>Ký: {d.nguoi_ky ?? '—'}</div>
              </td>
              <td style={td}>{d.ngay_phat_hanh}</td>
              <td style={td}><Badge text={OUTGOING_LABEL[d.status]} color={colorOf(d.status)} /></td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>
                <button onClick={() => setEditing(d)} style={link}>Sửa</button>{' '}
                <button onClick={() => setTransitioning({ doc: d })} style={link}>Chuyển trạng thái</button>
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      {filtered.length === 0 && <p style={{ color: C.muted }}>Không có văn bản phù hợp.</p>}

      {showCreate && (
        <OutgoingForm
          title="Soạn văn bản đi"
          categories={cats}
          onClose={() => setShowCreate(false)}
          onSubmit={(v) => mutate(async () => { await store!.createOutgoing(v); setShowCreate(false); })}
        />
      )}
      {editing && (
        <OutgoingForm
          title="Sửa văn bản đi"
          initial={editing}
          categories={cats}
          onClose={() => setEditing(null)}
          onSubmit={(v) => mutate(async () => { await store!.updateOutgoing(editing.id, v); setEditing(null); })}
        />
      )}
      {transitioning && (
        <PokaYokeTransitionModal
          title={`Quy trình văn bản — ${transitioning.doc.so_van_ban || transitioning.doc.tieu_de || 'Nháp'}`}
          pluginCode="document-module"
          table="document_outgoing"
          recordId={transitioning.doc.id}
          mode={mode}
          bffBaseUrl={bffBase()}
          currentState={toManifestDocStatus(transitioning.doc.status)}
          initialTargetState={transitioning.target}
          transitions={transitions}
          initialValues={{
            trich_yeu: transitioning.doc.trich_yeu || transitioning.doc.tieu_de || '',
            file_url: transitioning.doc.file_url,
            nguoi_ky: transitioning.doc.nguoi_ky ?? '',
            so_van_ban: transitioning.doc.so_van_ban,
            ngay_phat_hanh: transitioning.doc.ngay_phat_hanh,
          }}
          stateLabels={{
            draft: 'Nháp',
            pending_approval: 'Chờ ký',
            approved: 'Đã ký',
            published: 'Đã ban hành',
            rejected: 'Từ chối',
            archived: 'Lưu trữ',
          }}
          fieldConfigs={OUTGOING_FIELD_CONFIGS}
          onClose={() => setTransitioning(null)}
          onConfirm={async (targetState, vals) => {
            await mutate(async () => {
              await store!.updateOutgoing(transitioning.doc.id, {
                status: targetState as OutgoingDoc['status'],
                trich_yeu: vals.trich_yeu || undefined,
                file_url: vals.file_url || undefined,
                nguoi_ky: vals.nguoi_ky || undefined,
                so_van_ban: vals.so_van_ban || undefined,
                ngay_phat_hanh: vals.ngay_phat_hanh || undefined,
                ...(vals.rejection_reason ? { rejection_reason: vals.rejection_reason } : {}),
              } as Partial<OutgoingDoc>);
              setTransitioning(null);
            });
          }}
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

function OutgoingForm(props: {
  title: string;
  initial?: OutgoingDoc;
  categories: DocumentCategory[];
  onClose: () => void;
  onSubmit: (v: Omit<OutgoingDoc, 'id'>) => Promise<void>;
}) {
  const [tieu_de, setTieuDe] = useState(props.initial?.tieu_de ?? '');
  const [loai_vb, setLoai] = useState(props.initial?.loai_vb ?? props.categories[0]?.id ?? '');
  const [so_van_ban, setSo] = useState(props.initial?.so_van_ban ?? '');
  const [nguoi_ky, setNguoiKy] = useState(props.initial?.nguoi_ky ?? '');
  const [ngay_phat_hanh, setNgay] = useState(
    props.initial?.ngay_phat_hanh ?? new Date().toISOString().slice(0, 10),
  );
  return (
    <Modal title={props.title} onClose={props.onClose}>
      <div style={{ display: 'grid', gap: '.6rem' }}>
        <Input placeholder="Tiêu đề văn bản" value={tieu_de} onChange={(e) => setTieuDe(e.target.value)} />
        <Select value={loai_vb} onChange={(e) => setLoai(e.target.value)}>
          {props.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Input placeholder="Số văn bản (để trống nếu là nháp)" value={so_van_ban} onChange={(e) => setSo(e.target.value)} />
        <Input placeholder="Người ký" value={nguoi_ky} onChange={(e) => setNguoiKy(e.target.value)} />
        <Input type="date" value={ngay_phat_hanh} onChange={(e) => setNgay(e.target.value)} />
        <Btn
          primary
          disabled={!tieu_de.trim()}
          onClick={() =>
            props.onSubmit({
              so_van_ban: so_van_ban.trim(),
              loai_vb,
              nguoi_ky: nguoi_ky.trim() || null,
              ngay_phat_hanh,
              file_url: props.initial?.file_url ?? '',
              status: props.initial?.status ?? 'draft',
              tieu_de: tieu_de.trim(),
            })
          }
        >
          Lưu
        </Btn>
      </div>
    </Modal>
  );
}
