import json
import shutil
import time
from typing import Any

from .config import MCP_AUDIT_FILE, OUTPUT_DIR, detect_gpu_encoder, load_settings
from .muse_worker import MUSE_POOL
from .orchestrator import ORCHESTRATOR
from .product_crawler import crawl_product
from .store import STORE, parse_cookie_input
from .template_registry import REGISTRY

MCP_PROTOCOL_VERSION = "2025-03-26"
SECRET_KEYS = {"cookies", "cookies_exp", "totp_secret", "api_key", "mcp_token", "password", "vbee_token", "muse2api_key"}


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
    {"name": "muse_product_crawl", "description": "Tự động crawl thông tin & ảnh sản phẩm TikTok Shop theo Product ID (12-25 chữ số) hoặc URL.", "inputSchema": {"type": "object", "required": ["product_input"], "properties": {"product_input": {"type": "string"}, "method": {"type": "string", "enum": ["auto", "spaiauto", "meta", "browser"]}, "force_refresh": {"type": "boolean"}}}},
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
            return ok({"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}], "isError": False})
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
                    }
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
        return err(-32602, "Prompt không tồn tại.")

    return err(-32601, f"Phương thức không hỗ trợ: {method}")
