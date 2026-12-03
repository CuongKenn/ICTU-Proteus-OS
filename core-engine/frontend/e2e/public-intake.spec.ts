// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import { expect, test } from '@playwright/test';

test.describe('Public Intake Form (DX-Ticket Ch. 6.2.1)', () => {
  test('khách ngoài gửi ticket công khai và tự đối khớp CRM không cần đăng nhập', async ({ page }) => {
    if (process.env.E2E_LIVE !== '1') {
      await page.route('**/api/public/intake/ictu-demo', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            tenant_slug: 'ictu-demo',
            tenant_name: 'Đại học ICTU',
            categories: [{ id: '11111111-1111-1111-1111-111111111111', name: 'Mạng & VPN' }],
            priorities: ['P1', 'P2', 'P3', 'P4'],
          }),
        });
      });

      await page.route('**/api/public/intake/ictu-demo/tickets', async (route) => {
        const body = route.request().postDataJSON();
        await route.fulfill({
          status: 201,
          contentType: 'application/json',
          body: JSON.stringify({
            ticket_id: '22222222-2222-2222-2222-222222222222',
            ticket_code: 'DX-2026-0099',
            tenant_name: 'Đại học ICTU',
            title: body.title,
            priority: body.priority,
            status: 'OPEN',
            sla_deadline: '2026-12-04T15:00:00Z',
            matched_customer_name: 'Công ty Đối tác ICTU',
            matched_contact_name: body.reporter_name,
          }),
        });
      });
    }

    await page.goto('/intake/ictu-demo');
    await expect(page.getByText('Cổng Tiếp Nhận Hỗ Trợ (DX-Ticket)')).toBeVisible();

    await page.getByPlaceholder('Nguyễn Văn A').fill('Trần Khách Hàng');
    await page.getByPlaceholder('khachhang@congty.vn').fill('khachhang@doitac.vn');
    await page.getByPlaceholder('Mô tả ngắn gọn vấn đề bạn đang gặp').fill('Không truy cập được VPN');
    await page
      .getByPlaceholder(/Cung cấp các bước tái hiện/)
      .fill('Lỗi xác thực chứng chỉ VPN từ 08:30 sáng nay.');

    await page.getByRole('button', { name: 'Gửi yêu cầu hỗ trợ' }).click();

    await expect(page.getByText('Đã tiếp nhận yêu cầu hỗ trợ thành công')).toBeVisible();
    await expect(page.getByText('DX-2026-0099')).toBeVisible();
    await expect(page.getByText('Công ty Đối tác ICTU')).toBeVisible();
  });
});
