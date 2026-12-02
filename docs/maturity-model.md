# Mô hình Độ chín Số HPDI, 5 RÕ & Poka-Yoke trong Proteus OS

Tài liệu này ánh xạ các khung phương pháp luận quản trị chuyển đổi số (**DX-OS Chương 2 & Chương 3**) trực tiếp vào các thành phần kiến trúc và mã nguồn của **Proteus OS**, phục vụ thiết kế giải pháp và **SME Onboarding**.

---

## 1. Bảng ánh xạ Mô hình HPDI → Thành phần Proteus OS

| Trục HPDI | Trọng số | Bản chất quản trị | Thành phần hiện thực trong Proteus OS | Tiêu chí đo kiểm (Artifact / Endpoint) |
|---|:---:|---|---|---|
| **H — Human** (Con người & Văn hóa) | `0.25` | Cam kết lãnh đạo, năng lực đội ngũ, minh bạch trách nhiệm, đội tiên phong | Keycloak SSO & RBAC (`RoleModel`, `has_admin_role`), `Settings → Users/Roles`, AI Agent Templates theo vai trò (`AITemplatesTab`), Mattermost ChatOps | Tỷ lệ user kích hoạt SSO, log phê duyệt CEO UAT, khảo sát `H1–H5` trong `maturity-assessment` |
| **P — Process** (Quy trình & Kỷ luật) | `0.25` | Chuẩn hóa luồng việc, SLA rõ ràng, tự động hóa & rào chắn chống sai | `manifest.yaml` (`process`, `sla`, `workflows`), `enforce_transition_guard` (`poka_yoke.py`), n8n Workflows, Human-in-the-loop DX-DSL | Số quy trình có `process` state machine, % workflow tự động hóa, `P1–P5` trong `maturity-assessment` |
| **D — Data** (Dữ liệu & Tri thức) | `0.25` | Một nguồn sự thật, real-time BI, truy vết nguồn AI & chủ quyền dữ liệu | PostgreSQL Schema-per-Tenant + RLS, Digital Twin (`layer3` Orion-LD + Hasura sanitized views), Qdrant RAG (`RAG_MIN_SCORE` + citation refusal), Data Export (`POST /api/v1/export`, snapshot SHA-256) | Zero cross-tenant leak, RAG 0% bịa khi thiếu citation, backup 3-2-1 + `D1–D5` |
| **I — Infra & Innovation** (Hạ tầng & Đổi mới) | `0.25` | Hạ tầng tự chủ, mở rộng plugin không sửa lõi, giám sát & AI an toàn | Docker Compose (`dx-lite` → Full Stack → `layer3`), Traefik Ingress, Micro-Kernel `DynamicPluginLoader`, `plugins/_template`, Z3 SMT Solver, Prometheus/Grafana/Loki | Tỷ lệ container healthy, plugin hợp chuẩn `verify_plugin_contracts.py`, `I1–I5` |

---

## 2. Ánh xạ Nguyên lý "5 RÕ" vào `manifest.yaml` & Core Engine

Mọi nghiệp vụ đưa lên Proteus OS phải trả lời đủ **5 RÕ** (DX-OS Ch.3.2):

| Nguyên lý 5 RÕ | Ý nghĩa vận hành | Khai báo tương ứng trong Proteus OS |
|---|---|---|
| **1. Rõ Việc** | Đầu việc, bảng dữ liệu và thuộc tính đầu vào/đầu ra tường minh | `database.tables`, `ngsi.entities[].attributes`, `workflows[].webhook_path` |
| **2. Rõ Người** | Ai được xem, ai được xử lý, ai có quyền đóng/duyệt | `roles[].permissions` + kiểm soát RBAC trong `PluginRecordsUseCase` / `PluginActionUseCase` |
| **3. Rõ Quy Trình** | Các trạng thái hợp lệ và luồng chuyển trạng thái không đi tắt | `process.entities[].states` & `process.entities[].transitions` |
| **4. Rõ Kết Quả** | Bằng chứng/dữ liệu bắt buộc phải có khi hoàn thành bước | `process.entities[].transitions[].required_fields` / `guards` (ví dụ `it-helpdesk-module` buộc `resolution` khi đóng ticket) |
| **5. Rõ Thời Hạn (SLA)** | Cam kết phản hồi và xử lý tối đa kèm cảnh báo vi phạm | `sla.rules` (`priority`, `response_minutes`, `resolution_minutes`, `escalation_target`) + cron cảnh báo |

