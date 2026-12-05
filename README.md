# Muse Agent Studio — Multi-Account Bulk Video AI + MCP Server

Hệ thống sản xuất video Affiliate / Review **hàng loạt (SLL), đa luồng, đa tài khoản** trên nền **Muse AI**, tích hợp sẵn:
- **Giao diện Web quản trị 7 tab** (`http://127.0.0.1:18630`) dễ nhìn, theo dõi tiến độ từng phân cảnh thời gian thực qua WebSocket.
- **REST API (`/api/v1/*`) & MCP Server (`/mcp`, 21 tool)** giúp bất kỳ AI Agent nào (Antigravity, Claude Code, Cursor, Codex...) tự động điều khiển toàn bộ quy trình từ Product ID → Video Final 1080×1920.
- **Kho tài nguyên đồng bộ sẵn từ `Skill-Video-Veo`**:
  - **9 Nhân vật KOC** (`nv1`..`nv9`) kèm ảnh chân dung gốc & hồ sơ giọng vùng miền.
  - **8 Video Templates** (`#001`..`#008`), **16 mẫu phụ đề Karaoke ASS** (`SUB-001`..`SUB-016`), **252 mẫu OOTD**, **24 mẫu Thumbnail**, **7 Character Sheets**, và catalog **221 sản phẩm** mẫu.
- **Tối ưu thực chiến cho Muse AI**:
  - Ghép **Ảnh gốc dùng chung (Shared Anchor Cache)** cho cả 3 phiên bản `v1/v2/v3` của cùng 1 sản phẩm.
  - Chạy đa tài khoản qua Chrome CDP cô lập hồ sơ, chờ VM `Connected`, tự giữ phiên Keepalive 48h, hàng đợi slot an toàn (`1 img / 2 video` mỗi tài khoản).
  - Tự phát hiện từ chối văn bản trong 2 giây + **leo thang 3 tầng prompt (6 góc kịch bản đa dạng)** để tránh lặp và giữ tỷ lệ đậu cao.
  - Tự khôi phục hàng đợi & **giữ lại các phân cảnh đã xong** nếu máy/server khởi động lại.
  - Hậu kỳ FFmpeg 1-pass tăng tốc GPU (`h264_nvenc` / `h264_amf` / fallback `libx264`): upscale `1080×1920`, chỉnh tốc độ giữ tông giọng (`playback_speed: 1.15`), chèn slide ảnh sản phẩm góc màn hình, thẻ bình luận TikTok (Postfully), phụ đề Karaoke ASS & dòng cảnh báo TPCN 2 dòng.
  - Đặt tên file xuất tự động theo chuẩn **`<idsanpham>_<nvX>_v<ver>.mp4`** (và `.srt` cùng tên).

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
├── requirements.txt            # Danh sách thư viện Python
├── SKILL.md                    # Runbook điều khiển dành cho AI Agent
├── core/
│   ├── config.py               # Cấu hình hệ thống, phát hiện GPU FFmpeg & Chrome
│   ├── store.py                # SQLite WAL lưu tài khoản, sản phẩm, nhân vật, job SLL
│   ├── muse_worker.py          # Multi-profile Chrome CDP worker, Keepalive 48h, hàng đợi slot
│   ├── orchestrator.py         # Điều phối Anchor Cache, 3-tier prompt, retry & naming <id>_<nv>_v<ver>
│   ├── post_processor.py       # FFmpeg 1-pass 1080p, playback_speed, slide góc, Postfully card, ASS karaoke
│   ├── product_crawler.py      # Crawl sản phẩm theo Product ID (SPAI Auto HTTP + Catalog + CDP fallback)
│   ├── template_registry.py    # Nạp 8 Video Templates, 16 ASS Subtitles, 252 OOTD, 24 Thumbnails
│   └── mcp_server.py           # JSON-RPC 2.0 MCP Server (21 tools + resources)
├── static/                     # Giao diện Web Dark Admin 7 tab (HTML/CSS/JS)
├── assets/characters/          # 9 ảnh chân dung KOC gốc (nv1..nv9)
├── templates/                  # Toàn bộ kho Template từ Skill-Video-Veo
├── data/
│   └── repo_research_catalog.json  # Catalog 221 sản phẩm đồng bộ sẵn (DB & video xuất bị gitignore)
└── tests/                      # Bộ kiểm thử E2E (pytest)
```

---

## 5. Chạy kiểm thử tự động
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
