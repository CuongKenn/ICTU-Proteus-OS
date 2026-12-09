// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Procurement Module — Đề xuất mua hàng + PO: tạo mới + duyệt/từ chối.
import React, { useCallback, useEffect, useState } from 'react';
import { PO_STATUS_LABEL, REQUEST_STATUS_LABEL, formatVND, type Contract, type PoStatus, type PurchaseOrder, type PurchaseRequest, type RequestStatus } from '../types';
import { bffBase } from '../lib/api';
import { errText, reasonText, useStore } from '../lib/useStore';
import { Badge, Btn, C, DataSourceBar, InlineError, Input, Modal, Select, TableWrap, Toolbar, td, th } from '../components/ui';
import { PokaYokeTransitionModal, usePokaYokeProcess, type ProcessTransitionRule } from '@shared/pokaYoke';

const FALLBACK_REQUEST_TRANSITIONS: ProcessTransitionRule[] = [
  {
    from: 'draft',
    to: 'submitted',
    required_fields: ['item_name', 'estimated_cost'],
    guard: { error_message: 'Cần nhập tên hạng mục (item_name) và chi phí ước tính (estimated_cost) > 0.' },
  },
  {
    from: 'submitted',
    to: 'approved',
    required_fields: ['estimated_cost'],
    guard: { error_message: 'Chi phí ước tính (estimated_cost) phải lớn hơn 0 trước khi duyệt.' },
  },
  { from: 'submitted', to: 'rejected' },
];

const FALLBACK_PO_TRANSITIONS: ProcessTransitionRule[] = [
  {
    from: 'pending',
    to: 'approved',
    required_fields: ['voucher_code', 'vendor_id', 'total_amount'],
    guard: { error_message: 'Cần mã chứng từ (voucher_code), nhà cung cấp (vendor_id) và tổng tiền (total_amount) > 0.' },
  },
  {
    from: 'pending',
    to: 'rejected',
    required_fields: ['rejection_reason'],
    guard: { error_message: 'Phải ghi rõ lý do từ chối đơn đặt hàng (rejection_reason).' },
  },
  { from: 'approved', to: 'ordered' },
  { from: 'ordered', to: 'received' },
  { from: '*', to: 'cancelled' },
];

const REQUEST_FIELD_CONFIGS = {
  item_name: { label: 'Tên hạng mục (item_name)' },
  estimated_cost: { label: 'Chi phí ước tính (estimated_cost)', type: 'number' as const },
};

const PO_FIELD_CONFIGS = {
  voucher_code: { label: 'Mã chứng từ / PO (voucher_code)', placeholder: 'VD: PO-2026-001' },
  vendor_id: { label: 'Mã nhà cung cấp (vendor_id)' },
  total_amount: { label: 'Tổng giá trị PO (total_amount)', type: 'number' as const },
  rejection_reason: { label: 'Lý do từ chối (rejection_reason)' },
};

const ALL = 'ALL';

