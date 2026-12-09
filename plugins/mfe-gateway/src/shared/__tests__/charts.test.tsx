// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
import React from 'react';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import {
  DeadlineBadge,
  DonutStatusChart,
  MetricKpiCard,
  ProgressCell,
  computePercentages,
  evaluateDeadline,
} from '../charts';

beforeAll(() => {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
});

afterEach(() => {
  cleanup();
});

describe('computePercentages & DonutStatusChart', () => {
  it('computes exact percentage of total (2/5 = 40%, 3/5 = 60%, never 100%)', () => {
    const res = computePercentages([
      { key: 'ACTIVE', label: 'Đang triển khai', value: 2 },
      { key: 'DONE', label: 'Hoàn thành', value: 3 },
    ]);
    expect(res.total).toBe(5);
    expect(res.items[0].percent).toBe(40);
    expect(res.items[1].percent).toBe(60);
  });

  it('renders DonutStatusChart with total and true percentages and triggers onSelectStatus', () => {
    const onSelectStatus = vi.fn();
    render(
      <DonutStatusChart
        data={[
          { key: 'ACTIVE', label: 'Đang triển khai', value: 2 },
          { key: 'DONE', label: 'Hoàn thành', value: 3 },
        ]}
        totalLabel="Dự án"
        onSelectStatus={onSelectStatus}
      />,
    );

    expect(screen.getByText('5')).toBeTruthy();
    expect(screen.getByText('40%')).toBeTruthy();
    expect(screen.getByText('60%')).toBeTruthy();

    fireEvent.click(screen.getByRole('listitem', { name: /Đang triển khai/i }));
    expect(onSelectStatus).toHaveBeenCalledWith('ACTIVE');
  });

  it('renders ChartEmptyState cleanly when data is empty or all zeros', () => {
    const { container } = render(
      <DonutStatusChart
        data={[
          { key: 'A', label: 'Trạng thái A', value: 0 },
          { key: 'B', label: 'Trạng thái B', value: 0 },
        ]}
        emptyText="Không có dữ liệu nào"
      />,
    );

    expect(screen.getByText('Không có dữ liệu nào')).toBeTruthy();
    expect(container.querySelector('.mfe-chart-empty')).toBeTruthy();
  });
});

describe('DeadlineBadge & evaluateDeadline', () => {
  const ref = new Date('2026-05-10T00:00:00Z');

  it('flags overdue incomplete milestones as overdue badge', () => {
    const ev = evaluateDeadline('2026-05-05', { progressPct: 60, referenceDate: ref });
    expect(ev.state).toBe('overdue');
    expect(ev.label).toBe('Quá hạn 5 ngày');

    const { container } = render(
      <DeadlineBadge date="2026-05-05" progressPct={60} referenceDate={ref} />,
    );
    expect(screen.getByText('Quá hạn 5 ngày')).toBeTruthy();
    expect(container.querySelector('.mfe-deadline-badge--overdue')).toBeTruthy();
  });

  it('flags deadlines within 7 days as soon', () => {
    const { container } = render(
      <DeadlineBadge date="2026-05-13" progressPct={20} referenceDate={ref} />,
    );
    expect(screen.getByText('Còn 3 ngày')).toBeTruthy();
    expect(container.querySelector('.mfe-deadline-badge--soon')).toBeTruthy();
  });

  it('does NOT mark completed items (progressPct=100 or completed=true) as overdue', () => {
    const { container } = render(
      <DeadlineBadge date="2026-05-01" progressPct={100} referenceDate={ref} />,
    );
    expect(screen.queryByText(/Quá hạn/)).toBeNull();
    expect(screen.getByText('Hoàn tất')).toBeTruthy();
    expect(container.querySelector('.mfe-deadline-badge--done')).toBeTruthy();
  });
});

describe('ProgressCell & MetricKpiCard', () => {
  it('clamps out-of-range progress percentages', () => {
    render(<ProgressCell value={145} />);
    expect(screen.getByText('100%')).toBeTruthy();
  });

  it('applies alert styling and progress track on MetricKpiCard', () => {
    const { container } = render(
      <MetricKpiCard
        label="Cột mốc quá hạn"
        value={3}
        tone="danger"
        alert
        progressPct={42}
      />,
    );
    expect(container.querySelector('.mfe-kpi-v2--alert-danger')).toBeTruthy();
    expect(container.querySelector('.mfe-kpi-progress-track')).toBeTruthy();
    expect(screen.getByText('42%')).toBeTruthy();
  });
});
