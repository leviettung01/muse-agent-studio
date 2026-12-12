import json
import pathlib
import re
import time
import urllib.parse
import urllib.request
from typing import Any

import requests
from PIL import Image

from .config import DATA_DIR, PROJECTS_DIR, load_settings, push_log
from .store import STORE
from .tiktok_api import CHOCODE, extract_product_record_from_chocode, resolve_chocode_api_key

REPO_CATALOG_FILE = DATA_DIR / "repo_research_catalog.json"

UA_DESKTOP = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36"
)


def extract_product_id(raw_input: str) -> str:
    s = (raw_input or "").strip()
    if not s:
        return ""
    patterns = [
        r"product[/_]?id=([0-9]{12,25})",
        r"/product/([0-9]{12,25})",
        r"/pdp/([0-9]{12,25})",
        r"/p/([0-9]{12,25})",
        r"sku_id=([0-9]{12,25})",
        r"\b([0-9]{15,22})\b",
    ]
    for pat in patterns:
        m = re.search(pat, s, re.IGNORECASE)
        if m:
            return m.group(1)
    return ""


def resolve_input_to_pid(raw_input: str) -> tuple[str, str]:
    """Return (product_id, fallback_og_title)."""
    pid = extract_product_id(raw_input)
    if pid:
        return pid, ""
    s = raw_input.strip()
    url_m = re.search(r"https?://[^\s]+", s)
    if not url_m:
        return "", ""
    url = url_m.group(0)
    try:
        r = requests.get(
            url,
            allow_redirects=True,
            timeout=6,
            headers={"User-Agent": UA_DESKTOP, "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8"},
        )
        pid = extract_product_id(r.url) or extract_product_id(r.text[:12000])
        og = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', r.text, re.I)
        return pid, (og.group(1).strip() if og else "")
    except Exception:
        return "", ""


def to_pdp_url(pid: str) -> str:
    return f"https://shop.tiktok.com/vn/pdp/{pid}"


def _download_and_normalize_images(urls: list[str], out_dir: pathlib.Path, max_images: int = 12) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    seen_base: set[str] = set()
    idx = 1
    for u in urls:
        if idx > max_images:
            break
        if not isinstance(u, str) or not u.startswith("http"):
            continue
        low = u.lower()
        if any(b in low for b in ("avatar", "icon", "logo", "badge", "flag", "captcha", "verify", ".svg", ".gif", "100x100", "64x64")):
            continue
        base = re.sub(r"~tplv-[^/?]+", "", u.split("?")[0])
        if base in seen_base:
            continue
        seen_base.add(base)
        try:
            req = urllib.request.Request(
                u,
                headers={"User-Agent": UA_DESKTOP, "Referer": "https://www.tiktok.com/"},
            )
            raw = urllib.request.urlopen(req, timeout=15).read()
            if len(raw) <= 2000:
                continue
            tmp = out_dir / f"_dl_{idx}.tmp"
            tmp.write_bytes(raw)
            dst = out_dir / f"prod_{idx}.jpg"
            with Image.open(tmp) as im:
                if im.width < 120 or im.height < 120:
                    tmp.unlink(missing_ok=True)
                    continue
                im.convert("RGB").save(dst, format="JPEG", quality=93)
            tmp.unlink(missing_ok=True)
            saved.append(str(dst))
            idx += 1
        except Exception:
            continue
    return saved


def _crawl_via_repo_catalog(pid: str) -> dict[str, Any] | None:
    """Lookup product in synced Skill-Video-Veo 221-product catalog (HTTP CDN images)."""
    if not REPO_CATALOG_FILE.is_file():
        return None
    try:
        raw = json.loads(REPO_CATALOG_FILE.read_text(encoding="utf-8"))
        items = raw if isinstance(raw, list) else (raw.get("products") or raw.get("items") or [])
        for it in items:
            if not isinstance(it, dict):
                continue
            if str(it.get("id") or it.get("product_id") or "").strip() == str(pid):
                imgs = [u for u in (it.get("images") or []) if isinstance(u, str) and u.startswith("http")]
                desc_imgs = [u for u in (it.get("desc_images") or it.get("description_images") or []) if isinstance(u, str) and u.startswith("http")]
                price_val = it.get("price")
                price_str = f"{int(price_val):,}₫".replace(",", ".") if isinstance(price_val, (int, float)) and price_val > 0 else str(price_val or "")
                orig_val = it.get("original_price")
                orig_str = f"{int(orig_val):,}₫".replace(",", ".") if isinstance(orig_val, (int, float)) and orig_val > 0 else str(orig_val or "")
                return {
                    "product_id": pid,
                    "pdp_url": it.get("pdp_url") or to_pdp_url(pid),
                    "title": str(it.get("title") or it.get("name") or "").strip(),
                    "shop_name": str(it.get("shop_name") or ""),
                    "price": price_str,
                    "original_price": orig_str,
                    "sold_count": str(it.get("sold_total_label") or it.get("sold_count") or it.get("sold_total") or ""),
                    "description": str(it.get("description") or ""),
                    "variations": it.get("variations") or [],
                    "image_urls": imgs + desc_imgs,
                    "source": "repo_catalog",
                }
    except Exception:
        return None
    return None


