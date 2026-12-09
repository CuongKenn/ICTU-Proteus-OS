// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@shared': resolve(here, 'src/shared'),
      '@mfe-shared': resolve(here, 'src/shared'),
    },
  },
  // Serve dưới subpath /plugins-mfe/ để cùng origin với BFF (nttspace.online)
  // → iframe nhận được session cookie SameSite=Lax, plugin chạy LIVE
  // thay vì fallback DEMO do cookie bị chặn cross-origin.
  base: '/plugins-mfe/',
  server: {
    allowedHosts: true, // Allow all hosts (like crm-frontend.proteus.local)
    // Cho phép import source of truth ở plugins/<code>/frontend/src (ngoài root gateway)
    fs: { allow: ['..', '../..'] },
    proxy: {
      '/api': {
        target: 'http://localhost:3000',
        changeOrigin: true,
      },
    },
  },
})