export function RequestsPage() {
  const { mode, store, reason, message } = useStore();
  const [rows, setRows] = useState<PurchaseRequest[]>([]);
  const [pos, setPOs] = useState<PurchaseOrder[]>([]);
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState(ALL);
  const [showCreate, setShowCreate] = useState(false);
  const [showPO, setShowPO] = useState(false);
  const [reviewingReq, setReviewingReq] = useState<{ req: PurchaseRequest; target?: RequestStatus } | null>(null);
  const [reviewingPO, setReviewingPO] = useState<{ po: PurchaseOrder; target?: PoStatus | 'ordered' | 'received' } | null>(null);
  const reqTransitions = usePokaYokeProcess('procurement-module', 'procurement_requests', FALLBACK_REQUEST_TRANSITIONS, bffBase());
  const poTransitions = usePokaYokeProcess('procurement-module', 'procurement_purchase_orders', FALLBACK_PO_TRANSITIONS, bffBase());

  const load = useCallback(async () => {
    if (!store) return;
    setLoading(true);
    setError(null);
    try {
      const [rq, po, ct] = await Promise.all([store.listRequests(), store.listPOs(), store.listContracts()]);
      setRows(rq);
      setPOs(po);
      setContracts(ct);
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

  const filtered = rows.filter((r) => {
    const q = search.trim().toLowerCase();
    return (
      (!q || r.item_name.toLowerCase().includes(q) || r.requester_name.toLowerCase().includes(q)) &&
      (filter === ALL || r.status === filter)
    );
  });

  if (!store || loading) return <p style={{ color: C.muted }}>Đang tải...</p>;

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <Toolbar search={search} onSearch={setSearch} placeholder="Tìm theo hạng mục, người đề xuất...">
        <Select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value={ALL}>Mọi trạng thái</option>
          <option value="draft">Nháp</option>
          <option value="submitted">Chờ duyệt</option>
          <option value="approved">Đã duyệt</option>
          <option value="rejected">Từ chối</option>
        </Select>
        <Btn primary onClick={() => setShowCreate(true)}>+ Tạo đề xuất</Btn>
      </Toolbar>
      {mode === 'live' && (
        <p className="mfe-note">
          Đề xuất mua sắm mới tự động khởi tạo quy trình xét duyệt và gửi thông báo đến cấp phê duyệt.
        </p>
      )}

      <TableWrap>
        <thead>
          <tr>
            <th style={th}>Hạng mục / Người đề xuất</th>
            <th style={th}>SL × Ước tính</th>
            <th style={th}>Trạng thái</th>
            <th style={th}>Duyệt</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((r) => (
            <tr key={r.id}>
              <td style={td}>
                <b style={{ color: C.text }}>{r.item_name}</b>
                <div style={{ color: C.muted, fontSize: '.78rem' }}>
                  {r.requester_name} · {String(r.created_at).slice(0, 10)}
                </div>
              </td>
              <td style={td}>×{r.quantity} · {formatVND(r.estimated_cost)}</td>
              <td style={td}><Badge text={REQUEST_STATUS_LABEL[r.status]} status={r.status} /></td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>
                {r.status === 'submitted' || r.status === 'draft' ? (
                  <>
                    <button
                      onClick={() =>
                        setReviewingReq({
                          req: r,
                          target: r.status === 'draft' ? 'submitted' : 'approved',
                        })
                      }
                      style={ok}
                    >
                      {r.status === 'draft' ? 'Trình duyệt' : 'Duyệt'}
                    </button>{' '}
                    {r.status === 'submitted' && (
                      <button onClick={() => setReviewingReq({ req: r, target: 'rejected' })} style={no}>
                        Từ chối
                      </button>
                    )}
                  </>
                ) : (
                  <span style={{ color: C.muted }}>—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      {filtered.length === 0 && <p style={{ color: C.muted }}>Không có đề xuất phù hợp.</p>}

      <h3 style={{ color: C.text, margin: '1.5rem 0 .75rem' }}>
        Đơn đặt hàng (PO)
        <Btn onClick={() => setShowPO(true)} style={{ marginLeft: '.75rem' }}>+ Tạo PO</Btn>
      </h3>
      <TableWrap>
        <thead>
          <tr>
            <th style={th}>Nội dung</th>
            <th style={th}>Tổng tiền / Giao hàng</th>
            <th style={th}>Trạng thái</th>
            <th style={th}>Duyệt</th>
          </tr>
        </thead>
        <tbody>
          {pos.map((p) => (
            <tr key={p.id}>
              <td style={td}>
                {p.items_summary}
                <div style={{ color: C.muted, fontSize: '.78rem' }}>HĐ: {p.contract_id.slice(0, 8)}…</div>
              </td>
              <td style={td}>{formatVND(p.total_amount)} · {p.delivery_date || '—'}</td>
              <td style={td}><Badge text={PO_STATUS_LABEL[p.status]} status={p.status} /></td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>
                {p.status === 'pending' ? (
                  <>
                    <button onClick={() => setReviewingPO({ po: p, target: 'approved' })} style={ok}>Duyệt</button>{' '}
                    <button onClick={() => setReviewingPO({ po: p, target: 'rejected' })} style={no}>Từ chối</button>
                  </>
                ) : (p.status === 'approved' || (p.status as string) === 'ordered') ? (
                  <button
                    onClick={() =>
                      setReviewingPO({
                        po: p,
                        target: p.status === 'approved' ? 'ordered' : 'received',
                      })
                    }
                    style={ok}
                  >
                    Cập nhật
                  </button>
                ) : (
                  <span style={{ color: C.muted }}>—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      {mode === 'live' && (
        <p className="mfe-note">
          Thao tác duyệt hoặc từ chối đơn mua hàng (PO) được ghi nhận theo luồng phê duyệt chuẩn của doanh nghiệp.
        </p>
      )}

      {showCreate && (
        <CreateForm
          onClose={() => setShowCreate(false)}
          onSubmit={(v) =>
            mutate(async () => {
              await store!.createRequest(v);
              setShowCreate(false);
            })
          }
        />
      )}
      {showPO && (
        <POForm
          contracts={contracts.filter((c) => c.status === 'active' || c.status === 'draft')}
          onClose={() => setShowPO(false)}
          onSubmit={(v) =>
            mutate(async () => {
              await store!.createPO(v);
              setShowPO(false);
            })
          }
        />
      )}
      {reviewingReq && (
        <PokaYokeTransitionModal
          title={`Xử lý đề xuất — ${reviewingReq.req.item_name}`}
          pluginCode="procurement-module"
          table="procurement_requests"
          recordId={reviewingReq.req.id}
          mode={mode}
          bffBaseUrl={bffBase()}
          currentState={reviewingReq.req.status}
          initialTargetState={reviewingReq.target}
          transitions={reqTransitions}
          initialValues={{
            item_name: reviewingReq.req.item_name,
            estimated_cost:
              reviewingReq.req.estimated_cost > 0
                ? String(reviewingReq.req.estimated_cost)
                : '',
          }}
          stateLabels={REQUEST_STATUS_LABEL}
          fieldConfigs={REQUEST_FIELD_CONFIGS}
          onClose={() => setReviewingReq(null)}
          onConfirm={async (targetState, vals) => {
            await mutate(async () => {
              const payload: Record<string, unknown> = { ...vals };
              if (vals.estimated_cost) payload.estimated_cost = Number(vals.estimated_cost) || 0;
              await store!.reviewRequest(
                reviewingReq.req.id,
                targetState as RequestStatus,
                payload,
              );
              setReviewingReq(null);
            });
          }}
        />
      )}
      {reviewingPO && (
        <PokaYokeTransitionModal
          title={`Xử lý PO — ${reviewingPO.po.items_summary}`}
          pluginCode="procurement-module"
          table="procurement_purchase_orders"
          recordId={reviewingPO.po.id}
          mode={mode}
          bffBaseUrl={bffBase()}
          currentState={reviewingPO.po.status}
          initialTargetState={reviewingPO.target}
          transitions={poTransitions}
          initialValues={{
            total_amount:
              reviewingPO.po.total_amount > 0
                ? String(reviewingPO.po.total_amount)
                : '',
          }}
          stateLabels={PO_STATUS_LABEL}
          fieldConfigs={PO_FIELD_CONFIGS}
          onClose={() => setReviewingPO(null)}
          onConfirm={async (targetState, vals) => {
            await mutate(async () => {
              const payload: Record<string, unknown> = { ...vals };
              if (vals.total_amount) payload.total_amount = Number(vals.total_amount) || 0;
              await store!.reviewPO(
                reviewingPO.po.id,
                targetState as PoStatus,
                payload,
              );
              setReviewingPO(null);
            });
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
  onSubmit: (v: { requester_name: string; item_name: string; quantity: number; estimated_cost: number; status: 'submitted' }) => Promise<void>;
}) {
  const [requester_name, setRequester] = useState('');
  const [item_name, setItem] = useState('');
  const [quantity, setQty] = useState('1');
  const [cost, setCost] = useState('0');
  return (
    <Modal title="Tạo đề xuất mua hàng" onClose={props.onClose}>
      <div style={{ display: 'grid', gap: '.6rem' }}>
        <Input placeholder="Người đề xuất / Phòng ban (VD Nguyễn Văn An · Phòng Kỹ thuật)" value={requester_name} onChange={(e) => setRequester(e.target.value)} />
        <Input placeholder="Hạng mục (VD Laptop Dell x10)" value={item_name} onChange={(e) => setItem(e.target.value)} />
        <Input placeholder="Số lượng" value={quantity} onChange={(e) => setQty(e.target.value)} />
        <Input placeholder="Chi phí ước tính (VND)" value={cost} onChange={(e) => setCost(e.target.value)} />
        <Btn
          primary
          disabled={!item_name.trim()}
          onClick={() =>
            props.onSubmit({
              requester_name: requester_name.trim() || 'Chưa rõ',
              item_name: item_name.trim(),
              quantity: Number(quantity) || 1,
              estimated_cost: Number(cost) || 0,
              status: 'submitted',
            })
          }
        >
          Gửi đề xuất
        </Btn>
      </div>
    </Modal>
  );
}

function POForm(props: {
  contracts: Contract[];
  onClose: () => void;
  onSubmit: (v: { contract_id: string; items_summary: string; total_amount: number; delivery_date: string; status: 'pending' }) => Promise<void>;
}) {
  const [contract_id, setContract] = useState(props.contracts[0]?.id ?? '');
  const [items_summary, setItems] = useState('');
  const [total, setTotal] = useState('0');
  const [delivery_date, setDate] = useState('');
  return (
    <Modal title="Tạo đơn đặt hàng (PO)" onClose={props.onClose}>
      <div style={{ display: 'grid', gap: '.6rem' }}>
        <Select value={contract_id} onChange={(e) => setContract(e.target.value)}>
          {props.contracts.map((c) => (
            <option key={c.id} value={c.id}>
              HĐ {c.id.slice(0, 8)}… · {formatVND(c.value)}
            </option>
          ))}
        </Select>
        <Input placeholder="Nội dung hàng hóa (VD Laptop x10)" value={items_summary} onChange={(e) => setItems(e.target.value)} />
        <Input placeholder="Tổng tiền (VND)" value={total} onChange={(e) => setTotal(e.target.value)} />
        <Input type="date" value={delivery_date} onChange={(e) => setDate(e.target.value)} />
        <Btn
          primary
          disabled={!contract_id || !items_summary.trim()}
          onClick={() =>
            props.onSubmit({
              contract_id,
              items_summary: items_summary.trim(),
              total_amount: Number(total) || 0,
              delivery_date,
              status: 'pending',
            })
          }
        >
          Tạo PO
        </Btn>
      </div>
    </Modal>
  );
}
