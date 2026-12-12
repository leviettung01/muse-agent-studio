import json
import pathlib
import re
import sys
import time
import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.product_crawler import UA_DESKTOP
from core.tiktok_api import CHOCODE

PID = "1734836009488975774"
SELLER = "7494505575960053662"
OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b47_duo_ref"
)

# 1. Inspect aff_raw.json
aff = json.loads((OUT_DIR / f"product_{PID}_aff_raw.json").read_text(encoding="utf-8"))
print("=== aff_raw product_info ===")
print(json.dumps(aff.get("product_info"), ensure_ascii=False, indent=2)[:2500])

# 2. Inspect review_list inside detail_raw.json
det = json.loads((OUT_DIR / f"product_{PID}_detail_raw.json").read_text(encoding="utf-8"))
revs = (det.get("review_list") or {}).get("data") or {}
print("\n=== review_list items ===")
rev_img_urls = []
for i, ri in enumerate(revs.get("review_items") or []):
    rv = (ri.get("review_item") or {}).get("review") or {}
    sku = ri.get("sku_specification") or ""
    txt = rv.get("text") or ""
    imgs = []
    for im in rv.get("images") or []:
        ul = im.get("url_list") or []
        if ul:
            imgs.append(ul[0])
            rev_img_urls.append(ul[0])
    print(f"rev[{i}] sku={sku!r} rating={rv.get('rating')} text={txt[:150]!r} imgs={len(imgs)}")

# 3. Check Chrome CDP
try:
    r = requests.get("http://127.0.0.1:9222/json/version", timeout=2)
    print("\nChrome CDP 9222:", r.status_code, r.text[:200])
except Exception as e:
    print("\nChrome CDP 9222 not active:", e)

# 4. Try SPAI Auto directly to see exact response
try:
    r = requests.post(
        "https://tools.spaiauto.com/api.php",
        json={"action": "extract_product", "url": f"https://shop.tiktok.com/vn/pdp/{PID}", "recaptcha_token": ""},
        headers={
            "Content-Type": "application/json",
            "Origin": "https://tools.spaiauto.com",
            "Referer": "https://tools.spaiauto.com/lay-thong-tin-san-pham",
            "User-Agent": UA_DESKTOP,
        },
        timeout=15,
    )
    print("\nSPAI Auto:", r.status_code, r.text[:600])
except Exception as e:
    print("\nSPAI Auto error:", e)

# 5. Try fetching PDP HTML
for u in (
    f"https://www.tiktok.com/view/product/{PID}",
    f"https://shop.tiktok.com/vn/pdp/{PID}",
):
    try:
        r = requests.get(
            u,
            headers={"User-Agent": UA_DESKTOP, "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8"},
            allow_redirects=True,
            timeout=20,
        )
        scripts = re.findall(r'<script[^>]*id="([^"]+)"[^>]*>(.*?)</script>', r.text, re.S)
        print(f"\nPDP {u} -> {r.status_code} final={r.url} len={len(r.text)} scripts={[(s, len(c)) for s,c in scripts]}")
        for s, c in scripts:
            if len(c) > 500:
                (OUT_DIR / f"_pdp_{s}.json").write_text(c, encoding="utf-8")
    except Exception as e:
        print(f"\nPDP {u} error:", e)

# 6. Try ChoCode get_shop_products & search_shop_products
time.sleep(6.5)
try:
    sp = CHOCODE.get_shop_products(seller_id=SELLER, keyword="Akeio", count=20)
    (OUT_DIR / f"shop_{SELLER}_products.json").write_text(json.dumps(sp, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nget_shop_products keys:", list(sp.keys()) if isinstance(sp, dict) else type(sp))
    print(json.dumps(sp, ensure_ascii=False)[:1500])
except Exception as e:
    print("\nget_shop_products error:", e)

time.sleep(6.5)
try:
    ssp = CHOCODE.search_shop_products("Akeio Sụn Khớp", count=10)
    (OUT_DIR / "search_shop_akeio.json").write_text(json.dumps(ssp, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nsearch_shop_products:", json.dumps(ssp, ensure_ascii=False)[:1500])
except Exception as e:
    print("\nsearch_shop_products error:", e)
