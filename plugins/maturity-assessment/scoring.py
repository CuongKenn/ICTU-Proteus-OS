# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Thuật toán chấm điểm độ chín số HPDI (4 trục H-P-D-I, trọng số 0.25 mỗi trục).

from __future__ import annotations

from typing import Any

AXIS_DEFINITIONS: dict[str, dict[str, Any]] = {
    "H": {
        "code": "H",
        "label": "Human (Con người & Văn hóa)",
        "weight": 0.25,
    },
    "P": {
        "code": "P",
        "label": "Process (Quy trình 5 RÕ & Poka-Yoke)",
        "weight": 0.25,
    },
    "D": {
        "code": "D",
        "label": "Data (Dữ liệu & Quyết định real-time)",
        "weight": 0.25,
    },
    "I": {
        "code": "I",
        "label": "Infra & Innovation (Hạ tầng & AI Guardrails)",
        "weight": 0.25,
    },
}

DEFAULT_HPDI_QUESTIONS: list[dict[str, Any]] = [
    {
        "code": "H1",
        "axis": "H",
        "weight": 0.25,
        "display_order": 1,
        "question_text": "Mức độ cam kết và trực tiếp sử dụng số liệu vận hành của Ban Giám đốc (CEO test UAT)?",
    },
    {
        "code": "H2",
        "axis": "H",
        "weight": 0.25,
        "display_order": 2,
        "question_text": "Đội ngũ nhân sự có được đào tạo bài bản và sử dụng thành thạo hệ thống số hàng ngày?",
    },
    {
        "code": "H3",
        "axis": "H",
        "weight": 0.25,
        "display_order": 3,
        "question_text": "Văn hóa minh bạch trách nhiệm (Rõ người chịu trách nhiệm cho từng đầu việc) được duy trì ở mức nào?",
    },
    {
        "code": "H4",
        "axis": "H",
        "weight": 0.25,
        "display_order": 4,
        "question_text": "Doanh nghiệp có đội tiên phong (Champion Team) dẫn dắt lan tỏa khi triển khai thay đổi?",
    },
    {
        "code": "H5",
        "axis": "H",
        "weight": 0.25,
        "display_order": 5,
        "question_text": "Nhân sự có chủ động đề xuất cải tiến quy trình và sử dụng trợ lý AI trong công việc?",
    },
    {
        "code": "P1",
        "axis": "P",
        "weight": 0.25,
        "display_order": 6,
        "question_text": "Các quy trình tạo doanh thu cốt lõi (CRM, Bán hàng, CSKH/Helpdesk) đã được chuẩn hóa 5 RÕ chưa?",
    },
    {
        "code": "P2",
        "axis": "P",
        "weight": 0.25,
        "display_order": 7,
        "question_text": "Có cơ chế rào chắn lỗi (Poka-Yoke) ngăn nhân viên bỏ sót bước/trường bắt buộc trước khi đóng việc?",
    },
    {
        "code": "P3",
        "axis": "P",
        "weight": 0.25,
        "display_order": 8,
        "question_text": "Cam kết SLA (thời hạn phản hồi, thời hạn xử lý) có được hệ thống theo dõi và cảnh báo tự động?",
    },
    {
        "code": "P4",
        "axis": "P",
        "weight": 0.25,
        "display_order": 9,
        "question_text": "Luồng phê duyệt các tác vụ nhạy cảm/ngân sách có kiểm soát đa tầng và lưu vết Audit?",
    },
    {
        "code": "P5",
        "axis": "P",
        "weight": 0.25,
        "display_order": 10,
        "question_text": "Mức độ tự động hóa kết nối giữa các phòng ban (giảm nhập liệu lặp lại bằng tay)?",
    },
    {
        "code": "D1",
        "axis": "D",
        "weight": 0.25,
        "display_order": 11,
        "question_text": "Dữ liệu khách hàng, nhân sự, tài chính có tập trung một nguồn sự thật (Single Source of Truth)?",
    },
    {
        "code": "D2",
        "axis": "D",
        "weight": 0.25,
        "display_order": 12,
        "question_text": "Dữ liệu có được cập nhật theo thời gian thực để lãnh đạo ra quyết định không cần chờ báo cáo cuối tháng?",
    },
    {
        "code": "D3",
        "axis": "D",
        "weight": 0.25,
        "display_order": 13,
        "question_text": "Doanh nghiệp có cơ chế cô lập dữ liệu theo quyền/tổ chức và ẩn thông tin nhạy cảm (PII)?",
    },
    {
        "code": "D4",
        "axis": "D",
        "weight": 0.25,
        "display_order": 14,
        "question_text": "Tri thức nội bộ (quy chế, SOP, hợp đồng) có được số hóa có cấu trúc để tìm kiếm nhanh với trích dẫn nguồn?",
    },
    {
        "code": "D5",
        "axis": "D",
        "weight": 0.25,
        "display_order": 15,
        "question_text": "Dữ liệu quan trọng có được kết xuất định kỳ ra định dạng mở (CSV/JSON) và sao lưu theo chuẩn 3-2-1?",
    },
    {
        "code": "I1",
        "axis": "I",
        "weight": 0.25,
        "display_order": 16,
        "question_text": "Hạ tầng triển khai có hỗ trợ tự chủ dữ liệu (On-Premise / Private Cloud) và container hóa ổn định?",
    },
    {
        "code": "I2",
        "axis": "I",
        "weight": 0.25,
        "display_order": 17,
        "question_text": "Hệ thống xác thực tập trung (SSO / RBAC) và bảo mật cổng truy cập đã được áp dụng đồng bộ?",
    },
    {
        "code": "I3",
        "axis": "I",
        "weight": 0.25,
        "display_order": 18,
        "question_text": "Khả năng mở rộng linh hoạt theo mô-đun plugin (cài thêm nghiệp vụ không phải viết lại lõi)?",
    },
    {
        "code": "I4",
        "axis": "I",
        "weight": 0.25,
        "display_order": 19,
        "question_text": "Mức độ ứng dụng AI có kiểm soát (Guardrail chống bịa nguồn, giới hạn hành động theo vai trò)?",
    },
    {
        "code": "I5",
        "axis": "I",
        "weight": 0.25,
        "display_order": 20,
        "question_text": "Hệ thống giám sát vận hành (logs, metrics, cảnh báo sự cố, quy trình diễn tập khôi phục) đạt mức nào?",
    },
]

