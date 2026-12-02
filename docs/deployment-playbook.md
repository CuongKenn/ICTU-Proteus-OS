# Playbook Triển khai Thực chiến Proteus OS (GTM Playbook)

Tài liệu hướng dẫn đội ngũ tư vấn, đối tác và Ban Giám đốc doanh nghiệp vừa và nhỏ (SME) triển khai **Proteus OS** thành công theo phương pháp thực chiến (tham chiếu **DX-OS Chương 9.2**), giảm thiểu rủi ro thất bại của các dự án "Big-Bang ERP".

---

## 1. Nguyên tắc Vàng: Chiến lược "Vết dầu loang" (Oil-Stain Rollout)

Thay vì ép toàn bộ 10 phòng ban chuyển sang hệ thống mới cùng một lúc (**Big-Bang** — tỷ lệ đứt gãy cao), Proteus OS áp dụng chiến lược **Vết dầu loang**:

1. **Bắt đầu nhỏ nhưng chạy thật:** Kích hoạt profile tối giản `DX-Lite` chỉ gồm Core Engine + 1–2 plugin tạo giá trị ngay (`crm-module`, `it-helpdesk-module`).
2. **Đóng kín một luồng từ đầu đến cuối:** Một quy trình phải đi trọn vẹn trên Proteus OS từ khi phát sinh yêu cầu → xử lý → ghi nhận kết quả (không làm nửa hệ thống, nửa Zalo/Excel).
3. **Nhân bản từ điểm thắng:** Sau khi đội đầu tiên vận hành trơn tru sau 2–4 tuần, dùng chính số liệu thật và nhân sự nội bộ làm hình mẫu lan tỏa sang phòng ban tiếp theo (`hr-module`, `project-module`, `procurement-module`, `finance-module`).

---

## 2. Ưu tiên Go-Live vào Quy trình Tạo Doanh thu

Không bắt đầu bằng các phân hệ kế toán/hành chính nặng nề nếu dòng tiền và khách hàng chưa được kiểm soát. Thứ tự ưu tiên go-live chuẩn:

| Ưu tiên | Quy trình mục tiêu | Plugin / Thành phần Proteus OS | Giá trị thấy ngay sau 14 ngày |
|:---:|---|---|---|
| **1** | Quản lý Khách hàng, Cơ hội & Pipeline bán hàng | `crm-module` + AI CSKH Template | Không rơi rụng lead, theo dõi tỷ lệ chốt deal theo tuần |
| **2** | Hỗ trợ Khách hàng / IT nội bộ & SLA | `it-helpdesk-module` (Poka-Yoke + SLA) | Đo được thời gian phản hồi thực tế, bắt buộc hướng xử lý (`resolution`) khi đóng ticket |
| **3** | Điều phối Công việc & Văn bản nội bộ | `project-module` + `document-module` + Outline RAG | Rõ người – rõ hạn, hỏi đáp SOP nội bộ có trích dẫn nguồn |
| **4** | Mua sắm, Nhân sự, Tài sản & Tài chính | `procurement-module`, `hr-module`, `finance-module`, `asset-module` | Phê duyệt ngân sách có rào chắn Z3 (chống vượt hạn mức), xuất sổ liệu mở 3-2-1 |

---

## 3. Đội tiên phong (Champion Team) & Kỷ luật Vận hành

Mỗi đợt loang cần 1 **Đội tiên phong** quy mô nhỏ nhưng đủ quyền quyết định:

- **Sponsor (CEO / Phó Tổng Giám đốc):** Phê duyệt phạm vi, loại bỏ rào cản liên phòng ban, giữ kỷ luật "không quay lại Excel/Zalo cho quy trình đã lên OS".
- **Product Champion (Trưởng bộ phận nghiệp vụ):** Chuẩn hóa quy trình theo khung **5 RÕ**, trực tiếp cấu hình `manifest` / trạng thái / SLA cùng tư vấn.
- **Technical Owner (IT / Vận hành):** Quản lý hạ tầng `deploy/docker-compose.dx-lite.yml`, SSO Keycloak, backup 3-2-1 và kết xuất dữ liệu định kỳ.

