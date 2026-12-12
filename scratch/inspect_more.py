import json
import pathlib
import sys

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.product_crawler import _crawl_via_spaiauto, _crawl_via_direct_og, _crawl_via_logged_in_chrome_cdp
from core.tiktok_api import CHOCODE

PID = "1738182650542195847"
p = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3\_product_raw_debug.json")
data = json.loads(p.read_text(encoding="utf-8"))

print("=== SKUS ===")
print(json.dumps(data.get("chocode_skus"), ensure_ascii=False, indent=2)[:4000])

print("\n=== AFF creator_videos ===")
print(json.dumps(data.get("chocode_aff", {}).get("creator_videos"), ensure_ascii=False, indent=2)[:2000])

print("\n=== DETAIL review_list ===")
print(json.dumps(data.get("chocode_detail", {}).get("review_list"), ensure_ascii=False, indent=2)[:2000])

print("\n=== Trying SPAI Auto ===")
spai = _crawl_via_spaiauto(PID)
print("SPAI:", json.dumps(spai, ensure_ascii=False, indent=2)[:2000] if spai else None)

print("\n=== Trying Direct OG ===")
og = _crawl_via_direct_og(PID)
print("OG:", json.dumps(og, ensure_ascii=False, indent=2)[:1500] if og else None)

print("\n=== Trying ChoCode search_shop_products / search_affiliate_products / get_shop_products ===")
try:
    sp = CHOCODE.get_shop_products("7494541144290134151", count=20)
    print("get_shop_products:", json.dumps(sp, ensure_ascii=False, indent=2)[:2000])
except Exception as e:
    print("get_shop_products err:", repr(e))

try:
    sap = CHOCODE.search_affiliate_products("Đồng Hồ Đồ Chơi Trẻ Em Xoay 360", count=10)
    print("search_affiliate_products:", json.dumps(sap, ensure_ascii=False, indent=2)[:2000])
except Exception as e:
    print("search_affiliate_products err:", repr(e))
