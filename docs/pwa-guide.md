# Hướng dẫn Triển khai & Vận hành PWA + Web Push (Proteus OS)

## 1. Tổng quan Kiến trúc
Proteus OS hỗ trợ **Progressive Web App (PWA)** và **Web Push Notification (VAPID)** cho phép cài đặt Launchpad lên điện thoại (Android, iOS) và máy tính (Windows, macOS, Linux) như ứng dụng độc lập, đồng thời đẩy thông báo phê duyệt **AI HITL** và cảnh báo **SLA** ngay cả khi đã đóng tab trình duyệt.

* **Manifest:** `core-engine/frontend/src/app/manifest.ts` → `/manifest.webmanifest`
* **Service Worker:** `core-engine/frontend/public/sw.js` → `/sw.js` (header `Cache-Control: no-cache, no-store, must-revalidate` & `Service-Worker-Allowed: /`)
* **Offline Fallback:** `core-engine/frontend/src/app/offline/page.tsx` → `/offline`
* **Web Push Backend (RFC 8291 `aes128gcm` + RFC 8292 VAPID):**
  * Model + FORCE RLS: `push_subscriptions` (migration `u5p6q7r8s9t1_add_push_subscriptions.py`)
  * API Router: `/api/v1/notifications/push/*` (`config`, `subscriptions`, `subscribe`, `unsubscribe`, `test`)
  * Worker tự động: `WebPushDispatcherWorker` lắng nghe Redis Pub/Sub `proteus:notifications:*`

---

## 2. Chính sách Bảo mật Multi-Tenant RLS & Nghị định 13/2023
Để đảm bảo không rò rỉ dữ liệu giữa các tenant hoặc người dùng trên thiết bị dùng chung:
1. **Không cache dữ liệu nghiệp vụ:** Service Worker bỏ qua (`NetworkOnly`) toàn bộ `/api/*`, `/plugins-mfe/*`, SSE (`text/event-stream`), WebSocket và tài liệu HTML có xác thực (`request.mode === "navigate"`).
2. **Chỉ cache tài nguyên tĩnh:** `/_next/static/*`, `/icons/*`, `/images/*`, `/manifest.webmanifest` và trang fallback `/offline`.
3. **Dọn cache khi đăng xuất:** Khi người dùng bấm **Đăng xuất**, ứng dụng gửi thông điệp `CLEAR_CACHES` tới Service Worker và xóa trạng thái subscription cục bộ.
4. **Bảo vệ 4-mắt & Cô lập Tenant:** Bảng `push_subscriptions` bật `FORCE ROW LEVEL SECURITY`. Worker đẩy thông báo áp dụng đúng bộ lọc quyền xem và loại trừ người tự gửi lệnh AI khỏi thông báo phê duyệt của chính mình.

---

## 3. Cấu hình VAPID Key trên Production
Chạy script tạo cặp khóa P-256 (không cần cài thêm thư viện ngoài):

```bash
python scripts/generate_vapid_keys.py
```

Dán các biến sinh ra vào `deploy/.env`:

```env
WEB_PUSH_ENABLED=true
VAPID_PUBLIC_KEY=<public_key_base64url>
VAPID_PRIVATE_KEY=<private_key_base64url>
VAPID_SUBJECT=mailto:admin@yourdomain.com
```

Sau đó chạy Alembic migration (`alembic upgrade head`) và khởi động lại `backend` + `frontend` qua Docker Compose.

---

## 4. Kiểm tra trên Thiết bị Thực tế
* **Desktop (Chrome / Edge):** Mở trang bằng HTTPS (hoặc `http://localhost:3000`), nhấn biểu tượng **Cài App** trên Topbar hoặc biểu tượng Install trên thanh địa chỉ.
* **Android (Chrome):** Mở `https://<domain>`, chọn **Cài đặt ứng dụng**, vào **Cài đặt → Ứng dụng & Thông báo đẩy → Bật thông báo đẩy → Gửi thông báo thử**.
* **iOS / iPadOS (Safari 16.4+):** Mở bằng Safari → **Chia sẻ (Share)** → **Thêm vào MH chính (Add to Home Screen)** → mở app từ màn hình chính → bật thông báo đẩy trong **Cài đặt → Ứng dụng & Thông báo đẩy**.
