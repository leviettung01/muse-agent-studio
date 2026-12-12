import json
import pathlib
import re
import sys

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE, get_kalodata_status

PID = "1738182650542195847"
SELLER = "7494541144290134151"
OUT_SCRATCH = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3")

print("KaloData status:", get_kalodata_status())

# 1. Try get_product_detail with seller_id
d2 = CHOCODE.get_product_detail(PID, seller_id=SELLER)
print("d2 keys:", list(d2.keys()))
# Check if d2 has different product_info or aweme_detail
print("d2 aweme_detail:", bool(d2.get("aweme_detail")), type(d2.get("aweme_detail")))
print("d2 review_list count:", len(((d2.get("review_list") or {}).get("data") or {}).get("review_items") or []))

# 2. Try get_product_reviews
revs = CHOCODE.get_product_reviews(PID, seller_id=SELLER, size=30)
rev_items = ((revs.get("data") or {}).get("review_items") or [])
print("reviews fetched:", len(rev_items))
for i, ri in enumerate(rev_items[:5]):
    rv = (ri.get("review_item") or {}).get("review") or {}
    print(f"  rev {i}: rating={rv.get('rating')} text={rv.get('text','')[:80]} imgs={len(rv.get('images') or [])}")

# 3. Try search_shop_products with exact title / brand
ssp = CHOCODE.search_shop_products("FUNGUS Đồng Hồ Đồ Chơi Trẻ Em Xoay 360", count=20)
print("search_shop_products keys:", list(ssp.keys()) if isinstance(ssp, dict) else type(ssp))
(OUT_SCRATCH / "_more_product_debug.json").write_text(
    json.dumps({"d2": d2, "revs": revs, "ssp": ssp}, ensure_ascii=False, indent=2),
    encoding="utf-8",
)

# 4. Also inspect the resolved TikTok product page HTML for __NEXT_DATA__ / __UNIVERSAL_DATA_FOR_REHYDRATION__ / SIGI_STATE
import requests
from core.product_crawler import UA_DESKTOP
r = requests.get(
    "https://vt.tiktok.com/ZS95wAgoj3mx6-9H0HJ/",
    allow_redirects=True,
    timeout=15,
    headers={"User-Agent": UA_DESKTOP, "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8"},
)
print("HTML len:", len(r.text))
scripts = re.findall(r'<script[^>]*id="([^"]+)"[^>]*>(.*?)</script>', r.text, re.S)
print("Script IDs:", [(sid, len(sc)) for sid, sc in scripts])
for sid, sc in scripts:
    if len(sc) > 500:
        (OUT_SCRATCH / f"_html_{sid}.json").write_text(sc[:200000], encoding="utf-8")
        # look for image URLs or description
        imgs = re.findall(r'https://p\d+-[^"\\]+\.(?:jpeg|jpg|webp|png)[^"\\]*', sc)
        print(f"  script {sid}: {len(imgs)} image matches")
