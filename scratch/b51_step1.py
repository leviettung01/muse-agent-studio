import json
import math
import pathlib
import re
import sys
import time
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(ROOT))

from core.config import PROJECTS_DIR
from core.product_crawler import (
    UA_DESKTOP,
    _download_and_normalize_images,
    crawl_product,
    extract_product_id,
)
from core.store import STORE
from core.tiktok_api import (
    CHOCODE,
    extract_aweme_id,
    extract_product_record_from_chocode,
    extract_shop_anchors,
)

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b51_top3_research"
)
OUT_DIR.mkdir(parents=True, exist_ok=True)
LOCAL_SCRATCH = ROOT / "scratch"
LOCAL_SCRATCH.mkdir(parents=True, exist_ok=True)

INPUT_URL = "https://vt.tiktok.com/ZS95KQKnscH7g-Yzrkz/"

_LAST_CHOCODE_TS = 0.0


def chocode_call(fn, *args, **kwargs):
    global _LAST_CHOCODE_TS
    for attempt in range(4):
        elapsed = time.time() - _LAST_CHOCODE_TS
        if elapsed < 6.8:
            wait_s = 6.8 - elapsed
            time.sleep(wait_s)
        _LAST_CHOCODE_TS = time.time()
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            msg = str(e)
            if "429" in msg and attempt < 3:
                print(f"[RATE_LIMIT] Hit 429 on {fn.__name__}, sleeping 25s (attempt {attempt+1})...")
                time.sleep(25.0)
                continue
            raise


def resolve_url(url: str) -> dict[str, Any]:
    r = requests.get(
        url,
        allow_redirects=True,
        timeout=15,
        headers={
            "User-Agent": UA_DESKTOP,
            "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8",
        },
    )
    final_url = r.url
    pid = extract_product_id(final_url) or extract_product_id(r.text[:25000])
    aid = extract_aweme_id(final_url)
    # Be careful: extract_aweme_id matches any 15-22 digit number; only treat as aweme_id if /video/ or /photo/ or aweme_id= or != pid
    if aid and pid and aid == pid:
        aid = ""
    if not re.search(r"(/video/|/photo/|aweme_id=)", final_url, re.I):
        # check if there's an og:url with /video/
        og_url_m = re.search(
            r'<meta[^>]+property=["\']og:url["\'][^>]+content=["\']([^"\']+)["\']',
            r.text[:25000],
            re.I,
        )
        if og_url_m and re.search(r"(/video/|/photo/)", og_url_m.group(1), re.I):
            aid = extract_aweme_id(og_url_m.group(1))
        elif "/product/" in final_url or "/pdp/" in final_url or "product_id=" in final_url:
            aid = ""

    og_title_m = re.search(
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
        r.text[:25000],
        re.I,
    )
    og_desc_m = re.search(
        r'<meta[^>]+(?:property|name)=["\'](?:og:description|description)["\'][^>]+content=["\']([^"\']+)["\']',
        r.text[:25000],
        re.I,
    )
    return {
        "input_url": url,
        "status_code": r.status_code,
        "final_url": final_url,
        "product_id": pid,
        "aweme_id": aid,
        "og_title": og_title_m.group(1).strip() if og_title_m else "",
        "og_desc": og_desc_m.group(1).strip() if og_desc_m else "",
    }


