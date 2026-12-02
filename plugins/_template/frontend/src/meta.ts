// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later

export interface PluginRoute {
  path: string;
  label: string;
}

export const templateMeta = {
  code: "template-module",
  displayName: "Template Module",
  description: "Khuôn mẫu chuẩn cho phân hệ mở rộng Proteus OS.",
  routes: [{ path: "", label: "Tổng quan" }] as PluginRoute[],
};
