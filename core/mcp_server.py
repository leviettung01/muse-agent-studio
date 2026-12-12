import json
import shutil
import time
from typing import Any

from .broll_researcher import allocate_broll_for_variants, list_broll_vault_summary, research_product_broll
from .config import MCP_AUDIT_FILE, OUTPUT_DIR, detect_gpu_encoder, load_settings
from .muse_worker import MUSE_POOL
from .orchestrator import ORCHESTRATOR
from .post_processor import apply_broll_overlay_to_video
from .product_crawler import crawl_product
from .store import STORE, parse_cookie_input
from .telegram_orchestrator import TELEGRAM_ORCHESTRATOR, analyze_incoming_routing
from .template_registry import REGISTRY
from .tiktok_api import (
    CHOCODE,
    KALO,
    crawl_to_both_warehouses,
    enrich_product_with_chocode,
    extract_no_watermark_url,
    extract_shop_anchors,
    get_chocode_status,
    get_kalodata_status,
    get_tiktok_api_summary,
    list_chocode_endpoints,
    push_to_web_vault,
    save_chocode_api_key,
    save_kalodata_token,
    scan_creator_top_videos_and_crawl,
)

MCP_PROTOCOL_VERSION = "2025-03-26"
SECRET_KEYS = {
    "cookies",
    "cookies_exp",
    "totp_secret",
    "api_key",
    "mcp_token",
    "password",
    "vbee_token",
    "muse2api_key",
    "kalodata_token",
    "chocode_api_key",
}


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items() if k not in SECRET_KEYS}
    if isinstance(obj, list):
        return [_sanitize(x) for x in obj]
    return obj


def _audit(tool_name: str, ok: bool, elapsed_ms: int, note: str = "") -> None:
    entry = {
        "ts": int(time.time()),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tool": tool_name,
        "ok": ok,
        "elapsed_ms": elapsed_ms,
        "note": note[:200],
    }
    try:
        with MCP_AUDIT_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def read_mcp_audit(limit: int = 50) -> list[dict[str, Any]]:
    if not MCP_AUDIT_FILE.is_file():
        return []
    lines = MCP_AUDIT_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()
    out = []
    for ln in lines[-limit:]:
        try:
            out.append(json.loads(ln))
        except Exception:
            pass
    return list(reversed(out))