def _crawl_via_spaiauto(pid: str, timeout: int = 14) -> dict[str, Any] | None:
    pdp_url = to_pdp_url(pid)
    try:
        r = requests.post(
            "https://tools.spaiauto.com/api.php",
            json={"action": "extract_product", "url": pdp_url, "recaptcha_token": ""},
            headers={
                "Content-Type": "application/json",
                "Origin": "https://tools.spaiauto.com",
                "Referer": "https://tools.spaiauto.com/lay-thong-tin-san-pham",
                "Accept": "*/*",
                "Accept-Language": "vi,en;q=0.9",
                "User-Agent": UA_DESKTOP,
            },
            timeout=timeout,
        )
        if r.status_code != 200:
            return None
        j = r.json()
        data = j.get("data") if isinstance(j, dict) else None
        if not isinstance(data, dict):
            return None
        title = (data.get("title") or "").strip()
        imgs = [u for u in (data.get("images") or []) if isinstance(u, str)]
        desc_imgs = [u for u in (data.get("description_images") or []) if isinstance(u, str)]
        if not title and not imgs:
            return None
        return {
            "product_id": pid,
            "pdp_url": pdp_url,
            "title": title,
            "shop_name": str(data.get("shop_name") or ""),
            "price": str(data.get("price") or ""),
            "original_price": str(data.get("original_price") or ""),
            "sold_count": str(data.get("sold_count") or ""),
            "description": str(data.get("description") or ""),
            "variations": data.get("variations") or [],
            "image_urls": imgs + desc_imgs,
            "source": "spaiauto",
        }
    except Exception:
        return None


