# Proteus OS — Plugin Template (`plugins/_template`)

Thư mục này là **khuôn mẫu chuẩn** giúp lập trình viên khởi tạo nhanh một Plugin nghiệp vụ mới tuân thủ đầy đủ tiêu chuẩn kiến trúc, hợp đồng tĩnh, **5 RÕ (Ai làm / Khi nào xong / Tiêu chí hoàn thành)**, **Poka-Yoke guards** và **NGSI-LD**.

---

## Cấu trúc thư mục

```text
plugins/_template/
├── manifest.yaml                  # Khai báo metadata, DB, workflows, roles, NGSI, process & sla
├── README.md                      # Hướng dẫn này
├── db/
│   └── seed_data.sql              # DDL khởi tạo + dữ liệu mẫu khi cài lần đầu
├── migrations/
│   └── V1.0.0__initial.sql        # Migration lũy kế chuẩn Flyway-style
├── workflows/
│   └── item_create.json           # Workflow n8n mẫu (Webhook + Postgres {{TENANT_SCHEMA}})
└── frontend/
    └── src/
        ├── meta.ts                # Metadata routes cho MFE Gateway
        └── App.tsx                # Entry component Micro-Frontend
```

---

## Hướng dẫn tạo Plugin mới từ Template (5 bước)

1. **Sao chép thư mục & đổi tên:**
   ```bash
   cp -r plugins/_template plugins/myfeature-module
   ```
2. **Cập nhật `manifest.yaml`:**
   - Đổi `name` thành `myfeature-module` (định dạng `kebab-case`, hậu tố `-module`).
   - Đổi prefix toàn bộ bảng trong `database.tables` thành `myfeature_*` (khớp phần đầu tên plugin).
   - Cập nhật `roles`, `workflows[].webhook_path`, `ngsi.entities`, `process`, và `sla`.
3. **Cập nhật SQL (`migrations/V1.0.0__initial.sql` & `db/seed_data.sql`):**
   - Đổi tên bảng từ `template_items` sang `myfeature_*`.
   - Bảo đảm danh sách bảng và cột trong `db/seed_data.sql` và `migrations/V1.0.0__initial.sql` khớp 100% với `manifest.yaml`.
4. **Cập nhật Workflows & Micro-Frontend:**
   - Đổi `{{TENANT_SCHEMA}}.template_items` và `path` webhook trong `workflows/*.json`.
   - Cập nhật `frontend/src/meta.ts`, `App.tsx`, sau đó đăng ký plugin mới trong `plugins/mfe-gateway/scripts/sync-plugins.mjs` và `plugins/mfe-gateway/src/plugins/registry.tsx`.
5. **Kiểm tra hợp đồng tĩnh trước khi cài đặt qua Marketplace:**
   ```bash
   python scripts/verify_plugin_contracts.py
   ```
   Sau khi bộ kiểm tra báo `All plugin contracts verified successfully!`, khởi động backend để `sync_marketplace_plugins` nạp plugin mới lên **Plugin Marketplace**.
