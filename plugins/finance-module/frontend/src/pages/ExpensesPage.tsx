// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Finance Module — Đề xuất chi: tạo (qua workflow) + duyệt/từ chối.
import React, { useCallback, useEffect, useState } from 'react';
import { formatVND, type ExpenseRequest, type ExpenseStatus } from '../types';
import { bffBase } from '../lib/api';
import { errText, reasonText, useStore } from '../lib/useStore';
import { Badge, Btn, C, DataSourceBar, InlineError, Input, Modal, Select, TableWrap, Toolbar, td, th } from '../components/ui';
import { PokaYokeTransitionModal, usePokaYokeProcess, type ProcessTransitionRule } from '@shared/pokaYoke';

const FALLBACK_EXPENSE_TRANSITIONS: ProcessTransitionRule[] = [
  {
    from: 'PENDING',
    to: 'APPROVED',
    required_fields: ['voucher_code', 'vendor_name', 'amount'],
    guard: { error_message: 'Cần có mã chứng từ (voucher_code), nhà cung cấp (vendor_name) và số tiền (amount) > 0.' },
  },
  {
    from: 'APPROVED',
    to: 'PAID',
    required_fields: ['voucher_code', 'approved_by'],
    guard: { error_message: 'Cần mã chứng từ (voucher_code) và người duyệt (approved_by) trước khi chi tiền.' },
  },
  {
    from: 'PENDING',
    to: 'REJECTED',
    required_fields: ['rejection_reason'],
    guard: { error_message: 'Phải ghi rõ lý do từ chối đề xuất chi (rejection_reason).' },
  },
];

const EXPENSE_FIELD_CONFIGS = {
  voucher_code: { label: 'Mã chứng từ / Hóa đơn (voucher_code)', placeholder: 'VD: PC-2026-001' },
  vendor_name: { label: 'Nhà cung cấp / Đơn vị nhận (vendor_name)', placeholder: 'VD: Công ty ABC' },
  amount: { label: 'Số tiền (amount)', type: 'number' as const },
  approved_by: { label: 'Người phê duyệt (approved_by)', placeholder: 'VD: Kế toán trưởng / UUID' },
  rejection_reason: { label: 'Lý do từ chối (rejection_reason)' },
};

const ALL = 'ALL';