MCP_TOOLS: list[dict[str, Any]] = [
    {"name": "muse_get_health", "description": "Kiểm tra sức khỏe hệ thống, số tài khoản Muse sống, GPU encoder và luồng đang chạy.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "muse_accounts_list", "description": "Liệt kê toàn bộ tài khoản Muse AI (đã ẩn cookie/bí mật), trạng thái hạn mức và proxy.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "muse_accounts_keepalive", "description": "Chạy giữ phiên (/api/session + wake VM) cho tất cả hoặc một tài khoản Muse.", "inputSchema": {"type": "object", "properties": {"account_id": {"type": "string"}, "force": {"type": "boolean"}}}},
    {"name": "muse_accounts_import_or_login", "description": "Nạp cookie tài khoản Muse mới, đồng bộ tài khoản cũ (import_legacy=true) hoặc chạy auto-login theo email.", "inputSchema": {"type": "object", "properties": {"import_legacy": {"type": "boolean"}, "label": {"type": "string"}, "cookie_header": {"type": "string"}, "proxy": {"type": "string"}}}},
    {"name": "muse_product_crawl", "description": "Tự động crawl thông tin & ảnh sản phẩm TikTok Shop theo Product ID (12-25 chữ số) hoặc URL (hỗ trợ SPAI Auto, ChoCode TikTok App API, Catalog, PDP Meta, Chrome CDP).", "inputSchema": {"type": "object", "required": ["product_input"], "properties": {"product_input": {"type": "string"}, "method": {"type": "string", "enum": ["auto", "spaiauto", "chocode", "catalog", "meta", "browser"]}, "force_refresh": {"type": "boolean"}}}},
    {"name": "muse_product_get", "description": "Đọc thông tin sản phẩm & đường dẫn ảnh đã crawl theo Product ID.", "inputSchema": {"type": "object", "required": ["product_id"], "properties": {"product_id": {"type": "string"}}}},
    {"name": "muse_products_list", "description": "Liệt kê tất cả sản phẩm đã lưu trong kho.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "muse_characters_list", "description": "Liệt kê kho nhân vật KOC có sẵn từ Skill-Video-Veo (nv1..nv9) và nhân vật tự tạo.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "muse_character_save", "description": "Tạo mới hoặc cập nhật hồ sơ nhân vật KOC (tên, ngoại hình, giọng đọc, ảnh tham chiếu).", "inputSchema": {"type": "object", "required": ["name"], "properties": {"id": {"type": "string"}, "name": {"type": "string"}, "gender": {"type": "string"}, "region": {"type": "string"}, "tone": {"type": "string"}, "appearance_en": {"type": "string"}, "voice_prompt_en": {"type": "string"}, "ref_images": {"type": "array", "items": {"type": "string"}}}}},
    {"name": "muse_character_generate_sheet", "description": "Dùng Muse AI tạo bảng nhân vật (Character Sheet) từ mô tả theo mẫu Character_Sheet_Templates.", "inputSchema": {"type": "object", "required": ["prompt"], "properties": {"character_id": {"type": "string"}, "template_id": {"type": "string"}, "prompt": {"type": "string"}, "ref_images": {"type": "array", "items": {"type": "string"}}}}},
    {"name": "muse_compose_anchor", "description": "Ghép ảnh gốc (Anchor Image) kết hợp Nhân vật KOC + Ảnh sản phẩm chuẩn bị cho các phân cảnh 10s.", "inputSchema": {"type": "object", "required": ["prompt"], "properties": {"prompt": {"type": "string"}, "character_id": {"type": "string"}, "product_id": {"type": "string"}, "ref_images": {"type": "array", "items": {"type": "string"}}, "aspect_ratio": {"type": "string"}}}},
    {"name": "muse_templates_list", "description": "Liệt kê các Video Template (#001..#008), Role Skills, Character Sheets, Thumbnails, Fashion Catalog, Workflows.", "inputSchema": {"type": "object", "properties": {"kind": {"type": "string", "enum": ["video", "role_skills", "character_sheets", "subtitles", "thumbnails", "fashion", "workflows", "all"]}}}},
    {"name": "muse_template_get_detail", "description": "Đọc trọn vẹn ROLE_SKILL.md, KICH_BAN.md, RENDER.md và template_config.json của một Video Template.", "inputSchema": {"type": "object", "required": ["template_id"], "properties": {"template_id": {"type": "string"}}}},
    {"name": "muse_job_create", "description": "Khởi tạo 1 job tạo video Muse AI đầy đủ (crawl SP -> Anchor -> N phân cảnh 10s -> FFmpeg 1080p + Sub + Ảnh góc).", "inputSchema": {"type": "object", "required": ["template_id"], "properties": {"job_name": {"type": "string"}, "template_id": {"type": "string"}, "product_id": {"type": "string"}, "character_id": {"type": "string"}, "continuity_mode": {"type": "string"}, "scenes": {"type": "array", "items": {"type": "object"}}, "post_production": {"type": "object"}, "webhook_url": {"type": "string"}}}},
    {"name": "muse_job_batch_create", "description": "Chạy SLL (hàng loạt) nhiều video song song trên nhiều tài khoản Muse AI.", "inputSchema": {"type": "object", "required": ["items"], "properties": {"batch_id": {"type": "string"}, "defaults": {"type": "object"}, "items": {"type": "array", "items": {"type": "object"}}}}},
    {"name": "muse_job_status", "description": "Xem tiến độ, trạng thái từng phân cảnh 10s và đường dẫn video Final 1080p của job.", "inputSchema": {"type": "object", "required": ["job_id"], "properties": {"job_id": {"type": "string"}}}},
    {"name": "muse_job_retry_scene", "description": "Render lại chỉ 1 hoặc vài phân cảnh bị lỗi mà không phải chạy lại cả video.", "inputSchema": {"type": "object", "required": ["job_id", "scene_numbers"], "properties": {"job_id": {"type": "string"}, "scene_numbers": {"type": "array", "items": {"type": "integer"}}, "override_prompts": {"type": "object"}}}},
    {"name": "muse_job_remux", "description": "Fast Remux (2 giây): Đổi kiểu phụ đề SUB-001..016, đổi bố cục ảnh góc, thẻ bình luận hoặc BGM không tốn credit Muse.", "inputSchema": {"type": "object", "required": ["job_id"], "properties": {"job_id": {"type": "string"}, "post_production": {"type": "object"}, "updated_scenes": {"type": "array", "items": {"type": "object"}}}}},
    {"name": "muse_job_stop", "description": "Dừng khẩn cấp một job đang chạy.", "inputSchema": {"type": "object", "required": ["job_id"], "properties": {"job_id": {"type": "string"}}}},
    {"name": "muse_thumbnail_generate", "description": "Sinh ảnh Thumbnail viral từ mẫu Thumbnail_Templates bằng Muse AI.", "inputSchema": {"type": "object", "required": ["prompt"], "properties": {"prompt": {"type": "string"}, "product_id": {"type": "string"}, "character_id": {"type": "string"}, "aspect_ratio": {"type": "string"}}}},
    {"name": "muse_subtitles_list", "description": "Liệt kê toàn bộ 16 mẫu phụ đề ASS Karaoke (SUB-001..SUB-016) kèm cấu hình màu và hiệu ứng.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "muse_broll_vault_list", "description": "Liệt kê kho B-Roll 3 tầng tái sử dụng cục bộ (data/broll_library: products, symptoms, ingredients).", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "muse_broll_research", "description": "Tìm & lọc B-Roll 3 tầng (Template 04) bằng ChoCode TikTok API (6-10 video, tải CDN 0 quota) + OpenCV YuNet lọc 0% mặt người khác & sạch Policy TikTok, tự chia timeline chống trùng cho 3-5 video.", "inputSchema": {"type": "object", "properties": {"product_id": {"type": "string"}, "product_name": {"type": "string"}, "symptom_queries": {"type": "array", "items": {"type": "string"}}, "ingredient_queries": {"type": "array", "items": {"type": "string"}}, "target_total_videos": {"type": "integer"}, "variant_count": {"type": "integer"}, "video_duration_sec": {"type": "number"}, "has_comment_card": {"type": "boolean"}, "beats_per_video": {"type": "integer"}, "force_refresh": {"type": "boolean"}}}},
    {"name": "muse_broll_apply", "description": "Ghép lớp phủ B-Roll 3 tầng bo góc viền trắng lên video MP4 có sẵn (Fast Remux không tốn credit Muse), tự đo vị trí cằm KOC bằng OpenCV để TUYỆT ĐỐI không che mặt nhân vật đang nói.", "inputSchema": {"type": "object", "required": ["base_video_path", "overlays"], "properties": {"base_video_path": {"type": "string"}, "output_mp4": {"type": "string"}, "character_id": {"type": "string"}, "overlays": {"type": "array", "items": {"type": "object"}}, "has_subtitles": {"type": "boolean"}, "has_comment_card": {"type": "boolean"}, "avoid_speaker_face": {"type": "boolean"}, "subtitle": {"type": "object"}}}},
    # --- Integrated TikTok & TikTok Shop Dual-Platform API (KaloData + ChoCode 145 Endpoints) ---
    {
        "name": "kalodata_ask",
        "description": "Phân tích thị trường TikTok Shop (sản phẩm thắng, shop, creator, video, livestream, tỷ lệ đơn/video, ads ROAS) qua KaloData KaloPilot AI và chờ báo cáo Markdown hoàn chỉnh. Tự động hỗ trợ giới hạn gói Trial (1 category, <=10 dòng).",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string", "description": "Câu hỏi phân tích thị trường/sản phẩm bằng tiếng Việt hoặc tiếng Anh."},
                "task_id": {"type": "string", "description": "task_id trước đó để hỏi nối tiếp multi-turn giữ nguyên ngữ cảnh."},
                "trial_mode": {"type": "boolean", "default": True, "description": "Bật mặc định để an toàn với gói Dùng thử (1 category_id, limit <= 10)."},
                "max_wait_seconds": {"type": "number", "default": 180, "description": "Thời gian chờ tối đa (giây)."},
            },
        },
    },
    {
        "name": "kalodata_submit",
        "description": "Gửi câu hỏi phân tích KaloData bất đồng bộ và nhận ngay task_id (không cần chờ). Dùng kèm kalodata_get_result.",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string"},
                "task_id": {"type": "string"},
                "trial_mode": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "kalodata_get_result",
        "description": "Kiểm tra hoặc chờ kết quả báo cáo KaloData theo task_id (bỏ trống để lấy task_id gần nhất).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
                "wait_until_done": {"type": "boolean", "default": True},
                "max_wait_seconds": {"type": "number", "default": 120},
            },
        },
    },
    {
        "name": "kalodata_token_status",
        "description": "Kiểm tra trạng thái KaloData Bearer Token hoặc cập nhật nóng mã 64 ký tự hex mới (đồng bộ settings + ~/.kalopilot/token).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "new_token": {"type": "string", "description": "Mã KaloData Bearer Token mới (64 ký tự hex)."},
            },
        },
    },
    {
        "name": "chocode_creator",
        "description": "Quét hồ sơ Creator TikTok, danh sách video gắn giỏ hàng mới nhất hoặc thống kê GMV Affiliate theo @username qua ChoCode TikTok App API.",
        "inputSchema": {
            "type": "object",
            "required": ["username"],
            "properties": {
                "username": {"type": "string"},
                "mode": {"type": "string", "enum": ["profile", "videos", "affiliate"], "default": "profile"},
                "limit": {"type": "number", "default": 20},
                "since": {"type": "number"},
            },
        },
    },
    {
        "name": "chocode_video",
        "description": "Tra cứu link không logo, chi tiết video + sản phẩm gắn giỏ, batch nhiều aweme_id, bình luận, hoặc tải thẳng file MP4 gốc không watermark về ổ cứng.",
        "inputSchema": {
            "type": "object",
            "required": ["aweme_id"],
            "properties": {
                "action": {"type": "string", "enum": ["play_url", "detail", "batch", "comments", "download"], "default": "play_url"},
                "aweme_id": {"type": "string", "description": "aweme_id hoặc URL video TikTok (hoặc danh sách cách nhau dấu phẩy khi action='batch')."},
                "save_mp4_to": {"type": "string", "description": "Đường dẫn lưu file .mp4 khi action='download' (bỏ trống sẽ lưu vào data/research_downloads/)."},
                "count": {"type": "number", "default": 20},
                "cursor": {"type": "number", "default": 0},
            },
        },
    },
    {
        "name": "chocode_shop_product",
        "description": "Truy xuất thời gian thực từ TikTok App: hoa hồng Affiliate, chi tiết PDP, phân loại SKU & giá, đánh giá khách mua (reviews), video KOL gắn giỏ, link chia sẻ theo product_id.",
        "inputSchema": {
            "type": "object",
            "required": ["product_id"],
            "properties": {
                "action": {"type": "string", "enum": ["affiliate_info", "detail", "skus", "reviews", "affiliate_videos", "share_link"], "default": "affiliate_info"},
                "product_id": {"type": "string"},
                "seller_id": {"type": "string"},
                "aweme_id": {"type": "string"},
                "keyword": {"type": "string"},
                "count": {"type": "number", "default": 20},
            },
        },
    },
    {
        "name": "chocode_search",
        "description": "Tìm kiếm thời gian thực trên TikTok: sản phẩm Shop, sản phẩm Affiliate, video gắn giỏ, KOL Affiliate, video chung, người dùng hoặc phòng Live.",
        "inputSchema": {
            "type": "object",
            "required": ["keyword"],
            "properties": {
                "type": {
                    "type": "string",
                    "enum": ["shop_products", "affiliate_products", "affiliate_videos", "affiliate_creators", "videos", "general", "users", "live"],
                    "default": "shop_products",
                },
                "keyword": {"type": "string"},
                "count": {"type": "number", "default": 20},
                "offset": {"type": "number", "default": 0},
            },
        },
    },
    {
        "name": "chocode_call_api",
        "description": "Gọi trực tiếp BẤT KỲ endpoint nào trong 145 endpoints ChoCode TikTok App API (/v1/tiktok/<method>), tự nhận diện GET/POST theo OpenAPI.",
        "inputSchema": {
            "type": "object",
            "required": ["endpoint"],
            "properties": {
                "endpoint": {"type": "string"},
                "method": {"type": "string", "enum": ["AUTO", "GET", "POST"], "default": "AUTO"},
                "params": {"type": "object"},
                "body": {"type": "object"},
            },
        },
    },
    {
        "name": "chocode_list_endpoints",
        "description": "Tra cứu offline toàn bộ 145 endpoints ChoCode & schema OpenAPI theo tag/từ khóa (tốn 0 quota).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tag": {"type": "string"},
                "keyword": {"type": "string"},
                "endpoint": {"type": "string"},
            },
        },
    },
    {
        "name": "chocode_key_status",
        "description": "Kiểm tra trạng thái ChoCode X-API-Key, kết nối /health và quota còn lại, hoặc cập nhật nóng X-API-Key mới.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "new_api_key": {"type": "string", "description": "Khóa ChoCode X-API-Key mới (tk_live_...)."},
            },
        },
    },
    {
        "name": "tiktok_enrich_product",
        "description": "Quy trình hợp nhất 2 nền tảng: Đào sâu product_id qua ChoCode (Affiliate + SKU + Video KOL + tùy chọn PDP/Reviews/Tải MP4 không logo) và tùy chọn lưu thẳng vào kho sản phẩm Muse Studio sẵn sàng tạo video.",
        "inputSchema": {
            "type": "object",
            "required": ["product_id"],
            "properties": {
                "product_id": {"type": "string"},
                "seller_id": {"type": "string"},
                "keyword": {"type": "string"},
                "include_detail": {"type": "boolean", "default": False},
                "include_reviews": {"type": "boolean", "default": False},
                "video_count": {"type": "number", "default": 10},
                "download_videos": {"type": "boolean", "default": False},
                "max_downloads": {"type": "number", "default": 3},
                "save_to_warehouse": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "tiktok_scan_creator_and_crawl",
        "description": "Quét top N video mới & nhiều view nhất của kênh @username trong N ngày qua, trích xuất link sản phẩm & Product ID gắn giỏ, tự động crawl về CẢ 2 KHO (kho Muse Studio local + kho Web tt.leviettung01.workers.dev) và trả danh sách Product ID sẵn sàng tạo video.",
        "inputSchema": {
            "type": "object",
            "required": ["username"],
            "properties": {
                "username": {"type": "string", "description": "TikTok @username, VD: daumegym31"},
                "limit": {"type": "number", "default": 20},
                "days": {"type": "number", "default": 7, "description": "Số ngày gần nhất (7 = tuần qua, 0 = không giới hạn)."},
                "sort_by": {"type": "string", "enum": ["views", "newest"], "default": "views"},
                "crawl_local": {"type": "boolean", "default": True},
                "sync_web": {"type": "boolean", "default": True},
                "capture_url": {"type": "string", "description": "Tùy chọn URL webhook kho Web (mặc định dùng URL đã cấu hình trong settings)."},
            },
        },
    },
    {
        "name": "tiktok_push_web_vault",
        "description": "Đẩy 1 hoặc nhiều Product ID / URL TikTok lên kho Web (VD: https://tt.leviettung01.workers.dev/c/...) và tùy chọn crawl đồng thời về kho local Muse Studio.",
        "inputSchema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "items": {"type": "array", "items": {"type": "string"}, "description": "Danh sách Product ID hoặc URL TikTok Shop."},
                "crawl_local": {"type": "boolean", "default": True},
                "capture_url": {"type": "string"},
            },
        },
    },
    {
        "name": "telegram_tasks_list",
        "description": "Xem trạng thái các Subagent chạy song song (Research Subagent & Render Subagent) và danh sách tác vụ Telegram gần nhất kèm mã RES-xxx / RND-xxx.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "number", "default": 20},
            },
        },
    },
    {
        "name": "telegram_dispatch_command",
        "description": "Phân tách nhiều lệnh trong 1 câu, nhận diện chính xác ngữ cảnh Telegram Reply (reply_to_message_id) và định tuyến song song sang Research Subagent hoặc Render Subagent.",
        "inputSchema": {
            "type": "object",
            "required": ["text"],
            "properties": {
                "text": {"type": "string", "description": "Nội dung câu lệnh tiếng Việt hoặc lệnh / (hỗ trợ nhiều tác vụ cùng lúc)."},
                "reply_to_message_id": {"type": "number", "description": "Telegram message_id đang được reply để tự động khớp đúng tác vụ & subagent."},
                "reply_text": {"type": "string", "description": "Tùy chọn nội dung tin nhắn được reply."},
                "send_tg": {"type": "boolean", "default": True, "description": "Gửi kết quả & video hoàn thiện về Telegram."},
                "run_async": {"type": "boolean", "default": True, "description": "Chạy nền song song không chặn."},
                "dry_run": {"type": "boolean", "default": False, "description": "Chỉ phân tích định tuyến subagent & reply context mà chưa thực thi."},
            },
        },
    },
]


