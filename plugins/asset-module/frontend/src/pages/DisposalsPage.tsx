// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Asset Module — Thanh lý: đề xuất + duyệt/từ chối (PENDING → APPROVED/REJECTED).
import React, { useCallback, useEffect, useState } from 'react';
import type { AssetItem, DisposalRequest, DisposalStatus } from '../types';
import { bffBase } from '../lib/api';
import { errText, reasonText, useStore } from '../lib/useStore';
import { C, Btn, DataSourceBar, InlineError, Input, Modal, Select, SimpleBadge, TableWrap, Toolbar, td, th } from '../components/ui';
import { PokaYokeTransitionModal, usePokaYokeProcess, type ProcessTransitionRule } from '@shared/pokaYoke';

const FALLBACK_DISPOSAL_TRANSITIONS: ProcessTransitionRule[] = [
  {
    from: 'PENDING',
    to: 'APPROVED',
    required_fields: ['reason', 'inventory_report_ref', 'approved_by'],
    guard: { error_message: 'Thiếu lý do, biên bản kiểm kê (inventory_report_ref) hoặc người phê duyệt.' },
  },
  {
    from: 'APPROVED',
    to: 'DISPOSED',
    required_fields: ['inventory_report_ref', 'approved_by'],
    guard: { error_message: 'Phải có biên bản kiểm kê và người duyệt trước khi hoàn tất thanh lý.' },
  },
  {
    from: 'PENDING',
    to: 'REJECTED',
    required_fields: ['rejection_reason'],
    guard: { error_message: 'Phải ghi rõ lý do từ chối đề xuất thanh lý.' },
  },
];

const DISPOSAL_FIELD_CONFIGS = {
  reason: { label: 'Lý do thanh lý (reason)' },
  inventory_report_ref: { label: 'Mã biên bản kiểm kê (inventory_report_ref)', placeholder: 'VD: BBKK-2026-01' },
  approved_by: { label: 'Người phê duyệt (approved_by)', placeholder: 'VD: Giám đốc Tài chính / UUID' },
  rejection_reason: { label: 'Lý do từ chối (rejection_reason)' },
};

