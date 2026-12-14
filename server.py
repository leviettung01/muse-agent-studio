import asyncio
import json
import os
import pathlib
import re
import secrets
import shutil
import threading
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import Body, Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from core.config import (
    ASSETS_DIR,
    CHARACTERS_ASSET_DIR,
    DATA_DIR,
    HOST,
    MEDIA_DIR,
    OUTPUT_DIR,
    PORT,
    PROFILES_DIR,
    PROJECTS_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    detect_gpu_encoder,
    find_chrome,
    get_logs,
    load_settings,
    push_log,
    register_ws,
    save_settings,
    set_main_loop,
    unregister_ws,
)
from core.broll_researcher import allocate_broll_for_variants, list_broll_vault_summary, research_product_broll
from core.mcp_server import handle_mcp_rpc, read_mcp_audit
from core.muse_worker import MUSE_POOL
from core.orchestrator import ORCHESTRATOR
from core.post_processor import apply_broll_overlay_to_video
from core.product_crawler import crawl_product
from core.proxy_forwarder import check_proxy_health, parse_proxy_line
from core.store import STORE, parse_bulk_cookie_lines, parse_cookie_input
from core.telegram_orchestrator import TELEGRAM_ORCHESTRATOR, analyze_incoming_routing
from core.template_registry import REGISTRY, build_default_muse_plan
from core.video_catalog import (
    attach_template_demos,
    delete_final_video_file,
    get_final_videos_quick_counts,
    get_or_create_video_thumb,
    scan_final_videos_overview,
)
from core.tiktok_api import (
    CHOCODE,
    KALO,
    TRIAL_RETRY_PROMPT,
    crawl_to_both_warehouses,
    delete_research_download,
    enrich_product_with_chocode,
    extract_aweme_id,
    extract_no_watermark_url,
    extract_shop_anchors,
    get_chocode_status,
    get_kalodata_status,
    get_tiktok_api_summary,
    get_web_vault_capture_url,
    list_chocode_endpoints,
    list_research_downloads,
    push_to_web_vault,
    save_chocode_api_key,
    save_kalodata_token,
    save_web_vault_capture_url,
    scan_creator_top_videos_and_crawl,
)

_BOOT_TS = int(time.time())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    set_main_loop(asyncio.get_running_loop())
    threading.Thread(target=detect_gpu_encoder, daemon=True).start()
    if os.environ.get("MUSE_SKIP_LEGACY_IMPORT") != "1" and not STORE.list_accounts():
        try:
            STORE.import_legacy_accounts_and_proxies()
        except Exception:
            pass
    if os.environ.get("MUSE_DISABLE_BG") != "1":
        MUSE_POOL.start_background_daemons()
        threading.Thread(target=ORCHESTRATOR.resume_pending_jobs, daemon=True).start()
    push_log(f"Muse Agent Studio sẵn sàng tại http://{HOST}:{PORT}", "info", "system")
    yield
    MUSE_POOL.stop_background_daemons()


