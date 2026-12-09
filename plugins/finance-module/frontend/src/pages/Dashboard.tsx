// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Finance Module — Tổng quan: KPI thu/chi + Donut hóa đơn + Ngân sách vs Thực chi + giao dịch gần đây.
import React, { useEffect, useState } from 'react';
import { ArrowDownRight, ArrowUpRight, Clock, Scale } from 'lucide-react';
import {
  DeadlineBadge,
  DonutStatusChart,
  MetricKpiCard,
  TrendBarAreaChart,
  formatCompactNumber,
} from '@shared/charts';
import {
  INVOICE_STATUS_LABEL,
  formatVND,
  type ExpenseRequest,
  type FinanceBudget,
  type FinanceInvoice,
  type FinanceTransaction,
} from '../types';
import { errText, reasonText, useStore } from '../lib/useStore';
import { C, DataSourceBar, EmptyRow, InlineError, LoadingSkeleton, SimpleBadge, TableWrap, td, th } from '../components/ui';

export function Dashboard(props?: { onNavigate?: (sub: string) => void }) {
  const { mode, store, reason, message } = useStore();
  const [txns, setTxns] = useState<FinanceTransaction[]>([]);
  const [invoices, setInvoices] = useState<FinanceInvoice[]>([]);
  const [expenses, setExpenses] = useState<ExpenseRequest[]>([]);
  const [budgets, setBudgets] = useState<FinanceBudget[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!store) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [t, iv, ex, bg] = await Promise.all([
          store.listTransactions(),
          store.listInvoices(),
          store.listExpenses(),
          store.listBudgets().catch(() => [] as FinanceBudget[]),
        ]);
        if (!cancelled) {
          setTxns(t);
          setInvoices(iv);
          setExpenses(ex);
          setBudgets(bg);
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

  const totalIn = txns.filter((t) => t.type === 'CREDIT').reduce((s, t) => s + t.amount, 0);
  const totalOut = txns.filter((t) => t.type === 'DEBIT').reduce((s, t) => s + t.amount, 0);
  const pendingExpenses = expenses.filter((e) => e.status === 'PENDING');
  const pendingExpenseSum = pendingExpenses.reduce((s, e) => s + e.amount, 0);
  const overdue = invoices.filter((i) => i.status === 'OVERDUE');

  const invoiceStatusCounts = invoices.reduce<Record<string, number>>((acc, inv) => {
    acc[inv.status] = (acc[inv.status] ?? 0) + 1;
    return acc;
  }, {});
  const invoiceDonut = (Object.keys(INVOICE_STATUS_LABEL) as Array<keyof typeof INVOICE_STATUS_LABEL>).map(
    (st) => ({
      key: st,
      label: INVOICE_STATUS_LABEL[st],
      value: invoiceStatusCounts[st] ?? 0,
    }),
  );

  // Ngân sách dự toán vs Thực chi theo hạng mục (fallback Thu/Chi theo danh mục)
  const budgetChart = (() => {
    if (budgets.length > 0) {
      const grouped = new Map<string, { allocated: number; spent: number }>();
      for (const b of budgets) {
        const key = b.category || b.month || 'Khác';
        const cur = grouped.get(key) ?? { allocated: 0, spent: 0 };
        cur.allocated += Number(b.allocated_amount || 0);
        cur.spent += Number(b.spent_amount || 0);
        grouped.set(key, cur);
      }
      return {
        isBudget: true,
        data: Array.from(grouped.entries()).map(([name, v]) => ({
          name,
          allocated: v.allocated,
          spent: v.spent,
        })),
      };
    }
    const grouped = new Map<string, { credit: number; debit: number }>();
    for (const t of txns) {
      const key = t.category || 'Khác';
      const cur = grouped.get(key) ?? { credit: 0, debit: 0 };
      if (t.type === 'CREDIT') cur.credit += t.amount;
      else cur.debit += t.amount;
      grouped.set(key, cur);
    }
    return {
      isBudget: false,
      data: Array.from(grouped.entries()).map(([name, v]) => ({
        name,
        credit: v.credit,
        debit: v.debit,
      })),
    };
  })();

  const recent = [...txns].sort((a, b) => b.transaction_date.localeCompare(a.transaction_date)).slice(0, 5);
  const upcomingInvoices = [...invoices]
    .filter((i) => i.status === 'PENDING' || i.status === 'OVERDUE')
    .sort((a, b) => a.due_date.localeCompare(b.due_date))
    .slice(0, 5);

  return (
    <div>
      <DataSourceBar mode={mode} reasonText={reasonText(reason)} message={message} />
      <InlineError text={error} onClose={() => setError(null)} />
      <div className="mfe-kpi-grid">
        <MetricKpiCard
          label="Tổng thu"
          value={formatCompactNumber(totalIn, true)}
          sub={`${txns.filter((t) => t.type === 'CREDIT').length} giao dịch · ${formatVND(totalIn)}`}
          tone="success"
          icon={<ArrowUpRight size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/transactions') : undefined}
        />
        <MetricKpiCard
          label="Tổng chi"
          value={formatCompactNumber(totalOut, true)}
          sub={`${txns.filter((t) => t.type === 'DEBIT').length} giao dịch · ${formatVND(totalOut)}`}
          tone="danger"
          icon={<ArrowDownRight size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/transactions') : undefined}
        />
        <MetricKpiCard
          label="Số dư (thu − chi)"
          value={formatCompactNumber(totalIn - totalOut, true)}
          sub={formatVND(totalIn - totalOut)}
          tone="accent"
          icon={<Scale size={16} />}
        />
        <MetricKpiCard
          label="Chờ duyệt chi"
          value={pendingExpenses.length}
          sub={`${formatVND(pendingExpenseSum)} · ${overdue.length} HĐ quá hạn`}
          tone="warning"
          alert={pendingExpenses.length > 0 || overdue.length > 0}
          icon={<Clock size={16} />}
          onClick={props?.onNavigate ? () => props.onNavigate!('/expenses') : undefined}
        />
      </div>

      <div className="mfe-panel-grid" style={{ marginBottom: '1.15rem' }}>
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Phân bổ trạng thái hóa đơn</h4>
          <DonutStatusChart
            data={invoiceDonut}
            totalLabel="Hóa đơn"
            onSelectStatus={props?.onNavigate ? () => props.onNavigate!('/invoices') : undefined}
          />
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">
            {budgetChart.isBudget ? 'Ngân sách dự toán vs Thực chi' : 'Thu / Chi theo hạng mục'}
          </h4>
          <TrendBarAreaChart
            data={budgetChart.data}
            xKey="name"
            currency
            series={
              budgetChart.isBudget
                ? [
                    { dataKey: 'allocated', label: 'Dự toán', color: 'var(--mfe-accent)' },
                    { dataKey: 'spent', label: 'Thực chi', color: 'var(--mfe-warning)' },
                  ]
                : [
                    { dataKey: 'credit', label: 'Thu', color: 'var(--mfe-success)' },
                    { dataKey: 'debit', label: 'Chi', color: 'var(--mfe-danger)' },
                  ]
            }
          />
        </div>
      </div>

      <div className="mfe-panel-grid">
        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Giao dịch gần đây</h4>
          <TableWrap>
            <thead>
              <tr>
                <th style={th}>Ngày</th>
                <th style={th}>Nội dung</th>
                <th style={th}>Số tiền</th>
              </tr>
            </thead>
            <tbody>
              {recent.length === 0 ? (
                <EmptyRow colSpan={3} text="Chưa có giao dịch tài chính nào." />
              ) : (
                recent.map((t) => (
                  <tr key={t.id}>
                    <td style={{ ...td, whiteSpace: 'nowrap' }}>{t.transaction_date}</td>
                    <td style={td}>{t.description || t.category}</td>
                    <td style={{ ...td, color: t.type === 'CREDIT' ? C.green : C.red, fontWeight: 600, whiteSpace: 'nowrap' }}>
                      {t.type === 'CREDIT' ? '+' : '−'}{formatVND(t.amount)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </TableWrap>
        </div>

        <div className="mfe-panel">
          <h4 className="mfe-panel-title">Hóa đơn cần thanh toán ({overdue.length} quá hạn)</h4>
          <TableWrap>
            <thead>
              <tr>
                <th style={th}>Số HĐ</th>
                <th style={th}>Hạn TT</th>
                <th style={th}>Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              {upcomingInvoices.length === 0 ? (
                <EmptyRow colSpan={3} text="Không có hóa đơn chờ thanh toán." />
              ) : (
                upcomingInvoices.map((i) => (
                  <tr key={i.id}>
                    <td style={td}>
                      <b style={{ color: C.text }}>{i.invoice_number}</b>
                      <div style={{ color: C.muted, fontSize: '.78rem' }}>{i.vendor_name}</div>
                    </td>
                    <td style={td}>
                      <DeadlineBadge date={i.due_date} completed={i.status === 'PAID'} />
                    </td>
                    <td style={td}>
                      <SimpleBadge
                        text={INVOICE_STATUS_LABEL[i.status] ?? i.status}
                        color={i.status === 'OVERDUE' ? C.red : i.status === 'PAID' ? C.green : C.amber}
                      />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </TableWrap>
          <p className="mfe-note">
            Hệ thống theo dõi công nợ theo hạn thanh toán và gửi nhắc tự động trước kỳ hạn.
          </p>
        </div>
      </div>
    </div>
  );
}
