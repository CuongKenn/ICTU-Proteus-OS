# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Seeder dữ liệu Wiki doanh nghiệp chuẩn P.A.R.A lên Outline + đồng bộ Qdrant RAG.

Chạy trong container backend:
    python scripts/seed_outline_wiki.py
    python scripts/seed_outline_wiki.py --tenant-slug <slug>
    python scripts/seed_outline_wiki.py --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Any

# Đảm bảo import được package `app` dù chạy trực tiếp từ bất kỳ thư mục nào
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import text as sa_text  # noqa: E402

from app.adapters.external.outline_adapter import (  # noqa: E402
    OutlineAdapter,
    OutlineAdapterError,
)
from app.infrastructure.config import settings  # noqa: E402
from app.infrastructure.database import (  # noqa: E402
    AsyncSessionLocal,
    set_session_tenant,
)

logger = logging.getLogger("seed_outline_wiki")

WIKI_SEED_DOCUMENTS: tuple[dict[str, str], ...] = (
    # ─── 1. PROJECTS (3 tài liệu) ───────────────────────────────────────────
    {
        "space": "projects",
        "title": "Kế hoạch Chuyển đổi số & OKR Năm 2026",
        "text": """# Kế hoạch Chuyển đổi số & OKR Năm 2026 — {{TENANT_NAME}}

## 1. Tầm nhìn & Mục tiêu chiến lược 2026
Trong năm 2026, **{{TENANT_NAME}}** tập trung vận hành thống nhất trên nền tảng **Proteus OS**, lấy tự động hóa quy trình (n8n), điều phối AI có kiểm duyệt (Proteus AI + HITL) và dữ liệu thời gian thực (Digital Twin & Metabase BI) làm trụ cột.

## 2. Bộ chỉ tiêu OKR trọng tâm theo quý

| Quý | Objective (Mục tiêu) | Key Results (Kết quả then chốt) | Đơn vị chủ trì |
| :--- | :--- | :--- | :--- |
| **Q1/2026** | Chuẩn hóa dữ liệu lõi & phân quyền RBAC | 100% nhân sự đăng nhập SSO Keycloak; hoàn tất 10 phân hệ nghiệp vụ chuẩn | Ban Giám đốc & IT |
| **Q2/2026** | Số hóa phê duyệt & cảnh báo SLA | 95% đề xuất write/critical đi qua luồng duyệt HITL; giảm 40% trễ hạn SLA | Vận hành & HR |
| **Q3/2026** | Khai thác Tri thức RAG & Trợ lý AI | 100% quy chế nội bộ nằm trên Outline P.A.R.A; nhân viên tra cứu chính sách qua AI đạt độ chính xác ≥ 90% | Pháp chế & CSKH |
| **Q4/2026** | Tối ưu chỉ số Độ chín số (Maturity Score) | Đạt mức độ chín số ≥ 4.2/5.0; tự động hóa tối thiểu 30 quy trình lặp | Toàn công ty |

## 3. Lịch rà soát định kỳ
- **Thứ Hai hằng tuần (09:00):** Họp giao ban đầu tuần giữa Ban Giám đốc và Trưởng bộ phận tại kênh Mattermost `#Town Square`.
- **Ngày 25 hằng tháng:** Tổng hợp báo cáo SLA, ngân sách và tiến độ dự án trên Metabase Dashboard.
- **Cuối mỗi quý:** Đánh giá OKR và điều chỉnh nguồn lực cho quý kế tiếp.
""",
    },
    {
        "space": "projects",
        "title": "Dự án Chuẩn hóa Quy trình Phê duyệt HITL & SLA Toàn công ty",
        "text": """# Dự án Chuẩn hóa Quy trình Phê duyệt HITL & SLA Toàn công ty

## 1. Mục tiêu dự án
Đảm bảo mọi thao tác thay đổi dữ liệu quan trọng do người dùng hoặc Proteus AI khởi tạo đều được **kiểm tra tính hợp lệ (Poka-yoke + Z3)** trước khi thực thi và có **dấu vết kiểm toán (Audit Log)** minh bạch.

## 2. Nguyên tắc phân cấp rủi ro hành động
1. **Nhóm `read` (Tra cứu / Thống kê):** Thực thi tức thì, chỉ trả về dữ liệu thuộc phạm vi quyền của người hỏi, tự động che trường nhạy cảm theo Nghị định 13/2023/NĐ-CP.
2. **Nhóm `write` (Thêm mới / Cập nhật / Duyệt đơn):** Bắt buộc qua **1 cấp phê duyệt (Single HITL)** tại Trung tâm Phê duyệt (`/approvals`) hoặc Mattermost; thời hạn chờ duyệt mặc định **30 phút** (quá hạn tự động hủy `TIMEOUT`).
3. **Nhóm `critical` (Xóa / Khóa tài khoản / Hủy giao dịch lớn):** Bắt buộc kiểm soát **2 cấp (4-mắt)** bởi cấp quản lý trực tiếp và Ban Giám đốc.

## 3. Quy tắc kiểm tra dữ liệu đầu vào trước HITL
- Người tạo yêu cầu phải cung cấp đủ các **trường bắt buộc** (họ tên, số tiền, phòng ban, ngày hiệu lực...).
- Với trường phụ chưa có ngay, hệ thống hỗ trợ ghi chú **`bổ sung sau`** để vẫn tạo được phiếu nháp nhưng vẫn hiển thị rõ cho người duyệt.
- Người gửi yêu cầu **không được tự duyệt yêu cầu của chính mình** (nguyên tắc tách bạch nhiệm vụ).

## 4. Chỉ tiêu cam kết hoàn thành
- 100% quy trình duyệt nghỉ phép, tạm ứng, mua sắm, cấp phát tài sản và onboarding nhân sự áp dụng chuẩn HITL & theo dõi SLA tự động mỗi 30 phút.
""",
    },
    {
        "space": "projects",
        "title": "Chương trình Đào tạo Nội bộ & Nâng cao Năng lực AI 2026",
        "text": """# Chương trình Đào tạo Nội bộ & Nâng cao Năng lực AI 2026

## 1. Mục tiêu
Giúp 100% cán bộ nhân viên tại **{{TENANT_NAME}}** làm chủ hệ sinh thái Proteus OS, biết cách giao việc an toàn cho **Proteus AI**, sử dụng **Outline Wiki** đúng cấu trúc P.A.R.A và phản hồi nhanh trên **Mattermost**.

## 2. Lộ trình đào tạo 3 học phần

| Học phần | Đối tượng | Nội dung chính | Thời lượng |
| :--- | :--- | :--- | :--- |
| **Module 1: Vận hành cốt lõi** | Toàn bộ nhân viên | Đăng nhập SSO, chấm công, gửi đơn nghỉ phép, mở ticket IT, theo dõi thông báo @mention | 60 phút |
| **Module 2: Làm việc cùng Proteus AI** | Toàn bộ nhân viên | Cách đặt câu hỏi tra cứu dữ liệu thật, trích dẫn tài liệu Outline, gửi lệnh có kiểm duyệt HITL | 90 phút |
| **Module 3: Quản trị & No-code Studio** | Trưởng nhóm, Quản lý, Giám đốc | Thiết kế phân hệ mới bằng AI Plugin Studio, rà soát Dashboard Metabase, xử lý cảnh báo SLA | 120 phút |

## 3. Tiêu chí đánh giá sau đào tạo
- Hoàn thành bài kiểm tra thực hành trong tuần đầu tiên sau buổi tập huấn.
- Mỗi phòng ban chuẩn hóa ít nhất **3 tài liệu SOP** và đăng tải vào không gian `2. Areas` trên Outline Wiki.
- Bộ phận Nhân sự (HR Core) theo dõi tỷ lệ hoàn thành khóa học và lưu chứng nhận nội bộ trên hệ thống.
""",
    },
    # ─── 2. AREAS (7 tài liệu) ─────────────────────────────────────────────
    {
        "space": "areas",
        "title": "Nội quy Lao động & Chính sách Làm việc",
        "text": """# Nội quy Lao động & Chính sách Làm việc — {{TENANT_NAME}}

## 1. Thời gian làm việc chuẩn
- **Ngày làm việc:** Từ Thứ Hai đến Thứ Sáu hằng tuần.
- **Buổi sáng:** 08:00 – 12:00 | **Buổi chiều:** 13:30 – 17:30 (tổng 8 giờ/ngày, 40 giờ/tuần).
- **Thời gian linh hoạt:** Nhân sự khối kỹ thuật và vận hành được phép đến muộn/về sớm tối đa 30 phút nếu đảm bảo đủ 8 giờ/ngày và không vướng lịch họp cố định.

## 2. Quy định chấm công & Làm việc từ xa (WFH)
- Nhân viên thực hiện **Check-in trước 08:30** và **Check-out sau 17:00** trên phân hệ HR Core (hoặc qua trợ lý Proteus AI).
- Mỗi nhân sự chính thức được đăng ký tối đa **2 ngày làm việc từ xa (WFH)/tháng** (trừ trường hợp đặc biệt có phê duyệt của Trưởng bộ phận).
- Đề xuất WFH cần gửi trước **17:00 ngày làm việc liền trước** và giữ trạng thái trực tuyến trên Mattermost trong giờ hành chính.

## 3. Kỷ luật lao động & Đánh giá tuân thủ
- Đi muộn quá 15 phút không báo trước tính là 01 lần đi muộn; quá 03 lần/tháng sẽ trừ vào điểm chuyên cần kỳ đánh giá tháng.
- Nghỉ không phép từ 01 ngày trở lên không lý do chính đáng thuộc nhóm vi phạm kỷ luật mức nhắc nhở/cảnh cáo tùy mức độ.
- Mọi nhân sự có trách nhiệm bảo vệ tài sản công ty, giữ vệ sinh không gian chung và tuân thủ quy tắc an toàn thông tin.
""",
    },
    {
        "space": "areas",
        "title": "Chính sách Nhân sự, Nghỉ phép & Onboarding",
        "text": """# Chính sách Nhân sự, Nghỉ phép & Onboarding — {{TENANT_NAME}}

## 1. Chế độ nghỉ phép năm & Nghỉ hưởng nguyên lương
- **Phép năm tiêu chuẩn:** **12 ngày/năm** cho nhân viên chính thức đủ 12 tháng (cộng 01 ngày cho mỗi 05 năm thâm niên).
- **Thời gian thử việc:** 02 tháng (hưởng tối thiểu 85% lương chính thức); trong thời gian thử việc, nghỉ ốm/việc riêng áp dụng theo ngày không hưởng lương trừ trường hợp luật định.
- **Nghỉ hưởng nguyên lương theo luật định:** Kết hôn (03 ngày), con kết hôn (01 ngày), tang tứ thân phụ mẫu/vợ/chồng/con (03 ngày).

## 2. Quy trình xin nghỉ phép & Thời hạn báo trước

| Số ngày xin nghỉ | Thời hạn gửi đơn trước | Cấp phê duyệt bắt buộc |
| :--- | :--- | :--- |
| **≤ 1 ngày** | Trước ít nhất **24 giờ** (nghỉ ốm báo trước 08:30 cùng ngày) | Trưởng bộ phận |
| **2 – 3 ngày** | Trước ít nhất **03 ngày làm việc** | Trưởng bộ phận + HR |
| **Từ 4 ngày trở lên** | Trước ít nhất **07 ngày làm việc** | Trưởng bộ phận + Ban Giám đốc |

## 3. Quy trình tiếp nhận nhân viên mới (Onboarding)
1. **Trước ngày nhận việc (T-3):** HR tạo hồ sơ trên phân hệ `HR Core`, IT chuẩn bị thiết bị và cấp tài khoản SSO (Keycloak + Mattermost + Outline).
2. **Ngày đầu tiên (T0):** Bàn giao laptop/tài sản trên phân hệ Tài sản, giới thiệu đội ngũ trên `#Town Square`, đọc Cẩm nang nhân viên mới.
3. **Sau 7 ngày (T+7) & 60 ngày:** Đánh giá hòa nhập và chốt kết quả thử việc trên hệ thống.

## 4. Quy trình nghỉ việc & Thu hồi quyền (Offboarding 1-chạm)
- Nhân viên chính thức báo trước **30 ngày** (hoặc **45 ngày** với cấp quản lý).
- Ngày làm việc cuối cùng, sau khi bàn giao tài sản và công việc, Admin/Giám đốc kích hoạt thu hồi quyền tập trung (khóa đồng thời Keycloak, Mattermost, Outline và ghi Audit Log).
""",
    },
    {
        "space": "areas",
        "title": "Quy chế Tài chính, Tạm ứng & Thanh toán Chi phí",
        "text": """# Quy chế Tài chính, Tạm ứng & Thanh toán Chi phí — {{TENANT_NAME}}

## 1. Hạn mức phê duyệt chi phí & tạm ứng

| Hạn mức giá trị (VNĐ) | Thẩm quyền phê duyệt | Thời gian xử lý cam kết |
| :--- | :--- | :--- |
| **Dưới 5.000.000đ** | Trưởng bộ phận + Kế toán | Trong vòng **24 giờ làm việc** |
| **5.000.000đ – 50.000.000đ** | Kế toán trưởng + Ban Giám đốc | Trong vòng **48 giờ làm việc** |
| **Trên 50.000.000đ** | Tổng Giám đốc / Ban Giám đốc (2 cấp) | Trong vòng **72 giờ làm việc** |

## 2. Quy định tạm ứng & Hoàn ứng
- Nhân sự chỉ được phép giữ tối đa **01 khoản tạm ứng chưa hoàn ứng** tại một thời điểm (trừ công tác dài ngày được duyệt riêng).
- **Thời hạn hoàn ứng:** Trong vòng **05 ngày làm việc** kể từ ngày kết thúc sự kiện/chuyến công tác; quá 15 ngày chưa hoàn ứng hợp lệ sẽ tạm khấu trừ vào kỳ lương gần nhất.
- Chứng từ thanh toán hợp lệ gồm: Phiếu đề nghị thanh toán trên phân hệ Tài chính, hóa đơn GTGT điện tử (XML/PDF) mang đúng thông tin pháp nhân của công ty và biên bản nghiệm thu/bàn giao (nếu có).

## 3. Chính sách công tác phí
- **Phụ cấp lưu trú:** Tối đa 250.000đ/ngày trong nước (khi không bao ăn).
- **Phòng nghỉ:** Tối đa 900.000đ/đêm (công tác tỉnh) và 1.300.000đ/đêm (Hà Nội, TP.HCM, Đà Nẵng); khuyến khích đi ghép phòng cùng giới tính khi công tác nhóm.
- **Kỳ chi trả lương & hoàn ứng:** Lương thanh toán vào **ngày 05 hằng tháng** (nếu trùng cuối tuần/lễ sẽ chi vào ngày làm việc liền trước); đợt thanh toán công tác phí thực hiện vào **ngày 15 và 30 hằng tháng**.
""",
    },
    {
        "space": "areas",
        "title": "Quy trình Mua sắm, Đấu thầu & Quản lý Tài sản",
        "text": """# Quy trình Mua sắm, Đấu thầu & Quản lý Tài sản — {{TENANT_NAME}}

## 1. Quy trình đề xuất mua sắm (Procurement)
1. **Lập yêu cầu mua sắm (PR):** Bộ phận có nhu cầu tạo phiếu trên phân hệ Mua sắm, nêu rõ quy cách kỹ thuật, số lượng, mục đích và thời hạn cần hàng.
2. **Kiểm tra tồn kho & ngân sách:** Bộ phận Tài sản xác nhận không có thiết bị dự phòng sẵn; Tài chính kiểm tra hạn mức ngân sách.
3. **Thu thập báo giá tối thiểu:**
   - Giá trị **dưới 10 triệu đồng:** Tối thiểu **01 báo giá** chính thức.
   - Giá trị **10 – 100 triệu đồng:** Tối thiểu **02 báo giá** cạnh tranh.
   - Giá trị **trên 100 triệu đồng:** Tối thiểu **03 báo giá** kèm biên bản đánh giá nhà cung cấp và trình Ban Giám đốc phê duyệt.

## 2. Quản lý & Bàn giao Tài sản (Asset Management)
- Mọi tài sản cố định và thiết bị CNTT có giá trị từ **2.000.000đ** trở lên đều phải dán mã định danh (`ASSET-XXXX`) và cập nhật người giữ trên phân hệ Tài sản.
- Khi cấp phát hoặc thu hồi thiết bị, IT/Hành chính và nhân viên ký xác nhận bàn giao điện tử trên hệ thống.
- **Kiểm kê định kỳ:** Thực hiện **02 lần/năm** (Tháng 6 và Tháng 12). Trường hợp mất mát/hư hỏng do lỗi chủ quan của cá nhân, người sử dụng có trách nhiệm bồi thường theo giá trị còn lại trên sổ sách.
""",
    },
    {
        "space": "areas",
        "title": "Quy trình Quản lý Khách hàng (CRM) & Hợp đồng",
        "text": """# Quy trình Quản lý Khách hàng (CRM) & Hợp đồng — {{TENANT_NAME}}

## 1. Chuẩn hóa vòng đời khách hàng trên CRM
Mọi cơ hội bán hàng đều phải được ghi nhận đầy đủ trên phân hệ **CRM** theo 5 giai đoạn chuẩn:
1. **Tiềm năng (Lead):** Lưu đủ tên tổ chức, người liên hệ, email/SĐT và nguồn khách hàng.
2. **Đang tư vấn (Qualified):** Ghi nhận nhu cầu, ngân sách dự kiến và nhật ký trao đổi sau mỗi cuộc họp.
3. **Đã gửi đề xuất (Proposal):** Đính kèm báo giá/hồ sơ giải pháp và ngày dự kiến chốt.
4. **Chốt thành công (Closed Won):** Chuyển sang bộ phận Pháp chế/Vận hành lập hợp đồng và kế hoạch triển khai.
5. **Chưa phù hợp (Closed Lost):** Bắt buộc ghi rõ lý do để phục vụ phân tích thị trường.

## 2. Quy định rà soát & ký kết hợp đồng
- Mọi hợp đồng kinh tế trước khi ký phải qua rà soát 2 bước: **Kinh doanh** (phạm vi, tiến độ, giá trị) → **Pháp chế & Tài chính** (điều khoản phạt, thanh toán, bảo mật).
- **Thời gian rà soát chuẩn:** Tối đa **02 ngày làm việc** đối với hợp đồng mẫu; **04 ngày làm việc** đối với hợp đồng do đối tác soạn thảo.
- **Cảnh báo gia hạn:** Hệ thống tự động nhắc trước **30 ngày** và **15 ngày** trước ngày hết hạn hợp đồng để bộ phận phụ trách chủ động làm việc với khách hàng.
""",
    },
    {
        "space": "areas",
        "title": "Chính sách Hỗ trợ Kỹ thuật (IT Helpdesk) & Cam kết SLA",
        "text": """# Chính sách Hỗ trợ Kỹ thuật (IT Helpdesk) & Cam kết SLA

## 1. Kênh tiếp nhận yêu cầu hỗ trợ
- Nhân viên tạo ticket trực tiếp tại phân hệ **IT Helpdesk** hoặc nhắn nhờ **Proteus AI** tạo ticket giúp (nêu rõ mô tả lỗi, mức độ ảnh hưởng và ảnh chụp màn hình nếu có).
- Các sự cố khẩn cấp làm gián đoạn hệ thống sản xuất đồng thời báo ngay lên kênh `#it-alerts` trên Mattermost.

## 2. Phân loại mức độ ưu tiên & Cam kết thời gian (SLA)

| Mức độ | Mô tả tình huống | Thời gian phản hồi đầu | Thời gian xử lý mục tiêu (SLA) |
| :--- | :--- | :--- | :--- |
| **P1 — Khẩn cấp (Critical)** | Sập hệ thống lõi, mất kết nối toàn văn phòng, nghi ngờ rò rỉ dữ liệu | **≤ 15 phút** | **≤ 4 giờ** |
| **P2 — Cao (High)** | Lỗi chức năng chính ảnh hưởng cả nhóm/phòng ban, không có phương án thay thế | **≤ 30 phút** | **≤ 8 giờ làm việc** |
| **P3 — Trung bình (Medium)** | Lỗi cá nhân (phần mềm, máy in, tài khoản phụ) vẫn làm việc tạm được | **≤ 2 giờ làm việc** | **≤ 24 giờ làm việc** |
| **P4 — Thấp (Low)** | Yêu cầu cấp quyền đọc, hướng dẫn sử dụng, cải tiến nhỏ | **≤ 4 giờ làm việc** | **≤ 72 giờ làm việc** |

## 3. Cơ chế leo thang cảnh báo (Escalation)
- Hệ thống SLA Watchdog quét định kỳ; khi ticket đạt **80% thời gian SLA** mà chưa hoàn tất, hệ thống gửi **Cảnh báo SLA** cho nhân sự xử lý.
- Khi quá hạn SLA (**100%**), hệ thống ghi nhận **Vi phạm SLA**, đồng thời thông báo lên Trưởng bộ phận IT và Giám đốc vận hành tại `/approvals` để điều phối kịp thời.
""",
    },
    {
        "space": "areas",
        "title": "Chính sách Bảo mật Thông tin & Tuân thủ Nghị định 13/2023/NĐ-CP",
        "text": """# Chính sách Bảo mật Thông tin & Tuân thủ Nghị định 13/2023/NĐ-CP

## 1. Phân loại dữ liệu nội bộ (4 cấp độ)
1. **Công khai (Public):** Tài liệu truyền thông, thông báo tuyển dụng, giới thiệu công ty.
2. **Nội bộ (Internal):** Nội quy, quy trình SOP, biên bản họp giao ban, cẩm nang nhân viên.
3. **Bảo mật (Confidential):** Hợp đồng khách hàng, báo cáo tài chính, hồ sơ đấu thầu.
4. **Dữ liệu cá nhân nhạy cảm (Restricted / PII):** Số CCCD/CMND, số tài khoản ngân hàng, mức lương thưởng, hồ sơ sức khỏe, lịch sử kỷ luật.

## 2. Nguyên tắc bảo vệ dữ liệu cá nhân theo NĐ 13/2023/NĐ-CP
- **Cô lập theo tổ chức (Multi-tenant Isolation):** Mọi bảng dữ liệu nghiệp vụ đều bật Row-Level Security (`FORCE RLS`); nhân sự và AI của một tổ chức không bao giờ truy cập được dữ liệu của tổ chức khác.
- **Che giấu dữ liệu nhạy cảm khi AI trả lời:** Truy vấn AI không tự động xuất các trường nhạy cảm như `cccd`, `bank_account`, `salary`, `password` ra câu trả lời đại trà nếu người dùng không đủ thẩm quyền.
- **Quyền của chủ thể dữ liệu:** Nhân viên có quyền xem, yêu cầu chỉnh sửa hoặc rút lại sự đồng ý xử lý dữ liệu không bắt buộc tại mục **Settings → Quyền riêng tư (Privacy)**.

## 3. Quy tắc an toàn tài khoản hằng ngày
- Không chia sẻ tài khoản SSO, mật khẩu hoặc API Key qua tin nhắn chat thông thường.
- Bắt buộc khóa màn hình (`Win + L` / `Ctrl + Cmd + Q`) khi rời khỏi bàn làm việc.
- Khi phát hiện thiết bị bị mất hoặc nghi ngờ lộ mật khẩu, báo ngay IT trong vòng **30 phút** để khóa phiên đăng nhập tức thì.
""",
    },
    # ─── 3. RESOURCES (4 tài liệu) ──────────────────────────────────────────
    {
        "space": "resources",
        "title": "Cẩm nang Nhân viên Mới (Employee Handbook)",
        "text": """# Cẩm nang Nhân viên Mới — Chào mừng gia nhập {{TENANT_NAME}}!

## 1. Tuần đầu tiên bạn cần làm gì?
- **Ngày 1:** Kiểm tra email công việc, đăng nhập cổng chính thức bằng tài khoản SSO Keycloak, nhận thiết bị và hoàn tất hồ sơ nhân sự.
- **Ngày 2:** Tham gia kênh chung `#Town Square` và kênh phòng ban trên **Mattermost**; xem sơ đồ tổ chức và các phân hệ đang kích hoạt trên Launchpad.
- **Ngày 3 – 5:** Đọc toàn bộ mục `2. Areas` trên **Outline Wiki** để nắm rõ giờ làm việc, nghỉ phép, thanh toán chi phí và quy trình hỗ trợ IT.

## 2. Bản đồ công cụ làm việc hằng ngày

| Công cụ | Mục đích sử dụng chính | Truy cập nhanh |
| :--- | :--- | :--- |
| **Launchpad & Phân hệ** | Chấm công, nghỉ phép, tài sản, dự án, mua sắm, CRM... | Trang chủ & Thanh bên trái |
| **Proteus AI** | Hỏi đáp quy chế công ty, thống kê số liệu, nhờ tạo/cập nhật bản ghi | Mục **Proteus AI** |
| **Trung tâm Phê duyệt** | Xem và duyệt các đề xuất AI hoặc quy trình cần xác nhận | Mục **Phê duyệt** |
| **Mattermost Chat** | Trao đổi công việc hằng ngày; khi có người `@tag` bạn sẽ báo lên Chuông | Mục **Mattermost** |
| **Outline Wiki** | Tra cứu quy trình chuẩn, biểu mẫu, OKR và lịch sử dự án | Mục **Outline Wiki** |

## 3. Đầu mối liên hệ nhanh
- **Nhân sự & Hợp đồng, Bảo hiểm:** Bộ phận HR Core (tạo ticket hoặc `@hr` trên Mattermost).
- **Máy tính, mạng, phân quyền:** Bộ phận IT Helpdesk.
- **Thanh toán, tạm ứng, hóa đơn:** Bộ phận Tài chính & Kế toán.
""",
    },
    {
        "space": "resources",
        "title": "Hướng dẫn Sử dụng Hệ thống Proteus OS & Trợ lý Proteus AI",
        "text": """# Hướng dẫn Sử dụng Hệ thống Proteus OS & Trợ lý Proteus AI

## 1. Cách dùng Trợ lý Proteus AI hiệu quả
Bạn có thể nhập câu lệnh tiếng Việt tự nhiên để Proteus AI thực hiện 3 nhóm việc chính:

### Nhóm 1: Tra cứu tri thức nội bộ (RAG từ Outline Wiki)
- *"Quy định xin nghỉ phép từ 3 ngày trở lên cần ai duyệt?"*
- *"Hạn mức thanh toán công tác phí phòng nghỉ ở Hà Nội là bao nhiêu?"*
- *"Tóm tắt OKR quý 2/2026 của công ty."*
→ AI sẽ trả lời bám sát tài liệu nội bộ kèm **nguồn trích dẫn** về bài viết gốc trên Outline.

### Nhóm 2: Thống kê & Tra cứu dữ liệu thật từ phân hệ
- *"Liệt kê các nhân sự phòng Kinh doanh."*
- *"Hiện có bao nhiêu ticket IT đang mở mức P1/P2?"*
- *"Tổng hợp danh sách dự án đang triển khai."*

### Nhóm 3: Tạo mới hoặc cập nhật dữ liệu (Có kiểm duyệt HITL)
- *"Tạo đơn xin nghỉ phép ngày 2026-12-15 trong 2 ngày vì việc gia đình."*
- *"Thêm nhân viên Nguyễn Minh Tuấn, phòng Kỹ thuật, vị trí Backend Dev, bắt đầu 2026-12-20, email tuan.nm@congty.vn."*
- Nếu thiếu thông tin bắt buộc, AI sẽ **nhắc rõ các trường còn thiếu** (bạn có thể điền thêm hoặc ghi `bổ sung sau` cho trường phụ). Sau khi hợp lệ, lệnh chuyển sang `/approvals` để cấp có thẩm quyền phê duyệt trước khi ghi vào CSDL.

## 2. Phân biệt Chuông Thông báo & Trung tâm Phê duyệt
- **Chuông Thông báo (góc trên bên phải):** Chỉ hiển thị **lượt `@tag` từ Mattermost** và thông báo hệ thống để bạn không bỏ sót tin nhắn đồng nghiệp.
- **Mục Phê duyệt (Sidebar bên trái):** Tập trung toàn bộ yêu cầu cần phê duyệt HITL, kết quả duyệt AI và cảnh báo SLA.
""",
    },
    {
        "space": "resources",
        "title": "Hướng dẫn Giao tiếp Nội bộ trên Mattermost & Quản trị Tri thức trên Outline",
        "text": """# Hướng dẫn Giao tiếp Nội bộ trên Mattermost & Quản trị Tri thức trên Outline

## 1. Quy ước sử dụng Mattermost hiệu quả
- **Đúng kênh, đúng việc:** Trao đổi chung tại `#Town Square`, việc chuyên môn tại kênh riêng của phòng ban/dự án, trả lời theo **Thread (Reply)** để tránh trôi tin nhắn.
- **Dùng `@tag` có trách nhiệm:**
  - Dùng **`@username`** khi cần đích danh 1–2 người xử lý hoặc phản hồi.
  - Chỉ dùng **`@channel`** hoặc **`@all`** cho thông báo khẩn hoặc thông báo chính thức ảnh hưởng toàn bộ thành viên trong kênh.
  - Mọi lượt `@username`, `@all`, `@channel` đều tự động đồng bộ thành thông báo realtime lên **Chuông Thông báo** trên Proteus OS; bấm vào thông báo sẽ nhảy thẳng tới đúng tin nhắn đó.

## 2. Cấu trúc tri thức P.A.R.A trên Outline Wiki
Toàn bộ tài liệu của **{{TENANT_NAME}}** được sắp xếp thống nhất thành 4 thư mục (Collections) theo phương pháp **P.A.R.A**:
1. **`1. Projects`:** Dự án có ngày bắt đầu/kết thúc rõ ràng, OKR theo quý/năm.
2. **`2. Areas`:** Quy trình vận hành chuẩn (SOP), nội quy, chính sách dài hạn của từng phòng ban.
3. **`3. Resources`:** Cẩm nang, hướng dẫn sử dụng công cụ, bộ biểu mẫu và tài liệu tham khảo chung.
4. **`4. Archives`:** Báo cáo tổng kết các năm trước, quy chế cũ đã hết hiệu lực dùng để đối chiếu lịch sử.

## 3. Lưu ý để AI trả lời chuẩn xác từ Wiki
- Luôn đặt **tiêu đề rõ ràng**, trình bày bảng biểu và gạch đầu dòng mạch lạc.
- Sau khi sửa hoặc đăng quy chế mới quan trọng, Admin có thể bấm **Đồng bộ RAG** (hoặc chờ lịch đồng bộ tự động lúc 02:00 sáng) để Proteus AI cập nhật tri thức mới nhất.
""",
    },
    {
        "space": "resources",
        "title": "Bộ Biểu mẫu Chuẩn & Checklist Vận hành",
        "text": """# Bộ Biểu mẫu Chuẩn & Checklist Vận hành — {{TENANT_NAME}}

## 1. Danh mục biểu mẫu thường dùng

| STT | Tên biểu mẫu / Checklist | Phân hệ thực hiện | Lưu ý khi điền |
| :--- | :--- | :--- | :--- |
| 1 | **Đơn xin nghỉ phép / WFH** | HR Core | Ghi rõ ngày bắt đầu, số ngày nghỉ, người nhận bàn giao công việc |
| 2 | **Phiếu đề nghị tạm ứng / Hoàn ứng** | Finance | Đính kèm mã dự án/chuyến công tác và hóa đơn GTGT đúng thông tin công ty |
| 3 | **Phiếu yêu cầu mua sắm (PR)** | Procurement | Với đơn ≥ 10 triệu đồng phải đính kèm tối thiểu 02 báo giá |
| 4 | **Biên bản bàn giao / Thu hồi tài sản** | Asset | Đối chiếu đúng mã tài sản (`ASSET-XXXX`) và tình trạng thiết bị |
| 5 | **Checklist Onboarding nhân sự mới** | HR Core + IT | Hoàn tất SSO, bàn giao máy, giới thiệu nội quy trong 03 ngày đầu |
| 6 | **Phiếu báo sự cố (IT Ticket)** | IT Helpdesk | Chọn đúng mức độ P1–P4, đính kèm ảnh lỗi hoặc bước tái hiện |

## 2. Checklist đóng kỳ cuối tháng (dành cho Quản lý & Kế toán)
- [ ] Rà soát và xử lý dứt điểm 100% đơn nghỉ phép/chấm công phát sinh trước **ngày 02 tháng kế tiếp**.
- [ ] Kiểm tra tất cả phiếu tạm ứng quá 05 ngày làm việc chưa hoàn chứng từ.
- [ ] Xuất báo cáo SLA & tiến độ dự án trên Metabase BI phục vụ họp giao ban Ban Giám đốc.
- [ ] Chuyển các tài liệu dự án đã nghiệm thu từ `1. Projects` sang `4. Archives`.
""",
    },
    # ─── 4. ARCHIVES (2 tài liệu) ───────────────────────────────────────────
    {
        "space": "archives",
        "title": "Báo cáo Tổng kết Vận hành & Đánh giá Độ chín số Năm 2025",
        "text": """# Báo cáo Tổng kết Vận hành & Đánh giá Độ chín số Năm 2025

> **Trạng thái tài liệu:** Lưu trữ lịch sử (Đã hoàn tất kỳ đánh giá năm 2025). Dùng làm cơ sở đối chiếu cho kế hoạch OKR năm 2026.

## 1. Kết quả vận hành nổi bật năm 2025
- Hoàn thành hợp nhất quản lý nhân sự, tài chính, mua sắm và IT Helpdesk về một cổng quản trị tập trung thay cho bảng tính rời rạc.
- Giảm thời gian xử lý phê duyệt đơn từ hành chính trung bình từ **3 ngày** xuống còn **6 giờ làm việc**.
- Tỷ lệ tuân thủ SLA của bộ phận Hỗ trợ Kỹ thuật đạt **91,4%** trong Q4/2025.

## 2. Điểm đánh giá Độ chín số (Digital Maturity Assessment) cuối năm 2025
- **Hạ tầng & Bảo mật:** 4.1 / 5.0 (đã áp dụng SSO và cô lập dữ liệu đa tenant).
- **Quy trình & Tự động hóa:** 3.6 / 5.0 (đã số hóa các luồng cốt lõi, tiếp tục mở rộng sang AI tự kiểm tra).
- **Dữ liệu & Báo cáo BI:** 3.5 / 5.0 (nền tảng cho mục tiêu dashboard thời gian thực năm 2026).
- **Văn hóa số & Tri thức:** 3.4 / 5.0 (dẫn tới dự án chuẩn hóa Outline Wiki P.A.R.A năm 2026).

## 3. Bài học kinh nghiệm chuyển sang 2026
- Quy chế cần đặt tập trung tại Outline thay vì gửi file đính kèm trôi trên chat.
- Mọi thao tác tạo mới từ AI cần kiểm tra đủ trường bắt buộc ngay từ đầu để tránh phiếu thiếu thông tin.
""",
    },
    {
        "space": "archives",
        "title": "Lưu trữ Quy chế Nghỉ phép & Thanh toán Phiên bản cũ (Hết hiệu lực)",
        "text": """# Lưu trữ Quy chế Nghỉ phép & Thanh toán Phiên bản cũ (v1.0 — Đã hết hiệu lực)

> **Cảnh báo:** Tài liệu này chỉ phục vụ tra cứu đối chiếu hồ sơ cũ trước **01/01/2026**. Áp dụng hiện hành vui lòng xem tại mục **`2. Areas`**: *Chính sách Nhân sự, Nghỉ phép & Onboarding* và *Quy chế Tài chính, Tạm ứng & Thanh toán Chi phí*.

## 1. Tóm tắt thay đổi so với phiên bản cũ (v1.0 → v2.0 từ 2026)

| Nội dung | Quy chế cũ (v1.0 — Hết hiệu lực) | Quy chế hiện hành (v2.0 — 2026) |
| :--- | :--- | :--- |
| **Gửi đơn nghỉ phép** | Gửi email/tin nhắn rời cho quản lý, tổng hợp file Excel cuối tháng | Gửi qua HR Core hoặc Proteus AI, phê duyệt HITL tự động trừ phép |
| **Thời hạn hoàn ứng** | 10 ngày làm việc sau kết thúc công tác | **05 ngày làm việc** sau kết thúc sự kiện/công tác |
| **Hạn mức tạm ứng cấp Phòng** | Tối đa 3.000.000đ | **Dưới 5.000.000đ** (Trưởng bộ phận + Kế toán duyệt trong 24h) |
| **Định mức phòng nghỉ HN/HCM** | Tối đa 1.000.000đ/đêm | Tối đa **1.300.000đ/đêm** |
""",
    },
)


