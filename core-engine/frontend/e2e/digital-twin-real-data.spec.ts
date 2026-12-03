// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { expect, test } from '@playwright/test';
import { authenticateE2EContext } from './helpers';

test.describe('Digital Twin Real Data Policy (#925)', () => {
  test('hiển thị empty state hướng dẫn nạp dữ liệu thật khi bảng context.entity_state trống', async ({
    context,
    page,
  }) => {
    if (process.env.E2E_LIVE !== '1') {
      await authenticateE2EContext(context, page);

      await page.route('**/api/proxy/v1/context/entities*', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            tenant_id: '00000000-0000-0000-0000-000000000001',
            source: 'entity_state',
            schema_ready: true,
            empty_hint:
              'Chưa có thực thể số nào trong context.entity_state cho tổ chức hiện tại. Hãy nạp dữ liệu thật qua POST /api/v1/context/entities.',
            center: [105.8064, 21.585],
            total: 0,
            entities: [],
          }),
        });
      });
    }

    await page.goto('/digital-twin');
    await expect(page.getByText('Chưa có thực thể số nào trong context.entity_state.')).toBeVisible();
    await expect(page.getByText(/POST \/api\/v1\/context\/entities/)).toBeVisible();
  });

  test('hiển thị thực thể thật khi context.entity_state có dữ liệu NGSI-LD', async ({
    context,
    page,
  }) => {
    if (process.env.E2E_LIVE !== '1') {
      await authenticateE2EContext(context, page);

      await page.route('**/api/proxy/v1/context/entities*', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            tenant_id: '00000000-0000-0000-0000-000000000001',
            source: 'entity_state',
            schema_ready: true,
            center: [105.8064, 21.585],
            total: 1,
            entities: [
              {
                id: 'urn:ngsi-ld:Room:ictu:C6-302',
                entity_id: 'urn:ngsi-ld:Room:ictu:C6-302',
                tenant_id: '00000000-0000-0000-0000-000000000001',
                type: 'Room',
                name: 'Phòng Lab AI C6-302',
                coordinates: [105.8064, 21.585],
                longitude: 105.8064,
                latitude: 21.585,
                status_indicator: 'normal',
                relationships: [],
                payload: { id: 'urn:ngsi-ld:Room:ictu:C6-302', type: 'Room', name: 'Phòng Lab AI C6-302' },
              },
            ],
          }),
        });
      });
    }

    await page.goto('/digital-twin');
    await expect(page.getByText('Phòng Lab AI C6-302').first()).toBeVisible();
  });
});