_QUESTION_AXIS_MAP: dict[str, str] = {
    q["code"]: q["axis"] for q in DEFAULT_HPDI_QUESTIONS
}

MATURITY_LEVELS: list[tuple[float, int, str, str]] = [
    (
        1.8,
        1,
        "Level 1 — Khởi đầu",
        "Vận hành rời rạc/thủ công. Khuyến nghị bắt đầu với profile DX-Lite vào quy trình tạo doanh thu (CRM & Helpdesk).",
    ),
    (
        2.6,
        2,
        "Level 2 — Cơ bản",
        "Đã số hóa rời rạc. Cần chuẩn hóa 5 RÕ trên các quy trình lõi và tập trung dữ liệu trên Proteus OS.",
    ),
    (
        3.4,
        3,
        "Level 3 — Chuẩn hóa",
        "Kỷ luật quy trình tốt. Sẵn sàng kích hoạt Poka-Yoke, SLA tự động và Kho tri thức RAG có trích dẫn.",
    ),
    (
        4.2,
        4,
        "Level 4 — Dẫn dắt dữ liệu",
        "Dữ liệu liên thông real-time qua Digital Twin & Metabase BI. Tiếp tục mở rộng tự động hóa liên phòng ban.",
    ),
    (
        5.01,
        5,
        "Level 5 — Tối ưu & AI-Native",
        "Vận hành chủ động với AI Agent Templates, Z3 Guardrails và chuẩn chủ quyền dữ liệu 3-2-1.",
    ),
]


