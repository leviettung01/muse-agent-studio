import asyncio
import json
import os
import pathlib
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
from core.mcp_server import handle_mcp_rpc, read_mcp_audit
from core.muse_worker import MUSE_POOL
from core.orchestrator import ORCHESTRATOR
from core.product_crawler import crawl_product
from core.proxy_forwarder import check_proxy_health, parse_proxy_line
from core.store import STORE, parse_bulk_cookie_lines, parse_cookie_input
from core.template_registry import REGISTRY, build_default_muse_plan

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
    allowed_roots = [DATA_DIR.resolve(), ASSETS_DIR.resolve(), TEMPLATES_DIR.resolve()]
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
    return HTMLResponse(idx.read_text(encoding="utf-8"))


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
    jobs = STORE.list_jobs(limit=200)
    du = shutil.disk_usage(OUTPUT_DIR)
    st = load_settings()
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
        "templates": REGISTRY.summary_counts(),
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
    results = []
    for ln in raw_lines:
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        parts = [p.strip() for p in s.split("|")]
        email = parts[0]
        totp = parts[1] if len(parts) >= 2 else ""
        prx = parts[2] if len(parts) >= 3 else ""
        res = await asyncio.to_thread(MUSE_POOL.auto_login_single, email, totp, prx, enforce_us_ca, headless)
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
    proxies = [p for p in STORE.list_proxies() if p.get("status") != "dead"]
    if not proxies:
        raise HTTPException(status_code=400, detail="Không có proxy khả dụng để phân bổ.")
    accs = STORE.list_accounts(include_secrets=False)
    assigned = 0
    for idx, acc in enumerate(accs):
        prx = proxies[idx % len(proxies)]
        STORE.patch_account(acc["id"], {"proxy": prx["raw"], "proxy_country": prx.get("country_code", "")})
        assigned += 1
    push_log(f"Đã gán tự động proxy 1-1 cho {assigned} tài khoản Muse.", "info", "proxies")
    return {"ok": True, "assigned": assigned}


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
    return {"templates": REGISTRY.list_video_templates()}


@app.get("/api/v1/templates/video/{tid}", dependencies=[Depends(require_api_auth)])
def templates_video_detail(tid: str):
    d = REGISTRY.get_video_template_detail(tid)
    if not d:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy template {tid}")
    return d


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
