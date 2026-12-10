<div align="center">

  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./docs/images/proteus_logo_dark.png">
    <source media="(prefers-color-scheme: light)" srcset="./docs/images/proteus_logo_v2.png">
    <img src="./docs/images/proteus_logo_v2.png" alt="Proteus OS Logo" width="180">
  </picture>

  <h1>Proteus OS (ICTU.Proteus)</h1>

  <p><strong>Hệ điều hành Quản trị Đa năng Mã nguồn mở (Universal Work OS / DX-OS) — Tích hợp Điều phối AI (OpenAI API), Bản sao số Thời gian thực &amp; Rào chắn Poka-Yoke</strong></p>
  <p><em>Sản phẩm dự thi <strong>Olympic Tin học Sinh viên Việt Nam – Khối Phần mềm Nguồn mở 2026 (OLP PMNM / VFOSSA)</strong></em><br>
  <em>Đội tuyển <strong>ICTU.Proteus</strong> · Trường Đại học Công nghệ Thông tin và Truyền thông (ICTU) – Đại học Thái Nguyên</em></p>

  <br>

  [![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blueviolet.svg?style=flat-square&logo=gnu)](./LICENSE)
  [![Release: v1.4.0](https://img.shields.io/badge/Release-v1.4.0-0ea5e9.svg?style=flat-square&logo=github)](https://github.com/CuongKenn/ICTU-Proteus-OS/releases/tag/v1.4.0)
  [![Live Demo](https://img.shields.io/badge/Live_Demo-nttspace.online-10b981.svg?style=flat-square&logo=googlechrome&logoColor=white)](https://nttspace.online)
  [![Python: 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
  [![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg?style=flat-square&logo=fastapi&logoColor=white)](./core-engine/backend)
  [![Next.js 14](https://img.shields.io/badge/Frontend-Next.js_14-000000.svg?style=flat-square&logo=next.js&logoColor=white)](./core-engine/frontend)
  [![PostgreSQL 16 + PostGIS](https://img.shields.io/badge/Database-PostgreSQL_16_%2B_PostGIS-4169E1.svg?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
  [![FIWARE NGSI-LD](https://img.shields.io/badge/Digital_Twin-FIWARE_NGSI--LD-2563EB.svg?style=flat-square)](./docs/ngsi-ld-model.md)
  [![Hasura GraphQL](https://img.shields.io/badge/GraphQL-Hasura_v2.44-1EB4D4.svg?style=flat-square&logo=hasura&logoColor=white)](https://hasura.io/)
  [![Keycloak 26](https://img.shields.io/badge/Auth-Keycloak_26_OIDC-008AD7.svg?style=flat-square&logo=keycloak&logoColor=white)](https://www.keycloak.org/)
  [![OpenAI API](https://img.shields.io/badge/AI_LLM-OpenAI_API-10a37f.svg?style=flat-square&logo=openai&logoColor=white)](https://platform.openai.com/)
  [![Docker Ready](https://img.shields.io/badge/Docker-Ready-2496ED.svg?style=flat-square&logo=docker&logoColor=white)](./deploy)

  <br>

  [![GitHub Stars](https://img.shields.io/github/stars/CuongKenn/ICTU-Proteus-OS?style=flat-square&color=ffd700&logo=github)](https://github.com/CuongKenn/ICTU-Proteus-OS/stargazers)
  [![GitHub Issues](https://img.shields.io/github/issues/CuongKenn/ICTU-Proteus-OS?style=flat-square&color=f0455a&logo=github)](https://github.com/CuongKenn/ICTU-Proteus-OS/issues)
  [![GitHub Forks](https://img.shields.io/github/forks/CuongKenn/ICTU-Proteus-OS?style=flat-square&color=22c47a&logo=github)](https://github.com/CuongKenn/ICTU-Proteus-OS/network/members)
  [![Last Commit](https://img.shields.io/github/last-commit/CuongKenn/ICTU-Proteus-OS?style=flat-square&color=6c63ff&logo=git&logoColor=white)](https://github.com/CuongKenn/ICTU-Proteus-OS/commits/main)

  <br>

  <p>
    <a href="https://nttspace.online"><strong>Demo Trực tuyến</strong></a> ·
    <a href="#3-sơ-đồ-kiến-trúc-tổng-thể--phân-tầng-hệ-thống"><strong>Kiến trúc</strong></a> ·
    <a href="#4-hệ-sinh-thái-10-plugin-chính-thức--sdk-mở-rộng"><strong>10 Plugins</strong></a> ·
    <a href="#7-hướng-dẫn-cài-đặt-biên-dịch-từ-mã-nguồn--khởi-chạy-nhanh"><strong>Cài đặt &amp; Biên dịch</strong></a> ·
    <a href="./BUILDING.md"><strong>BUILDING.md</strong></a> ·
    <a href="https://github.com/CuongKenn/ICTU-Proteus-OS/issues"><strong>Báo lỗi</strong></a>
  </p>

</div>

---

## Mục lục
- [1. Giới thiệu Tổng quan & Bài toán Giải quyết](#1-giới-thiệu-tổng-quan--bài-toán-giải-quyết)
- [2. Trải nghiệm Trực tuyến & Giao diện Sản phẩm](#2-trải-nghiệm-trực-tuyến--giao-diện-sản-phẩm)
- [3. Sơ đồ Kiến trúc Tổng thể & Phân tầng Hệ thống](#3-sơ-đồ-kiến-trúc-tổng-thể--phân-tầng-hệ-thống)
- [4. Hệ sinh thái 10 Plugin Chính thức & SDK Mở rộng](#4-hệ-sinh-thái-10-plugin-chính-thức--sdk-mở-rộng)
- [5. Ngăn xếp Công nghệ 100% Mã nguồn mở](#5-ngăn-xếp-công-nghệ-100-mã-nguồn-mở)
- [6. Cấu trúc Thư mục Kho mã nguồn](#6-cấu-trúc-thư-mục-kho-mã-nguồn)
- [7. Hướng dẫn Cài đặt, Biên dịch từ Mã nguồn & Khởi chạy Nhanh](#7-hướng-dẫn-cài-đặt-biên-dịch-từ-mã-nguồn--khởi-chạy-nhanh)
- [8. Kiểm thử Tự động, CI/CD & Đảm bảo Chất lượng](#8-kiểm-thử-tự-động-cicd--đảm-bảo-chất-lượng)
- [9. Hệ thống Tài liệu Kỹ thuật](#9-hệ-thống-tài-liệu-kỹ-thuật)
- [10. Quy chuẩn Đóng góp, Đội ngũ Phát triển & Bản quyền](#10-quy-chuẩn-đóng-góp-đội-ngũ-phát-triển--bản-quyền)

---

## 1. Giới thiệu Tổng quan & Bài toán Giải quyết

### Thực trạng cần giải quyết
Trong phần lớn doanh nghiệp vừa và nhỏ (SME), trường học và bệnh viện hiện nay, công tác vận hành thường bị phân mảnh qua **6–10 phần mềm rời rạc** (nhân sự, bán hàng/CRM, tài sản, tài chính, nhóm chat rời, bảng Excel thủ công). Hệ quả là **ốc đảo dữ liệu (Data Silos)**, nhân sự phải nhập liệu lặp lại nhiều lần, quy trình thiếu kiểm soát dễ sai sót và việc đưa dữ liệu nội bộ lên các công cụ AI đám mây công cộng tiềm ẩn rủi ro lộ lọt bí mật tổ chức.

### Giải pháp Proteus OS (ICTU.Proteus)
**Proteus OS** là **Hệ điều hành Quản trị Đa năng (Universal Work Operating System / DX-OS)** mã nguồn mở theo mô hình **4 trụ cột H-P-D-I** *(Con người — Quy trình — Dữ liệu — Hạ tầng)*, đóng vai trò lớp **Micro-Kernel** hợp nhất danh tính, quy trình, điều phối AI và dữ liệu thời gian thực trên một nền tảng thống nhất:

| Tầng giá trị | Giải pháp kỹ thuật trong Proteus OS | Hiệu quả mang lại |
|:---|:---|:---|
| **1. Không gian Làm việc & SSO** | **Next.js 14 Launchpad** (BFF) + **Keycloak 26 OIDC** + **Admin 2FA TOTP** + **Traefik v3.7**. Tích hợp **Mattermost**, **Outline Wiki**, **Metabase**. | Một tài khoản đăng nhập toàn hệ sinh thái; **cắt quyền 1 chạm (Offboarding)** khóa đồng bộ Keycloak, Mattermost, Outline và Postgres. |
| **2. Vi nhân & Plugin Poka-Yoke** | **FastAPI Core Engine** (Hexagonal Ports & Adapters) + **10 Plugin chính thức** nạp động qua **MFE Gateway** + **n8n Workflows**. | Cài / nâng cấp / gỡ cài đặt qua **Saga 6 bước** có Rollback, không sửa mã lõi; **9/9 plugin tác nghiệp** phủ **Poka-Yoke (`process` + `sla`)** & **Z3 SMT Solver** chặn sai quy trình trước khi lưu. |
| **3. Điều phối AI & Kiểm soát HITL** | **OpenAI API** (`gpt-5.1` qua `AbstractLLMPort`) + **Qdrant RAG Grounding** (bắt buộc trích dẫn nguồn Outline Wiki) + **Human-in-the-Loop** duyệt 1 lần qua Chat/Notification. | Trả lời có trích dẫn nguồn, kiểm chứng Z3 SMT & chốt chặn trường bắt buộc trước khi gửi duyệt; AI không thể tự ý thực thi thao tác ghi/nhạy cảm (`write`/`critical`) nếu chưa có người có thẩm quyền phê duyệt. |
| **4. Bản sao số & Chủ quyền Dữ liệu** | **FIWARE Orion-LD** (ETSI NGSI-LD) + **PostgreSQL 16 PostGIS FORCE RLS** + **Transactional Outbox** + **Hasura GraphQL WebSocket** + **NĐ 13/2023**. | Bản sao số **100% dữ liệu thật** theo tenant; tuân thủ **Nghị định 13/2023/NĐ-CP** (Consent, DSAR, 4 mức mật) và kết xuất dữ liệu chủ quyền **JSON/CSV + SHA-256**. |

### Điểm nhấn Kỹ thuật Mới nhất (`v1.4.0`)
* **Poka-Yoke + Z3 Formal Guard & Generic SLA Watchdog:** Kiểm chứng quy tắc phê duyệt bằng **Z3 SMT Solver**; rào chắn liên bảng `no_open_children` (cấm đóng dự án khi còn công việc chưa `DONE`); cảnh báo sớm SLA (`80%`) và vi phạm SLA (`100%`) cho 9/9 phân hệ về cả **Mattermost** lẫn **Notification Center (In-App HITL)**.
* **Public Intake Form (`/intake/[tenantSlug]`):** Cổng tiếp nhận yêu cầu hỗ trợ công khai cho khách ngoài không cần đăng nhập, bảo vệ rate-limit bằng `SlowAPI` và tự động đối khớp hồ sơ CRM.
* **Chấm điểm Trưởng thành Số HPDI (`maturity-assessment`):** Bộ 20 câu hỏi chuẩn hóa trên 4 trục H-P-D-I, tính điểm tổng hợp và trực quan hóa biểu đồ radar.
* **Diễn tập Phục hồi Thảm họa (`dr_drill_verify.sh`) & Audit Log SHA-256:** Tra cứu Audit Log theo tenant, xuất chứng từ kiểm toán gắn mã băm toàn vẹn và kịch bản diễn tập đo RPO/RTO cho PostgreSQL + RLS.

---

## 2. Trải nghiệm Trực tuyến & Giao diện Sản phẩm

* **Môi trường Demo trực tuyến:** [**https://nttspace.online**](https://nttspace.online)
* **Kịch bản hướng dẫn Demo chi tiết (8 kịch bản):** xem tại [docs/demo-guide.md](./docs/demo-guide.md).

<table>
  <tr>
    <td width="50%" align="center">
      <img src="./docs/images/ui_marketplace.jpg" alt="Proteus OS Plugin Marketplace" width="100%">
      <br><em>Chợ Ứng dụng (Plugin Marketplace) hỗ trợ cài đặt động 10 phân hệ &amp; AI Plugin Studio</em>
    </td>
    <td width="50%" align="center">
      <img src="./docs/images/ui_digital_twin.jpg" alt="Proteus OS Digital Twin Command Center" width="100%">
      <br><em>Trung tâm Bản sao số (Digital Twin Command Center) chuẩn ETSI NGSI-LD &amp; PostGIS 2D</em>
    </td>
  </tr>
</table>

---

## 3. Sơ đồ Kiến trúc Tổng thể & Phân tầng Hệ thống

Toàn bộ hệ thống **Proteus OS** được module hóa thành **5 phân vùng kiến trúc** rõ ràng, kết nối qua các giao thức mở và ranh giới cô lập **Multi-Tenant RLS**:

<div align="center">
  <img src="./docs/images/architecture_flow_v4.svg" alt="Proteus OS System Architecture Diagram" width="100%">
  <p><em>Sơ đồ Kiến trúc Công nghệ &amp; 4 Luồng Ngữ nghĩa Hệ thống Proteus OS</em></p>
</div>

<div align="center">
  <img src="./docs/images/architecture_layers_v2.svg" alt="Proteus OS 3-Tier DX-OS Layered Architecture with Input-Process-Output Flow" width="100%">
  <p><em>Sơ đồ Kiến trúc Phân tầng 3 Lớp &amp; Luồng Input → Process → Output (Proteus OS · DX-OS · H-P-D-I)</em></p>
</div>

### Mô hình Tháp 3 tầng theo luồng Input → Process → Output
* **Tầng 3 — Ứng dụng Mỏng & Trải nghiệm *(Thin Applications)*:** Tiếp nhận **Input** từ thao tác Web/Desktop/PWA, câu lệnh AI tự nhiên, Form Public Intake, tệp `manifest.yaml` và tài liệu Wiki P.A.R.A → **Process** qua `Next.js 14 Launchpad`, **Plugin Ecosystem** (MFE · SDK · AI Plugin Studio), `Outline Wiki`, `Mattermost`, `Metabase BI` → trả về **Output** là giao diện plugin nạp động, dashboard BI nhúng JWT, câu trả lời AI có trích dẫn Wiki, thẻ duyệt HITL 1 chạm và cảnh báo Push/SLA.
* **Tầng 2 — Vi nhân Điều phối & Dịch vụ Lõi *(Micro-Kernel Open-Core)*:** Tiếp nhận **Input** gồm API Request + JWT/Tenant, lệnh DX-DSL, gói plugin (SQL + n8n), sự kiện Webhook/Bus và luật Poka-Yoke/SLA → **Process** qua `FastAPI Core` (Saga 6 bước + Rollback, RBAC 3 tầng), `Poka-Yoke + Z3 SMT Solver`, `OpenAI API` (ReAct · DX-DSL · RAG, tương thích Ollama), `n8n Engine`, `Hasura GraphQL` và `FIWARE Orion-LD` → tạo **Output** là phán quyết Z3 `SAT/UNSAT`, chặn lỗi trước khi lưu, workflow n8n Active (đã smoke test), dữ liệu realtime `<2s` và thực thể NGSI-LD.
* **Tầng 1 — Nền tảng Dày *(Thick Foundation)*:** Tiếp nhận **Input** gồm lưu lượng HTTPS/TLS, phiên SSO OIDC + 2FA, giao dịch SQL + Outbox, vector chunk và telemetry/logs → **Process** qua `Traefik v3.7`, `Keycloak 26`, `PostgreSQL 16 + PostGIS`, `Redis 7`, `Qdrant`, `Grafana · Prometheus · Loki` và `Docker Compose` → bảo đảm **Output** là dữ liệu cô lập `FORCE RLS`, Audit Log băm SHA-256, kết xuất chủ quyền NĐ 13 JSON/CSV, dashboard giám sát và bản sao lưu DR Drill.

### Giải mã 4 luồng dữ liệu & 5 phân vùng chính
1. **Giao diện (Presentation Layer):** `Next.js 14 Launchpad` (BFF + Proxy an toàn, không lộ access token xuống trình duyệt), `Plugins MFE Gateway` (Module Federation nạp UI động từ `plugins/<code>/frontend`), `Outline Wiki` (kho tri thức RAG), `Metabase BI` (báo cáo nhúng IFrame ký JWT) và `Mattermost` (ChatOps & duyệt lệnh AI **HITL**).
2. **Edge & Định danh (Ingress & IAM):** `Traefik Proxy v3.7` tiếp nhận HTTPS/TLS (Let's Encrypt) và định tuyến qua Path/Host; `Keycloak 26` xác thực tập trung **OIDC/JWT**, nhúng claim `x-hasura-tenant-id` / `x-hasura-default-role` và bắt buộc **2FA TOTP** với tài khoản quản trị.
3. **Proteus OS · Micro-Kernel (Core & Automation):**
   * `FastAPI Core Engine (Python 3.12)` thiết kế theo **Hexagonal Architecture (Ports & Adapters)**, quản lý **Plugin Lifecycle (Saga 6 bước + Rollback)**, thực thi **Poka-Yoke + Z3 Guard**, **AI Orchestrator (RAG + DX-DSL)** và ghi **Transactional Outbox** trong cùng giao dịch ACID.
   * `Hasura GraphQL Engine v2.44` cung cấp Live Queries qua WebSocket (<2s) với phân quyền dòng/cột theo JWT claim.
   * `FIWARE Orion-LD` + `Context Sync Worker` đồng bộ trạng thái thực thể sang Digital Twin với cơ chế **Anti-Sync Loop** (chống bão lặp webhook) và **Dead Letter Queue (DLQ)** (`POST /api/v1/context/outbox/replay-dlq`).
   * `n8n Workflow Engine` điều phối quy trình tự động hóa theo sự kiện từ **Redis Streams** và luồng phê duyệt đa tầng về Mattermost.
4. **Lưu trữ Dữ liệu & Suy luận AI (Persistence & LLM):** `PostgreSQL 16 + PostGIS` kích hoạt **`FORCE ROW LEVEL SECURITY`** cho toàn bộ bảng Core & Plugin; `Redis 7` làm Cache & Event Bus (`maxlen=10000`); `Qdrant Vector DB` phục vụ truy xuất ngữ nghĩa RAG; **OpenAI API** (`gpt-5.1`) phục vụ suy luận ngữ nghĩa, sinh DX-DSL và AI Plugin Studio *(tương thích chuyển sang Local LLM Ollama/vLLM qua `deploy/.env` khi cần tự host)*.
5. **Giám sát & Hạ tầng (Observability Stack):** Backend cung cấp endpoint `/metrics` và health probes (theo dõi Outbox lag, DLQ, containers), kết hợp `Grafana` hiển thị dashboard cảnh báo cùng `Grafana Loki` + `Promtail` tập trung log hệ thống.

---

## 4. Hệ sinh thái 10 Plugin Chính thức & SDK Mở rộng

Mọi phân hệ nghiệp vụ đều là các **Plugin độc lập** định nghĩa qua `manifest.yaml`, schema SQL cô lập theo schema `tenant_<id>` (có kiểm duyệt sandbox allowlist/denylist), migration có version, workflow n8n, dashboard Metabase và giao diện MFE riêng:

| Mã Plugin (`plugins/`) | Phiên bản | Nhóm | Số bảng DB | Số Workflows | Rào chắn Poka-Yoke & SLA |
|:---|:---:|:---|:---:|:---:|:---|
| [`hr-module`](./plugins/hr-module) | `v1.3.0` | HR | 12 | 10 | `process` + `sla` (Hồ sơ, chấm công, nghỉ phép, tuyển dụng) |
| [`crm-module`](./plugins/crm-module) | `v1.2.0` | CRM | 8 | 4 | `process` + `sla` (Lead, cơ hội, chăm sóc & đồng bộ intake) |
| [`asset-module`](./plugins/asset-module) | `v1.2.0` | IT | 8 | 4 | `process` + `sla` + `ngsi` (Tài sản cố định, cấp phát, bảo trì) |
| [`document-module`](./plugins/document-module) | `v1.1.0` | Utilities | 7 | 6 | `process` + `sla` (Văn thư đi/đến, trình ký, lưu trữ) |
| [`procurement-module`](./plugins/procurement-module) | `v1.1.0` | Operations | 6 | 5 | `process` + `sla` (Đề xuất mua sắm, PO, hợp đồng, vendor) |
| [`finance-module`](./plugins/finance-module) | `v1.1.0` | Finance | 6 | 4 | `process` + `sla` (Thu chi, ngân sách, hóa đơn, báo cáo) |
| [`it-helpdesk-module`](./plugins/it-helpdesk-module) | `v1.1.0` | IT | 6 | 4 | `process` + `sla` (Chặn đóng ticket thiếu `resolution`, escalation) |
| [`meeting-module`](./plugins/meeting-module) | `v1.1.0` | Communication | 6 | 4 | `process` + `sla` + `ngsi` (Đặt phòng họp, lịch họp, biên bản) |
| [`project-module`](./plugins/project-module) | `v1.1.0` | Operations | 6 | 4 | `process` + `sla` + `no_open_children` (Cấm đóng dự án khi còn task) |
| [`maturity-assessment`](./plugins/maturity-assessment) | `v1.0.0` | Analytics | 3 | — | Bộ 20 câu hỏi chấm điểm chuyển đổi số **4 trục H-P-D-I** |

* **Khuôn mẫu & Bộ công cụ phát triển Plugin:** Xem [`plugins/_template`](./plugins/_template), [`sdk/proteus_sdk`](./sdk/proteus_sdk), [docs/plugin-manifest-spec.md](./docs/plugin-manifest-spec.md) và [docs/plugin-developer-guide.md](./docs/plugin-developer-guide.md).
* **Kiểm định hợp đồng tự động:** Chạy `python scripts/verify_plugin_contracts.py` để kiểm tra schema, migration, workflow, AI tools và Poka-Yoke của toàn bộ plugin.

---

## 5. Ngăn xếp Công nghệ 100% Mã nguồn mở

Dự án thực hiện **chính sách Zero-Bundling** (không nhúng mã nguồn thư viện bên thứ ba vào Git; chi tiết xem tại [docs/LICENSE_NOTICE.md](./docs/LICENSE_NOTICE.md)):

### 5.1. Mã nguồn lõi & Thư viện liên kết trực tiếp (100% OSI-Approved, tương thích GNU AGPLv3)

| Thành phần | Công nghệ & Phiên bản | Giấy phép OSI | Vai trò trong hệ thống |
|:---|:---|:---|:---|
| **Core Backend** | Python `3.12`, FastAPI, SQLAlchemy, Alembic, Pydantic | `PSF` / `MIT` | Lõi vi nhân Hexagonal, REST API, Saga Plugin Lifecycle |
| **Formal Guard** | Microsoft `z3-solver` | `MIT` | Kiểm chứng hình thức quy tắc phê duyệt & chuyển trạng thái |
| **AI & Vector SDK** | LangChain, `qdrant-client`, `fastembed`, `httpx` | `MIT` / `Apache-2.0` / `BSD-3` | Điều phối LLM, embedding nội bộ, Grounded RAG |
| **Core Frontend** | Next.js `14`, React `18`, TypeScript, TailwindCSS, Zustand | `MIT` / `Apache-2.0` | Launchpad UI, BFF Proxy, Marketplace, MFE Gateway |
| **Testing & Lint** | `pytest`, `testcontainers`, Vitest, Playwright, `ruff` | `MIT` / `Apache-2.0` | Kiểm thử tự động Unit, Integration, Contract & E2E |

### 5.2. Hạ tầng & Dịch vụ Container Độc lập (*Separate Works Boundary* qua TCP/REST/OAuth2)

| Phân hệ | Image tham chiếu ([`docker-compose.yml`](./deploy/docker-compose.yml)) | Giấy phép | Ghi chú tuân thủ ([LICENSE_NOTICE.md](./docs/LICENSE_NOTICE.md)) |
|:---|:---|:---|:---|
| **Database & Geo** | `postgis/postgis:16-3.4`, `postgres:16.4-alpine` | `PostgreSQL` / `GPL-2.0+` | OSI-Approved — Lưu trữ quan hệ, không gian & `FORCE RLS` |
| **Event Bus & Cache** | `redis:7.2.16-alpine` | `BSD-3-Clause` | OSI-Approved — Redis Streams, Idempotency & Cache |
| **Vector Database** | `qdrant/qdrant:v1.8.4` | `Apache-2.0` | OSI-Approved — Tìm kiếm ngữ nghĩa & kho vector RAG |
| **Identity & SSO** | `quay.io/keycloak/keycloak:26.0.7` | `Apache-2.0` | OSI-Approved — OIDC/OAuth2, Realm đa tenant, Admin 2FA TOTP |
| **Edge Proxy & TLS** | `traefik:v3.7` | `MIT` | OSI-Approved — Reverse proxy, HTTPS Let's Encrypt, Path routing |
| **LLM Provider** | **OpenAI API** (`https://api.openai.com/v1`, `gpt-5.1`) | External REST API | Gọi qua HTTPS/REST (*Separate Service*, không ảnh hưởng AGPLv3); vẫn tương thích tự host `ollama`/`vllm` qua `deploy/.env` |
| **Digital Twin (Lớp 3)** | `fiware/orion-ld:1.6.0`, `hasura/graphql-engine:v2.44.0`, `mongo:5.0` | `AGPL-3.0` / `Apache-2.0` / `SSPL` | Broker chuẩn ETSI NGSI-LD & Realtime GraphQL Subscriptions |
| **ChatOps & BI** | `mattermost/mattermost-team-edition:10.0.2`, `metabase/metabase:v0.49.9` | `MIT`+`AGPLv3` / `AGPL-3.0` | OSI-Approved — Giao tiếp đội nhóm, ChatOps HITL & Dashboard |
| **Observability** | `grafana/grafana:10.4.3`, `grafana/loki:3.0.0`, `grafana/promtail:3.5` | `AGPL-3.0` | OSI-Approved — Theo dõi metrics, cảnh báo & tập trung log |
| **Workflow & Wiki** | `n8nio/n8n:1.54.4`, `outlinewiki/outline:0.76.1` | `SUL 1.0` / `BSL 1.1` | Service container riêng giao tiếp qua REST/OIDC; khai báo minh bạch ranh giới *Separate Works* |

---

## 6. Cấu trúc Thư mục Kho mã nguồn

```text
ICTU-Proteus-OS/
├── core-engine/
│   ├── backend/                 # FastAPI Micro-Kernel (Domain, Use Cases, Adapters, Alembic, 111+ tests)
│   ├── frontend/                # Next.js 14 Launchpad, BFF API Proxy, Marketplace, Vitest & Playwright E2E
│   └── Dockerfile               # Multi-stage Docker build chuẩn hóa cho Backend & Frontend
├── plugins/
│   ├── _template/               # Khuôn mẫu chuẩn để khởi tạo plugin mới
│   ├── mfe-gateway/             # Micro-Frontend Gateway + @shared/pokaYoke
│   └── <10 official modules>/   # hr, crm, asset, document, finance, it-helpdesk, meeting, procurement, project, maturity-assessment
├── sdk/proteus_sdk/             # SDK phát triển plugin & kiểm chuẩn hợp đồng
├── deploy/
│   ├── docker-compose.yml       # Stack chính (Core + Traefik + Keycloak + n8n + Mattermost + Metabase + Monitoring)
│   ├── docker-compose.prod.yml  # Overlay Production HTTPS/TLS (Let's Encrypt)
│   ├── docker-compose.dx-lite.yml # Profile tinh gọn tài nguyên cho SME
│   ├── .env.example             # Mẫu cấu hình biến môi trường (tuyệt đối không sửa mã nguồn khi cấu hình)
│   ├── setup.sh / setup.ps1     # Script cài đặt tự động Linux/macOS & Windows
│   └── scripts/                 # seed_context_entities.sql, dr_drill_verify.sh, backup_mongo.sh...
├── docs/                        # Hệ thống tài liệu kỹ thuật (SAD, BRD, ERD, OpenAPI, PoF Compliance, Playbook...)
├── scripts/                     # verify_plugin_contracts.py & công cụ kiểm định dự án
├── .github/workflows/           # CI/CD: backend-ci, frontend-ci, plugin-manifest-lint, license-scan, docker-ci-cd
├── BUILDING.md                  # Hướng dẫn biên dịch đầy đủ từ mã nguồn (Docker & Bare-Metal)
├── CHANGELOG.md                 # Lịch sử phiên bản theo chuẩn Keep a Changelog
├── CONTRIBUTING.md              # Quy trình đóng góp, Conventional Commits & SPDX header
├── CODE_OF_CONDUCT.md           # Bộ quy tắc ứng xử cộng đồng nguồn mở
├── SECURITY.md                  # Chính sách báo cáo lỗ hổng bảo mật riêng tư
├── NOTICE                       # Thông báo mục đích cấp phép, Zero-Bundling & Separate Works
├── REUSE.toml                   # Khai báo bản quyền & giấy phép chuẩn REUSE 3.3
├── LICENSES/                    # Toàn văn giấy phép chuẩn SPDX (AGPL-3.0-or-later.txt)
└── LICENSE                      # Toàn văn giấy phép GNU Affero General Public License v3 (GNU AGPLv3)
```

---

## 7. Hướng dẫn Cài đặt, Biên dịch từ Mã nguồn & Khởi chạy Nhanh

> Toàn bộ tham số triển khai (tên miền, mật khẩu DB, Keycloak, LLM model...) được cấu hình **100% qua biến môi trường `deploy/.env`** — không cần chỉnh sửa bất kỳ tệp mã nguồn hay tệp header nào. Hướng dẫn biên dịch Bare-Metal chi tiết xem tại [**BUILDING.md**](./BUILDING.md).

### Yêu cầu hệ thống
* **Hệ điều hành:** Linux (Ubuntu 22.04+ / 24.04 khuyên dùng), macOS hoặc Windows (WSL2).
* **Công cụ nguồn mở:** **Git**, **Docker Engine >= 24.0**, **Docker Compose >= 2.20** (hoặc Python `3.12+` & Node.js `20+` nếu chạy Bare-Metal).
* **Phần cứng khuyến nghị:**
  * Chế độ tinh gọn **DX-Lite**: `2 vCPU`, `4 GB RAM`.
  * Chế độ tiêu chuẩn: `4 vCPU`, `8 GB RAM`.
  * Bật đầy đủ **Layer 3 (Digital Twin)**: `8 vCPU`, `16 GB RAM` *(không yêu cầu GPU khi dùng OpenAI API; vẫn tương thích tự host Ollama/vLLM cục bộ nếu có GPU)*.

### Các bước cài đặt & biên dịch từ mã nguồn

1. **Clone mã nguồn dự án:**
   ```bash
   git clone https://github.com/CuongKenn/ICTU-Proteus-OS.git
   cd ICTU-Proteus-OS
   ```

2. **Khởi tạo cấu hình trước khi biên dịch (Pre-build Configuration):**
   ```bash
   cp deploy/.env.example deploy/.env
   ```
   *(Tùy chỉnh `DOMAIN`, mật khẩu và cấu hình OpenAI API trong `deploy/.env`: `LLM_PROVIDER=openai`, `LLM_MODEL_NAME=gpt-5.1`, `OPENAI_API_KEY=...`; vẫn tương thích `LLM_PROVIDER=local_llm` cho Ollama/vLLM nếu cần tự host).*

3. **Biên dịch & khởi chạy theo nhu cầu:**
   * **Cách nhanh nhất (tự động bootstrap toàn bộ stack + Keycloak + Database):**
     ```bash
     cd deploy
     ./setup.sh        # Trên Linux / macOS (hoặc .\setup.ps1 trên Windows PowerShell)
     ```
   * **Chạy bằng Docker Compose trực tiếp (biên dịch từ source với `--build`):**
     ```bash
     cd deploy

     # 1. Hệ thống lõi + Apps (Traefik, Keycloak, Postgres, Redis, n8n, Mattermost, Metabase, Outline, Monitoring)
     docker compose up -d --build

     # 2. Bật thêm Bản sao số Thời gian thực (Orion-LD + Hasura + Sync Worker)
     docker compose --profile layer3 up -d --build

     # 3. Chế độ tinh gọn DX-Lite cho máy cấu hình vừa (SME)
     docker compose -f docker-compose.dx-lite.yml up -d --build

     # 4. Triển khai Production có HTTPS/TLS tự động (Let's Encrypt)
     docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile layer3 up -d --build
     ```

4. **Nạp dữ liệu thực thể thật cho Digital Twin (tùy chọn):**
   Mặc định màn hình Bản sao số chỉ đọc dữ liệu thật từ `context.entity_state` (không sinh dữ liệu giả lập):
   ```bash
   # Cách 1: Nạp nhanh bộ thực thể chuẩn vào PostgreSQL
   docker exec -i proteus-postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < deploy/scripts/seed_context_entities.sql

   # Cách 2: Gửi trực tiếp qua API (yêu cầu quyền context.manage)
   # POST /api/v1/context/entities
   ```

### Điểm truy cập dịch vụ (mặc định qua Traefik Ingress)

| Dịch vụ | Đường dẫn mặc định (`DOMAIN=proteus.local`) | Chức năng |
|:---|:---|:---|
| **Proteus OS Launchpad** | `http://${DOMAIN}` | Giao diện điều hành, Marketplace, Proteus AI, Bản sao số |
| **Core Backend & Swagger** | `http://${DOMAIN}/api/v1` · `http://${DOMAIN}/docs` | REST API lõi & tài liệu OpenAPI tương tác |
| **Grafana Monitoring** | `http://${DOMAIN}/monitoring/` | Dashboard giám sát metrics, Layer 3 Outbox & Logs |
| **Plugin Micro-Frontends** | `http://plugins.${DOMAIN}` (hoặc `/plugins-mfe`) | Nạp giao diện động của 10 module plugin |
| **Keycloak SSO** | `http://auth.${DOMAIN}` | Quản trị định danh, Realm đa tenant, RBAC & 2FA |
| **Mattermost ChatOps** | `http://chat.${DOMAIN}` | Kênh trao đổi đội nhóm & phê duyệt AI HITL |
| **Outline Knowledge Wiki** | `http://wiki.${DOMAIN}` | Kho tri thức nội bộ phục vụ RAG |
| **n8n Workflows** | `http://workflow.${DOMAIN}` | Trình thiết kế luồng tự động hóa low-code |
| **Metabase BI Analytics** | `http://analytics.${DOMAIN}` | Phân tích dữ liệu & biểu đồ đa chiều |
| **Hasura GraphQL** | `http://graphql.${DOMAIN}` | Truy vấn GraphQL & WebSocket Live Queries (`profile layer3`) |

---

## 8. Kiểm thử Tự động, CI/CD & Đảm bảo Chất lượng

Dự án duy trì hơn **111 tệp kiểm thử Backend** (`core-engine/backend/tests/`), bộ test **Frontend Vitest + Playwright E2E** và bộ kiểm định hợp đồng plugin:

```bash
# 1. Backend Unit Tests (pytest)
cd core-engine/backend
python -m pytest tests/unit -q

# 2. Kiểm định hợp đồng 10 Plugin (manifest, SQL, migrations, workflows, Poka-Yoke)
cd ../..
python scripts/verify_plugin_contracts.py

# 3. Frontend Unit Tests & E2E (Vitest + Playwright)
cd core-engine/frontend
npm test
npx playwright test

# 4. Kiểm tra format chuẩn & benchmark Layer 3 Outbox/Context
cd ../backend
ruff check app/
ruff format --check app/
python benchmark_layer3.py

# 5. Diễn tập sao lưu & kiểm chứng phục hồi PostgreSQL + FORCE RLS
bash deploy/scripts/dr_drill_verify.sh
```

**Hệ thống CI/CD tự động qua GitHub Actions ([`.github/workflows`](./.github/workflows)):**
* [`backend-ci.yml`](./.github/workflows/backend-ci.yml): Chạy pytest & kiểm tra chất lượng code Python.
* [`frontend-ci.yml`](./.github/workflows/frontend-ci.yml): Chạy TypeScript check, Vitest và build Next.js.
* [`plugin-manifest-lint.yml`](./.github/workflows/plugin-manifest-lint.yml): Kiểm tra hợp đồng toàn bộ thư mục `plugins/`.
* [`license-scan.yml`](./.github/workflows/license-scan.yml): Quét giấy phép mọi thư viện Python/npm và cấm tag Docker `:latest` trôi nổi.
* [`docker-ci-cd.yml`](./.github/workflows/docker-ci-cd.yml) & [`pr-check.yml`](./.github/workflows/pr-check.yml): Kiểm chứng đóng gói Docker và quy chuẩn PR.

---

## 9. Hệ thống Tài liệu Kỹ thuật

Toàn bộ tài liệu phân tích, thiết kế và vận hành được lưu trữ có cấu trúc trong thư mục [`/docs`](./docs):

| Nhóm tài liệu | Tài liệu & Liên kết | Nội dung chính |
|:---|:---|:---|
| **Kiến trúc & Đặc tả** | [architecture.md](./docs/architecture.md) · [BRD.md](./docs/BRD.md) · [erd.md](./docs/erd.md) · [clarification.md](./docs/clarification.md) | Kiến trúc Micro-Kernel/Hexagonal, đặc tả nghiệp vụ, lược đồ CSDL & RLS |
| **API, AI & Digital Twin** | [api-swagger.yaml](./docs/api-swagger.yaml) · [dsl-spec.md](./docs/dsl-spec.md) · [ngsi-ld-model.md](./docs/ngsi-ld-model.md) · [entity-catalog.md](./docs/entity-catalog.md) | Hợp đồng OpenAPI, DX-DSL cho AI Orchestrator & mô hình thực thể ETSI NGSI-LD |
| **Phát triển Plugin & HPDI** | [plugin-manifest-spec.md](./docs/plugin-manifest-spec.md) · [plugin-developer-guide.md](./docs/plugin-developer-guide.md) · [maturity-model.md](./docs/maturity-model.md) | Đặc tả `manifest.yaml`, hướng dẫn viết plugin và mô hình đánh giá độ chín số H-P-D-I |
| **Triển khai & Demo** | [deployment.md](./docs/deployment.md) · [deployment-playbook.md](./docs/deployment-playbook.md) · [demo-guide.md](./docs/demo-guide.md) | Kịch bản triển khai theo quy mô tổ chức (DX-Lite / Prod TLS) và 8 kịch bản Demo |
| **An toàn & Vận hành** | [runbook-layer3.md](./docs/runbook-layer3.md) · [security-review-layer3.md](./docs/security-review-layer3.md) · [secret-rotation.md](./docs/secret-rotation.md) | Diễn tập xử lý sự cố Outbox/DLQ, đánh giá an toàn Layer 3 & xoay vòng khóa bí mật |
| **Tuân thủ Nguồn mở** | [LICENSE_NOTICE.md](./docs/LICENSE_NOTICE.md) · [POF_COMPLIANCE.md](./docs/POF_COMPLIANCE.md) · [IEEE_PAPER_DRAFT.md](./docs/IEEE_PAPER_DRAFT.md) | Ma trận giấy phép OSI, giải trình nguồn mở & bài báo nghiên cứu kiến trúc |

---

## 10. Quy chuẩn Đóng góp, Đội ngũ Phát triển & Bản quyền

### Quy chuẩn Đóng góp
Dự án hoan nghênh mọi đóng góp từ cộng đồng nguồn mở:
1. Tham khảo quy trình chi tiết tại [CONTRIBUTING.md](./CONTRIBUTING.md), [CODE_OF_CONDUCT.md](./CODE_OF_CONDUCT.md) và chính sách bảo mật tại [SECURITY.md](./SECURITY.md).
2. Tuân thủ chuẩn **Conventional Commits** (ví dụ: `feat(sla): ...`, `fix(plugins): ...`, `docs(readme): ...`).
3. Mọi tệp mã nguồn mới đều gắn tiêu đề bản quyền SPDX (hoặc khai báo trong [REUSE.toml](./REUSE.toml)):
   ```python
   # Copyright (c) 2026 CuongKenn & ICTU Team
   # SPDX-License-Identifier: AGPL-3.0-or-later
   ```
4. Cập nhật [CHANGELOG.md](./CHANGELOG.md) với các thay đổi đáng chú ý và đảm bảo CI (`pytest`, `Vitest`, `verify_plugin_contracts.py`) đạt **100% PASS**.

### Đội ngũ Phát triển (`ICTU.Proteus`)
* **Đơn vị:** Khoa Công nghệ Thông tin — **Trường Đại học Công nghệ Thông tin và Truyền thông (ICTU) – Đại học Thái Nguyên**
* **Các thành viên phát triển chính trên kho mã nguồn:**
  * **Hoàng Mạnh Cường** ([`@CuongKenn`](https://github.com/CuongKenn)) — Kiến trúc lõi Micro-Kernel, Backend, Điều phối triển khai & Plugin Ecosystem
  * **Lưu Thế Hà** ([`@haluu07`](https://github.com/haluu07)) — Digital Twin Layer 3 (FIWARE Orion-LD / Hasura / Outbox), Poka-Yoke & Kiểm thử hệ thống
  * **Nguyễn Thành Trung** ([`@ThanhTrunggDEV`](https://github.com/ThanhTrunggDEV)) — Frontend Launchpad, MFE Gateway & Trải nghiệm người dùng

### Bản quyền & Giấy phép
* **Proteus OS** được phát hành chính thức dưới giấy phép mã nguồn mở **GNU Affero General Public License Version 3 (`AGPL-3.0-or-later`)**, được **Open Source Initiative (OSI)** công nhận.
* Toàn văn giấy phép xem tại [`LICENSE`](./LICENSE) và [`LICENSES/AGPL-3.0-or-later.txt`](./LICENSES/AGPL-3.0-or-later.txt); thông báo mục đích cấp phép và ranh giới dịch vụ xem tại [`NOTICE`](./NOTICE), [`REUSE.toml`](./REUSE.toml) và [`docs/LICENSE_NOTICE.md`](./docs/LICENSE_NOTICE.md).
