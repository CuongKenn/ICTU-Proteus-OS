-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Seed Data & Schema — plugin maturity-assessment (HPDI 20 câu hỏi chuẩn)

CREATE TABLE IF NOT EXISTS maturity_questions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(20) NOT NULL UNIQUE,
    axis VARCHAR(1) NOT NULL CHECK (axis IN ('H', 'P', 'D', 'I')),
    weight NUMERIC(4, 2) NOT NULL DEFAULT 0.25,
    question_text TEXT NOT NULL,
    display_order INTEGER NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS maturity_assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    title VARCHAR(255) NOT NULL,
    organization_unit VARCHAR(255),
    assessor_id UUID,
    status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
    h_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    p_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    d_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    i_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    overall_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    maturity_level INTEGER NOT NULL DEFAULT 1,
    summary_notes TEXT,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS maturity_answers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    assessment_id UUID NOT NULL REFERENCES maturity_assessments(id) ON DELETE CASCADE,
    question_code VARCHAR(20) NOT NULL REFERENCES maturity_questions(code) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    evidence_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_maturity_answers_assessment_question UNIQUE (assessment_id, question_code)
);

INSERT INTO maturity_questions (code, axis, weight, question_text, display_order) VALUES
    ('H1', 'H', 0.25, 'Mức độ cam kết và trực tiếp sử dụng số liệu vận hành của Ban Giám đốc (CEO test UAT)?', 1),
    ('H2', 'H', 0.25, 'Đội ngũ nhân sự có được đào tạo bài bản và sử dụng thành thạo hệ thống số hàng ngày?', 2),
    ('H3', 'H', 0.25, 'Văn hóa minh bạch trách nhiệm (Rõ người chịu trách nhiệm cho từng đầu việc) được duy trì ở mức nào?', 3),
    ('H4', 'H', 0.25, 'Doanh nghiệp có đội tiên phong (Champion Team) dẫn dắt lan tỏa khi triển khai thay đổi?', 4),
    ('H5', 'H', 0.25, 'Nhân sự có chủ động đề xuất cải tiến quy trình và sử dụng trợ lý AI trong công việc?', 5),
    ('P1', 'P', 0.25, 'Các quy trình tạo doanh thu cốt lõi (CRM, Bán hàng, CSKH/Helpdesk) đã được chuẩn hóa 5 RÕ chưa?', 6),
    ('P2', 'P', 0.25, 'Có cơ chế rào chắn lỗi (Poka-Yoke) ngăn nhân viên bỏ sót bước/trường bắt buộc trước khi đóng việc?', 7),
    ('P3', 'P', 0.25, 'Cam kết SLA (thời hạn phản hồi, thời hạn xử lý) có được hệ thống theo dõi và cảnh báo tự động?', 8),
    ('P4', 'P', 0.25, 'Luồng phê duyệt các tác vụ nhạy cảm/ngân sách có kiểm soát đa tầng và lưu vết Audit?', 9),
    ('P5', 'P', 0.25, 'Mức độ tự động hóa kết nối giữa các phòng ban (giảm nhập liệu lặp lại bằng tay)?', 10),
    ('D1', 'D', 0.25, 'Dữ liệu khách hàng, nhân sự, tài chính có tập trung một nguồn sự thật (Single Source of Truth)?', 11),
    ('D2', 'D', 0.25, 'Dữ liệu có được cập nhật theo thời gian thực để lãnh đạo ra quyết định không cần chờ báo cáo cuối tháng?', 12),
    ('D3', 'D', 0.25, 'Doanh nghiệp có cơ chế cô lập dữ liệu theo quyền/tổ chức và ẩn thông tin nhạy cảm (PII)?', 13),
    ('D4', 'D', 0.25, 'Tri thức nội bộ (quy chế, SOP, hợp đồng) có được số hóa có cấu trúc để tìm kiếm nhanh với trích dẫn nguồn?', 14),
    ('D5', 'D', 0.25, 'Dữ liệu quan trọng có được kết xuất định kỳ ra định dạng mở (CSV/JSON) và sao lưu theo chuẩn 3-2-1?', 15),
    ('I1', 'I', 0.25, 'Hạ tầng triển khai có hỗ trợ tự chủ dữ liệu (On-Premise / Private Cloud) và container hóa ổn định?', 16),
    ('I2', 'I', 0.25, 'Hệ thống xác thực tập trung (SSO / RBAC) và bảo mật cổng truy cập đã được áp dụng đồng bộ?', 17),
    ('I3', 'I', 0.25, 'Khả năng mở rộng linh hoạt theo mô-đun plugin (cài thêm nghiệp vụ không phải viết lại lõi)?', 18),
    ('I4', 'I', 0.25, 'Mức độ ứng dụng AI có kiểm soát (Guardrail chống bịa nguồn, giới hạn hành động theo vai trò)?', 19),
    ('I5', 'I', 0.25, 'Hệ thống giám sát vận hành (logs, metrics, cảnh báo sự cố, quy trình diễn tập khôi phục) đạt mức nào?', 20)
ON CONFLICT (code) DO NOTHING;
