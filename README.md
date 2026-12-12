# Muse Agent Studio — Multi-Account Bulk Video AI + MCP Server

Hệ thống sản xuất video Affiliate / Review **hàng loạt (SLL), đa luồng, đa tài khoản** trên nền **Muse AI**, tích hợp sẵn:
- **Giao diện Web quản trị 9 tab** (`http://127.0.0.1:18630`) chuyên nghiệp: **Tổng Quan** & **Tổng Quát Video** (thống kê sản lượng 14 ngày, phân bổ KOC/Template, tìm kiếm/lọc đa tiêu chí, **xem trực tiếp video 1080p ngay trên trang** qua Cinema Player), và theo dõi tiến độ từng phân cảnh thời gian thực qua WebSocket.
- **Tích hợp trọn bộ Research TikTok API 2 nền tảng (`leviettung01/tiktok-api` — thuần Python, không cần Node.js)**:
  - **KaloData (KaloPilot AI)**: lọc sản phẩm thắng 7/30 ngày, tỷ lệ đơn/video, Ads ROAS, tự động bật `trial_mode` (1 category, `<= 10` dòng) và lưu lịch sử multi-turn.
  - **ChoCode TikTok App API (145 Endpoints)**: soi PDP & biến thể SKU, % hoa hồng Affiliate thực tế, đánh giá khách mua (reviews), quét kênh KOL/Creator, tra cứu offline 145 endpoint (0 quota), tải video `.mp4` gốc không logo vào `data/research_downloads/` và làm nguồn fallback crawl sản phẩm trực tiếp.
- **REST API (`/api/v1/*`) & MCP Server (`/mcp`, 37 tools = 21 Muse + 14 KaloData/ChoCode/Web Vault + 2 Telegram Multi-Subagent)** giúp bất kỳ AI Agent nào (Antigravity, Claude Code, Cursor, Codex...) tự động điều khiển trọn vẹn quy trình từ Research sản phẩm thắng → Video Final 1080×1920.
- **Telegram Bot Đa Subagent & 0-Token Guardian cho Antigravity**:
  - `run_telegram_bot.bat` (`core/telegram_orchestrator.py` + `core/telegram_bot_handler.py` + `core/telegram_bridge.py`): Bot Telegram 24/7 chạy 2 pool độc lập (**Research 4 luồng** + **Render 4 luồng**) kèm Reply-Thread Router và chế độ `wait-batch` gom lệnh, xử lý trực tiếp bằng Python ở mức **0 token AI**.
  - `run_studio_guardian.bat` (`scripts/studio_guardian.py` + `scripts/check_daumegym31.py`): tiến trình giám sát nền **0-Token Guardian** thay thế các cron đánh thức AI (báo cáo tiến độ ban ngày `08:00–20:00 VN`, cảnh báo khi `< 5` tài khoản live, theo dõi kênh TikTok mỗi 2 giờ) giúp Antigravity ngủ hoàn toàn không tốn token khi render/rảnh.
- **Kho tài nguyên đồng bộ sẵn từ `Skill-Video-Veo`**:
  - **9 Nhân vật KOC** (`nv1`..`nv9`) kèm ảnh chân dung gốc & hồ sơ giọng vùng miền.
  - **14 Video Templates thực chiến** (`#01`..`#03`, `#007`..`#023`) chi tiết từng phân cảnh, thông số kỹ thuật, bối cảnh & **Video Demo phát trực tiếp** (tự động ghép từ video đã render + hỗ trợ tải lên / gắn video demo riêng), cùng **16 mẫu phụ đề Karaoke ASS** (`SUB-001`..`SUB-016`), **252 mẫu OOTD**, **24 mẫu Thumbnail**, **7 Character Sheets**, và catalog **221 sản phẩm** mẫu.