async def seed_tenant_outline_wiki(
    outline: OutlineAdapter,
    *,
    tenant_id: str,
    tenant_name: str = "",
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, int]:
    """Khởi tạo 4 không gian P.A.R.A trên Outline và nạp bộ tài liệu Wiki mẫu (idempotent)."""
    spaces = await outline.bootstrap_para_collections(
        tenant_id=tenant_id,
        tenant_name=tenant_name,
    )
    space_map: dict[str, dict[str, Any]] = {}
    for sp in spaces or []:
        if sp.get("mode") == "outline" and sp.get("key") and sp.get("collection_id"):
            space_map[str(sp["key"])] = sp

    if len(space_map) < 4:
        raise OutlineAdapterError(
            "Không kết nối được Outline API thật (đang rơi về local_para). "
            "Hãy kiểm tra OUTLINE_URL và OUTLINE_API_KEY."
        )

    existing_titles_by_space: dict[str, set[str]] = {}
    for key, sp in space_map.items():
        coll_id = str(sp["collection_id"])
        docs = await outline.list_documents(collection_id=coll_id, limit=100)
        existing_titles_by_space[key] = {
            str(d.get("title") or "").strip().lower()
            for d in (docs or [])
            if str(d.get("title") or "").strip()
        }

    org_name = (tenant_name or "").strip() or "Doanh nghiệp"
    summary = {"created": 0, "skipped": 0, "planned": 0, "failed": 0}

    for doc in WIKI_SEED_DOCUMENTS:
        space_key = doc["space"]
        sp = space_map.get(space_key)
        if not sp:
            summary["failed"] += 1
            continue

        title = doc["title"].strip()
        existing = existing_titles_by_space.get(space_key, set())
        if not force and title.lower() in existing:
            summary["skipped"] += 1
            logger.info("[%s] Bỏ qua (đã tồn tại): %s", space_key, title)
            continue

        if dry_run:
            summary["planned"] += 1
            logger.info("[%s] [DRY-RUN] Sẽ tạo: %s", space_key, title)
            continue

        body = doc["text"].replace("{{TENANT_NAME}}", org_name)
        await outline.publish_document(
            title=title,
            text=body,
            collection_id=str(sp["collection_id"]),
            publish=True,
        )
        existing.add(title.lower())
        summary["created"] += 1
        logger.info("[%s] Đã đăng: %s", space_key, title)

    return summary