def _crawl_via_direct_og(pid: str, timeout: int = 10) -> dict[str, Any] | None:
    """Lightweight direct PDP meta/embedded JSON fetch (no browser needed when unblocked)."""
    pdp_url = to_pdp_url(pid)
    try:
        r = requests.get(
            pdp_url,
            headers={"User-Agent": UA_DESKTOP, "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8"},
            timeout=timeout,
            allow_redirects=True,
        )
        if r.status_code != 200:
            return None
        html = r.text
        og_t = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        og_i = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        og_d = re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:description|description)["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        title = og_t.group(1).strip() if og_t else ""
        if title.lower() in ("", "tiktok", "tiktok shop", "security check", "verify"):
            return None
        imgs = []
        if og_i:
            u = og_i.group(1).strip()
            # Upgrade TikTok CDN thumbnail template to 1000x1000 where applicable
            u = re.sub(r"resize-[a-z]+:\d+:\d+", "resize-jpeg:1000:1000", u)
            imgs.append(u)
        return {
            "product_id": pid,
            "pdp_url": pdp_url,
            "title": title,
            "shop_name": "",
            "price": "",
            "original_price": "",
            "sold_count": "",
            "description": og_d.group(1).strip()[:500] if og_d else "",
            "variations": [],
            "image_urls": imgs,
            "source": "pdp_meta",
        }
    except Exception:
        return None


def _crawl_via_logged_in_chrome_cdp(pid: str, cdp_port: int = 9222) -> dict[str, Any] | None:
    """
    Connect to an already-open local Chrome debug session (127.0.0.1:<port>)
    to extract embedded TikTok Shop JSON/DOM cleanly.
    Reuses an already-open tab for `pid` if present (so user-verified tabs work immediately).
    If an interactive security check is detected, leaves the tab open and returns status='NEED_USER_VERIFY'.
    """
    try:
        ver = requests.get(f"http://127.0.0.1:{cdp_port}/json/version", timeout=2)
        if ver.status_code != 200:
            return None
        import websocket  # websocket-client
    except Exception:
        return None

    target_url = f"https://shop.tiktok.com/view/product/{pid}?region=VN&locale=vi-VN"
    created_new = False
    try:
        existing_tabs = requests.get(f"http://127.0.0.1:{cdp_port}/json", timeout=3).json()
        tab = next(
            (t for t in existing_tabs if t.get("type") == "page" and pid in str(t.get("url", ""))),
            None,
        )
        if not tab:
            tab = requests.put(f"http://127.0.0.1:{cdp_port}/json/new?{urllib.parse.quote(target_url)}", timeout=5).json()
            created_new = True
        ws_url = tab.get("webSocketDebuggerUrl")
        tid = tab.get("id")
        if not ws_url:
            return None
        ws = websocket.create_connection(ws_url, timeout=15)
        seq = 0

        def send(method: str, params: dict | None = None) -> dict:
            nonlocal seq
            seq += 1
            ws.send(json.dumps({"id": seq, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == seq:
                    return msg.get("result", {})

        send("Page.enable")
        send("Runtime.enable")
        time.sleep(4.5 if created_new else 1.0)
        js = r"""
        (() => {
          const titleText = (document.title || '').toLowerCase();
          const bodyText = (document.body ? document.body.innerText : '').toLowerCase();
          if (titleText.includes('verify') || titleText.includes('security check') || document.querySelector('[class*="captcha"], #captcha_container')) {
            return { need_verify: true };
          }
          const res = { title: '', shop_name: '', price: '', original_price: '', sold_count: '', description: '', variations: [], image_urls: [] };
          for (const sel of ['#__MODERN_ROUTER_DATA__', '#__UNIVERSAL_DATA_FOR_WEB__', '#RENDER_DATA', '#__NEXT_DATA__']) {
            const el = document.querySelector(sel);
            if (!el || !el.textContent) continue;
            try {
              const obj = JSON.parse(el.textContent);
              const walk = (o, d) => {
                if (!o || typeof o !== 'object' || d > 14) return;
                if (o.product_base || o.productInfo) {
                  const pb = o.product_base || o.productInfo;
                  if (pb.title && !res.title) res.title = String(pb.title);
                  if (pb.price && !res.price) res.price = String(pb.price.real_price || pb.price.sale_price || pb.price.format_price || '');
                  if (pb.images && Array.isArray(pb.images)) {
                    for (const im of pb.images) {
                      const u = (im.url_list && im.url_list[0]) || im.url || (typeof im === 'string' ? im : '');
                      if (u) res.image_urls.push(u);
                    }
                  }
                  if (pb.desc_detail && !res.description) res.description = String(pb.desc_detail).slice(0, 1500);
                }
                if (o.seller && o.seller.name && !res.shop_name) res.shop_name = String(o.seller.name);
                for (const v of Object.values(o)) walk(v, d + 1);
              };
              walk(obj, 0);
            } catch (e) {}
          }
          if (!res.title) {
            const h1 = document.querySelector('h1, [data-testid*="product-title"], [class*="title-"]');
            if (h1) res.title = h1.innerText.trim();
          }
          if (!res.description && bodyText.length > 60) {
            res.description = (document.body.innerText || '').slice(0, 1400);
          }
          for (const img of document.querySelectorAll('img')) {
            if ((img.naturalWidth || 0) >= 160 && img.src && /ibyteimg|tiktokcdn|ttcdn/i.test(img.src)) {
              res.image_urls.push(img.src);
            }
          }
          return res;
        })()
        """
        ev = send("Runtime.evaluate", {"expression": js, "returnByValue": True})
        val = (ev.get("result") or {}).get("value") or {}
        ws.close()
        if val.get("need_verify"):
            return {"status": "NEED_USER_VERIFY", "product_id": pid, "pdp_url": target_url}
        if created_new and tid:
            try:
                requests.get(f"http://127.0.0.1:{cdp_port}/json/close/{tid}", timeout=2)
            except Exception:
                pass
        if not val.get("title") and not val.get("image_urls"):
            return None
        val["product_id"] = pid
        val["pdp_url"] = to_pdp_url(pid)
        val["source"] = "chrome_cdp"
        return val
    except Exception:
        return None


def _crawl_via_chocode(pid: str, require_key: bool = False) -> dict[str, Any] | None:
    """Crawl real-time TikTok Shop PDP, SKUs & Affiliate info via ChoCode TikTok App API."""
    key, _ = resolve_chocode_api_key()
    if not key:
        if require_key:
            raise ValueError(
                "Chưa cấu hình ChoCode X-API-Key. Hãy vào tab 'Research TikTok API' để nhập khóa ChoCode."
            )
        return None
    detail_resp: dict[str, Any] | None = None
    aff_resp: dict[str, Any] | None = None
    skus_resp: dict[str, Any] | None = None
    try:
        detail_resp = CHOCODE.get_product_detail(pid)
    except Exception:
        detail_resp = None
    record = extract_product_record_from_chocode(pid, detail_resp=detail_resp)
    if record is None or not record.get("image_urls") or not record.get("title"):
        try:
            aff_resp = CHOCODE.get_product_affiliate_info(pid)
        except Exception:
            aff_resp = None
        try:
            skus_resp = CHOCODE.get_product_skus(pid)
        except Exception:
            skus_resp = None
        record = extract_product_record_from_chocode(
            pid,
            detail_resp=detail_resp,
            skus_resp=skus_resp,
            aff_resp=aff_resp,
        )
    return record


def crawl_product(raw_input: str, method: str = "auto", max_images: int = 12, force_refresh: bool = False) -> dict[str, Any]:
    """
    Crawl product metadata and images by Product ID or TikTok Shop URL.
    Order for method='auto': Local Cache -> SPAI Auto API -> Repo Catalog -> ChoCode API (if configured) -> Direct PDP OG -> Local Chrome CDP.
    """
    pid, og_fallback_title = resolve_input_to_pid(raw_input)
    if not pid:
        raise ValueError("Không trích xuất được Product ID (12–25 chữ số) từ đầu vào.")

    proj_img_dir = PROJECTS_DIR / pid / "product_images"
    info_path = proj_img_dir / "info.json"

    # Tier 1: Local cache
    if not force_refresh:
        cached = STORE.get_product(pid)
        if cached and cached.get("images") and all(pathlib.Path(p).is_file() for p in cached["images"][:1]):
            return {**cached, "cached": True}
        if info_path.is_file():
            existing_imgs = sorted(str(p) for p in proj_img_dir.glob("prod_*.jpg"))
            if existing_imgs:
                info = json.loads(info_path.read_text(encoding="utf-8"))
                info["images"] = existing_imgs
                info["info_path"] = str(info_path)
                STORE.upsert_product(info)
                return {**info, "cached": True}

    push_log(f"Đang crawl sản phẩm ID {pid} (method={method})...", "info", "crawler")
    st = load_settings()
    cdp_port = int(st.get("tiktok_chrome_cdp_port") or 9222)
    raw_data: dict[str, Any] | None = None

    if method == "chocode":
        raw_data = _crawl_via_chocode(pid, require_key=True)
    if raw_data is None and method in ("auto", "spaiauto"):
        raw_data = _crawl_via_spaiauto(pid)
    if raw_data is None and method in ("auto", "spaiauto", "catalog"):
        raw_data = _crawl_via_repo_catalog(pid)
    if raw_data is None and method == "auto":
        raw_data = _crawl_via_chocode(pid, require_key=False)
    if raw_data is None and method in ("auto", "meta"):
        raw_data = _crawl_via_direct_og(pid)
    if raw_data is None and method in ("auto", "browser"):
        raw_data = _crawl_via_logged_in_chrome_cdp(pid, cdp_port=cdp_port)

    if raw_data and raw_data.get("status") == "NEED_USER_VERIFY":
        push_log(f"Sản phẩm {pid} gặp xác minh trên trình duyệt — cần người dùng xác nhận trực tiếp trên Chrome.", "warn", "crawler")
        return {
            "ok": False,
            "status": "NEED_USER_VERIFY",
            "product_id": pid,
            "pdp_url": to_pdp_url(pid),
            "message": "Trang TikTok Shop đang yêu cầu xác minh trên trình duyệt. Hãy mở Chrome và xác nhận thủ công hoặc tải ảnh sản phẩm lên.",
        }

    if raw_data is None:
        raise RuntimeError(
            f"Không thể lấy thông tin sản phẩm {pid} tự động (SPAI Auto / ChoCode / PDP / Chrome CDP :{cdp_port}). "
            "Hãy kiểm tra kết nối mạng, cấu hình ChoCode API Key, mở Chrome đã đăng nhập TikTok Shop (--remote-debugging-port=9222), hoặc thêm ảnh thủ công."
        )

    if not raw_data.get("title") and og_fallback_title:
        raw_data["title"] = og_fallback_title

    saved_imgs = _download_and_normalize_images(raw_data.get("image_urls") or [], proj_img_dir, max_images=max_images)
    record = {
        "product_id": pid,
        "title": raw_data.get("title", ""),
        "shop_name": raw_data.get("shop_name", ""),
        "price": raw_data.get("price", ""),
        "original_price": raw_data.get("original_price", ""),
        "sold_count": raw_data.get("sold_count", ""),
        "description": raw_data.get("description", ""),
        "variations": raw_data.get("variations") or [],
        "images": saved_imgs,
        "pdp_url": raw_data.get("pdp_url") or to_pdp_url(pid),
        "source": raw_data.get("source", "auto"),
        "info_path": str(info_path),
        "fetched_at": int(time.time()),
    }
    proj_img_dir.mkdir(parents=True, exist_ok=True)
    info_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    STORE.upsert_product(record)
    push_log(f"Crawl thành công SP {pid}: '{record['title'][:50]}' ({len(saved_imgs)} ảnh)", "info", "crawler")
    return {**record, "cached": False}
