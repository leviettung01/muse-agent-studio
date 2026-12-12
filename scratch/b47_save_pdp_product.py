import json
import math
import pathlib
import re
import sys
import time
import requests
from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import PROJECTS_DIR
from core.store import STORE

PID = "1734836009488975774"
OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b47_duo_ref"
)
PROJ_DIR = PROJECTS_DIR / PID / "product_images"
PROJ_DIR.mkdir(parents=True, exist_ok=True)

pc = json.loads((OUT_DIR / "_pdp_page_config.json").read_text(encoding="utf-8"))
pi_comp = pc["components_map"][3]["component_data"]
p = pi_comp["product_info"]

# 1. Extract images from p['images'], p['sale_props'], p['desc_blocks']
def pick_best_url(img_obj: dict) -> str:
    if not isinstance(img_obj, dict):
        return ""
    for key in ("urls", "url_list"):
        arr = img_obj.get(key)
        if isinstance(arr, list) and arr:
            # Prefer 800x800 or origin over 200x200
            for u in arr:
                if isinstance(u, str) and ("800:800" in u or "origin" in u or "1000:1000" in u):
                    return u
            return str(arr[0])
    return ""


raw_img_urls = []
for im in p.get("images") or []:
    u = pick_best_url(im)
    if u:
        raw_img_urls.append(("gallery", u))

for sp in p.get("sale_props") or []:
    for val in sp.get("sale_prop_values") or []:
        im = val.get("image") or {}
        u = pick_best_url(im)
        if u:
            raw_img_urls.append((f"sku_{val.get('prop_value','')}", u))

desc_texts = []
for blk in p.get("desc_blocks") or []:
    if not isinstance(blk, dict):
        continue
    btype = blk.get("type") or blk.get("block_type") or ""
    if blk.get("text"):
        desc_texts.append(str(blk["text"]).strip())
    if isinstance(blk.get("content"), list):
        for item in blk["content"]:
            if isinstance(item, str) and item.strip():
                desc_texts.append(f"- {item.strip()}")
    if isinstance(blk.get("paragraphs"), list):
        for para in blk["paragraphs"]:
            if isinstance(para, dict) and para.get("text"):
                desc_texts.append(str(para["text"]).strip())
            elif isinstance(para, str):
                desc_texts.append(para.strip())
    if isinstance(blk.get("image"), dict):
        u = pick_best_url(blk["image"])
        if u:
            raw_img_urls.append(("desc_block", u))
    if isinstance(blk.get("images"), list):
        for im in blk["images"]:
            u = pick_best_url(im)
            if u:
                raw_img_urls.append(("desc_block", u))

# Deduplicate image URLs by URI/base path
dedup_urls = []
seen_base = set()
for tag, u in raw_img_urls:
    base = re.sub(r"~tplv-[^/?]+", "", u.split("?")[0])
    if base not in seen_base:
        seen_base.add(base)
        dedup_urls.append((tag, u))