export function ExpensesPage() {
  const { mode, store, reason, message } = useStore();
  const [rows, setRows] = useState<ExpenseRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<string>(ALL);
  const [showCreate, setShowCreate] = useState(false);
  const [reviewing, setReviewing] = useState<{ expense: ExpenseRequest; target?: ExpenseStatus } | null>(null);
  const transitions = usePokaYokeProcess('finance-module', 'finance_expense_requests', FALLBACK_EXPENSE_TRANSITIONS, bffBase());

  const load = useCallback(async () => {
    if (!store) return;
    setLoading(true);
    setError(null);
    try {
      setRows(await store.listExpenses());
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

  const filtered = rows.filter((e) => {
    const q = search.trim().toLowerCase();
    const hit =
      !q ||
      e.requester_name.toLowerCase().includes(q) ||
      e.reason.toLowerCase().includes(q) ||
      e.category.toLowerCase().includes(q);
    return hit && (filter === ALL || e.status === filter);
  });

  if (!store || loading) return <p style={{ color: C.muted }}>Đang tải...</p>;

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <Toolbar search={search} onSearch={setSearch} placeholder="Tìm theo người đề xuất, lý do...">
        <Select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value={ALL}>Mọi trạng thái</option>
          <option value="PENDING">Chờ duyệt</option>
          <option value="APPROVED">Đã duyệt</option>
          <option value="PAID">Đã thanh toán</option>
          <option value="REJECTED">Từ chối</option>
        </Select>
        <Btn primary onClick={() => setShowCreate(true)}>+ Đề xuất chi</Btn>
      </Toolbar>

      <TableWrap>
        <thead>
          <tr>
            <th style={th}>Người đề xuất / Danh mục</th>
            <th style={th}>Lý do</th>
            <th style={th}>Số tiền</th>
            <th style={th}>Trạng thái</th>
            <th style={th}>Duyệt</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((e) => (
            <tr key={e.id}>
              <td style={td}>
                <b style={{ color: C.text }}>{e.requester_name}</b>
                <div style={{ color: C.muted, fontSize: '.78rem' }}>
                  {e.category} · {String(e.created_at).slice(0, 10)}
                </div>
              </td>
              <td style={td}>{e.reason}</td>
              <td style={{ ...td, fontWeight: 700, whiteSpace: 'nowrap' }}>{formatVND(e.amount)}</td>
              <td style={td}><Badge status={e.status} /></td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>
                {e.status === 'PENDING' ? (
                  <>
                    <button onClick={() => setReviewing({ expense: e, target: 'APPROVED' })} style={ok}>
                      Duyệt
                    </button>{' '}
                    <button onClick={() => setReviewing({ expense: e, target: 'REJECTED' })} style={no}>
                      Từ chối
                    </button>
                  </>
                ) : e.status === 'APPROVED' ? (
                  <button onClick={() => setReviewing({ expense: e, target: 'PAID' })} style={ok}>
                    Thanh toán
                  </button>
                ) : (
                  <span style={{ color: C.muted }}>—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      {filtered.length === 0 && <p style={{ color: C.muted }}>Không có đề xuất phù hợp.</p>}
      {mode === 'live' && (
        <p className="mfe-note">
          Đề xuất chi mới sẽ tự động đi vào luồng phê duyệt và gửi thông báo tới cấp duyệt liên quan.
        </p>
      )}

      {showCreate && (
        <CreateForm
          onClose={() => setShowCreate(false)}
          onSubmit={(v) =>
            mutate(async () => {
              await store!.createExpense(v);
              setShowCreate(false);
            }, true)
          }
        />
      )}
      {reviewing && (
        <PokaYokeTransitionModal
          title={`Xử lý đề xuất chi — ${reviewing.expense.requester_name}`}
          pluginCode="finance-module"
          table="finance_expense_requests"
          recordId={reviewing.expense.id}
          mode={mode}
          bffBaseUrl={bffBase()}
          currentState={reviewing.expense.status}
          initialTargetState={reviewing.target}
          transitions={transitions}
          initialValues={{
            amount: reviewing.expense.amount > 0 ? String(reviewing.expense.amount) : '',
            approved_by: reviewing.expense.approved_by ?? '',
          }}
          stateLabels={{
            PENDING: 'Chờ duyệt',
            APPROVED: 'Đã duyệt',
            PAID: 'Đã thanh toán',
            REJECTED: 'Từ chối',
          }}
          fieldConfigs={EXPENSE_FIELD_CONFIGS}
          onClose={() => setReviewing(null)}
          onConfirm={async (targetState, vals) => {
            await mutate(async () => {
              const payload: Record<string, unknown> = { ...vals };
              if (vals.amount) payload.amount = Number(vals.amount) || 0;
              await store!.reviewExpense(
                reviewing.expense.id,
                targetState as ExpenseStatus,
                payload,
              );
              setReviewing(null);
            }, true);
          }}
        />
      )}
    </div>
  );
}

const ok: React.CSSProperties = { background: 'none', border: 'none', color: 'var(--mfe-success)', cursor: 'pointer' };
const no: React.CSSProperties = { background: 'none', border: 'none', color: 'var(--mfe-danger)', cursor: 'pointer' };

function CreateForm(props: {
  onClose: () => void;
  onSubmit: (v: { requester_id: string; requester_name: string; amount: number; category: string; reason: string }) => Promise<void>;
}) {
  const [requester, setRequester] = useState('');
  const [amount, setAmount] = useState('0');
  const [category, setCategory] = useState('');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);
  const [formErr, setFormErr] = useState<string | null>(null);
  const submit = async () => {
    if (saving || !requester.trim() || !reason.trim()) return;
    setSaving(true);
    setFormErr(null);
    try {
      await props.onSubmit({
        requester_id: requester.trim(),
        requester_name: requester.trim(),
        amount: Number(amount) || 0,
        category: category.trim() || 'Khác',
        reason: reason.trim(),
      });
    } catch (e) {
      setFormErr(errText(e));
    } finally {
      setSaving(false);
    }
  };
  return (
    <Modal title="Đề xuất chi" onClose={props.onClose}>
      <div style={{ display: 'grid', gap: '.6rem' }}>
        <InlineError text={formErr} onClose={() => setFormErr(null)} />
        <Input placeholder="Người đề xuất (VD Nguyễn Văn An)" value={requester} onChange={(e) => setRequester(e.target.value)} />
        <Input placeholder="Số tiền (VND)" value={amount} onChange={(e) => setAmount(e.target.value)} />
        <Input placeholder="Danh mục (VD Công tác, Thiết bị...)" value={category} onChange={(e) => setCategory(e.target.value)} />
        <Input placeholder="Lý do chi" value={reason} onChange={(e) => setReason(e.target.value)} />
        <Btn
          primary
          disabled={!requester.trim() || !reason.trim() || saving}
          onClick={submit}
        >
          {saving ? 'Đang gửi...' : 'Gửi đề xuất'}
        </Btn>
      </div>
    </Modal>
  );
}