async def _load_target_tenants(tenant_slug: str | None) -> list[tuple[str, str]]:
    """Lấy danh sách `(tenant_id, tenant_name)` đang hoạt động từ CSDL."""
    async with AsyncSessionLocal() as session:
        await set_session_tenant(session, "__system__")
        if tenant_slug:
            rows = (
                await session.execute(
                    sa_text(
                        "SELECT id, name FROM tenants "
                        "WHERE deleted_at IS NULL AND slug = :slug"
                    ),
                    {"slug": tenant_slug.strip()},
                )
            ).all()
        else:
            rows = (
                await session.execute(
                    sa_text(
                        "SELECT id, name FROM tenants "
                        "WHERE deleted_at IS NULL AND is_active = TRUE "
                        "ORDER BY created_at ASC"
                    )
                )
            ).all()
        return [(str(r[0]), str(r[1] or "")) for r in rows if r[0]]


async def _ingest_tenant_rag(
    outline: OutlineAdapter, tenant_id: str
) -> dict[str, Any] | None:
    """Kích hoạt đồng bộ tài liệu vừa seed từ Outline vào Qdrant (best-effort)."""
    try:
        from app.adapters.external.qdrant_adapter import QdrantAdapter
        from app.core.use_cases.rag_ingestion import RAGIngestionUseCase

        qdrant = QdrantAdapter()
        try:
            uc = RAGIngestionUseCase(
                document_source_port=outline,
                vector_db_port=qdrant,
            )
            return await uc.execute(tenant_id)
        finally:
            try:
                await qdrant.aclose()
            except Exception:
                pass
    except Exception as exc:
        logger.warning(
            "Không thể đồng bộ Qdrant RAG cho tenant %s (có thể chạy lại sau): %s",
            tenant_id,
            exc,
        )
        return None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Khởi tạo Outline Wiki chuẩn P.A.R.A với 16 tài liệu doanh nghiệp."
    )
    parser.add_argument(
        "--tenant-slug",
        default=None,
        help="Chỉ seed cho 1 tenant theo slug (mặc định: toàn bộ tenant đang hoạt động).",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Outline API key (mặc định đọc từ biến môi trường OUTLINE_API_KEY).",
    )
    parser.add_argument(
        "--outline-url",
        default=None,
        help="URL Outline nội bộ (mặc định đọc từ biến môi trường OUTLINE_URL).",
    )
    parser.add_argument(
        "--no-ingest",
        action="store_true",
        help="Không tự động chạy RAG ingestion sang Qdrant sau khi seed.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Tạo tài liệu mới ngay cả khi đã có tài liệu trùng tiêu đề.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Xem trước danh sách tài liệu sẽ seed mà không ghi dữ liệu.",
    )
    return parser