def build_prod_contact_sheet(img_paths: list[str], out_path: pathlib.Path, title: str) -> str | None:
    imgs = []
    for p in img_paths:
        pp = pathlib.Path(p)
        if not pp.is_file():
            continue
        try:
            im = Image.open(pp).convert("RGB")
            tw = 360
            th = 360
            im.thumbnail((tw, th), Image.Resampling.LANCZOS)
            tile = Image.new("RGB", (tw, th), (245, 245, 245))
            tile.paste(im, ((tw - im.width) // 2, (th - im.height) // 2))
            draw = ImageDraw.Draw(tile)
            try:
                font = ImageFont.truetype("arial.ttf", 20)
            except Exception:
                font = ImageFont.load_default()
            lbl = pp.name
            bbox = draw.textbbox((0, 0), lbl, font=font)
            draw.rectangle([4, 4, 14 + (bbox[2] - bbox[0]), 14 + (bbox[3] - bbox[1])], fill=(0, 0, 0))
            draw.text((9, 8), lbl, fill=(255, 230, 0), font=font)
            imgs.append(tile)
        except Exception as e:
            print(f"Skipping image {p}: {e}")
    if not imgs:
        return None
    cols = min(4, len(imgs))
    rows = math.ceil(len(imgs) / cols)
    tw, th = 360, 360
    header_h = 46
    canvas = Image.new("RGB", (cols * tw, header_h + rows * th), (25, 25, 30))
    cdraw = ImageDraw.Draw(canvas)
    try:
        hfont = ImageFont.truetype("arial.ttf", 20)
    except Exception:
        hfont = ImageFont.load_default()
    cdraw.text((10, 12), f"{title[:80]} ({len(imgs)} imgs)", fill=(255, 255, 255), font=hfont)
    for idx, tile in enumerate(imgs):
        r = idx // cols
        c = idx % cols
        canvas.paste(tile, (c * tw, header_h + r * th))
    canvas.save(out_path, quality=92)
    return str(out_path)


def extract_specs_from_detail(detail_resp: dict[str, Any], skus_resp: dict[str, Any] | None, aff_resp: dict[str, Any] | None) -> dict[str, Any]:
    specs: dict[str, Any] = {}
    if not isinstance(detail_resp, dict):
        return specs
    pi_data = (detail_resp.get("product_info") or {}).get("data") or detail_resp.get("data") or {}
    products_list = pi_data.get("products") if isinstance(pi_data.get("products"), list) else []
    prod0 = products_list[0] if products_list else pi_data
    pb = prod0.get("product_base") or {}

    if pb.get("specifications"):
        specs["specifications"] = pb.get("specifications")
    if pb.get("desc_detail"):
        specs["desc_detail"] = pb.get("desc_detail")
    if pb.get("size_guide"):
        specs["size_guide"] = pb.get("size_guide")

    sale_props = []
    for sp in prod0.get("sale_props") or []:
        if isinstance(sp, dict):
            pname = sp.get("prop_name")
            vals = [
                v.get("prop_value")
                for v in (sp.get("sale_prop_values") or [])
                if isinstance(v, dict) and v.get("prop_value")
            ]
            if pname:
                sale_props.append({pname: vals})
    if sale_props:
        specs["sale_props"] = sale_props

    # Check dynamic components for product_attributes / description / specifications
    comp_hits = []
    for comp in prod0.get("components") or []:
        if not isinstance(comp, dict):
            continue
        ctype = str(comp.get("component_type") or comp.get("component_name") or "")
        if any(k in ctype.lower() for k in ("desc", "spec", "attr", "detail", "sku", "pack", "weight", "size", "param")):
            comp_hits.append({"type": ctype, "data": comp.get("component_data") or comp})
    if comp_hits:
        specs["components"] = comp_hits

    # Also check skus_resp
    if isinstance(skus_resp, dict):
        specs["skus_summary"] = skus_resp.get("data") or skus_resp

    # Also check aff_resp
    if isinstance(aff_resp, dict):
        specs["affiliate_summary"] = aff_resp.get("data") or aff_resp

    return specs


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    print("=== STEP 1A: Resolve URL ===")
    res = resolve_url(INPUT_URL)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    (OUT_DIR / "resolved_url.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    pid = res.get("product_id") or ""
    aid = res.get("aweme_id") or ""
    seller_id = None

    if not pid and aid:
        print(f"\nLink resolved to video aweme_id={aid}, fetching video detail via ChoCode...")
        vdet = chocode_call(CHOCODE.get_video_detail, aid)
        (LOCAL_SCRATCH / "b51_source_video_raw.json").write_text(json.dumps(vdet, ensure_ascii=False, indent=2), encoding="utf-8")
        aweme = vdet.get("aweme_detail") or vdet.get("data") or vdet
        anchors = extract_shop_anchors(aweme)
        print("Shop anchors found:", json.dumps(anchors, ensure_ascii=False, indent=2))
        if anchors:
            pid = anchors[0]["product_id"]
            seller_id = anchors[0].get("seller_id")

    if not pid:
        raise RuntimeError(f"Could not resolve product_id from {INPUT_URL}: {res}")

    print(f"\n=== STEP 1B: Crawl Product {pid} via ChoCode + Studio ===")
    detail_resp = None
    skus_resp = None
    aff_resp = None

    try:
        detail_resp = chocode_call(CHOCODE.get_product_detail, pid, seller_id=seller_id, aweme_id=aid or None)
        (LOCAL_SCRATCH / f"b51_{pid}_detail_raw.json").write_text(json.dumps(detail_resp, ensure_ascii=False, indent=2), encoding="utf-8")
        print("get_product_detail OK")
    except Exception as e:
        print("get_product_detail error:", e)

    try:
        skus_resp = chocode_call(CHOCODE.get_product_skus, pid, seller_id=seller_id, aweme_id=aid or None)
        (LOCAL_SCRATCH / f"b51_{pid}_skus_raw.json").write_text(json.dumps(skus_resp, ensure_ascii=False, indent=2), encoding="utf-8")
        print("get_product_skus OK")
    except Exception as e:
        print("get_product_skus error:", e)

    try:
        aff_resp = chocode_call(CHOCODE.get_product_affiliate_info, pid, seller_id=seller_id, aweme_id=aid or None)
        (LOCAL_SCRATCH / f"b51_{pid}_aff_raw.json").write_text(json.dumps(aff_resp, ensure_ascii=False, indent=2), encoding="utf-8")
        print("get_product_affiliate_info OK")
    except Exception as e:
        print("get_product_affiliate_info error:", e)

    record = extract_product_record_from_chocode(pid, detail_resp=detail_resp, skus_resp=skus_resp, aff_resp=aff_resp)
    # Also check if crawl_product (spaiauto/repo_catalog/etc.) has extra info or images
    studio_crawl = None
    try:
        studio_crawl = crawl_product(pid, method="auto", max_images=20, force_refresh=True)
        (LOCAL_SCRATCH / f"b51_{pid}_studio_crawl.json").write_text(json.dumps(studio_crawl, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        print("studio crawl_product(auto) fallback note:", e)

    proj_img_dir = PROJECTS_DIR / pid / "product_images"
    info_path = proj_img_dir / "info.json"

    # Merge best info and ensure all ChoCode + studio images are downloaded cleanly
    if record and record.get("image_urls"):
        saved_imgs = _download_and_normalize_images(record["image_urls"], proj_img_dir, max_images=20)
        merged = {
            "product_id": pid,
            "title": record.get("title") or (studio_crawl or {}).get("title") or res.get("og_title") or "",
            "shop_name": record.get("shop_name") or (studio_crawl or {}).get("shop_name") or "",
            "price": record.get("price") or (studio_crawl or {}).get("price") or "",
            "original_price": record.get("original_price") or (studio_crawl or {}).get("original_price") or "",
            "sold_count": record.get("sold_count") or (studio_crawl or {}).get("sold_count") or "",
            "description": record.get("description") or (studio_crawl or {}).get("description") or "",
            "variations": record.get("variations") or (studio_crawl or {}).get("variations") or [],
            "images": saved_imgs if saved_imgs else (studio_crawl or {}).get("images") or [],
            "pdp_url": record.get("pdp_url"),
            "source": "chocode+studio",
            "info_path": str(info_path),
            "fetched_at": int(time.time()),
        }
        proj_img_dir.mkdir(parents=True, exist_ok=True)
        info_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        STORE.upsert_product(merged)
    elif studio_crawl:
        merged = studio_crawl
    else:
        raise RuntimeError(f"Both ChoCode and studio crawl failed for {pid}")

    specs = extract_specs_from_detail(detail_resp or {}, skus_resp, aff_resp)
    (OUT_DIR / "product_specs_raw.json").write_text(json.dumps(specs, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "product_info.json").write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    sheet_path = build_prod_contact_sheet(merged.get("images") or [], OUT_DIR / "prod_sheet.jpg", f"PID {pid} | {merged.get('title','')}")
    print("\n=== STEP 1 COMPLETE ===")
    print("PRODUCT_ID:", pid)
    print("TITLE:", merged.get("title"))
    print("PRICE:", merged.get("price"), "| ORIG:", merged.get("original_price"))
    print("SOLD:", merged.get("sold_count"))
    print("SHOP:", merged.get("shop_name"))
    print("IMAGES_SAVED:", len(merged.get("images") or []))
    print("INFO_JSON:", info_path)
    print("PROD_SHEET:", sheet_path)


if __name__ == "__main__":
    main()
