// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
import React from 'react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { DynamicModuleApp, type DynamicUISchema } from '../DynamicModuleApp';

const SAMPLE_SCHEMA: DynamicUISchema = {
  code_name: 'contract-demo',
  display_name: 'Quản lý Hợp đồng',
  description: 'Theo dõi hợp đồng kinh tế và tiến độ nghiệm thu',
  kpis: [
    { label: 'Tổng hợp đồng', table: 'contracts', agg: 'count' },
    { label: 'Đang hiệu lực', table: 'contracts', agg: 'count_status', status: 'ACTIVE' },
  ],
  tabs: [
    {
      id: 'contracts',
      label: 'Hợp đồng',
      table: 'contracts',
      singular: 'hợp đồng',
      status_field: 'status',
      statuses: [
        { value: 'ACTIVE', label: 'Đang hiệu lực', tone: 'success' },
        { value: 'EXPIRED', label: 'Hết hạn', tone: 'danger' },
      ],
      columns: [
        { key: 'title', label: 'Tên hợp đồng', type: 'text', required: true },
        { key: 'partner_type', label: 'Loại đối tác', type: 'text' },
        { key: 'contract_value', label: 'Giá trị hợp đồng', type: 'number' },
        { key: 'progress_pct', label: 'Tiến độ', type: 'number' },
        { key: 'expiry_date', label: 'Ngày hết hạn', type: 'date' },
        { key: 'notes', label: 'Ghi chú', type: 'textarea' },
        { key: 'status', label: 'Trạng thái', type: 'select' },
      ],
    },
  ],
};

const SAMPLE_ROWS = [
  {
    id: 'c1',
    title: 'HĐ Cung cấp Server',
    partner_type: 'Nhà cung cấp',
    contract_value: 250_000_000,
    progress_pct: 80,
    expiry_date: '2026-06-30',
    notes: 'Đợt 1',
    status: 'ACTIVE',
  },
  {
    id: 'c2',
    title: 'HĐ Bảo trì Phần mềm',
    partner_type: 'Khách hàng',
    contract_value: 120_000_000,
    progress_pct: 40,
    expiry_date: '2026-07-15',
    notes: 'Đợt 2',
    status: 'EXPIRED',
  },
];

beforeAll(() => {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
});

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/ui-schema')) {
        return new Response(JSON.stringify(SAMPLE_SCHEMA), { status: 200 });
      }
      if (url.includes('/process')) {
        return new Response(JSON.stringify({ process: { entities: [] } }), { status: 200 });
      }
      if (url.includes('/records/contracts')) {
        return new Response(JSON.stringify({ rows: SAMPLE_ROWS, total: SAMPLE_ROWS.length }), {
          status: 200,
        });
      }
      return new Response('{}', { status: 200 });
    }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  document.documentElement.removeAttribute('data-theme');
});

describe('DynamicModuleApp Dashboard, Filter, Table & Kanban', () => {
  it('renders KPI cards, Metabase button, Donut chart & 2nd chart on Overview and drills down on click', async () => {
    let currentSub = '';
    const navigate = vi.fn((sub: string) => {
      currentSub = sub;
    });

    const { rerender } = render(
      <DynamicModuleApp
        codeName="contract-demo"
        subPath={currentSub}
        navigate={navigate}
        onBack={() => {}}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText(/Mở báo cáo BI chuyên sâu/i)).toBeTruthy();
    });

    expect(screen.getByText('Tổng hợp đồng')).toBeTruthy();
    expect(screen.getByText('Phân bổ trạng thái — Hợp đồng')).toBeTruthy();
    expect(screen.getByText(/Giá trị hợp đồng theo Loại đối tác/i)).toBeTruthy();
    expect(screen.getAllByText('50%').length).toBeGreaterThanOrEqual(2);

    // Clicking Donut legend item navigates to /contracts and pre-filters by ACTIVE
    fireEvent.click(screen.getByRole('listitem', { name: /Đang hiệu lực/i }));
    expect(navigate).toHaveBeenCalledWith('/contracts');

    rerender(
      <DynamicModuleApp
        codeName="contract-demo"
        subPath="/contracts"
        navigate={navigate}
        onBack={() => {}}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText('HĐ Cung cấp Server')).toBeTruthy();
    });

    // Should be filtered to ACTIVE row only
    expect(screen.queryByText('HĐ Bảo trì Phần mềm')).toBeNull();
  });

  it('switches cleanly between Table (with sticky cols) and Kanban view on both dark and light themes', async () => {
    for (const theme of ['dark', 'light'] as const) {
      document.documentElement.setAttribute('data-theme', theme);
      const { container, unmount } = render(
        <DynamicModuleApp
          codeName="contract-demo"
          subPath="/contracts"
          navigate={() => {}}
          onBack={() => {}}
        />,
      );

      await waitFor(() => {
        expect(screen.getByText('HĐ Cung cấp Server')).toBeTruthy();
      });

      // Wide table (>6 columns) applies sticky classes
      expect(container.querySelector('.mfe-col-sticky-actions')).toBeTruthy();
      expect(container.querySelector('.mfe-col-sticky-status')).toBeTruthy();
      expect(container.querySelector('.mfe-progress-cell')).toBeTruthy();

      // Switch to Kanban view
      fireEvent.click(screen.getByRole('button', { name: /Kanban/i }));
      expect(container.querySelector('.mfe-kanban-board')).toBeTruthy();
      expect(container.querySelectorAll('.mfe-kanban-col').length).toBe(2);

      // Switch back to Table view
      fireEvent.click(screen.getByRole('button', { name: /Bảng/i }));
      expect(container.querySelector('.mfe-table')).toBeTruthy();

      unmount();
    }
  });
});