async def _async_main(args: argparse.Namespace) -> int:
    api_key = (args.api_key or settings.OUTLINE_API_KEY or "").strip()
    if not api_key:
        if args.dry_run:
            print(
                "[DRY-RUN] Chưa cấu hình OUTLINE_API_KEY. Danh sách 16 tài liệu sẽ tạo:"
            )
            for idx, doc in enumerate(WIKI_SEED_DOCUMENTS, start=1):
                print(f"  {idx:2d}. [{doc['space']}] {doc['title']}")
            return 0

        print(
            "❌ Chưa cấu hình OUTLINE_API_KEY.\n"
            "Cách lấy nhanh trong 30 giây:\n"
            "  1. Mở Outline Wiki -> Settings -> API & Apps -> New API Key.\n"
            "  2. Thêm dòng OUTLINE_API_KEY=<key> vào file deploy/.env (hoặc truyền --api-key <key>).\n"
            "  3. Khởi động lại backend (`docker compose up -d backend`) rồi chạy lại lệnh này.",
            file=sys.stderr,
        )
        return 1

    tenants = await _load_target_tenants(args.tenant_slug)
    if not tenants:
        print("⚠️ Không tìm thấy tenant phù hợp trong CSDL.", file=sys.stderr)
        return 1

    outline = OutlineAdapter()
    if args.outline_url:
        outline.base_url = str(args.outline_url).strip().rstrip("/")
        if outline.base_url.startswith("https://"):
            outline.headers.pop("X-Forwarded-Proto", None)
        elif outline.base_url.startswith(
            "http://"
        ) and outline.public_base_url.startswith("https://"):
            outline.headers["X-Forwarded-Proto"] = "https"
    outline.api_key = api_key
    outline.headers["Authorization"] = f"Bearer {api_key}"

    try:
        for tid, tname in tenants:
            print(f"\n==> Đang seed Outline Wiki cho tenant: {tname} ({tid})")
            stats = await seed_tenant_outline_wiki(
                outline,
                tenant_id=tid,
                tenant_name=tname,
                force=args.force,
                dry_run=args.dry_run,
            )
            print(
                f"    Kết quả Outline: created={stats['created']}, "
                f"skipped={stats['skipped']}, planned={stats['planned']}, "
                f"failed={stats['failed']}"
            )
            if not args.dry_run and not args.no_ingest:
                rag_res = await _ingest_tenant_rag(outline, tid)
                if rag_res is not None:
                    print(f"    Kết quả RAG Qdrant: {rag_res}")
    finally:
        await outline.aclose()

    return 0


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = _build_parser()
    args = parser.parse_args()
    return asyncio.run(_async_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