app = FastAPI(title="Muse Agent Studio", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
if CHARACTERS_ASSET_DIR.is_dir():
    app.mount("/assets/characters", StaticFiles(directory=str(CHARACTERS_ASSET_DIR)), name="character_assets")


@app.middleware("http")
async def _no_stale_static_cache(request: Request, call_next):
    response = await call_next(request)
    p = request.url.path
    if p == "/" or p.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


# ---------------- Auth Helpers ----------------
def _extract_bearer(req: Request) -> str:
    auth_h = req.headers.get("authorization") or ""
    if auth_h.lower().startswith("bearer "):
        return auth_h[7:].strip()
    return (req.headers.get("x-api-key") or "").strip()


def require_api_auth(request: Request) -> None:
    st = load_settings()
    tok = _extract_bearer(request)
    valid = {st.get("api_key", ""), st.get("mcp_token", "")} - {""}
    if not tok or tok not in valid:
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai API Key (Authorization: Bearer <api_key>).")


def _is_loopback(request: Request) -> bool:
    host = (request.client.host if request.client else "") or ""
    return host in ("127.0.0.1", "::1", "localhost", "testclient")


def _safe_resolved_file(raw_path: str) -> pathlib.Path:
    p = pathlib.Path(raw_path).resolve()
    out_root = pathlib.Path(load_settings().get("output_dir") or OUTPUT_DIR).resolve()
    allowed_roots = [DATA_DIR.resolve(), ASSETS_DIR.resolve(), TEMPLATES_DIR.resolve(), out_root]
    if not any(p == r or r in p.parents for r in allowed_roots):
        raise HTTPException(status_code=403, detail="Đường dẫn nằm ngoài thư mục dữ liệu cho phép.")
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp.")
    return p


# ---------------- Root & Local UI Bootstrap ----------------
@app.get("/", response_class=HTMLResponse)
def ui_index():
    idx = STATIC_DIR / "index.html"
    if not idx.is_file():
        return HTMLResponse("<h1>Muse Agent Studio</h1><p>Thiếu tệp static/index.html</p>")
    html = idx.read_text(encoding="utf-8")
    css_f = STATIC_DIR / "styles.css"
    js_f = STATIC_DIR / "app.js"
    css_v = str(int(css_f.stat().st_mtime)) if css_f.is_file() else str(_BOOT_TS)
    js_v = str(int(js_f.stat().st_mtime)) if js_f.is_file() else str(_BOOT_TS)
    html = re.sub(r'/static/styles\.css(?:\?v=[^"\']*)?', f"/static/styles.css?v={css_v}", html)
    html = re.sub(r'/static/app\.js(?:\?v=[^"\']*)?', f"/static/app.js?v={js_v}", html)
    return HTMLResponse(
        html,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/v1/ui-bootstrap")
def ui_bootstrap(request: Request):
    if not _is_loopback(request):
        raise HTTPException(status_code=403, detail="Chỉ cho phép truy cập bootstrap từ localhost.")
    st = load_settings()
    return {
        "api_key": st["api_key"],
        "mcp_token": st["mcp_token"],
        "mcp_enabled": st["mcp_enabled"],
        "host": HOST,
        "port": PORT,
    }


@app.get("/api/v1/file")
def serve_local_file(path: str = Query(...)):
    p = _safe_resolved_file(path)
    return FileResponse(str(p))


# ---------------- Health, Settings & Logs ----------------
@app.get("/api/v1/health")
def health():
    accs = STORE.list_accounts(include_secrets=False)
    live_accs = [a for a in accs if a["enabled"] and a["ok"] is not False and a["has_session"]]
    jobs = STORE.list_jobs(limit=5000)
    du = shutil.disk_usage(OUTPUT_DIR)
    st = load_settings()
    vid_counts = get_final_videos_quick_counts()
    return {
        "status": "ok",
        "version": "1.0.0",
        "uptime_sec": int(time.time()) - _BOOT_TS,
        "accounts_total": len(accs),
        "accounts_live": len(live_accs),
        "proxies_total": len(STORE.list_proxies()),
        "characters_count": len(STORE.list_characters()),
        "products_count": len(STORE.list_products()),
        "jobs_total": len(jobs),
        "jobs_completed": sum(1 for j in jobs if j["status"] == "completed"),
        "jobs_running": sum(1 for j in jobs if j["status"] in ("running", "queued")),
        "final_videos_count": vid_counts["final_videos_count"],
        "final_videos_size_gb": vid_counts["final_videos_size_gb"],
        "templates": REGISTRY.summary_counts(),
        "tiktok_api": get_tiktok_api_summary(),
        "gpu_encoder": detect_gpu_encoder(),
        "video_encoder_setting": st.get("video_encoder", "auto"),
        "muse2api_healthy": MUSE_POOL.muse2api_healthy(),
        "mcp_enabled": bool(st.get("mcp_enabled", True)),
        "disk_free_gb": round(du.free / (1024**3), 1),
        "keepalive": MUSE_POOL.keepalive_state,
        **ORCHESTRATOR.get_runtime_stats(),
    }


@app.get("/api/v1/settings", dependencies=[Depends(require_api_auth)])
def get_settings_api():
    return load_settings()


@app.patch("/api/v1/settings", dependencies=[Depends(require_api_auth)])
def patch_settings_api(patch: dict[str, Any] = Body(...)):
    updated = save_settings(patch)
    if patch.get("kalodata_token"):
        try:
            save_kalodata_token(str(patch["kalodata_token"]))
        except Exception:
            pass
    if patch.get("chocode_api_key"):
        try:
            save_chocode_api_key(str(patch["chocode_api_key"]))
        except Exception:
            pass
    push_log("Đã cập nhật cấu hình hệ thống.", "info", "system")
    return updated


@app.post("/api/v1/settings/rotate-keys", dependencies=[Depends(require_api_auth)])
def rotate_keys(payload: dict[str, Any] = Body(default={})):
    patch: dict[str, Any] = {}
    if payload.get("rotate_api_key", True):
        patch["api_key"] = "mas_" + secrets.token_hex(20)
    if payload.get("rotate_mcp_token", True):
        patch["mcp_token"] = "skv_muse_mcp_" + secrets.token_hex(16)
    updated = save_settings(patch)
    push_log("Đã xoay mới API Key / MCP Token.", "warn", "security")
    return {"api_key": updated["api_key"], "mcp_token": updated["mcp_token"]}


@app.get("/api/v1/logs", dependencies=[Depends(require_api_auth)])
def api_logs(limit: int = 120):
    return {"logs": get_logs(limit)}


@app.websocket("/ws/logs")
async def ws_logs(ws: WebSocket):
    await ws.accept()
    register_ws(ws)
    try:
        for item in get_logs(60):
            await ws.send_text(json.dumps(item, ensure_ascii=False))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        unregister_ws(ws)


# ---------------- Accounts ----------------
@app.get("/api/v1/accounts", dependencies=[Depends(require_api_auth)])
def list_accounts():
    return {"accounts": STORE.list_accounts(include_secrets=False)}


@app.post("/api/v1/accounts", dependencies=[Depends(require_api_auth)])
def add_or_update_account(payload: dict[str, Any] = Body(...)):
    raw_bulk = str(payload.get("bulk_text") or payload.get("cookie_header") or (payload.get("cookies") if isinstance(payload.get("cookies"), str) else "") or "")
    if "[{" in raw_bulk and "|" in raw_bulk:
        bulk_items = parse_bulk_cookie_lines(raw_bulk)
        if bulk_items:
            saved = []
            for item in bulk_items:
                acc = STORE.upsert_account(
                    label=item["label"],
                    cookies=item["cookies"],
                    cookies_exp=item["cookies_exp"],
                    email=item["email"],
                    totp_secret=item["totp_secret"],
                    proxy=str(payload.get("proxy") or ""),
                    enabled=True,
                    ok=True if item["cookies"].get("hatch_sess") else None,
                    note=item["note"],
                )
                saved.append(acc)
            push_log(f"Đã nạp SLL {len(saved)} tài khoản Muse từ danh sách FullCookie.", "info", "accounts")
            return {"ok": True, "count": len(saved), "accounts": saved, "account": saved[0]}

    cookies, cexp = parse_cookie_input(payload.get("cookies"), payload.get("cookie_header"))
    if not cookies and not payload.get("email"):
        raise HTTPException(status_code=400, detail="Cần nhập Cookie (JSON, Header hoặc danh sách mail|...|[{cookie}]) hoặc Email.")
    acc = STORE.upsert_account(
        label=str(payload.get("label") or payload.get("email") or "Muse Account"),
        cookies=cookies,
        cookies_exp=cexp,
        email=str(payload.get("email") or ""),
        totp_secret=str(payload.get("totp_secret") or ""),
        proxy=str(payload.get("proxy") or ""),
        enabled=bool(payload.get("enabled", True)),
        ok=True if cookies.get("hatch_sess") else None,
        note="Nạp cookie qua API/UI",
    )
    push_log(f"Đã lưu tài khoản '{acc['label']}' ({acc['cookie_count']} cookies)", "info", "accounts")
    return {"ok": True, "account": acc}


@app.patch("/api/v1/accounts/{aid}", dependencies=[Depends(require_api_auth)])
def patch_account(aid: str, payload: dict[str, Any] = Body(...)):
    acc = STORE.patch_account(aid, payload)
    if not acc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    if "proxy" in payload:
        MUSE_POOL.invalidate_worker_if_idle(aid)
    return {"ok": True, "account": acc}


@app.delete("/api/v1/accounts/{aid}", dependencies=[Depends(require_api_auth)])
def delete_account(aid: str):
    if not STORE.delete_account(aid):
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    return {"ok": True, "deleted": aid}


@app.post("/api/v1/accounts/import-legacy", dependencies=[Depends(require_api_auth)])
def import_legacy_accounts():
    res = STORE.import_legacy_accounts_and_proxies()
    return {"ok": True, **res, "accounts": STORE.list_accounts(include_secrets=False)}


@app.post("/api/v1/accounts/keepalive", dependencies=[Depends(require_api_auth)])
async def keepalive_all_api(force: bool = True):
    return await asyncio.to_thread(MUSE_POOL.keepalive_all, force)


@app.post("/api/v1/accounts/{aid}/keepalive", dependencies=[Depends(require_api_auth)])
async def keepalive_one_api(aid: str):
    return await asyncio.to_thread(MUSE_POOL.keepalive_account, aid)


@app.post("/api/v1/accounts/auto-login", dependencies=[Depends(require_api_auth)])
async def bulk_auto_login(payload: dict[str, Any] = Body(...)):
    raw_lines = str(payload.get("accounts_text") or "").splitlines()
    enforce_us_ca = bool(payload.get("enforce_us_ca", False))
    headless = bool(payload.get("headless", False))
    default_proxy = str(payload.get("proxy") or "").strip()
    results = []
    for ln in raw_lines:
        s = ln.strip()
        if not s or s.startswith("#") or "@" not in s:
            continue
        parts = [p.strip() for p in s.split("|")]
        email = parts[0]
        totp = ""
        prx = default_proxy
        mail_url = ""
        # Support both mail|pass|2fa|mail_url(|proxy) and legacy mail|totp|proxy
        if len(parts) >= 4 or (len(parts) >= 2 and parts[1].upper() == "NO_PASS"):
            totp = parts[2] if len(parts) >= 3 and parts[2].upper() != "NO_PASS" else ""
            cand3 = parts[3] if len(parts) >= 4 else ""
            if cand3.lower().startswith(("http://", "https://")):
                mail_url = cand3
                if len(parts) >= 5 and parts[4]:
                    prx = parts[4]
            elif cand3:
                prx = cand3
        else:
            totp = parts[1] if len(parts) >= 2 and parts[1].upper() != "NO_PASS" else ""
            if len(parts) >= 3 and parts[2]:
                prx = parts[2]
        res = await asyncio.to_thread(MUSE_POOL.auto_login_single, email, totp, prx, enforce_us_ca, headless, mail_url)
        results.append(res)
    return {"ok": True, "count": len(results), "results": results}


@app.post("/api/v1/accounts/{aid}/manual-chrome/open", dependencies=[Depends(require_api_auth)])
def manual_chrome_open(aid: str):
    try:
        return MUSE_POOL.open_manual_chrome(aid)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/accounts/{aid}/manual-chrome/sync", dependencies=[Depends(require_api_auth)])
def manual_chrome_sync(aid: str):
    try:
        return MUSE_POOL.sync_manual_chrome_cookies(aid)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/accounts/{aid}/manual-chrome/close", dependencies=[Depends(require_api_auth)])
def manual_chrome_close(aid: str):
    return MUSE_POOL.close_manual_chrome(aid)


# ---------------- Proxies ----------------
@app.get("/api/v1/proxies", dependencies=[Depends(require_api_auth)])
def list_proxies():
    items = STORE.list_proxies()
    for p in items:
        p["has_auth"] = bool(p.get("username"))
        p.pop("password", None)
    return {"proxies": items}


@app.post("/api/v1/proxies/import", dependencies=[Depends(require_api_auth)])
def import_proxies(payload: dict[str, Any] = Body(...)):
    lines = str(payload.get("proxies_text") or "").splitlines()
    added = []
    for ln in lines:
        item = parse_proxy_line(ln)
        if item:
            added.append(STORE.upsert_proxy(item))
    push_log(f"Đã nạp {len(added)} proxy vào kho.", "info", "proxies")
    return {"ok": True, "count": len(added)}


@app.post("/api/v1/proxies/check-all", dependencies=[Depends(require_api_auth)])
async def check_all_proxies():
    items = STORE.list_proxies()
    def _run():
        res = []
        for p in items:
            checked = check_proxy_health(p)
            STORE.upsert_proxy(checked)
            res.append({"id": checked["id"], "status": checked["status"], "country_code": checked.get("country_code", ""), "latency_ms": checked.get("latency_ms", 0)})
        return res
    results = await asyncio.to_thread(_run)
    return {"ok": True, "checked": len(results), "results": results}


@app.post("/api/v1/proxies/auto-assign", dependencies=[Depends(require_api_auth)])
def auto_assign_proxies():
    all_proxies = STORE.list_proxies()
    proxies = [p for p in all_proxies if p.get("status") != "dead"]
    if not proxies:
        raise HTTPException(status_code=400, detail="Không có proxy khả dụng để phân bổ.")
    accs = STORE.list_accounts(include_secrets=False)
    assigned = 0
    counts: dict[str, int] = {p["id"]: 0 for p in all_proxies}
    for idx, acc in enumerate(accs):
        prx = proxies[idx % len(proxies)]
        STORE.patch_account(acc["id"], {"proxy": prx["raw"], "proxy_country": prx.get("country_code", "")})
        MUSE_POOL.invalidate_worker_if_idle(acc["id"])
        counts[prx["id"]] = counts.get(prx["id"], 0) + 1
        assigned += 1
    for p in all_proxies:
        STORE.upsert_proxy({**p, "assigned_count": counts.get(p["id"], 0)})
    push_log(f"Đã gán tự động proxy 1-1 cho {assigned} tài khoản Muse ({len(proxies)} proxy khả dụng).", "info", "proxies")
    return {"ok": True, "assigned": assigned, "proxies_used": len(proxies)}


@app.delete("/api/v1/proxies/{pid}", dependencies=[Depends(require_api_auth)])
def delete_proxy(pid: str):
    if not STORE.delete_proxy(pid):
        raise HTTPException(status_code=404, detail="Không tìm thấy proxy.")
    return {"ok": True, "deleted": pid}


# ---------------- Characters (nv1..nv9 + Custom) ----------------
@app.get("/api/v1/characters", dependencies=[Depends(require_api_auth)])
def list_characters():
    return {"characters": STORE.list_characters()}


@app.post("/api/v1/characters", dependencies=[Depends(require_api_auth)])
def save_character(payload: dict[str, Any] = Body(...)):
    if not payload.get("name"):
        raise HTTPException(status_code=400, detail="Cần nhập tên nhân vật.")
    ch = STORE.upsert_character(payload)
    push_log(f"Đã lưu nhân vật KOC '{ch['name']}' ({ch['id']})", "info", "characters")
    return {"ok": True, "character": ch}


@app.post("/api/v1/characters/upload-ref", dependencies=[Depends(require_api_auth)])
async def upload_character_ref(file: UploadFile = File(...), character_id: str = Form(default="")):
    ext = pathlib.Path(file.filename or "ref.jpg").suffix.lower() or ".jpg"
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ ảnh .jpg, .png, .webp")
    dst_dir = MEDIA_DIR / "characters"
    dst_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{character_id or uuid.uuid4().hex[:8]}_{int(time.time())}{ext}"
    dst = dst_dir / fname
    dst.write_bytes(await file.read())
    if character_id:
        ch = STORE.get_character(character_id)
        if ch:
            refs = [str(dst)] + [r for r in ch.get("ref_images", []) if r != str(dst)]
            STORE.upsert_character({**ch, "ref_images": refs})
    return {"ok": True, "path": str(dst)}


@app.post("/api/v1/characters/generate-sheet", dependencies=[Depends(require_api_auth)])
async def generate_character_sheet(payload: dict[str, Any] = Body(...)):
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Cần nhập mô tả prompt tạo Character Sheet.")
    refs = list(payload.get("ref_images") or [])
    if payload.get("character_id"):
        ch = STORE.get_character(str(payload["character_id"]))
        if ch:
            refs = list(ch.get("ref_images") or []) + refs
    try:
        res = await asyncio.to_thread(MUSE_POOL.generate, "image", prompt, refs[:3], "16:9", 10, 300)
        return {"ok": True, **res}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.delete("/api/v1/characters/{cid}", dependencies=[Depends(require_api_auth)])
def delete_character(cid: str):
    if not STORE.delete_character(cid):
        raise HTTPException(status_code=404, detail="Không tìm thấy nhân vật.")
    return {"ok": True, "deleted": cid}


# ---------------- Products & Auto-Crawl by ID ----------------
@app.get("/api/v1/products", dependencies=[Depends(require_api_auth)])
def list_products():
    return {"products": STORE.list_products()}


@app.get("/api/v1/products/{pid}", dependencies=[Depends(require_api_auth)])
def get_product(pid: str):
    p = STORE.get_product(pid)
    if not p:
        raise HTTPException(status_code=404, detail=f"Chưa có sản phẩm {pid}")
    return p


@app.post("/api/v1/products/open-tiktok-chrome", dependencies=[Depends(require_api_auth)])
def open_tiktok_chrome(payload: dict[str, Any] = Body(default={})):
    import subprocess
    st = load_settings()
    cdp_port = int(st.get("tiktok_chrome_cdp_port") or 9222)
    chrome = find_chrome()
    if not chrome:
        raise HTTPException(status_code=400, detail="Không tìm thấy Chrome/Edge trên máy.")
    pid = str(payload.get("product_id") or "").strip()
    url = f"https://shop.tiktok.com/view/product/{pid}?region=VN&locale=vi-VN" if pid else "https://shop.tiktok.com/vn"
    prof = PROFILES_DIR / "tiktok_shop_cdp"
    prof.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(
        [
            chrome,
            f"--remote-debugging-port={cdp_port}",
            "--remote-allow-origins=*",
            f"--user-data-dir={prof}",
            "--no-first-run",
            "--no-default-browser-check",
            url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    push_log(f"Đã mở Chrome TikTok Shop (CDP :{cdp_port}) tại {url}", "info", "crawler")
    return {"ok": True, "cdp_port": cdp_port, "url": url}


@app.post("/api/v1/products/crawl", dependencies=[Depends(require_api_auth)])
async def crawl_product_api(payload: dict[str, Any] = Body(...)):
    raw = str(payload.get("product_input") or payload.get("product_id") or payload.get("url") or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="Cần nhập Product ID hoặc link TikTok Shop.")
    method = str(payload.get("method") or "auto")
    force_refresh = bool(payload.get("force_refresh", False))
    try:
        res = await asyncio.to_thread(crawl_product, raw, method, int(payload.get("max_images") or 12), force_refresh)
        return {"ok": res.get("status") != "NEED_USER_VERIFY", "product": res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/v1/products/crawl-batch", dependencies=[Depends(require_api_auth)])
async def crawl_product_batch_api(payload: dict[str, Any] = Body(...)):
    raw_items = payload.get("items") or [ln.strip() for ln in str(payload.get("product_inputs_text") or "").splitlines() if ln.strip()]
    method = str(payload.get("method") or "auto")
    force_refresh = bool(payload.get("force_refresh", False))
    results = []
    for item in raw_items:
        try:
            r = await asyncio.to_thread(crawl_product, str(item), method, 12, force_refresh)
            results.append({"input": item, "ok": r.get("status") != "NEED_USER_VERIFY", "product": r})
        except Exception as exc:
            results.append({"input": item, "ok": False, "error": str(exc)})
    return {"ok": True, "count": len(results), "results": results}


@app.post("/api/v1/products/manual", dependencies=[Depends(require_api_auth)])
async def create_manual_product(
    product_id: str = Form(...),
    title: str = Form(...),
    price: str = Form(default=""),
    shop_name: str = Form(default=""),
    description: str = Form(default=""),
    files: list[UploadFile] = File(default=[]),
):
    pid = product_id.strip() or f"manual_{uuid.uuid4().hex[:8]}"
    pdir = PROJECTS_DIR / pid / "product_images"
    pdir.mkdir(parents=True, exist_ok=True)
    saved = []
    for idx, f in enumerate(files, 1):
        ext = pathlib.Path(f.filename or "img.jpg").suffix.lower() or ".jpg"
        dst = pdir / f"prod_{idx}{ext}"
        dst.write_bytes(await f.read())
        saved.append(str(dst))
    rec = {
        "product_id": pid,
        "title": title.strip(),
        "shop_name": shop_name.strip(),
        "price": price.strip(),
        "description": description.strip(),
        "images": saved,
        "source": "manual_upload",
        "info_path": str(pdir / "info.json"),
        "fetched_at": int(time.time()),
    }
    (pdir / "info.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    STORE.upsert_product(rec)
    push_log(f"Đã thêm sản phẩm thủ công {pid} ({len(saved)} ảnh)", "info", "crawler")
    return {"ok": True, "product": rec}


@app.delete("/api/v1/products/{pid}", dependencies=[Depends(require_api_auth)])
def delete_product(pid: str):
    if not STORE.delete_product(pid):
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm.")
    return {"ok": True, "deleted": pid}


# ---------------- Templates Hub (Skill-Video-Veo) ----------------
@app.get("/api/v1/templates/summary", dependencies=[Depends(require_api_auth)])
def templates_summary():
    return REGISTRY.summary_counts()


@app.get("/api/v1/templates/video", dependencies=[Depends(require_api_auth)])
def templates_video_list():
    tpls = attach_template_demos(REGISTRY.list_video_templates())
    return {"templates": tpls}


@app.get("/api/v1/templates/video/{tid}", dependencies=[Depends(require_api_auth)])
def templates_video_detail(tid: str):
    d = REGISTRY.get_video_template_detail(tid)
    if not d:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy template {tid}")
    enriched = attach_template_demos([d])[0]
    return enriched


@app.post("/api/v1/templates/video/{tid}/demo-upload", dependencies=[Depends(require_api_auth)])
async def templates_video_demo_upload(tid: str, file: UploadFile = File(...)):
    meta, fdir = REGISTRY.resolve_video_template(tid)
    if not meta or not fdir:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy template {tid}")
    ext = pathlib.Path(file.filename or "demo.mp4").suffix.lower() or ".mp4"
    if ext not in (".mp4", ".mov", ".webm"):
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ tệp video .mp4, .mov, .webm")
    dst = fdir / f"demo{ext}"
    dst.write_bytes(await file.read())
    REGISTRY.set_demo_video_path(meta["id"], str(dst.resolve()))
    push_log(f"Đã tải lên video demo cho Template #{meta['code']} ({dst.name})", "info", "templates")
    return {"ok": True, "template_id": meta["id"], "demo_video_path": str(dst.resolve())}


@app.post("/api/v1/templates/video/{tid}/demo-select", dependencies=[Depends(require_api_auth)])
def templates_video_demo_select(tid: str, payload: dict[str, Any] = Body(...)):
    raw_p = str(payload.get("video_path") or "").strip()
    if not raw_p:
        raise HTTPException(status_code=400, detail="Cần truyền video_path.")
    p = _safe_resolved_file(raw_p)
    try:
        res = REGISTRY.set_demo_video_path(tid, str(p))
        push_log(f"Đã gắn video demo {p.name} cho Template {tid}", "info", "templates")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.delete("/api/v1/templates/video/{tid}/demo-video", dependencies=[Depends(require_api_auth)])
def templates_video_demo_clear(tid: str):
    try:
        return REGISTRY.set_demo_video_path(tid, "")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# ---------------- Final Videos Overview & Cached Poster Thumbnails ----------------
@app.get("/api/v1/videos/overview", dependencies=[Depends(require_api_auth)])
async def videos_overview_api(
    search: str = "",
    character: str = "",
    template: str = "",
    date_range: str = "all",
    sort: str = "newest",
    limit: int = 48,
    offset: int = 0,
):
    return await asyncio.to_thread(
        scan_final_videos_overview,
        search,
        character,
        template,
        date_range,
        sort,
        limit,
        offset,
    )


@app.get("/api/v1/videos/thumb")
async def video_thumb_api(path: str = Query(...)):
    thumb = await asyncio.to_thread(get_or_create_video_thumb, path)
    if not thumb or not thumb.is_file():
        raise HTTPException(status_code=404, detail="Không tạo được ảnh thumbnail cho video.")
    return FileResponse(str(thumb), media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@app.delete("/api/v1/videos/file", dependencies=[Depends(require_api_auth)])
def delete_final_video_api(path: str = Query(...)):
    try:
        res = delete_final_video_file(path)
        push_log(f"Đã xóa video final: {pathlib.Path(path).name}", "warn", "videos")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.put("/api/v1/templates/video/{tid}/doc", dependencies=[Depends(require_api_auth)])
def templates_video_save_doc(tid: str, payload: dict[str, Any] = Body(...)):
    try:
        return REGISTRY.save_video_template_doc(tid, str(payload.get("filename") or ""), str(payload.get("content") or ""))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/v1/templates/role-skills", dependencies=[Depends(require_api_auth)])
def templates_role_skills():
    return {"role_skills": REGISTRY.list_role_skills()}


@app.get("/api/v1/templates/role-skills/{filename}", dependencies=[Depends(require_api_auth)])
def templates_role_skill_detail(filename: str):
    txt = REGISTRY.get_role_skill(filename)
    if txt is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy role skill.")
    return {"filename": filename, "content": txt}


@app.get("/api/v1/templates/character-sheets", dependencies=[Depends(require_api_auth)])
def templates_char_sheets():
    return {"templates": REGISTRY.list_character_sheets()}


@app.get("/api/v1/templates/subtitles", dependencies=[Depends(require_api_auth)])
def templates_subtitles():
    return REGISTRY.list_subtitles()


@app.get("/api/v1/templates/thumbnails", dependencies=[Depends(require_api_auth)])
def templates_thumbnails(category: str | None = None):
    return REGISTRY.list_thumbnails(category=category)


@app.get("/api/v1/templates/fashion", dependencies=[Depends(require_api_auth)])
def templates_fashion(category: str = "", search: str = "", limit: int = 40, offset: int = 0):
    return REGISTRY.list_fashion_catalog(category=category, search=search, limit=limit, offset=offset)


@app.get("/api/v1/templates/workflows", dependencies=[Depends(require_api_auth)])
def templates_workflows():
    return {"workflows": REGISTRY.list_saved_workflows()}


# ---------------- Script Preview & Anchor Compose ----------------
@app.post("/api/v1/scripts/generate", dependencies=[Depends(require_api_auth)])
def generate_script_plan(payload: dict[str, Any] = Body(...)):
    tpl_meta, _ = REGISTRY.resolve_video_template(str(payload.get("template_id") or "001_nha_xuong"))
    if not tpl_meta:
        raise HTTPException(status_code=404, detail="Template không tồn tại.")
    prod = STORE.get_product(str(payload.get("product_id") or "")) if payload.get("product_id") else None
    ch = STORE.get_character(str(payload.get("character_id") or "")) if payload.get("character_id") else None
    plan = build_default_muse_plan(
        tpl_meta,
        prod,
        ch,
        custom_topic=str(payload.get("custom_topic") or ""),
        num_scenes=payload.get("num_scenes"),
        scene_duration_sec=payload.get("scene_duration_sec"),
    )
    return {"ok": True, "plan": plan}


@app.post("/api/v1/media/compose-anchor", dependencies=[Depends(require_api_auth)])
async def compose_anchor(payload: dict[str, Any] = Body(...), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    if idempotency_key:
        st, saved = STORE.check_idempotency(idempotency_key, payload)
        if st == "hit" and saved is not None:
            return saved
        if st == "conflict":
            raise HTTPException(status_code=409, detail="Idempotency-Key xung đột với payload khác.")
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Cần nhập prompt ghép ảnh Anchor.")
    refs = list(payload.get("ref_images") or [])
    if payload.get("character_id"):
        ch = STORE.get_character(str(payload["character_id"]))
        if ch and ch.get("ref_images"):
            refs.append(ch["ref_images"][0])
    if payload.get("product_id"):
        pr = STORE.get_product(str(payload["product_id"]))
        if pr and pr.get("images"):
            refs.extend(pr["images"][:2])
    try:
        res = await asyncio.to_thread(MUSE_POOL.generate, "image", prompt, refs[:3], str(payload.get("aspect_ratio") or "9:16"), 10, 300)
        out = {"ok": True, **res}
        if idempotency_key:
            STORE.save_idempotency(idempotency_key, payload, out)
        return out
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


# ---------------- Jobs & SLL Batch Queue ----------------
@app.get("/api/v1/jobs", dependencies=[Depends(require_api_auth)])
def list_jobs(status: str | None = None, batch_id: str | None = None, limit: int = 100):
    return {"jobs": STORE.list_jobs(status=status, batch_id=batch_id, limit=limit)}


@app.post("/api/v1/jobs", dependencies=[Depends(require_api_auth)])
def create_job(payload: dict[str, Any] = Body(...), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    if idempotency_key:
        st, saved = STORE.check_idempotency(idempotency_key, payload)
        if st == "hit" and saved is not None:
            return saved
        if st == "conflict":
            raise HTTPException(status_code=409, detail="Idempotency-Key đã được dùng với payload khác.")
    job = ORCHESTRATOR.submit_job(payload, run_async=bool(payload.get("run_async", True)))
    resp = {"ok": True, "job": job}
    if idempotency_key:
        STORE.save_idempotency(idempotency_key, payload, resp)
    return resp


@app.post("/api/v1/jobs/batch", dependencies=[Depends(require_api_auth)])
def create_batch(payload: dict[str, Any] = Body(...), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    if idempotency_key:
        st, saved = STORE.check_idempotency(idempotency_key, payload)
        if st == "hit" and saved is not None:
            return saved
        if st == "conflict":
            raise HTTPException(status_code=409, detail="Idempotency-Key đã được dùng với payload khác.")
    try:
        res = ORCHESTRATOR.submit_batch(payload, run_async=bool(payload.get("run_async", True)))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    resp = {"ok": True, **res}
    if idempotency_key:
        STORE.save_idempotency(idempotency_key, payload, resp)
    return resp


@app.get("/api/v1/jobs/{jid}", dependencies=[Depends(require_api_auth)])
def get_job(jid: str):
    j = STORE.get_job(jid)
    if not j:
        raise HTTPException(status_code=404, detail="Không tìm thấy job.")
    return j


@app.post("/api/v1/jobs/{jid}/retry-scene", dependencies=[Depends(require_api_auth)])
def retry_scene_api(jid: str, payload: dict[str, Any] = Body(...)):
    nums = payload.get("scene_numbers") or []
    if not nums:
        raise HTTPException(status_code=400, detail="Cần truyền danh sách scene_numbers.")
    try:
        return {"ok": True, "job": ORCHESTRATOR.retry_scenes(jid, nums, payload.get("override_prompts"))}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/v1/jobs/{jid}/remux", dependencies=[Depends(require_api_auth)])
async def remux_job_api(jid: str, payload: dict[str, Any] = Body(default={})):
    try:
        return await asyncio.to_thread(ORCHESTRATOR.remux_job, jid, payload.get("post_production"), payload.get("updated_scenes"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/v1/jobs/{jid}/retry", dependencies=[Depends(require_api_auth)])
def retry_job_api(jid: str):
    try:
        return {"ok": True, "job": ORCHESTRATOR.retry_job(jid)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/jobs/{jid}/stop", dependencies=[Depends(require_api_auth)])
def stop_job_api(jid: str):
    try:
        return {"ok": True, "job": ORCHESTRATOR.stop_job(jid)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.delete("/api/v1/jobs/{jid}", dependencies=[Depends(require_api_auth)])
def delete_job_api(jid: str):
    if not STORE.delete_job(jid):
        raise HTTPException(status_code=404, detail="Không tìm thấy job.")
    return {"ok": True, "deleted": jid}


# ---------------- B-Roll 3-Layer Overlay Research & Face-Safe Compositor (Template 04) ----------------
@app.get("/api/v1/broll/vault", dependencies=[Depends(require_api_auth)])
def broll_vault_api():
    return {"ok": True, **list_broll_vault_summary()}


@app.post("/api/v1/broll/research", dependencies=[Depends(require_api_auth)])
async def broll_research_api(payload: dict[str, Any] = Body(...)):
    pid = str(payload.get("product_id") or "").strip()
    pname = str(payload.get("product_name") or "").strip()
    if not pid and not pname:
        raise HTTPException(status_code=400, detail="Cần truyền product_id hoặc product_name.")
    prod = STORE.get_product(pid) if pid else None
    if prod and not pname:
        pname = str(prod.get("title") or "")
    prod_imgs = list(payload.get("product_images") or (prod or {}).get("images") or [])
    res = await asyncio.to_thread(
        research_product_broll,
        product_id=pid,
        product_name=pname,
        symptom_queries=payload.get("symptom_queries") or [],
        ingredient_queries=payload.get("ingredient_queries") or [],
        product_images=prod_imgs,
        target_total_videos=int(payload.get("target_total_videos") or 8),
        product_video_quota=int(payload.get("product_video_quota") or 5),
        symptom_video_quota=int(payload.get("symptom_video_quota") if payload.get("symptom_video_quota") is not None else 2),
        ingredient_video_quota=int(payload.get("ingredient_video_quota") if payload.get("ingredient_video_quota") is not None else 2),
        force_refresh=bool(payload.get("force_refresh", False)),
        make_sheets=bool(payload.get("make_sheets", True)),
    )
    n_var = int(payload.get("variant_count") or 3)
    plans = allocate_broll_for_variants(
        segments=res.get("segments") or [],
        variant_count=n_var,
        video_duration_sec=float(payload.get("video_duration_sec") or 34.0),
        has_comment_card=bool(payload.get("has_comment_card", False)),
        beats_per_video=int(payload.get("beats_per_video") or 7),
        pdp_image_segments=res.get("pdp_image_segments") or [],
    )
    res["variant_plans"] = plans
    return res


@app.post("/api/v1/broll/apply", dependencies=[Depends(require_api_auth)])
async def broll_apply_api(payload: dict[str, Any] = Body(...)):
    base_video = str(payload.get("base_video_path") or "").strip()
    out_video = str(payload.get("output_mp4") or "").strip()
    overlays = payload.get("overlays") or []
    if not base_video or not overlays:
        raise HTTPException(status_code=400, detail="Cần truyền base_video_path và danh sách overlays.")
    if not out_video:
        bp = pathlib.Path(base_video)
        out_video = str(bp.with_name(f"{bp.stem}_overlay{bp.suffix}"))
    try:
        info = await asyncio.to_thread(
            apply_broll_overlay_to_video,
            base_video_path=base_video,
            output_mp4=out_video,
            overlays=overlays,
            character_id=str(payload.get("character_id") or ""),
            has_subtitles=bool(payload.get("has_subtitles", True)),
            has_comment_card=bool(payload.get("has_comment_card", False)),
            comment_card_end_sec=float(payload.get("comment_card_end_sec") or 5.5),
            card_w=int(payload.get("card_w") or 680),
            card_h=int(payload.get("card_h") or 560),
            avoid_speaker_face=bool(payload.get("avoid_speaker_face", True)),
            subtitle_cfg=payload.get("subtitle"),
            scenes_meta=payload.get("scenes_meta"),
        )
        return {"ok": True, **info}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ---------------- TikTok & TikTok Shop Dual-Platform API (KaloData + ChoCode 145 Endpoints) ----------------
@app.get("/api/v1/tiktok-api/status", dependencies=[Depends(require_api_auth)])
async def tiktok_api_status(check_health: bool = False):
    kalo_st = get_kalodata_status()
    cho_st = await asyncio.to_thread(get_chocode_status, check_health)
    dls = list_research_downloads()
    web_u = get_web_vault_capture_url()
    return {
        "ok": True,
        "kalodata": kalo_st,
        "chocode": cho_st,
        "web_vault_capture_url": web_u,
        "downloads_count": len(dls),
    }


@app.post("/api/v1/tiktok-api/keys", dependencies=[Depends(require_api_auth)])
async def tiktok_api_save_keys(payload: dict[str, Any] = Body(...)):
    res: dict[str, Any] = {"ok": True}
    if "kalodata_token" in payload and str(payload.get("kalodata_token") or "").strip():
        res["kalodata_saved"] = save_kalodata_token(str(payload["kalodata_token"]))
    if "kalodata_trial_mode" in payload:
        save_settings({"kalodata_trial_mode": bool(payload["kalodata_trial_mode"])})
    if "chocode_api_key" in payload and str(payload.get("chocode_api_key") or "").strip():
        res["chocode_saved"] = save_chocode_api_key(str(payload["chocode_api_key"]))
    if "web_vault_capture_url" in payload:
        res["web_vault_capture_url"] = save_web_vault_capture_url(str(payload.get("web_vault_capture_url") or ""))
    verify = bool(payload.get("verify", False))
    res["kalodata"] = get_kalodata_status()
    res["chocode"] = await asyncio.to_thread(get_chocode_status, verify)
    res["web_vault_capture_url"] = get_web_vault_capture_url()
    return res


@app.post("/api/v1/tiktok-api/scan-creator", dependencies=[Depends(require_api_auth)])
async def tiktok_scan_creator_api(payload: dict[str, Any] = Body(...)):
    username = str(payload.get("username") or "").strip().lstrip("@")
    if not username:
        raise HTTPException(status_code=400, detail="Cần nhập @username kênh TikTok.")
    limit = max(1, min(50, int(payload.get("limit") or 20)))
    days_raw = payload.get("days", 7)
    days = int(days_raw) if (days_raw is not None and str(days_raw).strip() != "" and int(days_raw) > 0) else None
    sort_by = str(payload.get("sort_by") or "views")
    crawl_local = bool(payload.get("crawl_local", True))
    sync_web = bool(payload.get("sync_web", True))
    capture_url = str(payload.get("capture_url") or "").strip() or None
    try:
        res = await asyncio.to_thread(
            scan_creator_top_videos_and_crawl,
            username,
            limit,
            days,
            sort_by,
            crawl_local,
            sync_web,
            capture_url,
            bool(payload.get("sync_videos_to_web", False)),
            f"🤖 Studio Scan @{username}",
        )
        STORE.save_research_item(
            {
                "platform": "dual",
                "action": "scan_creator",
                "query": f"@{username} (limit={limit}, days={days})",
                "status": "completed",
                "summary": f"Quét @{username}: {res['returned_videos_count']} video · {res['unique_products_count']} SP gắn giỏ",
                "payload": res,
                "meta_info": f"quota={res.get('quota_remaining') or ''}",
            }
        )
        return res
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/v1/tiktok-api/web-vault/push", dependencies=[Depends(require_api_auth)])
async def tiktok_web_vault_push_api(payload: dict[str, Any] = Body(...)):
    items = payload.get("items") or ([payload["text"]] if payload.get("text") else [])
    clean_items = [str(x).strip() for x in items if str(x).strip()]
    if not clean_items:
        raise HTTPException(status_code=400, detail="Cần truyền items hoặc text (Product ID / URL).")
    crawl_local = bool(payload.get("crawl_local", True))
    cap_url = str(payload.get("capture_url") or "").strip() or None
    results = []
    for it in clean_items:
        if crawl_local:
            r = await asyncio.to_thread(crawl_to_both_warehouses, it, "auto", cap_url, True, True)
        else:
            r = {"input": it, **(await asyncio.to_thread(push_to_web_vault, it, cap_url))}
        results.append(r)
    return {"ok": True, "count": len(results), "results": results}


@app.post("/api/v1/tiktok-api/kalodata/submit", dependencies=[Depends(require_api_auth)])
async def tiktok_kalodata_submit(payload: dict[str, Any] = Body(...)):
    query = str(payload.get("query") or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="Cần nhập câu hỏi phân tích cho KaloData.")
    st = load_settings()
    trial_mode = bool(payload.get("trial_mode", st.get("kalodata_trial_mode", True)))
    task_id = str(payload.get("task_id") or "").strip() or None
    try:
        sub = await asyncio.to_thread(KALO.submit_query, query, task_id, trial_mode)
        hist = STORE.save_research_item(
            {
                "platform": "kalodata",
                "action": "ask",
                "query": query,
                "task_id": sub["task_id"],
                "status": sub.get("status", "submitted"),
                "summary": "Đang chờ KaloPilot xử lý...",
                "payload": {"task_id": sub["task_id"], "status": sub.get("status", "submitted"), "trial_mode": trial_mode},
            }
        )
        return {"ok": True, "task_id": sub["task_id"], "status": sub["status"], "history_id": hist["id"]}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/v1/tiktok-api/kalodata/result", dependencies=[Depends(require_api_auth)])
async def tiktok_kalodata_result(
    task_id: str | None = None,
    wait: bool = False,
    max_wait_sec: int = 120,
    auto_retry_trial: bool = True,
):
    try:
        if wait:
            res = await asyncio.to_thread(
                KALO.wait_for_result,
                task_id,
                0.0,
                10.0,
                float(max(5, min(300, max_wait_sec))),
            )
        else:
            res = await asyncio.to_thread(KALO.get_result, task_id)

        err_code = (res.get("error") or {}).get("code")
        if res.get("status") == "error" and err_code == "MEMBERSHIP_REQUIRED" and auto_retry_trial:
            retry_sub = await asyncio.to_thread(KALO.submit_query, TRIAL_RETRY_PROMPT, res["task_id"], False)
            return {
                "ok": True,
                "retried_trial": True,
                "task_id": retry_sub["task_id"],
                "status": "running",
                "message": "Chạm giới hạn gói Trial — đã tự động gửi lại với ràng buộc an toàn (1 category, <=10 dòng).",
            }

        clean_res = {k: v for k, v in res.items() if k != "raw"}
        if res.get("status") not in ("running", "submitted"):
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
        return {"ok": res.get("status") != "error", **clean_res}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/v1/tiktok-api/kalodata/ask", dependencies=[Depends(require_api_auth)])
async def tiktok_kalodata_ask(payload: dict[str, Any] = Body(...)):
    query = str(payload.get("query") or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="Cần nhập câu hỏi phân tích cho KaloData.")
    st = load_settings()
    trial_mode = bool(payload.get("trial_mode", st.get("kalodata_trial_mode", True)))
    task_id = str(payload.get("task_id") or "").strip() or None
    max_wait = max(15.0, min(300.0, float(payload.get("max_wait_seconds") or 180)))
    try:
        res = await asyncio.to_thread(
            KALO.ask,
            query,
            task_id,
            trial_mode,
            True,
            12.0,
            10.0,
            max_wait,
        )
        clean_res = {k: v for k, v in res.items() if k != "raw"}
        hist = STORE.save_research_item(
            {
                "platform": "kalodata",
                "action": "ask",
                "query": query,
                "task_id": res.get("task_id", ""),
                "status": res.get("status", "completed"),
                "summary": (res.get("markdown") or "")[:360],
                "payload": clean_res,
                "meta_info": f"credits={res.get('credits_consumed')}" if res.get("credits_consumed") is not None else "",
            }
        )
        return {"ok": res.get("status") != "error", "history_id": hist["id"], **clean_res}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/v1/tiktok-api/chocode/search", dependencies=[Depends(require_api_auth)])
async def tiktok_chocode_search(payload: dict[str, Any] = Body(...)):
    keyword = str(payload.get("keyword") or "").strip()
    if not keyword:
        raise HTTPException(status_code=400, detail="Cần nhập từ khóa tìm kiếm.")
    stype = str(payload.get("type") or "shop_products").strip()
    count = max(1, min(50, int(payload.get("count") or 20)))
    offset = max(0, int(payload.get("offset") or 0))
    try:
        def _run():
            if stype == "affiliate_products":
                return CHOCODE.search_affiliate_products(keyword, count=count)
            if stype == "affiliate_videos":
                return CHOCODE.search_affiliate_videos(keyword, count=count)
            if stype == "affiliate_creators":
                return CHOCODE.search_affiliate_creators(keyword, count=count)
            if stype == "videos":
                return CHOCODE.search_videos(keyword, count=count, offset=offset)
            if stype == "general":
                return CHOCODE.search_general(keyword, count=count, offset=offset)
            if stype == "users":
                return CHOCODE.search_users(keyword, count=count, cursor=offset)
            if stype == "live":
                return CHOCODE.search_live(keyword, count=count, offset=offset)
            return CHOCODE.search_shop_products(keyword, count=count)

        data = await asyncio.to_thread(_run)
        STORE.save_research_item(
            {
                "platform": "chocode",
                "action": f"search:{stype}",
                "query": keyword,
                "status": "completed",
                "summary": f"ChoCode search ({stype}): {keyword}",
                "payload": data,
                "meta_info": f"quota={CHOCODE.last_quota_remaining}" if CHOCODE.last_quota_remaining else "",
            }
        )
        return {"ok": True, "type": stype, "keyword": keyword, "quota_remaining": CHOCODE.last_quota_remaining, "data": data}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/v1/tiktok-api/chocode/product", dependencies=[Depends(require_api_auth)])
async def tiktok_chocode_product(payload: dict[str, Any] = Body(...)):
    pid = str(payload.get("product_id") or "").strip()
    if not pid:
        raise HTTPException(status_code=400, detail="Cần nhập product_id TikTok Shop.")
    action = str(payload.get("action") or "affiliate_info").strip()
    seller_id = str(payload.get("seller_id") or "").strip() or None
    aweme_id = str(payload.get("aweme_id") or "").strip() or None
    keyword = str(payload.get("keyword") or "").strip() or None
    count = max(1, min(50, int(payload.get("count") or 20)))
    try:
        def _run():
            if action == "enrich":
                return enrich_product_with_chocode(
                    product_id=pid,
                    seller_id=seller_id,
                    keyword=keyword,
                    include_detail=bool(payload.get("include_detail", False)),
                    include_reviews=bool(payload.get("include_reviews", False)),
                    video_count=count,
                    download_videos=bool(payload.get("download_videos", False)),
                    max_downloads=int(payload.get("max_downloads") or 3),
                )
            if action == "detail":
                return CHOCODE.get_product_detail(pid, seller_id=seller_id, aweme_id=aweme_id)
            if action == "skus":
                return CHOCODE.get_product_skus(pid, seller_id=seller_id, aweme_id=aweme_id)
            if action == "reviews":
                return CHOCODE.get_product_reviews(pid, seller_id=seller_id, size=count)
            if action == "affiliate_videos":
                return CHOCODE.get_product_affiliate_videos(pid, seller_id=seller_id, keyword=keyword, count=count)
            if action == "share_link":
                return CHOCODE.get_affiliate_share_link(pid, seller_id=seller_id, aweme_id=aweme_id)
            return CHOCODE.get_product_affiliate_info(pid, seller_id=seller_id, aweme_id=aweme_id)

        data = await asyncio.to_thread(_run)
        STORE.save_research_item(
            {
                "platform": "dual" if action == "enrich" else "chocode",
                "action": f"product:{action}",
                "query": pid,
                "status": "completed",
                "summary": f"ChoCode product ({action}): {pid}",
                "payload": data,
                "meta_info": f"quota={CHOCODE.last_quota_remaining}" if CHOCODE.last_quota_remaining else "",
            }
        )
        return {"ok": True, "product_id": pid, "action": action, "quota_remaining": CHOCODE.last_quota_remaining, "data": data}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/v1/tiktok-api/chocode/creator", dependencies=[Depends(require_api_auth)])
async def tiktok_chocode_creator(payload: dict[str, Any] = Body(...)):
    username = str(payload.get("username") or "").strip().lstrip("@")
    if not username:
        raise HTTPException(status_code=400, detail="Cần nhập @username của Creator.")
    mode = str(payload.get("mode") or "profile").strip()
    limit = max(1, min(50, int(payload.get("limit") or 20)))
    since = payload.get("since")
    try:
        def _run():
            if mode == "videos":
                return CHOCODE.get_creator_videos(username, limit=limit, since=since)
            if mode == "affiliate":
                return CHOCODE.get_creator_affiliate_profile(username)
            return CHOCODE.get_creator_profile(username)

        data = await asyncio.to_thread(_run)
        STORE.save_research_item(
            {
                "platform": "chocode",
                "action": f"creator:{mode}",
                "query": f"@{username}",
                "status": "completed",
                "summary": f"ChoCode creator @{username} ({mode})",
                "payload": data,
                "meta_info": f"quota={CHOCODE.last_quota_remaining}" if CHOCODE.last_quota_remaining else "",
            }
        )
        return {"ok": True, "username": username, "mode": mode, "quota_remaining": CHOCODE.last_quota_remaining, "data": data}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/v1/tiktok-api/chocode/video", dependencies=[Depends(require_api_auth)])
async def tiktok_chocode_video(payload: dict[str, Any] = Body(...)):
    raw_id = str(payload.get("aweme_id") or "").strip()
    if not raw_id:
        raise HTTPException(status_code=400, detail="Cần nhập aweme_id hoặc URL video TikTok.")
    action = str(payload.get("action") or "play_url").strip()
    count = max(1, min(50, int(payload.get("count") or 20)))
    cursor = max(0, int(payload.get("cursor") or 0))
    prefix = str(payload.get("prefix") or "").strip()
    try:
        def _run():
            if action == "batch":
                data = CHOCODE.get_video_batch(raw_id)
                details = data.get("aweme_details") or []
                videos = [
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
                return {"count": len(videos), "videos": videos, "raw_keys": list(data.keys())}
            aid = extract_aweme_id(raw_id) or raw_id
            if action == "download":
                return CHOCODE.download_video_no_watermark(aid, output_path=None, prefix=prefix)
            if action == "detail":
                data = CHOCODE.get_video_detail(aid)
                aw = data.get("aweme_detail") if isinstance(data.get("aweme_detail"), dict) else data
                return {
                    "no_watermark_url": extract_no_watermark_url(data),
                    "attached_products": extract_shop_anchors(aw),
                    "data": data,
                }
            if action == "comments":
                return CHOCODE.get_video_comments(aid, cursor=cursor, count=count)
            data = CHOCODE.get_video_play_url(aid)
            return {"no_watermark_url": extract_no_watermark_url(data), "data": data}

        out = await asyncio.to_thread(_run)
        return {"ok": True, "action": action, "quota_remaining": CHOCODE.last_quota_remaining, "result": out}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/v1/tiktok-api/chocode/endpoints", dependencies=[Depends(require_api_auth)])
def tiktok_chocode_endpoints(tag: str | None = None, keyword: str | None = None, endpoint: str | None = None):
    return list_chocode_endpoints(tag=tag, keyword=keyword, endpoint=endpoint)


@app.post("/api/v1/tiktok-api/chocode/call", dependencies=[Depends(require_api_auth)])
async def tiktok_chocode_call(payload: dict[str, Any] = Body(...)):
    endpoint = str(payload.get("endpoint") or "").strip()
    if not endpoint:
        raise HTTPException(status_code=400, detail="Cần truyền tên endpoint ChoCode (VD: get_trending_searches).")
    method = str(payload.get("method") or "AUTO").strip()
    params = payload.get("params") if isinstance(payload.get("params"), dict) else None
    body = payload.get("body") if isinstance(payload.get("body"), dict) else None
    try:
        data = await asyncio.to_thread(CHOCODE.call, endpoint, method, params, body)
        return {"ok": True, "endpoint": endpoint, "quota_remaining": CHOCODE.last_quota_remaining, "data": data}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/v1/tiktok-api/history", dependencies=[Depends(require_api_auth)])
def tiktok_api_history(platform: str | None = None, limit: int = 30):
    return {"items": STORE.list_research_history(platform=platform, limit=limit, include_payload=False)}


@app.get("/api/v1/tiktok-api/history/{rid}", dependencies=[Depends(require_api_auth)])
def tiktok_api_history_detail(rid: str):
    item = STORE.get_research_item(rid)
    if not item:
        raise HTTPException(status_code=404, detail="Không tìm thấy lịch sử research.")
    return item


@app.delete("/api/v1/tiktok-api/history/{rid}", dependencies=[Depends(require_api_auth)])
def tiktok_api_history_delete(rid: str):
    if not STORE.delete_research_item(rid):
        raise HTTPException(status_code=404, detail="Không tìm thấy lịch sử research.")
    return {"ok": True, "deleted": rid}


@app.get("/api/v1/tiktok-api/downloads", dependencies=[Depends(require_api_auth)])
def tiktok_api_downloads():
    return {"downloads": list_research_downloads()}


@app.delete("/api/v1/tiktok-api/downloads/{filename}", dependencies=[Depends(require_api_auth)])
def tiktok_api_delete_download(filename: str):
    if not delete_research_download(filename):
        raise HTTPException(status_code=404, detail="Không tìm thấy file video đã tải.")
    return {"ok": True, "deleted": filename}


# ---------------- Telegram Multi-Subagent Orchestrator API ----------------
@app.get("/api/v1/telegram/tasks", dependencies=[Depends(require_api_auth)])
def telegram_tasks_list(limit: int = 30):
    return {"ok": True, **TELEGRAM_ORCHESTRATOR.get_dashboard(limit=limit)}


@app.get("/api/v1/telegram/tasks/{tid}", dependencies=[Depends(require_api_auth)])
def telegram_task_detail(tid: str):
    tk = STORE.get_tg_task(tid)
    if not tk:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tác vụ Telegram {tid}.")
    return {"ok": True, "task": tk}


@app.post("/api/v1/telegram/tasks/{tid}/cancel", dependencies=[Depends(require_api_auth)])
def telegram_task_cancel(tid: str):
    res = TELEGRAM_ORCHESTRATOR.cancel_task(tid)
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail=res.get("error") or "Không thể hủy tác vụ.")
    return res


@app.post("/api/v1/telegram/dispatch", dependencies=[Depends(require_api_auth)])
async def telegram_dispatch_api(payload: dict[str, Any] = Body(...)):
    text = str(payload.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Cần truyền nội dung lệnh text.")
    reply_to = payload.get("reply_to")
    if not reply_to and (payload.get("reply_to_message_id") or payload.get("reply_text")):
        reply_to = {
            "message_id": int(payload.get("reply_to_message_id") or 0),
            "text": str(payload.get("reply_text") or ""),
        }
    if payload.get("dry_run"):
        return {"ok": True, "routing": analyze_incoming_routing(text, reply_to)}
    send_tg = bool(payload.get("send_tg", False))
    run_async = bool(payload.get("run_async", True))
    msg = {
        "text": text,
        "chat_id": payload.get("chat_id"),
        "message_id": payload.get("message_id"),
        "reply_to": reply_to,
    }
    return await asyncio.to_thread(TELEGRAM_ORCHESTRATOR.submit_incoming_message, msg, send_tg, run_async)


# ---------------- MCP Server (/mcp JSON-RPC 2.0) ----------------
@app.post("/mcp")
async def mcp_endpoint(request: Request):
    st = load_settings()
    if not st.get("mcp_enabled", True):
        raise HTTPException(status_code=403, detail="MCP Server đang tắt trong cấu hình.")
    tok = _extract_bearer(request)
    if not tok or tok != st.get("mcp_token"):
        raise HTTPException(status_code=401, detail="Sai hoặc thiếu Bearer MCP Token.")
    body = await request.json()
    resp = await asyncio.to_thread(handle_mcp_rpc, body)
    if resp is None:
        return Response(status_code=204)
    return JSONResponse(resp)


@app.get("/api/v1/mcp/audit", dependencies=[Depends(require_api_auth)])
def mcp_audit_api(limit: int = 50):
    return {"audit": read_mcp_audit(limit)}


@app.get("/api/v1/mcp/configs", dependencies=[Depends(require_api_auth)])
def mcp_configs_api():
    st = load_settings()
    base = f"http://{HOST}:{PORT}"
    tok = st["mcp_token"]
    api_key = st["api_key"]
    json_cfg = {
        "mcpServers": {
            "muse-agent-studio": {
                "url": f"{base}/mcp",
                "headers": {"Authorization": f"Bearer {tok}"},
            }
        }
    }
    codex_toml = (
        f'[mcp_servers.muse_agent_studio]\n'
        f'url = "{base}/mcp"\n'
        f'bearer_token_env_var = "MUSE_MCP_TOKEN"\n'
        f'# Hoặc header trực tiếp: Authorization: Bearer {tok}\n'
    )
    curl_sample = (
        f'curl -X POST "{base}/api/v1/jobs" \\\n'
        f'  -H "Authorization: Bearer {api_key}" \\\n'
        f'  -H "Content-Type: application/json" \\\n'
        f'  -d \'{{"template_id":"001_nha_xuong","product_id":"1731538566295553898","character_id":"nv4"}}\''
    )
    return {
        "mcp_url": f"{base}/mcp",
        "api_base": f"{base}/api/v1",
        "antigravity_claude_cursor_json": json.dumps(json_cfg, indent=2, ensure_ascii=False),
        "codex_toml": codex_toml,
        "curl_sample": curl_sample,
    }


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
