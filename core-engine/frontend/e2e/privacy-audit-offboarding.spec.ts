// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { expect, test } from '@playwright/test';
import { authenticateE2EContext } from './helpers';

test.describe('Privacy NĐ 13/2023, Audit Logs Explorer & 1-Click Offboarding', () => {
  test('quản trị viên kiểm tra tab NĐ 13, Audit Explorer SHA-256 và nút Cắt quyền 1 chạm', async ({
    context,
    page,
  }) => {
    if (process.env.E2E_LIVE !== '1') {
      await authenticateE2EContext(context, page);

      await page.route('**/api/proxy/v1/privacy/classifications', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([
            {
              code: 'CONFIDENTIAL',
              level: 3,
              name_vi: 'Mật',
              description_vi: 'Dữ liệu cá nhân, hợp đồng',
              access_control: 'RBAC + RLS',
              encryption: 'TLS + At-Rest',
              examples: ['CCCD', 'Lương'],
              active_consents: 3,
            },
          ]),
        });
      });

      await page.route('**/api/proxy/v1/privacy/consents', async (route) => {
        await route.fulfill({ status: 200, contentType: 'application/json', body: '[]' });
      });

      await page.route('**/api/proxy/v1/privacy/dsar/requests', async (route) => {
        await route.fulfill({ status: 200, contentType: 'application/json', body: '[]' });
      });

      await page.route('**/api/proxy/v1/audit-logs?*', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            total: 1,
            limit: 50,
            offset: 0,
            items: [
              {
                id: '33333333-3333-3333-3333-333333333333',
                tenant_id: '00000000-0000-0000-0000-000000000001',
                user_id: '00000000-0000-0000-0000-000000000099',
                actor_type: 'admin',
                action: 'USER_ONE_CLICK_OFFBOARD',
                resource_type: 'user',
                resource_id: '00000000-0000-0000-0000-000000000088',
                payload: { reason: 'Nghỉ việc' },
                result: { keycloak: 'revoked', mattermost: 'revoked' },
                status: 'success',
                ip_address: '127.0.0.1',
                created_at: '2026-12-03T07:30:00Z',
              },
            ],
          }),
        });
      });

      await page.route('**/api/proxy/v1/audit-logs/export?*', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            filename: 'proteus_audit_demo.json',
            format: 'json',
            record_count: 1,
            sha256: 'a'.repeat(64),
            generated_at: '2026-12-03T08:00:00Z',
            content: '{"items":[]}',
          }),
        });
      });

      await page.route('**/api/proxy/v1/users', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([
            {
              id: '00000000-0000-0000-0000-000000000088',
              tenant_id: '00000000-0000-0000-0000-000000000001',
              keycloak_id: '00000000-0000-0000-0000-000000000077',
              email: 'nhanvien@ictu.edu.vn',
              full_name: 'Nguyễn Nhân Viên',
              roles: ['staff'],
              is_active: true,
              last_login_at: '2026-12-01T08:00:00Z',
            },
          ]),
        });
      });

      await page.route('**/api/proxy/v1/roles', async (route) => {
        await route.fulfill({ status: 200, contentType: 'application/json', body: '[]' });
      });
    }

    await page.goto('/settings');

    await page.getByRole('button', { name: 'Dữ liệu cá nhân (NĐ13)' }).click();
    await expect(page.getByText('Mật').first()).toBeVisible();

    await page.getByRole('button', { name: 'Kiểm toán & Tuân thủ' }).click();
    await expect(page.getByText('USER_ONE_CLICK_OFFBOARD')).toBeVisible();

    await page.getByRole('button', { name: 'Xuất JSON (SHA-256)' }).click();
    await expect(page.getByTestId('audit-export-checksum')).toBeVisible();

    await page.getByRole('button', { name: 'Người dùng' }).click();
    await expect(page.getByText('nhanvien@ictu.edu.vn')).toBeVisible();
  });
});