def _dispatch_tool(name: str, args: dict[str, Any]) -> Any:
    if name == "muse_get_health":
        accs = STORE.list_accounts(include_secrets=False)
        du = shutil.disk_usage(OUTPUT_DIR)
        return {
            "status": "ok",
            "accounts_total": len(accs),
            "accounts_live": sum(1 for a in accs if a["enabled"] and a["ok"] is not False and a["has_session"]),
            "characters_count": len(STORE.list_characters()),
            "products_count": len(STORE.list_products()),
            "templates": REGISTRY.summary_counts(),
            "tiktok_api": get_tiktok_api_summary(),
            "gpu_encoder": detect_gpu_encoder(),
            "disk_free_gb": round(du.free / (1024**3), 1),
            **ORCHESTRATOR.get_runtime_stats(),
        }
    if name == "muse_accounts_list":
        return {"accounts": STORE.list_accounts(include_secrets=False)}
    if name == "muse_accounts_keepalive":
        aid = args.get("account_id")
        return MUSE_POOL.keepalive_account(aid) if aid else MUSE_POOL.keepalive_all(force=bool(args.get("force", True)))
    if name == "muse_accounts_import_or_login":
        if args.get("import_legacy"):
            return STORE.import_legacy_accounts_and_proxies()
        ck, cexp = parse_cookie_input(cookie_header=args.get("cookie_header"))
        if not ck:
            raise ValueError("Cần truyền import_legacy=true hoặc cookie_header hợp lệ.")
        return STORE.upsert_account(label=args.get("label") or "Agent Account", cookies=ck, cookies_exp=cexp, proxy=args.get("proxy", ""))
    if name == "muse_product_crawl":
        return crawl_product(args["product_input"], method=args.get("method", "auto"), force_refresh=bool(args.get("force_refresh", False)))
    if name == "muse_product_get":
        p = STORE.get_product(str(args["product_id"]))
        if not p:
            raise ValueError(f"Chưa có sản phẩm ID {args['product_id']}. Hãy gọi muse_product_crawl trước.")
        return p
    if name == "muse_products_list":
        return {"products": STORE.list_products()}
    if name == "muse_characters_list":
        return {"characters": STORE.list_characters()}
    if name == "muse_character_save":
        return STORE.upsert_character(args)
    if name == "muse_character_generate_sheet":
        refs = list(args.get("ref_images") or [])
        if args.get("character_id"):
            ch = STORE.get_character(args["character_id"])
            if ch:
                refs = list(ch.get("ref_images") or []) + refs
        return MUSE_POOL.generate("image", args["prompt"], ref_images=refs[:3], aspect_ratio="16:9")
    if name == "muse_compose_anchor":
        refs = list(args.get("ref_images") or [])
        if args.get("character_id"):
            ch = STORE.get_character(args["character_id"])
            if ch and ch.get("ref_images"):
                refs.append(ch["ref_images"][0])
        if args.get("product_id"):
            pr = STORE.get_product(str(args["product_id"]))
            if pr and pr.get("images"):
                refs.extend(pr["images"][:2])
        return MUSE_POOL.generate("image", args["prompt"], ref_images=refs[:3], aspect_ratio=args.get("aspect_ratio", "9:16"))
    if name == "muse_templates_list":
        k = args.get("kind", "video")
        if k == "video":
            return {"video_templates": REGISTRY.list_video_templates()}
        if k == "role_skills":
            return {"role_skills": REGISTRY.list_role_skills()}
        if k == "character_sheets":
            return {"character_sheets": REGISTRY.list_character_sheets()}
        if k == "subtitles":
            return REGISTRY.list_subtitles()
        if k == "thumbnails":
            return REGISTRY.list_thumbnails()
        if k == "fashion":
            return REGISTRY.list_fashion_catalog(limit=30)
        if k == "workflows":
            return {"workflows": REGISTRY.list_saved_workflows()}
        return {"counts": REGISTRY.summary_counts(), "video_templates": REGISTRY.list_video_templates()}
    if name == "muse_template_get_detail":
        d = REGISTRY.get_video_template_detail(args["template_id"])
        if not d:
            raise ValueError(f"Không tìm thấy template {args['template_id']}")
        return d
    if name == "muse_job_create":
        return ORCHESTRATOR.submit_job(args, run_async=True)
    if name == "muse_job_batch_create":
        return ORCHESTRATOR.submit_batch(args, run_async=True)
    if name == "muse_job_status":
        j = STORE.get_job(args["job_id"])
        if not j:
            raise ValueError(f"Không tìm thấy job {args['job_id']}")
        return j
    if name == "muse_job_retry_scene":
        return ORCHESTRATOR.retry_scenes(args["job_id"], args["scene_numbers"], args.get("override_prompts"))
    if name == "muse_job_remux":
        return ORCHESTRATOR.remux_job(args["job_id"], args.get("post_production"), args.get("updated_scenes"))
    if name == "muse_job_stop":
        return ORCHESTRATOR.stop_job(args["job_id"])
    if name == "muse_thumbnail_generate":
        refs = []
        if args.get("character_id"):
            ch = STORE.get_character(args["character_id"])
            if ch and ch.get("ref_images"):
                refs.append(ch["ref_images"][0])
        if args.get("product_id"):
            pr = STORE.get_product(str(args["product_id"]))
            if pr and pr.get("images"):
                refs.append(pr["images"][0])
        return MUSE_POOL.generate("image", args["prompt"], ref_images=refs[:3], aspect_ratio=args.get("aspect_ratio", "9:16"))
    if name == "muse_subtitles_list":
        return REGISTRY.list_subtitles()
    if name == "muse_broll_vault_list":
        return list_broll_vault_summary()
    if name == "muse_broll_research":
        pid = str(args.get("product_id") or "").strip()
        pname = str(args.get("product_name") or "").strip()
        prod = STORE.get_product(pid) if pid else None
        if prod and not pname:
            pname = str(prod.get("title") or "")
        res = research_product_broll(
            product_id=pid,
            product_name=pname,
            symptom_queries=args.get("symptom_queries") or [],
            ingredient_queries=args.get("ingredient_queries") or [],
            product_images=list(args.get("product_images") or (prod or {}).get("images") or []),
            target_total_videos=int(args.get("target_total_videos") or 8),
            force_refresh=bool(args.get("force_refresh", False)),
        )
        res["variant_plans"] = allocate_broll_for_variants(
            segments=res.get("segments") or [],
            variant_count=int(args.get("variant_count") or 3),
            video_duration_sec=float(args.get("video_duration_sec") or 34.0),
            has_comment_card=bool(args.get("has_comment_card", False)),
            beats_per_video=int(args.get("beats_per_video") or 7),
            pdp_image_segments=res.get("pdp_image_segments") or [],
        )
        return res
    if name == "muse_broll_apply":
        base_v = str(args["base_video_path"])
        out_v = str(args.get("output_mp4") or "")
        if not out_v:
            import pathlib as _pl
            bp = _pl.Path(base_v)
            out_v = str(bp.with_name(f"{bp.stem}_overlay{bp.suffix}"))
        return apply_broll_overlay_to_video(
            base_video_path=base_v,
            output_mp4=out_v,
            overlays=args["overlays"],
            character_id=str(args.get("character_id") or ""),
            has_subtitles=bool(args.get("has_subtitles", True)),
            has_comment_card=bool(args.get("has_comment_card", False)),
            avoid_speaker_face=bool(args.get("avoid_speaker_face", True)),
            subtitle_cfg=args.get("subtitle"),
        )

    # --- Integrated KaloData Tools ---
    if name == "kalodata_token_status":
        new_tok = str(args.get("new_token") or "").strip()
        if new_tok:
            return save_kalodata_token(new_tok)
        return get_kalodata_status()
    if name == "kalodata_submit":
        trial_mode = bool(args.get("trial_mode", True))
        sub = KALO.submit_query(str(args["query"]), task_id=args.get("task_id"), trial_mode=trial_mode)
        STORE.save_research_item(
            {
                "platform": "kalodata",
                "action": "submit",
                "query": str(args["query"]),
                "task_id": sub["task_id"],
                "status": sub.get("status", "submitted"),
                "summary": "Đang chờ KaloPilot xử lý...",
                "payload": {"task_id": sub["task_id"], "status": sub.get("status")},
            }
        )
        return {
            "task_id": sub["task_id"],
            "status": sub["status"],
            "next_step": "Gọi kalodata_get_result với task_id này để nhận báo cáo Markdown.",
        }
    if name == "kalodata_get_result":
        wait_done = bool(args.get("wait_until_done", True))
        max_wait = max(5.0, float(args.get("max_wait_seconds") or 120))
        res = (
            KALO.wait_for_result(args.get("task_id"), initial_delay_sec=0.0, poll_interval_sec=10.0, max_wait_sec=max_wait)
            if wait_done
            else KALO.get_result(args.get("task_id"))
        )
        clean_res = {k: v for k, v in res.items() if k != "raw"}
        prev = STORE.get_research_by_task_id(res["task_id"])
        STORE.save_research_item(
            {
                "id": prev["id"] if prev else "",
                "platform": "kalodata",
                "action": "ask",
                "query": prev["query"] if prev else f"task_id={res['task_id']}",
                "task_id": res["task_id"],
                "status": res.get("status", "completed"),
                "summary": (res.get("markdown") or "")[:360],
                "payload": clean_res,
                "meta_info": f"credits={res.get('credits_consumed')}" if res.get("credits_consumed") is not None else "",
            }
        )
        return clean_res
    if name == "kalodata_ask":
        trial_mode = bool(args.get("trial_mode", True))
        max_wait = max(15.0, float(args.get("max_wait_seconds") or 180))
        res = KALO.ask(
            str(args["query"]),
            task_id=args.get("task_id"),
            trial_mode=trial_mode,
            auto_fallback_trial=True,
            max_wait_sec=max_wait,
        )
        clean_res = {k: v for k, v in res.items() if k != "raw"}
        STORE.save_research_item(
            {
                "platform": "kalodata",
                "action": "ask",
                "query": str(args["query"]),
                "task_id": res.get("task_id", ""),
                "status": res.get("status", "completed"),
                "summary": (res.get("markdown") or "")[:360],
                "payload": clean_res,
                "meta_info": f"credits={res.get('credits_consumed')}" if res.get("credits_consumed") is not None else "",
            }
        )
        return clean_res

    # --- Integrated ChoCode TikTok App API Tools (145 Endpoints) ---
    if name == "chocode_key_status":
        new_key = str(args.get("new_api_key") or "").strip()
        if new_key:
            return save_chocode_api_key(new_key)
        return get_chocode_status(check_health=True)
    if name == "chocode_list_endpoints":
        return list_chocode_endpoints(
            tag=args.get("tag"),
            keyword=args.get("keyword"),
            endpoint=args.get("endpoint"),
        )
    if name == "chocode_creator":
        mode = str(args.get("mode") or "profile")
        username = str(args["username"])
        if mode == "videos":
            data = CHOCODE.get_creator_videos(username, limit=int(args.get("limit") or 20), since=args.get("since"))
        elif mode == "affiliate":
            data = CHOCODE.get_creator_affiliate_profile(username)
        else:
            data = CHOCODE.get_creator_profile(username)
        return {"quota_remaining": CHOCODE.last_quota_remaining, "mode": mode, "username": username.lstrip("@"), "data": data}
    if name == "chocode_video":
        action = str(args.get("action") or "play_url")
        aid = str(args["aweme_id"])
        if action == "download":
            return CHOCODE.download_video_no_watermark(aid, output_path=args.get("save_mp4_to") or None)
        if action == "detail":
            data = CHOCODE.get_video_detail(aid)
            aw = data.get("aweme_detail") if isinstance(data.get("aweme_detail"), dict) else data
            return {
                "quota_remaining": CHOCODE.last_quota_remaining,
                "no_watermark_url": extract_no_watermark_url(data),
                "attached_products": extract_shop_anchors(aw),
                "data": data,
            }
        if action == "batch":
            data = CHOCODE.get_video_batch(aid)
            details = data.get("aweme_details") or []
            summary = [
                {
                    "aweme_id": aw.get("id") or aw.get("aweme_id"),
                    "desc": aw.get("desc"),
                    "create_time": aw.get("create_time"),
                    "stats": aw.get("statistics") or aw.get("stats"),
                    "no_watermark_url": extract_no_watermark_url(aw),
                    "attached_products": extract_shop_anchors(aw),
                }
                for aw in details
                if isinstance(aw, dict)
            ]
            return {"quota_remaining": CHOCODE.last_quota_remaining, "count": len(summary), "videos": summary}
        if action == "comments":
            data = CHOCODE.get_video_comments(aid, cursor=int(args.get("cursor") or 0), count=int(args.get("count") or 20))
            return {"quota_remaining": CHOCODE.last_quota_remaining, "data": data}
        data = CHOCODE.get_video_play_url(aid)
        return {"quota_remaining": CHOCODE.last_quota_remaining, "no_watermark_url": extract_no_watermark_url(data), "data": data}
    if name == "chocode_shop_product":
        action = str(args.get("action") or "affiliate_info")
        pid = str(args["product_id"])
        sid = args.get("seller_id")
        awid = args.get("aweme_id")
        cnt = int(args.get("count") or 20)
        if action == "detail":
            data = CHOCODE.get_product_detail(pid, seller_id=sid, aweme_id=awid)
        elif action == "skus":
            data = CHOCODE.get_product_skus(pid, seller_id=sid, aweme_id=awid)
        elif action == "reviews":
            data = CHOCODE.get_product_reviews(pid, seller_id=sid, size=cnt)
        elif action == "affiliate_videos":
            data = CHOCODE.get_product_affiliate_videos(pid, seller_id=sid, keyword=args.get("keyword"), count=cnt)
        elif action == "share_link":
            data = CHOCODE.get_affiliate_share_link(pid, seller_id=sid, aweme_id=awid)
        else:
            data = CHOCODE.get_product_affiliate_info(pid, seller_id=sid, aweme_id=awid)
        return {"quota_remaining": CHOCODE.last_quota_remaining, "product_id": pid, "action": action, "data": data}
    if name == "chocode_search":
        stype = str(args.get("type") or "shop_products")
        kw = str(args["keyword"])
        cnt = int(args.get("count") or 20)
        off = int(args.get("offset") or 0)
        if stype == "affiliate_products":
            data = CHOCODE.search_affiliate_products(kw, count=cnt)
        elif stype == "affiliate_videos":
            data = CHOCODE.search_affiliate_videos(kw, count=cnt)
        elif stype == "affiliate_creators":
            data = CHOCODE.search_affiliate_creators(kw, count=cnt)
        elif stype == "videos":
            data = CHOCODE.search_videos(kw, count=cnt, offset=off)
        elif stype == "general":
            data = CHOCODE.search_general(kw, count=cnt, offset=off)
        elif stype == "users":
            data = CHOCODE.search_users(kw, count=cnt, cursor=off)
        elif stype == "live":
            data = CHOCODE.search_live(kw, count=cnt, offset=off)
        else:
            data = CHOCODE.search_shop_products(kw, count=cnt)
        return {"quota_remaining": CHOCODE.last_quota_remaining, "type": stype, "keyword": kw, "data": data}
    if name == "chocode_call_api":
        data = CHOCODE.call(
            str(args["endpoint"]),
            method=str(args.get("method") or "AUTO"),
            params=args.get("params"),
            body=args.get("body"),
        )
        return {"quota_remaining": CHOCODE.last_quota_remaining, "endpoint": args["endpoint"], "data": data}
    if name == "tiktok_enrich_product":
        enriched = enrich_product_with_chocode(
            product_id=str(args["product_id"]),
            seller_id=args.get("seller_id"),
            keyword=args.get("keyword"),
            include_detail=bool(args.get("include_detail", False)),
            include_reviews=bool(args.get("include_reviews", False)),
            video_count=int(args.get("video_count") or 10),
            download_videos=bool(args.get("download_videos", False)),
            max_downloads=int(args.get("max_downloads") or 3),
        )
        if args.get("save_to_warehouse"):
            try:
                enriched["warehouse_product"] = crawl_product(str(args["product_id"]), method="auto")
            except Exception as exc:
                enriched["warehouse_error"] = str(exc)
        return enriched
    if name == "tiktok_scan_creator_and_crawl":
        days_arg = args.get("days", 7)
        days_val = int(days_arg) if (days_arg is not None and int(days_arg) > 0) else None
        return scan_creator_top_videos_and_crawl(
            username=str(args["username"]),
            limit=int(args.get("limit") or 20),
            days=days_val,
            sort_by=str(args.get("sort_by") or "views"),
            crawl_local=bool(args.get("crawl_local", True)),
            sync_web=bool(args.get("sync_web", True)),
            capture_url=args.get("capture_url") or None,
        )
    if name == "tiktok_push_web_vault":
        items = [str(x).strip() for x in (args.get("items") or []) if str(x).strip()]
        crawl_local = bool(args.get("crawl_local", True))
        cap_url = args.get("capture_url") or None
        if crawl_local:
            results = [crawl_to_both_warehouses(it, capture_url=cap_url, crawl_local=True, sync_web=True) for it in items]
        else:
            results = [{"input": it, **push_to_web_vault(it, capture_url=cap_url)} for it in items]
        return {"ok": True, "count": len(results), "results": results}
    if name == "telegram_tasks_list":
        return TELEGRAM_ORCHESTRATOR.get_dashboard(limit=int(args.get("limit") or 20))
    if name == "telegram_dispatch_command":
        reply_to = None
        if args.get("reply_to_message_id") or args.get("reply_text"):
            reply_to = {
                "message_id": int(args.get("reply_to_message_id") or 0),
                "text": str(args.get("reply_text") or ""),
            }
        if args.get("dry_run"):
            return {"ok": True, "routing": analyze_incoming_routing(str(args["text"]), reply_to)}
        return TELEGRAM_ORCHESTRATOR.submit_incoming_message(
            {"text": str(args["text"]), "reply_to": reply_to},
            send_tg=bool(args.get("send_tg", True)),
            run_async=bool(args.get("run_async", True)),
        )

    raise ValueError(f"Công cụ MCP không tồn tại: {name}")


