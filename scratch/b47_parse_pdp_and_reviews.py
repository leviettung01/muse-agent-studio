import json
import math
import pathlib
import re
import requests
from PIL import Image, ImageDraw, ImageFont

PID = "1734836009488975774"
OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b47_duo_ref"
)
PROJ_DIR = pathlib.Path(
    rf"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\{PID}\product_images"
)

# 1. Inspect _pdp___MODERN_ROUTER_DATA__.json
rd_path = OUT_DIR / "_pdp___MODERN_ROUTER_DATA__.json"
if rd_path.is_file():
    rd = json.loads(rd_path.read_text(encoding="utf-8"))
    pg = (rd.get("loaderData") or {}).get("(region)/pdp/(product_name_slug$)/(product_id)/page") or {}
    print("PDP waf_decision:", pg.get("waf_decision"))
    print("PDP bot_info:", pg.get("bot_info"))
    pc = pg.get("page_config") or {}
    print("PDP page_config keys:", list(pc.keys()) if isinstance(pc, dict) else type(pc))
    rd_str = json.dumps(rd, ensure_ascii=False)
    print("PDP 'Akeio' matches:", len(re.findall(r"Akeio", rd_str, re.I)))
    for m in re.finditer(r"Akeio", rd_str, re.I):
        print("  snippet:", rd_str[max(0, m.start() - 80) : m.end() + 200])
        break

# 2. Inspect shop_products
sp_path = OUT_DIR / "shop_7494505575960053662_products.json"
if sp_path.is_file():
    sp = json.loads(sp_path.read_text(encoding="utf-8"))
    for k in ("showcase_product_list", "search_item", "product_info"):
        val = sp.get(k)
        s = json.dumps(val, ensure_ascii=False)
        if PID in s:
            print(f"\nshop[{k}] contains {PID}, len={len(s)}")
            for m in re.finditer(PID, s):
                print("  snippet:", s[max(0, m.start() - 100) : m.end() + 600])
                break

# 3. Inspect review_list images in detail_raw.json
det = json.loads((OUT_DIR / f"product_{PID}_detail_raw.json").read_text(encoding="utf-8"))
revs = ((det.get("review_list") or {}).get("data") or {}).get("review_items") or []
rev_dir = OUT_DIR / "_tmp_reviews"
rev_dir.mkdir(parents=True, exist_ok=True)
rev_tiles = []
for idx, ri in enumerate(revs):
    rv = (ri.get("review_item") or {}).get("review") or {}
    for j, im in enumerate(rv.get("images") or []):
        ul = im.get("url_list") or []
        if not ul:
            continue
        u = ul[0]
        try:
            r = requests.get(u, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.tiktok.com/"}, timeout=15)
            if r.status_code == 200 and len(r.content) > 2000:
                p = rev_dir / f"rev_{idx}_{j}.jpg"
                p.write_bytes(r.content)
                pil = Image.open(p).convert("RGB")
                tw = 320
                th = max(1, int(round(pil.height * (tw / pil.width))))
                pil = pil.resize((tw, th), Image.Resampling.LANCZOS)
                draw = ImageDraw.Draw(pil)
                draw.rectangle([4, 4, 150, 30], fill=(0, 0, 0))
                draw.text((8, 8), f"rev_{idx}_{j}", fill=(255, 230, 0))
                rev_tiles.append((p, pil))
        except Exception as e:
            print(f"rev_{idx}_{j} err: {e}")

print(f"\nDownloaded {len(rev_tiles)} review images")
if rev_tiles:
    cols = 4
    rows = math.ceil(len(rev_tiles) / cols)
    max_h = max(t[1].height for t in rev_tiles)
    tw = 320
    canvas = Image.new("RGB", (cols * tw, rows * max_h), (20, 20, 24))
    for k, (_, im) in enumerate(rev_tiles):
        r = k // cols
        c = k % cols
        canvas.paste(im, (c * tw, r * max_h))
    sheet = OUT_DIR / "reviews_sheet.jpg"
    canvas.save(sheet, quality=90)
    print(f"Saved review sheet: {sheet}")