export function DisposalsPage() {
  const { mode, store, reason, message } = useStore();
  const [rows, setRows] = useState<DisposalRequest[]>([]);
  const [items, setItems] = useState<AssetItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('ALL');
  const [showCreate, setShowCreate] = useState(false);
  const [reviewing, setReviewing] = useState<{ disposal: DisposalRequest; target?: 'APPROVED' | 'REJECTED' | 'DISPOSED' } | null>(null);
  const transitions = usePokaYokeProcess('asset-module', 'asset_disposal_requests', FALLBACK_DISPOSAL_TRANSITIONS, bffBase());

  const load = useCallback(async () => {
    if (!store) return;
    setLoading(true);
    setError(null);
    try {
      const [dp, it] = await Promise.all([store.listDisposals(), store.listItems()]);
      setRows(dp);
      setItems(it);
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

  const nameOf = (id: string) => {
    const it = items.find((i) => i.id === id);
    return it ? `${it.code} — ${it.name}` : id;
  };
  const filtered = rows.filter((d) => {
    const q = search.trim().toLowerCase();
    return (!q || nameOf(d.asset_id).toLowerCase().includes(q)) && (filter === 'ALL' || d.status === filter);
  });

  const color = (s: string) => (s === 'APPROVED' ? 'var(--mfe-success)' : s === 'REJECTED' ? 'var(--mfe-danger)' : 'var(--mfe-warning)');

  if (!store || loading) return <p style={{ color: C.muted }}>Đang tải...</p>;

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <Toolbar search={search} onSearch={setSearch} placeholder="Tìm theo tài sản...">
        <Select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="ALL">Mọi trạng thái</option>
          <option value="PENDING">Chờ duyệt</option>
          <option value="APPROVED">Đã duyệt</option>
          <option value="REJECTED">Từ chối</option>
        </Select>
        <Btn primary onClick={() => setShowCreate(true)}>+ Đề xuất thanh lý</Btn>
      </Toolbar>
      <TableWrap>
        <thead>
          <tr>
            <th style={th}>Tài sản</th>
            <th style={th}>Lý do / Người đề xuất</th>
            <th style={th}>Giá trị ước tính</th>
            <th style={th}>Trạng thái</th>
            <th style={th}>Duyệt</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((d) => (
            <tr key={d.id}>
              <td style={td}>{nameOf(d.asset_id)}</td>
              <td style={td}>
                {d.reason}
                <div style={{ color: C.muted, fontSize: '.78rem' }}>{d.requester} · {String(d.created_at).slice(0, 10)}</div>
              </td>
              <td style={td}>{new Intl.NumberFormat('vi-VN').format(d.estimated_value)} đ</td>
              <td style={td}><SimpleBadge text={d.status} color={color(d.status)} /></td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>
                {d.status === 'PENDING' ? (
                  <>
                    <button onClick={() => setReviewing({ disposal: d, target: 'APPROVED' })} style={ok}>Duyệt</button>{' '}
                    <button onClick={() => setReviewing({ disposal: d, target: 'REJECTED' })} style={no}>Từ chối</button>
                  </>
                ) : d.status === 'APPROVED' ? (
                  <button onClick={() => setReviewing({ disposal: d, target: 'DISPOSED' })} style={ok}>Hoàn tất thanh lý</button>
                ) : (
                  <span style={{ color: C.muted }}>—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      {showCreate && (
        <CreateForm
          assets={items.filter((i) => i.status !== 'DISPOSED').map((i) => ({ id: i.id, label: `${i.code} — ${i.name}` }))}
          onClose={() => setShowCreate(false)}
          onSubmit={(v) =>
            mutate(async () => {
              await store!.createDisposal(v);
              setShowCreate(false);
            })
          }
        />
      )}
      {reviewing && (
        <PokaYokeTransitionModal
          title={`Xử lý thanh lý — ${nameOf(reviewing.disposal.asset_id)}`}
          pluginCode="asset-module"
          table="asset_disposal_requests"
          recordId={reviewing.disposal.id}
          mode={mode}
          bffBaseUrl={bffBase()}
          currentState={reviewing.disposal.status}
          initialTargetState={reviewing.target}
          transitions={transitions}
          initialValues={{
            reason: reviewing.disposal.reason,
          }}
          stateLabels={{
            PENDING: 'Chờ duyệt',
            APPROVED: 'Đã duyệt',
            DISPOSED: 'Đã thanh lý',
            REJECTED: 'Từ chối',
          }}
          fieldConfigs={DISPOSAL_FIELD_CONFIGS}
          onClose={() => setReviewing(null)}
          onConfirm={async (targetState, vals) => {
            await mutate(async () => {
              await store!.reviewDisposal(
                reviewing.disposal.id,
                targetState as DisposalStatus | 'DISPOSED',
                vals,
              );
              setReviewing(null);
            });
          }}
        />
      )}
      <p className="mfe-note">
        Khi duyệt thanh lý, trạng thái tài sản sẽ chuyển sang Đã thanh lý và giá trị còn lại được cập nhật về 0.
      </p>
    </div>
  );
}

const ok: React.CSSProperties = { background: 'none', border: 'none', color: 'var(--mfe-success)', cursor: 'pointer' };
const no: React.CSSProperties = { background: 'none', border: 'none', color: 'var(--mfe-danger)', cursor: 'pointer' };

function CreateForm(props: {
  assets: Array<{ id: string; label: string }>;
  onClose: () => void;
  onSubmit: (v: { asset_id: string; requester: string; reason: string; estimated_value: number }) => Promise<void>;
}) {
  const [asset_id, setAsset] = useState(props.assets[0]?.id ?? '');
  const [requester, setRequester] = useState('');
  const [reason, setReason] = useState('');
  const [val, setVal] = useState('0');
  return (
    <Modal title="Đề xuất thanh lý" onClose={props.onClose}>
      <div style={{ display: 'grid', gap: '.6rem' }}>
        <Select value={asset_id} onChange={(e) => setAsset(e.target.value)}>
          {props.assets.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
        </Select>
        <Input placeholder="Người đề xuất / Phòng ban" value={requester} onChange={(e) => setRequester(e.target.value)} />
        <Input placeholder="Lý do thanh lý" value={reason} onChange={(e) => setReason(e.target.value)} />
        <Input placeholder="Giá trị ước tính (VND)" value={val} onChange={(e) => setVal(e.target.value)} />
        <Btn primary onClick={() => props.onSubmit({ asset_id, requester, reason, estimated_value: Number(val) || 0 })}>
          Gửi đề xuất
        </Btn>
      </div>
    </Modal>
  );
}
