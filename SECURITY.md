<!--
Copyright (c) 2026 CuongKenn & ICTU Team
SPDX-License-Identifier: AGPL-3.0-or-later
-->

# Chính sách Bảo mật (Security Policy)

## 1. Phiên bản được hỗ trợ (Supported Versions)

| Phiên bản | Hỗ trợ cập nhật bảo mật |
| :--- | :---: |
| `v1.3.x` (hiện tại) | ✅ Đang hỗ trợ |
| `< v1.3.0` | ❌ Vui lòng nâng cấp lên `v1.3.x` |

## 2. Báo cáo lỗ hổng bảo mật (Reporting a Vulnerability)

**Vui lòng KHÔNG mở GitHub Issue công khai** đối với các lỗ hổng bảo mật, lộ thông tin xác thực hoặc khai thác vượt quyền (RLS / RBAC / BFF).

Hãy báo cáo riêng tư qua một trong các kênh sau:
- **GitHub Security Advisories:** [Report a vulnerability](https://github.com/CuongKenn/ICTU-Proteus-OS/security/advisories/new)
- **Liên hệ trực tiếp nhóm duy trì (`ICTU.Proteus`):** mở báo cáo riêng tư tới `@CuongKenn`, `@haluu07` hoặc `@ThanhTrunggDEV` kèm mô tả phạm vi ảnh hưởng, bước tái hiện và phiên bản đang chạy.

Nhóm duy trì cam kết:
1. Xác nhận tiếp nhận trong vòng **48 giờ**.
2. Đánh giá mức độ nghiêm trọng và phối hợp khắc phục theo quy trình nhánh bảo mật trước khi công bố bản vá.
3. Ghi nhận đóng góp (nếu người báo cáo đồng ý) trong [CHANGELOG.md](./CHANGELOG.md).

## 3. Các lớp kiểm soát an toàn đã triển khai

- **Định danh & Biên mạng:** Keycloak 26 OIDC + 2FA TOTP bắt buộc cho quản trị viên, Next.js BFF Proxy (không lộ access token xuống trình duyệt), Traefik TLS.
- **Cô lập dữ liệu đa tổ chức:** PostgreSQL `FORCE ROW LEVEL SECURITY` trên toàn bộ bảng Core & Plugin (`app.current_tenant_id`).
- **Kiểm soát AI & Quy trình:** Z3 SMT Formal Guard kiểm chứng bất biến DX-DSL trước khi thực thi; Poka-Yoke state machine; duyệt HITL bắt buộc cho thao tác ghi/nhạy cảm (`write` / `critical`).
- **Kiểm toán & Vận hành:** Tài liệu chi tiết tại [docs/security-review-layer3.md](./docs/security-review-layer3.md) và [docs/secret-rotation.md](./docs/secret-rotation.md).