---

## 3. Ánh xạ Cơ chế "Poka-Yoke" (Rào chắn chống sai sót)

Poka-Yoke nghĩa là thiết kế hệ thống sao cho **người dùng muốn làm sai cũng không được**:

| Điểm dễ sai sót | Rào chắn Poka-Yoke trong Proteus OS | Hành vi khi vi phạm |
|---|---|---|
| Đóng ticket / duyệt việc khi thiếu nội dung xử lý | `enforce_transition_guard` đọc `manifest.process` ở tầng Use Case (`plugin_records.py`, `plugin_action.py`) | Chặn thao tác, trả HTTP `400` nêu rõ các trường còn thiếu |
| AI phê duyệt đơn chi vượt ngân sách hoặc sai logic | `Z3Adapter.verify_with_proof` (SMT Solver + `escalated_to_critical >= 50M`) | Chặn thực thi nếu `UNSAT`, tự nâng phê duyệt 2 cấp nếu vượt ngưỡng |
| Trợ lý AI bịa thông tin khi kho tri thức không có tài liệu | `RAG_MIN_SCORE`, `RAG_GROUNDED_ONLY` và kiểm tra citation trong `ai_chat.py` | Bỏ qua bước sinh văn bản LLM, trả thông báo từ chối chuẩn |
| AI gọi nhầm action ngoài vai trò được giao | `AIAgentTemplate.allowed_actions` trong `ai_chat.py` | Ẩn action khỏi prompt và chặn bước ở runtime trước khi gọi `ai_command` |
| Nhân viên tổ chức A nhìn/sửa dữ liệu tổ chức B | PostgreSQL `FORCE ROW LEVEL SECURITY` + Schema isolation + `TenantContext` từ JWT | Từ chối `403` / cô lập hoàn toàn ở tầng CSDL |
| Sửa/xóa vết snapshot pháp lý | Trigger `BEFORE UPDATE OR DELETE` trên bảng `data_snapshots` | CSDL raise exception chặn chỉnh sửa lịch sử |

---

## 4. Hướng dẫn Sử dụng Mô hình cho SME Onboarding

Quy trình 4 bước dành cho tư vấn viên khi tiếp nhận doanh nghiệp SME mới:

1. **Bước 1 — Đo Baseline bằng `maturity-assessment`:**
   - Cài plugin `maturity-assessment` và tổ chức buổi đánh giá 30 phút gồm CEO + các trưởng bộ phận.
   - Chấm 20 câu hỏi HPDI (`H1–I5`) qua UI hoặc `POST /api/v1/plugins/maturity-assessment/assessments/{id}/answers`.
   - Đọc kết quả biểu đồ Radar: xác định trục yếu nhất và Level hiện tại (thường các SME mới bắt đầu ở **Level 1–2**).

2. **Bước 2 — Chọn Profile Khởi động phù hợp theo Level:**
   - **Level 1–2:** Bắt buộc khởi chạy với **`deploy/docker-compose.dx-lite.yml`** (chỉ Core + `crm-module`, `it-helpdesk-module`), tập trung rèn **5 RÕ** và quy trình tạo doanh thu trước trong 30 ngày đầu (xem [`docs/deployment-playbook.md`](./deployment-playbook.md)).
   - **Level 3:** Kích hoạt thêm Outline RAG, `ai_agent_templates` và sao lưu dữ liệu tự động 3-2-1.
   - **Level 4–5:** Bật đầy đủ Docker Compose stack + profile `layer3` (Orion-LD, Hasura GraphQL) & BI Metabase.

3. **Bước 3 — Thiết kế Plugin & Guardrail từ Template Chuẩn:**
   - Khi doanh nghiệp cần nghiệp vụ mới, sao chép `plugins/_template/`, điền `manifest.yaml` kèm đầy đủ khối `process` (5 RÕ) và `sla`, chạy `python scripts/verify_plugin_contracts.py` trước khi phát hành.

4. **Bước 4 — Tái đánh giá sau 90 ngày:**
   - Thực hiện kỳ đánh giá `maturity-assessment` thứ 2, so sánh điểm Radar 4 trục với kỳ baseline để nghiệm thu hiệu quả chuyển đổi số.
