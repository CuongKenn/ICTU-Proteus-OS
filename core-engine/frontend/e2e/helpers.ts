// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

import type { BrowserContext, Page } from '@playwright/test';
import { encode } from 'next-auth/jwt';

const E2E_SECRET = process.env.NEXTAUTH_SECRET || 'ci-build-secret-placeholder';

/**
 * Tạo NextAuth session cookie hợp lệ để qua middleware `withAuth` khi chạy E2E
 * với Next.js server mà không phụ thuộc Keycloak sống.
 */
export async function authenticateE2EContext(
  context: BrowserContext,
  page: Page,
  baseURL = 'http://localhost:3000'
) {
  const token = await encode({
    token: {
      sub: '00000000-0000-0000-0000-000000000010',
      name: 'Admin E2E',
      email: 'admin@ictu.edu.vn',
      roles: ['tenant_admin'],
      tenant_id: '00000000-0000-0000-0000-000000000001',
    },
    secret: E2E_SECRET,
  });

  const parsed = new URL(baseURL);
  await context.addCookies([
    {
      name: 'next-auth.session-token',
      value: token,
      domain: parsed.hostname,
      path: '/',
      httpOnly: true,
      sameSite: 'Lax',
    },
  ]);

  await page.route('**/api/auth/session', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        user: {
          id: '00000000-0000-0000-0000-000000000010',
          name: 'Admin E2E',
          email: 'admin@ictu.edu.vn',
          roles: ['tenant_admin'],
          tenant_id: '00000000-0000-0000-0000-000000000001',
        },
        expires: new Date(Date.now() + 3600_000).toISOString(),
      }),
    });
  });

  await page.route('**/api/proxy/v1/users/me/permissions', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(['*']),
    });
  });
}