> [!IMPORTANT]
> **Nguyên tắc "0 đồng kỷ luật":** Phần mềm không thay thế kỷ luật quản trị. Nếu quy trình chưa định nghĩa được Ai làm – Hạn bao lâu – Đầu ra là gì (**5 RÕ**), không được đưa lên tự động hóa.

---

## 4. Checklist CEO / Lãnh đạo Test UAT Trước Go-Live

Lãnh đạo cao nhất trực tiếp nghiệm thu (**CEO Test UAT**) trong **45 phút** trước ngày chính thức vận hành:

- [ ] **Đăng nhập 1 cửa (SSO):** Đăng nhập Launchpad bằng tài khoản thật qua Keycloak, chuyển sang MFE plugin không bị hỏi mật khẩu lại.
- [ ] **Luồng tạo doanh thu trọn vẹn:** Tự tạo thử 1 Lead/Khách hàng (`crm-module`) hoặc 1 Ticket (`it-helpdesk-module`) và theo dõi đủ các bước chuyển trạng thái.
- [ ] **Kiểm chứng Poka-Yoke ("muốn làm sai cũng không được"):** Thử đóng ticket khi bỏ trống `resolution` hoặc gửi lệnh chi vượt ngân sách → Hệ thống **bắt buộc chặn** và báo lỗi rõ ràng.
- [ ] **Kiểm chứng phê duyệt Human-in-the-loop:** Ra lệnh nhạy cảm qua Proteus AI Chat → Nhận thẻ duyệt, bấm phê duyệt/từ chối và kiểm tra Audit Log.
- [ ] **Kiểm chứng RAG Grounding:** Hỏi 1 câu nằm trong quy chế nội bộ (trả lời kèm nguồn trích dẫn) và 1 câu ngoài tài liệu (AI từ chối thẳng, không bịa).
- [ ] **Kiểm chứng Chủ quyền Dữ liệu:** Bấm `POST /api/v1/export` kết xuất dữ liệu tổ chức ra JSON/CSV và đối chiếu checksum `sha256`.

---

## 5. Lộ trình Triển khai 30 – 60 – 90 Ngày

### Giai đoạn 0–30 Ngày: Khởi động Gọn nhẹ (`DX-Lite`)
- Đánh giá baseline độ chín số với plugin `maturity-assessment` (xác định điểm 4 trục H-P-D-I).
- Dựng môi trường tối giản bằng `deploy/docker-compose.dx-lite.yml` (`crm-module`, `it-helpdesk-module`).
- Chuẩn hóa **5 RÕ** cho đội Kinh doanh & CSKH, hoàn thành **CEO Test UAT** vào tuần thứ 3, Go-live chính thức tuần thứ 4.
- **KPI:** >= 85% giao dịch bán hàng/CSKH phát sinh mới được ghi nhận trên Proteus OS; 0 ticket đóng thiếu hướng xử lý.

### Giai đoạn 31–60 Ngày: Chuẩn hóa Liên thông & Tri thức RAG
- Bật Outline Wiki + Qdrant RAG (`core-engine`), nạp bộ SOP/quy chế P.A.R.A. và kích hoạt **AI Agent Templates** (`CSKH`, `Pháp chế`, `Phân tích`).
- Mở rộng vết dầu loang sang `project-module` và `hr-module` cho khối văn phòng.
- Thiết lập cronjob kết xuất dữ liệu hằng đêm và kiểm tra sao lưu 3-2-1.
- **KPI:** Thời gian tra cứu quy định giảm >= 50%; 100% snapshot nightly có checksum hợp lệ.

### Giai đoạn 61–90 Ngày: Dẫn dắt bằng Dữ liệu & Mở rộng Hệ sinh thái
- Chuyển từ `dx-lite` lên Full Stack (`metabase`, `n8n`, `mattermost`, profile `layer3` Digital Twin nếu cần real-time GraphQL).
- Kết nối phê duyệt tài chính/mua sắm (`procurement-module`, `finance-module`) với rào chắn Z3.
- Đánh giá lại **HPDI Maturity Assessment** sau 90 ngày để đo mức tăng điểm thực tế theo từng trục.
- **KPI:** Điểm HPDI tăng tối thiểu +1.0 điểm thang 5 (hoặc +20 điểm thang 100) so với baseline.