- **Tối ưu thực chiến cho Muse AI**:
  - Ghép **Ảnh gốc dùng chung (Shared Anchor Cache)** cho cả 3 phiên bản `v1/v2/v3` của cùng 1 sản phẩm.
  - Chạy đa tài khoản qua Chrome CDP cô lập hồ sơ, chờ VM `Connected`, tự giữ phiên Keepalive 48h, hàng đợi slot an toàn (`1 img / 2 video` mỗi tài khoản).
  - Tự phát hiện từ chối văn bản trong 2 giây + **leo thang 3 tầng prompt (6 góc kịch bản đa dạng)** để tránh lặp và giữ tỷ lệ đậu cao.
  - Tự khôi phục hàng đợi & **giữ lại các phân cảnh đã xong** nếu máy/server khởi động lại.
  - Hậu kỳ FFmpeg 1-pass tăng tốc GPU (`h264_nvenc` / `h264_amf` / fallback `libx264`): upscale `1080×1920`, chỉnh tốc độ giữ tông giọng (`playback_speed: 1.15`), chèn slide ảnh sản phẩm góc màn hình, thẻ bình luận TikTok (Postfully), phụ đề Karaoke ASS & dòng cảnh báo TPCN 2 dòng.
  - Đặt tên file xuất tự động theo chuẩn **`<idsanpham>_<nvX>_v<ver>.mp4`** gọn gàng trong `data/final_videos/` (burn phụ đề trực tiếp từ file `.ass` tạm, không xuất kèm file `.srt` thừa).

---

## 1. Yêu cầu trên máy Windows mới
1. **Python 3.10+** (khuyên dùng Python 3.12 hoặc `uv`).
2. **Google Chrome** bản mới nhất.
3. **FFmpeg & FFprobe** nằm trong `PATH` (cài nhanh qua PowerShell: `winget install Gyan.FFmpeg`).

---

## 2. Cài đặt nhanh 1-Click trên máy khác

Mở **PowerShell** hoặc **Command Prompt**:

```powershell
git clone https://github.com/leviettung01/muse-agent-studio.git
cd muse-agent-studio
.\install.bat
```

Sau khi `install.bat` cài xong `.venv` và thư viện, chỉ cần bấm đúp **`run_muse_agent_studio.bat`** (hoặc chạy `.\run_muse_agent_studio.bat`).
- Giao diện Web tự mở tại: `http://127.0.0.1:18630`
- Lần đầu khởi động, hệ thống tự sinh `data/studio.db` sạch và `data/settings.json` mới kèm `API_KEY` + `MCP_TOKEN` riêng cho máy đó.

---

## 3. Hướng dẫn sử dụng nhanh

### Bước 1: Nạp tài khoản Muse AI (đa tài khoản)
- Vào tab **Tài Khoản** trên Web UI → chọn **Nạp Cookie Hàng Loạt** → dán danh sách tài khoản/cookie (`FullCookie` từ file `.txt`) → nhấn **Nạp & Kiểm Tra**.
- Khuyên dùng cấu hình ổn định cho mỗi tài khoản: **`img_threads = 1`, `vid_threads = 2`** (5 tài khoản = 10 luồng song song mượt mà; 10 tài khoản = 20 luồng).

### Bước 2: Crawl sản phẩm theo ID
- Vào tab **Sản Phẩm** → dán Product ID TikTok Shop (ví dụ `1737129943053206571`) hoặc danh sách nhiều ID → hệ thống tự tải tên, giá, mô tả và toàn bộ ảnh thật qua HTTP SPAI Auto (`tools.spaiauto.com`).
- Nếu sản phẩm không có trên SPAI Auto, có thể nạp thủ công tên + ảnh ngay tại tab **Sản Phẩm**.

### Bước 3: Tạo Video Đơn / Chạy SLL Hàng Loạt
- Vào tab **Tạo Video / SLL** (hoặc giao việc qua AI Agent ở tab **API & AI Agent**):
  - Chọn nhân vật `nv1`..`nv9`, chọn Template (`#001`..`#008`), chọn danh sách sản phẩm & số phiên bản `V1/V2/V3`.
  - Theo dõi tiến độ từng phân cảnh 10s tại tab **Hàng Chờ SLL**.
  - Video hoàn thiện được lưu tự động trong `data/final_videos/<idsanpham>_<nvX>_v<ver>.mp4`.

### Bước 4: Kết nối AI Agent điều khiển qua MCP / REST API
- Mở tab **API & AI Agent** để lấy sẵn cấu hình JSON MCP cho **Antigravity / Claude Code / Cursor / Codex** (`POST http://127.0.0.1:18630/mcp`).
- Xem chi tiết quy trình 6 bước cho AI Agent tại [SKILL.md](SKILL.md).

