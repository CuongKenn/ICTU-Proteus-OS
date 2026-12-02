# Đánh giá Độ chín Số Doanh nghiệp theo Mô hình HPDI (`maturity-assessment`)

Plugin chính thức của **Proteus OS** dùng để đo lường mức độ trưởng thành chuyển đổi số của doanh nghiệp theo khung **HPDI** (tham chiếu **DX-OS Chương 2**):

- **H — Human (Con người & Văn hóa số)** — Trọng số: `0.25` (25%)
- **P — Process (Quy trình & Kỷ luật vận hành 5 RÕ / Poka-Yoke)** — Trọng số: `0.25` (25%)
- **D — Data (Dữ liệu & Quyết định dựa trên sự thật)** — Trọng số: `0.25` (25%)
- **I — Infrastructure & Innovation (Hạ tầng, Tích hợp & AI)** — Trọng số: `0.25` (25%)

---

## 1. Thang điểm Likert 1–5

Mỗi câu hỏi được chấm theo 5 mức chuẩn hóa:

| Điểm | Mức độ | Diễn giải |
|:---:|---|---|
| **1** | Chưa hình thành / Thủ công hoàn toàn | Chưa có công cụ, làm rời rạc trên giấy/Zalo cá nhân |
| **2** | Khởi đầu / Rời rạc theo cá nhân | Có file Excel/ứng dụng đơn lẻ, chưa chuẩn hóa quy trình |
| **3** | Chuẩn hóa cơ bản | Có quy trình & phân quyền, vận hành ổn định trong bộ phận |
| **4** | Liên thông & Đo lường real-time | Hệ thống kết nối liên phòng ban, có SLA & dashboard tự động |
| **5** | Tối ưu tự động & AI-Native | Dữ liệu chuẩn xác cao (Digital Twin / RAG), tự động hóa & kiểm soát Poka-Yoke |

---

## 2. Bộ 20 câu hỏi chuẩn hóa (5 câu / trục)

### Trục H — Human (Con người, Trọng số `0.25`)
| Mã | Câu hỏi đánh giá |
|---|---|
| `H1` | Mức độ cam kết và trực tiếp sử dụng số liệu vận hành của Ban Giám đốc (CEO test UAT)? |
| `H2` | Đội ngũ nhân sự có được đào tạo bài bản và sử dụng thành thạo hệ thống số hàng ngày? |
| `H3` | Văn hóa minh bạch trách nhiệm (Rõ người chịu trách nhiệm cho từng đầu việc) được duy trì ở mức nào? |
| `H4` | Doanh nghiệp có đội tiên phong (Champion Team) dẫn dắt lan tỏa khi triển khai thay đổi? |
| `H5` | Nhân sự có chủ động đề xuất cải tiến quy trình và sử dụng trợ lý AI trong công việc? |

### Trục P — Process (Quy trình, Trọng số `0.25`)
| Mã | Câu hỏi đánh giá |
|---|---|
| `P1` | Các quy trình tạo doanh thu cốt lõi (CRM, Bán hàng, CSKH/Helpdesk) đã được chuẩn hóa 5 RÕ chưa? |
| `P2` | Có cơ chế rào chắn lỗi (Poka-Yoke) ngăn nhân viên bỏ sót bước/trường bắt buộc trước khi đóng việc? |
| `P3` | Cam kết SLA (thời hạn phản hồi, thời hạn xử lý) có được hệ thống theo dõi và cảnh báo tự động? |
| `P4` | Luồng phê duyệt các tác vụ nhạy cảm/ngân sách có kiểm soát đa tầng và lưu vết Audit? |
| `P5` | Mức độ tự động hóa kết nối giữa các phòng ban (giảm nhập liệu lặp lại bằng tay)? |

