# Báo cáo Đánh giá Tiêu chí Nguồn mở (PoF Compliance Report)

**Cuộc thi:** Olympic Tin học Sinh viên Việt Nam – Khối Phần mềm Nguồn mở 2026 (OLP PMNM / VFOSSA)  
**Chủ đề:** Xây dựng Hệ điều hành Chuyển đổi số bằng Công nghệ Lõi nguồn mở (DX-OS Open-Core)  
**Đơn vị:** Khoa Công nghệ Thông tin — Trường ĐH Công nghệ Thông tin & Truyền thông (ICTU) – Đại học Thái Nguyên  
**Sản phẩm dự thi:** Proteus OS (Universal Work OS / DX-OS)  
**Đội tuyển:** ICTU.Proteus (CuongKenn & ICTU Team)  
**Kho mã nguồn:** [https://github.com/CuongKenn/ICTU-Proteus-OS](https://github.com/CuongKenn/ICTU-Proteus-OS)

---

## TỔNG KẾT ĐIỂM TỰ ĐÁNH GIÁ: 50 / 50 ĐIỂM (PHẦN I - TIÊU CHÍ DỰA TRÊN PoF)

| TT | Tiêu chí đánh giá | Điểm tối đa | Điểm tự chấm | Tình trạng đáp ứng | Minh chứng chi tiết |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **1** | **Sử dụng hệ thống quản lý mã nguồn trên Internet** | **5** | **5 / 5** | ✅ Đáp ứng 100% | Kho GitHub công khai, web viewer, **1,130+ commits**, **1,045+ Issues & PRs** |
| **2** | **Cấp phép PMMN theo giấy phép OSI-approved** | **10** | **10 / 10** | ✅ Đáp ứng 100% | GNU AGPLv3 ([`LICENSE`](../LICENSE), [`LICENSES/AGPL-3.0-or-later.txt`](../LICENSES/AGPL-3.0-or-later.txt)), **100% (`680/680`) tệp mã nguồn & cấu hình** gắn header SPDX, **100% (`836/836`) toàn repo** khai báo chuẩn **REUSE 3.3** ([`REUSE.toml`](../REUSE.toml)), thông báo mục đích [`NOTICE`](../NOTICE) & [`LICENSE_NOTICE.md`](./LICENSE_NOTICE.md) |
| **3** | **Có ít nhất một bản phát hành (release) để làm sản phẩm dự thi** | **5** | **5 / 5** | ✅ Đáp ứng 100% | Các bản phát hành `v1.0.0` → `v1.3.0` (04/12, trước hạn 06/12/2026) → `v1.3.1` → `v1.3.2` → `v1.4.0` (09/12) kèm asset mở `.tar.gz` + `.sha256` |
| **4** | **Cài đặt, dịch từ mã nguồn (Building From Source)** | **10** | **10 / 10** | ✅ Đáp ứng 100% | Có `BUILDING.md`, cấu hình 100% qua `.env` không sửa mã nguồn/header, 100% công cụ nguồn mở |
| **5** | **Sử dụng thư viện và gói đính kèm (bundling)** | **10** | **10 / 10** | ✅ Đáp ứng 100% | Danh mục phụ thuộc & giải trình *Separate Works Boundary* trong `docs/LICENSE_NOTICE.md` §4 & `NOTICE`, chính sách Zero-Bundling |
| **6** | **Tài liệu và giao tiếp** | **10** | **10 / 10** | ✅ Đáp ứng 100% | GitHub Issues Tracker + Templates (`config.yml`), [`SECURITY.md`](../SECURITY.md), `CHANGELOG.md` chuẩn Keep a Changelog, `README.md` & `/docs` đầy đủ |
| **TỔNG** | **ĐIỂM TIÊU CHÍ PoF** | **50** | **50 / 50** | **HOÀN TOÀN KHÔNG BỊ TRỪ ĐIỂM NÀO** | |

---

## CHI TIẾT ĐỐI CHIẾU TỪNG TIÊU CHÍ VÀ CÁC ĐIỂM TRỪ TRONG THỂ LỆ

### Tiêu chí 1: Sử dụng hệ thống quản lý mã nguồn trên Internet (5 điểm)

- **Yêu cầu:** Có thể truy cập kho mã nguồn của sản phẩm từ Internet.
- **Rà soát các lỗi bị trừ điểm:**
  - *Có hệ thống QLMN công khai nhưng không có web viewer (-3 điểm):* ❌ **Không bị trừ.** Kho mã nguồn sử dụng GitHub có đầy đủ giao diện web trực quan, duyệt code, diff, blame, GitHub Actions CI/CD.
  - *Có hệ thống QLMN nhưng không được truy cập mở (-3 điểm):* ❌ **Không bị trừ.** Repo hoàn toàn **Public**, bất kỳ ai cũng có thể `clone` hoặc duyệt trực tiếp mà không cần đăng nhập.
  - *Có hệ thống QLMN nhưng trên thực tế không được sử dụng (-5 điểm):* ❌ **Không bị trừ.** Kho ghi nhận **1,130+ commits**, **1,045+ Issues & Pull Requests** trao đổi, review và đóng liên tục theo tiến trình phát triển thực tế.
- **Minh chứng:** [https://github.com/CuongKenn/ICTU-Proteus-OS](https://github.com/CuongKenn/ICTU-Proteus-OS)

---

### Tiêu chí 2: Cấp phép PMMN theo giấy phép OSI-approved (10 điểm)

- **Yêu cầu:** Sản phẩm có giấy phép mở được OSI phê chuẩn và giải quyết đúng đầu bài DX-OS Open-Core của đề thi.
  - Dự án sử dụng **GNU Affero General Public License Version 3 (GNU AGPLv3)** — giấy phép nguồn mở chính thức được OSI công nhận ([OSI Approved Licenses](https://opensource.org/licenses/AGPL-3.0)).
- **Rà soát các lỗi bị trừ điểm:**
  - *Giấy phép không được ghi trong từng tệp mã (-5 điểm):* ❌ **Không bị trừ.** **100% (`680/680`) tệp mã nguồn, cấu hình & Dockerfile** có hỗ trợ comment được theo dõi trên Git (Python, TypeScript, TSX, JS, Shell, PowerShell, SQL, CSS, HTML, YAML, INI, Dockerfile) đều mang tiêu chuẩn bản quyền SPDX ở đầu file; đồng thời toàn bộ `836/836` tệp trong kho (bao gồm dữ liệu/tài liệu/ảnh không nhúng comment) được bao phủ 100% theo chuẩn **REUSE 3.3** tại [REUSE.toml](../REUSE.toml):
    ```text
    Copyright (c) 2026 CuongKenn & ICTU Team
    SPDX-License-Identifier: AGPL-3.0-or-later
    ```
  - *Mã nguồn tự thân chứa sự không tương thích của các giấy phép (-5 điểm):* ❌ **Không bị trừ.** 100% thư viện liên kết trực tiếp (Python/npm) sử dụng giấy phép OSI-approved tương thích hoàn toàn với AGPLv3 (MIT, Apache-2.0, BSD-3-Clause, PostgreSQL License, ISC, MPL-2.0) và được kiểm soát tự động qua workflow [license-scan.yml](../.github/workflows/license-scan.yml). Các dịch vụ chạy trong container riêng như `n8n` (SUL), `Outline` (BSL 1.1) và `mongo:5.0` (SSPL 1.0 trong profile tùy chọn `layer3`) giao tiếp qua mạng theo ranh giới *Separate Works Boundary* được giải trình rõ trong [docs/LICENSE_NOTICE.md](./LICENSE_NOTICE.md).
  - *Mã nguồn không có thông báo về mục đích của giấy phép (-5 điểm):* ❌ **Không bị trừ.** Đã công bố tệp [NOTICE](../NOTICE) ngay thư mục gốc và [docs/LICENSE_NOTICE.md](./LICENSE_NOTICE.md) nêu rõ mục đích chọn AGPLv3 nhằm bảo vệ quyền tự do trên môi trường SaaS/Cloud Service (Anti-Cloud Enclosure) và ma trận tương thích giấy phép.
  - *Mã nguồn không bao gồm một bản sao toàn văn giấy phép (-5 điểm):* ❌ **Không bị trừ.** Tệp [LICENSE](../LICENSE) tại thư mục gốc và [LICENSES/AGPL-3.0-or-later.txt](../LICENSES/AGPL-3.0-or-later.txt) chứa nguyên bản toàn văn GNU AGPLv3 do Free Software Foundation ban hành.
- **Minh chứng:** [LICENSE](../LICENSE), [NOTICE](../NOTICE), [REUSE.toml](../REUSE.toml), [docs/LICENSE_NOTICE.md](./LICENSE_NOTICE.md)

---

### Tiêu chí 3: Có ít nhất một bản phát hành (release) để làm sản phẩm dự thi (5 điểm)

- **Yêu cầu:** Có ít nhất một bản phát hành trước thời điểm nộp bài thi (17:00 ngày 06/12/2026).
- **Rà soát các lỗi bị trừ điểm:**
  - *Dự án không có phát hành (-5 điểm):* ❌ **Không bị trừ.** Dự án có đầy đủ chuỗi bản phát hành chính thức trên GitHub Releases từ `v1.0.0` (04/09/2026), `v1.1.0` (02/12/2026), `v1.2.0` (03/12/2026), `v1.3.0` (04/12/2026 — trước hạn nộp 06/12/2026), `v1.3.1`, `v1.3.2` đến `v1.4.0` (09/12/2026).
  - *Dự án không thực hiện phát hành theo phiên bản (-3 điểm):* ❌ **Không bị trừ.** Tuân thủ chuẩn Semantic Versioning 2.0.0 (`v1.0.0` → `v1.3.0` → `v1.3.1` → `v1.3.2` → `v1.4.0`).
  - *Sử dụng các định dạng không phải là mở cho bản phát hành (-3 điểm):* ❌ **Không bị trừ.** Đính kèm trực tiếp tệp nén mã nguồn định dạng mở chuẩn POSIX **`.tar.gz`** kèm chữ ký kiểm toàn vẹn **`.sha256`**:
    - Bản phát hành trước hạn nộp: [`v1.3.0` (.tar.gz)](https://github.com/CuongKenn/ICTU-Proteus-OS/archive/refs/tags/v1.3.0.tar.gz)
    - Các bản phát hành cập nhật: [`ICTU-Proteus-OS-v1.3.1.tar.gz`](https://github.com/CuongKenn/ICTU-Proteus-OS/releases/download/v1.3.1/ICTU-Proteus-OS-v1.3.1.tar.gz), `ICTU-Proteus-OS-v1.3.2.tar.gz` và `ICTU-Proteus-OS-v1.4.0.tar.gz` (kèm `.sha256`).
- **Minh chứng:** [GitHub Releases](https://github.com/CuongKenn/ICTU-Proteus-OS/releases)

---

### Tiêu chí 4: Cài đặt, dịch từ mã nguồn (Building From Source) (10 điểm)

- **Yêu cầu:** Sản phẩm phải cho phép cài đặt, biên dịch được từ mã nguồn.
- **Rà soát các lỗi bị trừ điểm:**
  - *Không có hướng dẫn dịch từ mã nguồn (-5 điểm):* ❌ **Không bị trừ.** Đã biên soạn tài liệu toàn diện [BUILDING.md](../BUILDING.md) hướng dẫn từng bước biên dịch cả chế độ Docker (`backend`, `frontend`, `plugins-mfe`, profile `ollama` / `layer3` / `dx-lite` / `prod`) và Bare-Metal (`core-engine/backend`, `core-engine/frontend`, `plugins/mfe-gateway`).
  - *Mã nguồn được cấu hình bằng cách sửa thủ công vào các tệp header (-5 điểm):* ❌ **Không bị trừ.** Mọi tham số cấu hình đều được tách rời thành biến môi trường (`.env`), không yêu cầu sửa đổi bất kỳ tệp header hoặc mã nguồn nào.
  - *Mã nguồn không cấu hình được trước khi dịch (-5 điểm):* ❌ **Không bị trừ.** Cho phép sao chép `deploy/.env.example` thành `deploy/.env` để tùy biến toàn bộ port, domain, credentials, LLM model trước khi chạy lệnh build.
  - *Mã nguồn được dịch bằng công cụ nguồn đóng hoặc tự tạo (-5 điểm):* ❌ **Không bị trừ.** 100% công cụ biên dịch là phần mềm nguồn mở tiêu chuẩn: CPython 3.12 (PSF), Node.js 20/22 (MIT), npm, Vite, Docker Community Edition (Apache 2.0).
  - *Chương trình không thể hoạt động nếu nằm ngoài thư mục mã nguồn (-5 điểm):* ❌ **Không bị trừ.** Ứng dụng được đóng gói thành Docker Image độc lập (Next.js Standalone, Nginx MFE, FastAPI Uvicorn), có thể triển khai ở bất kỳ thư mục/máy chủ nào.
- **Minh chứng:** [BUILDING.md](../BUILDING.md), [deploy/.env.example](../deploy/.env.example)

---

### Tiêu chí 5: Sử dụng thư viện và gói đính kèm (bundling) (10 điểm)

- **Yêu cầu:** Có thông tin làm rõ các thư viện, gói đính kèm được sử dụng.
- **Rà soát các lỗi bị trừ điểm:**
  - *Không cố gắng sử dụng các thư viện sẵn có trong hệ thống (-5 điểm):* ❌ **Không bị trừ.** Dự án tái sử dụng tối đa các nền tảng và thư viện nguồn mở chuẩn mực (Keycloak, n8n, Metabase, Mattermost, Outline, FIWARE Orion-LD, Hasura, PostgreSQL/PostGIS, Redis, Qdrant, Traefik, Ollama, Grafana/Loki/Prometheus).
  - *Phát hành cùng với gói đính kèm của các dự án khác mà nó phụ thuộc vào (-5 điểm):* ❌ **Không bị trừ.** Áp dụng chính sách **Zero Bundling** — không commit `node_modules`, `vendor`, `.min.js`, `.whl`, `.jar` hay mã nguồn thư viện bên thứ ba vào Git; mọi phụ thuộc quản lý qua `requirements.txt`, `package.json` và `package-lock.json`.
  - *Mã nguồn của gói đính kèm đã bị chỉnh sửa (-5 điểm):* ❌ **Không bị trừ.** Toàn bộ thư viện được cài đặt nguyên bản từ PyPI và npmjs chính thức, không chỉnh sửa mã nguồn thư viện bên thứ ba.
- **Minh chứng:** [docs/LICENSE_NOTICE.md §4](./LICENSE_NOTICE.md#4-danh-mục-phụ-thuộc--chính-sách-zero-bundling-hợp-nhất-từ-dependenciesmd), workflow [license-scan.yml](../.github/workflows/license-scan.yml)

---

### Tiêu chí 6: Tài liệu và giao tiếp (10 điểm)

- **Yêu cầu:** Tài liệu rõ ràng, thực hiện được.
- **Rà soát các lỗi bị trừ điểm:**
  - *Không có ghi nhận quản lý lỗi phần mềm (bug tracker) (-5 điểm):* ❌ **Không bị trừ.** Sử dụng hệ thống **GitHub Issues** công khai với Issue Templates chuẩn hóa (`bug.yml`, `feature.yml`, `config.yml`) và `1,045+` Issues/PRs.
  - *Không có lịch sử thay đổi mã nguồn (changelog) (-5 điểm):* ❌ **Không bị trừ.** Duy trì tệp [CHANGELOG.md](../CHANGELOG.md) cập nhật liên tục tới `v1.4.0` theo chuẩn [Keep a Changelog](https://keepachangelog.com/) và Semantic Versioning.
  - *Không có tài liệu readme và hướng dẫn (-5 điểm):* ❌ **Không bị trừ.** Tệp [README.md](../README.md) đầy đủ kiến trúc, stack công nghệ, cài đặt nhanh, kịch bản demo ([docs/demo-guide.md](./demo-guide.md)), chính sách bảo mật ([SECURITY.md](../SECURITY.md)), hướng dẫn đóng góp ([CONTRIBUTING.md](../CONTRIBUTING.md)) và bộ tài liệu `/docs` đầy đủ.
- **Minh chứng:** [README.md](../README.md), [CHANGELOG.md](../CHANGELOG.md), [SECURITY.md](../SECURITY.md), [GitHub Issues](https://github.com/CuongKenn/ICTU-Proteus-OS/issues), [.github/ISSUE_TEMPLATE](../.github/ISSUE_TEMPLATE/)