---

## 4. Cấu trúc thư mục
```text
muse_agent_studio/
├── server.py                   # FastAPI Server + REST API + MCP Endpoint + WebSocket logs
├── install.bat                 # Cài đặt 1-click trên Windows mới
├── run_muse_agent_studio.bat   # Khởi chạy nhanh Studio + tự mở trình duyệt
├── run_telegram_bot.bat        # Chạy Telegram Bot Đa Subagent 24/7 (0 token AI)
├── run_studio_guardian.bat     # Chạy 0-Token Studio Guardian (báo cáo & quét kênh nền)
├── requirements.txt            # Danh sách thư viện Python
├── SKILL.md                    # Runbook điều khiển dành cho AI Agent
├── core/
│   ├── config.py               # Cấu hình hệ thống, phát hiện GPU FFmpeg & Chrome
│   ├── store.py                # SQLite WAL lưu tài khoản, sản phẩm, nhân vật, job SLL, tg_tasks
│   ├── muse_worker.py          # Multi-profile Chrome CDP worker, Auto-Login OTP, Keepalive 48h
│   ├── orchestrator.py         # Điều phối Anchor Cache, 3-tier prompt, retry & naming <id>_<nv>_v<ver>
│   ├── post_processor.py       # FFmpeg 1-pass 1080p, Seed-VC 44.1kHz, slide góc, Postfully card, ASS karaoke
│   ├── product_crawler.py      # Crawl sản phẩm theo Product ID (SPAI Auto HTTP + Catalog + ChoCode API + CDP fallback)
│   ├── tiktok_api.py           # Dual-Platform TikTok API SDK (KaloData KaloPilot + ChoCode 145 Endpoints + Web Vault)
│   ├── telegram_bridge.py      # Cầu nối Telegram 2 chiều (`wait-batch`, `run-bot`, Reply-Thread links)
│   ├── telegram_bot_handler.py # Bộ phân tích lệnh Slash + Tiếng Việt tự nhiên
│   ├── telegram_orchestrator.py# Điều phối 2 pool Research (4 luồng) & Render (4 luồng) song song
│   ├── schemas/                # OpenAPI 3.0 schema offline cho 145 endpoints ChoCode
│   ├── template_registry.py    # Nạp toàn bộ 14 Video Templates chi tiết + Video Demo, 16 ASS Subtitles, 252 OOTD, 24 Thumbnails
│   ├── video_catalog.py        # Quét tổng quát video final, thống kê 14 ngày, tạo cache thumbnail FFmpeg & gắn Video Demo template
│   └── mcp_server.py           # JSON-RPC 2.0 MCP Server (37 tools + resources)
├── scripts/
│   ├── studio_guardian.py      # 0-Token Guardian thay thế AI cron (tiết kiệm token Antigravity)
│   └── check_daumegym31.py     # Bộ quét video mới đa kênh theo dõi (watch_channels.json)
├── tools/
│   ├── seed_vc_unify_scenes.py # Wrapper Seed-VC 44.1kHz đồng nhất giọng giữa các phân cảnh
│   └── install_seed_vc.bat     # Script cài đặt 1-click Seed-VC trên máy mới
├── static/                     # Giao diện Web Dark Admin 8 tab (HTML/CSS/JS)
├── .agents/skills/             # Skill & tài liệu tra cứu research-san-pham-tiktok-api
├── assets/characters/          # 9 ảnh chân dung KOC gốc (nv1..nv9)
├── templates/                  # Toàn bộ kho Template video thực chiến
├── data/
│   ├── repo_research_catalog.json  # Catalog 221 sản phẩm mẫu (DB, cookies, API key & video bị gitignore)
│   ├── tts_vietnamese_rules.md     # 19 tiêu chuẩn chuẩn hóa TTS, nhãn 100%, tỷ lệ 1:1, B-roll 3 tầng
│   └── viral_comment_hooks_14.md   # Thư viện 14 mẫu & 6 công thức Comment Hook viral
└── tests/                      # Bộ kiểm thử E2E (pytest)
```

---

## 5. Chạy kiểm thử tự động
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
