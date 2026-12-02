// Copyright (c) 2026 CuongKenn & ICTU Team
// SPDX-License-Identifier: AGPL-3.0-or-later
import React, { useMemo, useState } from 'react';
import { maturityAssessmentMeta } from './meta';
import { RadarChart, type RadarPoint } from './components/RadarChart';

interface QuestionItem {
  code: string;
  axis: 'H' | 'P' | 'D' | 'I';
  text: string;
}

const QUESTIONS: QuestionItem[] = [
  { code: 'H1', axis: 'H', text: 'Ban Giám đốc trực tiếp sử dụng số liệu vận hành và test UAT?' },
  { code: 'H2', axis: 'H', text: 'Nhân sự được đào tạo và thao tác hệ thống số hàng ngày?' },
  { code: 'H3', axis: 'H', text: 'Minh bạch trách nhiệm theo nguyên tắc 5 RÕ cho từng đầu việc?' },
  { code: 'H4', axis: 'H', text: 'Có đội tiên phong (Champion Team) dẫn dắt lan tỏa thay đổi?' },
  { code: 'H5', axis: 'H', text: 'Nhân sự chủ động cải tiến quy trình và ứng dụng trợ lý AI?' },
  { code: 'P1', axis: 'P', text: 'Quy trình tạo doanh thu cốt lõi (CRM, Helpdesk) đã chuẩn hóa 5 RÕ?' },
  { code: 'P2', axis: 'P', text: 'Có rào chắn lỗi Poka-Yoke ngăn bỏ sót trường bắt buộc trước khi đóng?' },
  { code: 'P3', axis: 'P', text: 'SLA phản hồi và xử lý được theo dõi, cảnh báo tự động?' },
  { code: 'P4', axis: 'P', text: 'Tác vụ nhạy cảm có phê duyệt đa tầng và lưu vết Audit?' },
  { code: 'P5', axis: 'P', text: 'Liên thông tự động giữa các phòng ban, hạn chế nhập liệu tay?' },
  { code: 'D1', axis: 'D', text: 'Dữ liệu khách hàng, nhân sự, tài chính tập trung một nguồn sự thật?' },
  { code: 'D2', axis: 'D', text: 'Dữ liệu cập nhật real-time hỗ trợ ra quyết định tức thì?' },
  { code: 'D3', axis: 'D', text: 'Cô lập dữ liệu đa tenant/RBAC và ẩn thông tin nhạy cảm PII?' },
  { code: 'D4', axis: 'D', text: 'Tri thức nội bộ được số hóa có cấu trúc để tìm kiếm RAG kèm nguồn?' },
  { code: 'D5', axis: 'D', text: 'Dữ liệu được kết xuất định dạng mở (CSV/JSON) và sao lưu 3-2-1?' },
  { code: 'I1', axis: 'I', text: 'Hạ tầng tự chủ dữ liệu (On-Premise/Private Cloud) và container hóa?' },
  { code: 'I2', axis: 'I', text: 'Áp dụng SSO / RBAC tập trung và bảo mật cổng truy cập đồng bộ?' },
  { code: 'I3', axis: 'I', text: 'Mở rộng linh hoạt theo mô-đun plugin không phải sửa lõi?' },
  { code: 'I4', axis: 'I', text: 'Ứng dụng AI có guardrail chống bịa nguồn và giới hạn action?' },
  { code: 'I5', axis: 'I', text: 'Giám sát tập trung (metrics, logs, alert) và diễn tập khôi phục?' },
];

const AXIS_LABELS: Record<'H' | 'P' | 'D' | 'I', string> = {
  H: 'Human (Con người)',
  P: 'Process (Quy trình)',
  D: 'Data (Dữ liệu)',
  I: 'Infra & AI (Hạ tầng)',
};

export function MaturityAssessmentModuleApp(_props: {
  subPath: string;
  navigate: (sub: string) => void;
}) {
  const [scores, setScores] = useState<Record<string, number>>(() => {
    const init: Record<string, number> = {};
    for (const q of QUESTIONS) init[q.code] = 3;
    return init;
  });

  const computed = useMemo(() => {
    const axes: ('H' | 'P' | 'D' | 'I')[] = ['H', 'P', 'D', 'I'];
    const radar: RadarPoint[] = axes.map((ax) => {
      const qs = QUESTIONS.filter((q) => q.axis === ax);
      const avg = qs.reduce((acc, q) => acc + (scores[q.code] ?? 3), 0) / qs.length;
      const pct = Math.round((avg / 5) * 10000) / 100;
      return {
        axis: ax,
        label: AXIS_LABELS[ax],
        score_5: Math.round(avg * 100) / 100,
        score_100: pct,
      };
    });
    const overall5 =
      Math.round(radar.reduce((acc, r) => acc + 0.25 * r.score_5, 0) * 100) / 100;
    const overall100 = Math.round((overall5 / 5) * 10000) / 100;
    const level =
      overall5 < 1.8 ? 1 : overall5 < 2.6 ? 2 : overall5 < 3.4 ? 3 : overall5 < 4.2 ? 4 : 5;
    return { radar, overall5, overall100, level };
  }, [scores]);

  return (
    <div className="mfe-module-shell">
      <header className="mfe-module-header">
        <div>
          <h2 className="mfe-module-title">{maturityAssessmentMeta.displayName}</h2>
          <p className="mfe-module-desc">{maturityAssessmentMeta.description}</p>
        </div>
      </header>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 20 }}>
        <section style={{ padding: 16, borderRadius: 12, border: '1px solid var(--mfe-border, #e2e8f0)' }}>
          <h3 style={{ marginTop: 0 }}>Biểu đồ Radar H-P-D-I</h3>
          <RadarChart data={computed.radar} />
          <div style={{ textAlign: 'center', marginTop: 12 }}>
            <div style={{ fontSize: 24, fontWeight: 700 }}>{computed.overall100} / 100</div>
            <div style={{ fontSize: 14, opacity: 0.8 }}>
              HPDI trung bình: {computed.overall5}/5 — Cấp độ: <strong>Level {computed.level}</strong>
            </div>
          </div>
        </section>

        <section style={{ padding: 16, borderRadius: 12, border: '1px solid var(--mfe-border, #e2e8f0)' }}>
          <h3 style={{ marginTop: 0 }}>Bảng chấm điểm 20 tiêu chí (1–5)</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxHeight: 420, overflowY: 'auto' }}>
            {QUESTIONS.map((q) => (
              <div
                key={q.code}
                style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}
              >
                <span style={{ fontSize: 13 }}>
                  <strong>{q.code}</strong>: {q.text}
                </span>
                <select
                  aria-label={`Điểm ${q.code}`}
                  value={scores[q.code] ?? 3}
                  onChange={(e) =>
                    setScores((prev) => ({ ...prev, [q.code]: Number(e.target.value) }))
                  }
                >
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}

export default MaturityAssessmentModuleApp;
