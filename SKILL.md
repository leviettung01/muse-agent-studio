---
name: muse-agent-studio
description: Điều khiển Muse Agent Studio (http://127.0.0.1:18630) qua REST API hoặc MCP Server (/mcp) để tự động crawl sản phẩm theo Product ID, chọn KOC nv1..nv9 & Template Skill-Video-Veo, chạy SLL đa tài khoản Muse AI và xuất video Final 1080p (<product_id>_<nvX>_v<ver>.mp4) kèm phụ đề ASS + ảnh sản phẩm góc màn hình.
---

# Muse Agent Studio — Agent Runbook

## 1. Kết Nối
- **Base URL REST**: `http://127.0.0.1:18630/api/v1` (Header: `Authorization: Bearer <API_KEY>` hoặc `X-API-Key: <API_KEY>`)
- **MCP Endpoint (JSON-RPC 2.0)**: `POST http://127.0.0.1:18630/mcp` (Header: `Authorization: Bearer <MCP_TOKEN>`)
- Mở giao diện quản trị `http://127.0.0.1:18630` → Tab **API & AI Agent** để copy `API_KEY`, `MCP_TOKEN` và cấu hình MCP cho Antigravity / Claude Code / Cursor / Codex.

## 2. Quy Trình 6 Bước Chuẩn Tạo Video / Lô SLL
1. **Kiểm tra sức khỏe & tài khoản Muse**: gọi `muse_get_health` hoặc `GET /api/v1/health`. Nếu `accounts_live == 0`, nạp cookie hàng loạt tại `POST /api/v1/accounts/import-bulk` rồi chạy `POST /api/v1/accounts/keepalive`.
2. **Crawl sản phẩm theo Product ID**: gọi `muse_product_crawl(product_input="<PRODUCT_ID_OR_URL>")` → ưu tiên HTTP SPAI Auto (`tools.spaiauto.com`) + catalog 221 sản phẩm đồng bộ sẵn → nhận `title`, `price`, `description`, và mảng ảnh `images` (`prod_1.jpg`..`prod_N.jpg`).
3. **Chọn Nhân vật KOC (`nv1`..`nv9`) & Template (`#001`..`#008`)**:
   - `muse_characters_list()` để xem 9 nhân vật KOC có sẵn (`nv1`..`nv9`).
   - `muse_template_get_detail(template_id="007_suc_khoe_tpcn")` để đọc `ROLE_SKILL.md`, `KICH_BAN.md`, `RENDER.md`.
4. **Soạn kịch bản phân cảnh 10s tối ưu cho Muse AI**:
   - Sử dụng lời thoại tự nhiên, ngắn gọn, nhịp nhanh **3 nhịp** (`[0.0-3.0s]`, `[3.0-6.1s]`, `[6.1-9.2s]`, ~40–46 từ/10s), tránh từ nhạy cảm y tế/chữa bệnh và lời thúc giục mua hàng gắt.
   - Orchestrator tự động bọc khung nhân vật AI gốc, dùng **1 ảnh Anchor sạch**, tự phát hiện từ chối trong 2 giây và leo thang 3 tầng (`Tier 0 → Tier 1 → Tier 2`) trên tài khoản khác.
   - Đặt `post_production.playback_speed = 1.15` để giọng đọc nhanh gọn sắc nét mà vẫn giữ chuẩn tông giọng.
5. **Khởi tạo Job đơn hoặc Lô SLL**:
   - 1 video: `muse_job_create` / `POST /api/v1/jobs` (kèm `Idempotency-Key`).
   - Chạy SLL nhiều sản phẩm song song: `muse_job_batch_create` / `POST /api/v1/jobs/batch`.
   - File xuất Final tự động đặt tên chuẩn **`<product_id>_<nvX>_v<version>.mp4`** + `.srt` trong `data/final_videos/`.
6. **Theo dõi, Retry giữ cảnh đã xong, hoặc Fast Remux**:
   - Poll `muse_job_status(job_id=...)` tới khi `status == "completed"`.
   - Chạy lại job lỗi (giữ nguyên các phân cảnh đã xong trên đĩa): `POST /api/v1/jobs/{jid}/retry`.
   - Chạy lại đúng 1 phân cảnh: `muse_job_retry_scene(job_id=..., scene_numbers=[2])`.
   - Đổi kiểu phụ đề (`SUB-001`..`SUB-016`), tốc độ `playback_speed` hoặc bố cục ảnh góc trong vài giây không tốn credit Muse: `muse_job_remux(job_id=..., post_production=...)`.