# Download to temporary staging names first, then replace prod_*.jpg only after download succeeds
saved_imgs = []
img_dims = []
for idx, (tag, u) in enumerate(dedup_urls, 1):
    urls_to_try = [u]
    if "p16-oec-sg" in u:
        urls_to_try.append(u.replace("p16-oec-sg", "p19-oec-sg"))
    content = None
    for attempt in range(4):
        cand_u = urls_to_try[attempt % len(urls_to_try)]
        try:
            r = requests.get(cand_u, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://shop.tiktok.com/"}, timeout=20)
            if r.status_code == 200 and len(r.content) >= 2000:
                content = r.content
                break
        except Exception as exc:
            if attempt == 3:
                print(f"Err downloading {tag} {cand_u}: {exc}")
            time.sleep(2.0 * (attempt + 1))
    if not content:
        continue
    tmp = PROJ_DIR / f"_tmp_{idx}.bin"
    tmp.write_bytes(content)
    dst = PROJ_DIR / f"prod_{len(saved_imgs) + 1}.jpg"
    with Image.open(tmp) as im:
        im.convert("RGB").save(dst, format="JPEG", quality=94)
        img_dims.append({"file": dst.name, "tag": tag, "w": im.width, "h": im.height})
    tmp.unlink(missing_ok=True)
    saved_imgs.append(str(dst))

# Remove any leftover higher-numbered prod_*.jpg if count decreased
for old in PROJ_DIR.glob("prod_*.jpg"):
    if str(old) not in saved_imgs:
        old.unlink()

# 2. Extract specs, variations, price, seller
specs_list = []
for sp in p.get("specifications") or []:
    if isinstance(sp, dict):
        name = sp.get("name") or sp.get("prop_name") or ""
        val = sp.get("value") or sp.get("prop_value") or ""
        if name or val:
            specs_list.append({"name": name, "value": val})

variations = []
for sp in p.get("sale_props") or []:
    if isinstance(sp, dict):
        pname = sp.get("prop_name") or ""
        vals = [v.get("prop_value") for v in (sp.get("sale_prop_values") or []) if isinstance(v, dict) and v.get("prop_value")]
        if pname:
            variations.append({"name": pname, "values": vals})

skus_summary = []
for sk in p.get("skus") or []:
    if isinstance(sk, dict):
        skus_summary.append(
            {
                "sku_id": sk.get("sku_id"),
                "price": (sk.get("price") or {}).get("real_price") or (sk.get("price") or {}).get("sale_price"),
                "original_price": (sk.get("price") or {}).get("original_price"),
                "stock": sk.get("stock"),
                "sale_prop_value_ids": sk.get("sale_prop_value_ids"),
                "sku_sale_props": sk.get("sku_sale_props"),
            }
        )

price_obj = p.get("price") or {}
seller_obj = p.get("seller") or pi_comp.get("shop_info") or {}
shop_name = seller_obj.get("name") or seller_obj.get("shop_name") or "Anvitra - Chuyên Gia Dạ Dày"

desc_text = "\n".join(x for x in desc_texts if x)
info_path = PROJ_DIR / "info.json"
record = {
    "product_id": PID,
    "title": p.get("title") or "",
    "shop_name": shop_name,
    "seller_id": p.get("seller_id") or seller_obj.get("seller_id") or "7494505575960053662",
    "price": price_obj.get("real_price") or price_obj.get("format_price") or "",
    "original_price": price_obj.get("original_price") or "",
    "discount": price_obj.get("discount") or "",
    "sold_count": str(p.get("sold_count") or ""),
    "rating": (p.get("review") or {}).get("rating") or "",
    "review_count": (p.get("review") or {}).get("review_count") or "",
    "categories": [c.get("category_name") for c in (pi_comp.get("categories") or []) if isinstance(c, dict) and c.get("category_name")],
    "specifications": specs_list,
    "description": desc_text,
    "variations": variations,
    "skus": skus_summary,
    "logistic": p.get("logistic") or {},
    "images": saved_imgs,
    "image_meta": img_dims,
    "pdp_url": f"https://shop.tiktok.com/vn/pdp/{PID}",
    "source": "pdp_modern_router_data",
    "info_path": str(info_path),
    "fetched_at": int(time.time()),
}
info_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
STORE.upsert_product(record)

# Save raw product_info from PDP for full transparency
(OUT_DIR / f"product_{PID}_pdp_info.json").write_text(json.dumps(pi_comp, ensure_ascii=False, indent=2), encoding="utf-8")

# Build prod_sheet.jpg
tiles = []
for p_str, meta in zip(saved_imgs, img_dims):
    im = Image.open(p_str).convert("RGB")
    tw = 360
    th = max(1, int(round(im.height * (tw / im.width))))
    im = im.resize((tw, th), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(im)
    lbl = f"{meta['file']} ({meta['tag']}) {meta['w']}x{meta['h']}"
    draw.rectangle([4, 4, 354, 28], fill=(0, 0, 0))
    draw.text((8, 8), lbl[:48], fill=(255, 230, 0))
    tiles.append(im)

if tiles:
    cols = 4 if len(tiles) >= 4 else len(tiles)
    rows = math.ceil(len(tiles) / cols)
    max_h = max(t.height for t in tiles)
    tw = 360
    canvas = Image.new("RGB", (cols * tw, rows * max_h), (18, 18, 22))
    for i, t in enumerate(tiles):
        r, c = i // cols, i % cols
        canvas.paste(t, (c * tw, r * max_h))
    canvas.save(OUT_DIR / "prod_sheet.jpg", quality=92)

print("=== PDP Product Saved ===")
print("Title:", record["title"])
print("Shop:", record["shop_name"], "| Seller ID:", record["seller_id"])
print("Price:", record["price"], "| Original:", record["original_price"], "| Discount:", record["discount"])
print("Sold:", record["sold_count"], "| Rating:", record["rating"], "| Reviews:", record["review_count"])
print("Specifications:", json.dumps(specs_list, ensure_ascii=False))
print("Variations:", json.dumps(variations, ensure_ascii=False))
print("SKUs:", json.dumps(skus_summary, ensure_ascii=False))
print("Images saved:", len(saved_imgs))
for m in img_dims:
    print(" ", m)
print("\nDescription text:\n", desc_text[:2500])
