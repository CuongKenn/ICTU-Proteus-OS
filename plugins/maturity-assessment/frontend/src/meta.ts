// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
// Maturity Assessment Module — meta cho gateway (catalog + nav).
export interface PluginRoute {
  path: string;
  label: string;
}

export const maturityAssessmentMeta = {
  code: 'maturity-assessment',
  displayName: 'Đánh giá Độ chín Số (HPDI)',
  description:
    'Chấm điểm trưởng thành chuyển đổi số theo 4 trục H-P-D-I (Con người, Quy trình, Dữ liệu, Hạ tầng) và biểu đồ Radar.',
  routes: [
    { path: '', label: 'Radar & Chấm điểm' },
  ] as PluginRoute[],
};