def handle_mcp_rpc(body: dict[str, Any]) -> dict[str, Any] | None:
    req_id = body.get("id")
    method = str(body.get("method") or "")
    params = body.get("params") or {}

    if method == "notifications/initialized":
        return None

    def ok(result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        return ok(
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False}, "prompts": {"listChanged": False}},
                "serverInfo": {"name": "muse-agent-studio", "version": "1.0.0"},
            }
        )
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": MCP_TOOLS})
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        t0 = time.time()
        try:
            res = _sanitize(_dispatch_tool(tname, targs))
            _audit(tname, True, int((time.time() - t0) * 1000))
            txt = json.dumps(res, ensure_ascii=False, indent=2)
            if len(txt) > 120_000:
                txt = txt[:120_000] + f"\n... [truncated {len(txt) - 120_000} chars]"
            return ok({"content": [{"type": "text", "text": txt}], "isError": False})
        except Exception as exc:
            _audit(tname, False, int((time.time() - t0) * 1000), str(exc))
            return ok({"content": [{"type": "text", "text": f"Lỗi: {exc}"}], "isError": True})
    if method == "resources/list":
        return ok(
            {
                "resources": [
                    {"uri": "muse://health", "name": "Trạng thái Muse Agent Studio", "mimeType": "application/json"},
                    {"uri": "muse://characters", "name": "Kho nhân vật KOC (nv1..nv9)", "mimeType": "application/json"},
                    {"uri": "muse://templates", "name": "Kho Video Template Skill-Video-Veo", "mimeType": "application/json"},
                    {"uri": "muse://tiktok-api/endpoints", "name": "Danh mục 145 Endpoints ChoCode TikTok App API", "mimeType": "application/json"},
                ]
            }
        )
    if method == "resources/read":
        uri = str(params.get("uri") or "")
        if uri == "muse://health":
            payload = _dispatch_tool("muse_get_health", {})
        elif uri == "muse://characters":
            payload = _dispatch_tool("muse_characters_list", {})
        elif uri == "muse://templates":
            payload = _dispatch_tool("muse_templates_list", {"kind": "all"})
        elif uri == "muse://tiktok-api/endpoints":
            payload = list_chocode_endpoints()
        else:
            return err(-32602, f"Resource không tồn tại: {uri}")
        return ok({"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(_sanitize(payload), ensure_ascii=False)}]})
    if method == "prompts/list":
        return ok(
            {
                "prompts": [
                    {
                        "name": "muse_make_product_video",
                        "description": "Quy trình chuẩn cho AI Agent tạo video TikTok Affiliate Muse AI từ Product ID + Template + KOC.",
                        "arguments": [
                            {"name": "product_id", "description": "Product ID TikTok Shop", "required": True},
                            {"name": "template_id", "description": "Mã template (#001..#008)", "required": False},
                            {"name": "character_id", "description": "Mã nhân vật (nv1..nv9)", "required": False},
                        ],
                    },
                    {
                        "name": "muse_research_to_video",
                        "description": "Quy trình khép kín 2 nền tảng: Lọc sản phẩm thắng trên KaloData -> Soi SKU/Hoa hồng/Review/Video mẫu bằng ChoCode -> Crawl SP -> Sản xuất video Muse AI.",
                        "arguments": [
                            {"name": "niche", "description": "Ngành hàng / từ khóa nghiên cứu (VD: Sức khỏe > Thực phẩm bổ sung)", "required": True},
                            {"name": "template_id", "description": "Mã template video Muse AI", "required": False},
                            {"name": "character_id", "description": "Mã nhân vật KOC (nv1..nv9)", "required": False},
                        ],
                    },
                ]
            }
        )
    if method == "prompts/get":
        if params.get("name") == "muse_make_product_video":
            a = params.get("arguments") or {}
            pid = a.get("product_id", "<PRODUCT_ID>")
            tid = a.get("template_id", "001_nha_xuong")
            cid = a.get("character_id", "nv4")
            text = (
                f"Hãy thực hiện tuần tự qua MCP Muse Agent Studio cho sản phẩm {pid}:\n"
                f"1) Gọi muse_product_crawl(product_input='{pid}').\n"
                f"2) Gọi muse_template_get_detail(template_id='{tid}') và muse_characters_list() để lấy đúng văn phong & giọng đọc nhân vật {cid}.\n"
                f"3) Viết kịch bản chia phân cảnh 10s (mỗi cảnh [0.0-3.5s]/[3.5-7.0s]/[7.0-10.0s], tiền tố [PRODUCTION_CONTEXT], CLEAN FRAME không chữ dính trong video).\n"
                f"4) Gọi muse_job_create với template_id='{tid}', product_id='{pid}', character_id='{cid}' cùng scenes và post_production.\n"
                f"5) Theo dõi muse_job_status cho tới khi completed và báo đường dẫn Final 1080p."
            )
            return ok({"messages": [{"role": "user", "content": {"type": "text", "text": text}}]})
        if params.get("name") == "muse_research_to_video":
            a = params.get("arguments") or {}
            niche = a.get("niche", "Sức khỏe > Thực phẩm bổ sung")
            tid = a.get("template_id", "007_suc_khoe_tpcn")
            cid = a.get("character_id", "nv4")
            text = (
                f"Thực hiện quy trình khép kín Research -> Sản xuất Video cho ngành '{niche}':\n"
                f"1) Gọi kalodata_ask(query='Trong ngành {niche} tại Việt Nam 7 ngày qua, tìm sản phẩm lượt bán < 5000, tỷ lệ đơn/video > 3, có chạy Ads', trial_mode=true) để lọc danh sách product_id tiềm năng.\n"
                f"2) Với product_id tiềm năng nhất, gọi tiktok_enrich_product(product_id='<PID>', include_reviews=true, download_videos=true, max_downloads=2, save_to_warehouse=true) để kiểm tra hoa hồng Affiliate, SKU, review khen/chê thật từ khách mua và tự lưu vào kho sản phẩm.\n"
                f"3) Dùng nỗi đau thực tế từ review khách mua + template '{tid}' + KOC '{cid}' để tạo kịch bản và gọi muse_job_create."
            )
            return ok({"messages": [{"role": "user", "content": {"type": "text", "text": text}}]})
        return err(-32602, "Prompt không tồn tại.")

    return err(-32601, f"Phương thức không hỗ trợ: {method}")