def _classify_maturity_level(score_5: float) -> tuple[int, str, str]:
    for threshold, level, label, summary in MATURITY_LEVELS:
        if score_5 < threshold:
            return level, label, summary
    _, level, label, summary = MATURITY_LEVELS[-1]
    return level, label, summary


def _normalize_answers(
    answers: list[dict[str, Any]] | dict[str, int],
) -> list[tuple[str, str, int]]:
    normalized: list[tuple[str, str, int]] = []
    if isinstance(answers, dict):
        items = [
            {"question_code": code, "score": score} for code, score in answers.items()
        ]
    else:
        items = list(answers or [])

    for item in items:
        code = str(item.get("question_code") or item.get("code") or "").strip().upper()
        axis = (
            str(item.get("axis") or _QUESTION_AXIS_MAP.get(code) or "").strip().upper()
        )
        if axis not in AXIS_DEFINITIONS:
            raise ValueError(
                f"Câu hỏi '{code}' không thuộc 4 trục hợp lệ (H, P, D, I)."
            )
        try:
            score = int(item.get("score"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Điểm câu hỏi '{code}' phải là số nguyên 1..5.") from exc
        if score < 1 or score > 5:
            raise ValueError(
                f"Điểm câu hỏi '{code}' ({score}) phải nằm trong khoảng 1..5."
            )
        normalized.append((code, axis, score))
    return normalized


def calculate_hpdi_radar(
    answers: list[dict[str, Any]] | dict[str, int],
) -> dict[str, Any]:
    """Tính điểm HPDI 4 trục, tổng điểm 0-100 / 1-5 và mức độ chín số (Level 1-5)."""
    normalized = _normalize_answers(answers)

    scores_by_axis: dict[str, list[int]] = {ax: [] for ax in AXIS_DEFINITIONS}
    for _code, axis, score in normalized:
        scores_by_axis[axis].append(score)

    total_questions_per_axis = {
        ax: sum(1 for q in DEFAULT_HPDI_QUESTIONS if q["axis"] == ax)
        for ax in AXIS_DEFINITIONS
    }

    axis_scores_5: dict[str, float] = {}
    axis_scores_100: dict[str, float] = {}
    radar: list[dict[str, Any]] = []
    recommendations: list[str] = []

    overall_5 = 0.0
    for ax, meta in AXIS_DEFINITIONS.items():
        vals = scores_by_axis[ax]
        avg_5 = round(sum(vals) / len(vals), 2) if vals else 0.0
        pct_100 = round((avg_5 / 5.0) * 100.0, 2)
        axis_scores_5[ax] = avg_5
        axis_scores_100[ax] = pct_100
        overall_5 += float(meta["weight"]) * avg_5
        radar.append(
            {
                "axis": ax,
                "label": meta["label"],
                "weight": meta["weight"],
                "score_5": avg_5,
                "score_100": pct_100,
                "answered": len(vals),
                "total": total_questions_per_axis[ax],
            }
        )
        if avg_5 > 0 and avg_5 < 3.0:
            recommendations.append(
                f"Cần ưu tiên cải thiện trục {meta['label']} (hiện đạt {pct_100}/100)."
            )

    overall_score_5 = round(overall_5, 2)
    overall_score_100 = round((overall_score_5 / 5.0) * 100.0, 2)
    level, label, summary = _classify_maturity_level(overall_score_5)

    return {
        "axis_scores_5": axis_scores_5,
        "axis_scores_100": axis_scores_100,
        "radar": radar,
        "overall_score_5": overall_score_5,
        "overall_score_100": overall_score_100,
        "maturity_level": level,
        "maturity_label": label,
        "summary": summary,
        "recommendations": recommendations,
    }