### Trục D — Data (Dữ liệu, Trọng số `0.25`)
| Mã | Câu hỏi đánh giá |
|---|---|
| `D1` | Dữ liệu khách hàng, nhân sự, tài chính có tập trung một nguồn sự thật (Single Source of Truth)? |
| `D2` | Dữ liệu có được cập nhật theo thời gian thực để lãnh đạo ra quyết định không cần chờ báo cáo cuối tháng? |
| `D3` | Doanh nghiệp có cơ chế cô lập dữ liệu theo quyền/tổ chức và ẩn thông tin nhạy cảm (PII)? |
| `D4` | Tri thức nội bộ (quy chế, SOP, hợp đồng) có được số hóa có cấu trúc để tìm kiếm nhanh với trích dẫn nguồn? |
| `D5` | Dữ liệu quan trọng có được kết xuất định kỳ ra định dạng mở (CSV/JSON) và sao lưu theo chuẩn 3-2-1? |

### Trục I — Infrastructure & Innovation (Hạ tầng & Đổi mới, Trọng số `0.25`)
| Mã | Câu hỏi đánh giá |
|---|---|
| `I1` | Hạ tầng triển khai có hỗ trợ tự chủ dữ liệu (On-Premise / Private Cloud) và container hóa ổn định? |
| `I2` | Hệ thống xác thực tập trung (SSO / RBAC) và bảo mật cổng truy cập đã được áp dụng đồng bộ? |
| `I3` | Khả năng mở rộng linh hoạt theo mô-đun plugin (cài thêm nghiệp vụ không phải viết lại lõi)? |
| `I4` | Mức độ ứng dụng AI có kiểm soát (Guardrail chống bịa nguồn, giới hạn hành động theo vai trò)? |
| `I5` | Hệ thống giám sát vận hành (logs, metrics, cảnh báo sự cố, quy trình diễn tập khôi phục) đạt mức nào? |

---

## 3. Công thức chấm điểm & Phân hạng Độ chín

Cho mỗi trục $a \in \{H, P, D, I\}$ với trọng số $w_a = 0.25$:

1. **Điểm trung bình trục (thang 1–5):**
   $$\text{axis\_avg}_a = \frac{1}{|Q_a|} \sum_{q \in Q_a} \text{score}_q$$
   *(Nếu câu hỏi trong trục chưa trả lời hết, tính trung bình trên tập câu đã chấm trong trục; trục chưa có câu nào mặc định `0.0`)*

2. **Điểm phần trăm trục (thang 0–100 cho biểu đồ Radar):**
   $$\text{axis\_score\_100}_a = \text{round}\left(\frac{\text{axis\_avg}_a}{5.0} \times 100,\; 2\right)$$

3. **Tổng điểm HPDI (thang 1–5 và 0–100):**
   $$\text{overall\_score\_5} = \text{round}\left(\sum_{a \in \{H,P,D,I\}} w_a \cdot \text{axis\_avg}_a,\; 2\right)$$
   $$\text{overall\_score\_100} = \text{round}\left(\frac{\text{overall\_score\_5}}{5.0} \times 100,\; 2\right)$$

4. **Phân cấp 5 Level Độ chín Số:**
   - **Level 1 — Khởi đầu (`< 1.8`):** Vận hành thủ công, cần triển khai `dx-lite` để số hóa quy trình tạo doanh thu trước.
   - **Level 2 — Cơ bản (`1.80 – 2.59`):** Đã có công cụ số bước đầu; cần chuẩn hóa 5 RÕ và tập trung dữ liệu.
   - **Level 3 — Chuẩn hóa (`2.60 – 3.39`):** Kỷ luật vận hành tốt; sẵn sàng bật Poka-Yoke, SLA tự động & kho tri thức RAG.
   - **Level 4 — Dẫn dắt dữ liệu (`3.40 – 4.19`):** Quyết định real-time qua Digital Twin & Metabase BI, tích hợp liên phòng ban.
   - **Level 5 — Tối ưu & AI-Native (`>= 4.20`):** Tự động hóa toàn diện với AI Agent Templates, Z3 Guardrails và chủ quyền dữ liệu 3-2-1.
