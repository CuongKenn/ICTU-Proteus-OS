// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { expect, test } from '@playwright/test';
import { authenticateE2EContext } from './helpers';

test.describe('Poka-Yoke Interactive UX trên Plugin', () => {
  test('PokaYokeGuideBar hiển thị state machine, trường bắt buộc (*) và cảnh báo no_open_children', async ({
    context,
    page,
  }) => {
    if (process.env.E2E_LIVE !== '1') {
      await authenticateE2EContext(context, page);

      await page.route('**/api/proxy/v1/plugins', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            plugins: [
              {
                id: '11111111-1111-1111-1111-111111111111',
                code_name: 'project-module',
                display_name: 'Quản lý Dự án Công việc',
                status: 'ACTIVE',
                external_url: '/plugins-mfe/project-module',
              },
            ],
          }),
        });
      });

      await page.route('**/api/proxy/v1/plugins/project-module/process', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            plugin: 'project-module',
            version: '1.1.0',
            process: {
              entities: [
                {
                  table: 'project_projects',
                  status_field: 'status',
                  initial_state: 'ACTIVE',
                  states: ['PLANNING', 'ACTIVE', 'ON_HOLD', 'COMPLETED', 'CANCELLED'],
                  transitions: [
                    {
                      from: 'ACTIVE',
                      to: 'COMPLETED',
                      required_fields: ['manager_id', 'acceptance_report_url'],
                      guard: {
                        required_fields: ['manager_id', 'acceptance_report_url'],
                        allowed_roles: ['project_manager'],
                        no_open_children: [
                          {
                            table: 'project_tasks',
                            foreign_key: 'project_id',
                            status_field: 'status',
                            closed_states: ['DONE'],
                          },
                        ],
                      },
                    },
                  ],
                },
              ],
            },
            sla: {
              business_hours_only: true,
              rules: [
                {
                  table: 'project_tasks',
                  priority: 'URGENT',
                  response_hours: 2,
                  resolve_hours: 8,
                  escalate_to_role: 'project_manager',
                },
              ],
            },
          }),
        });
      });
    }

    await page.goto('/plugins/project-module');
    const bar = page.getByTestId('poka-yoke-guide-bar');
    await expect(bar).toBeVisible();
    await expect(bar.getByText('Poka-Yoke Active')).toBeVisible();

    await bar.getByRole('button', { name: /Xem quy tắc/ }).click();
    await expect(bar.getByText('acceptance_report_url*')).toBeVisible();
    await expect(bar.getByText(/Chặn nếu bảng con/)).toBeVisible();
  });
});
