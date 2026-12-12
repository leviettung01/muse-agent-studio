import json
import pathlib
import sys

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE, list_chocode_endpoints

p = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3\_product_raw_debug.json")
data = json.loads(p.read_text(encoding="utf-8"))

print("=== ChoCode product endpoints ===")
for ep in list_chocode_endpoints("product"):
    print(ep)

print("\n=== Extracting ALL images & specs from skus/detail/aff ===")
def walk_keys(obj, prefix=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("sale_props", "skus", "product_base", "description", "desc", "specs", "attributes", "product_detail", "review_list", "images", "pdp_creator_video_recommend_card"):
                print(f"Found key {prefix}.{k}: type={type(v).__name__}, len={len(v) if hasattr(v, '__len__') else 'N/A'}")
            walk_keys(v, f"{prefix}.{k}")
    elif isinstance(obj, list):
        for i, x in enumerate(obj[:3]):
            walk_keys(x, f"{prefix}[{i}]")

print("--- detail ---")
walk_keys(data.get("chocode_detail"))
print("--- skus ---")
walk_keys(data.get("chocode_skus"))
print("--- aff ---")
walk_keys(data.get("chocode_aff"))

# Print full skus sale_props and skus list if present
skus_data = (data.get("chocode_skus") or {}).get("data") or {}
for k, v in skus_data.items():
    if k != "products":
        print(f"skus.data.{k}:", json.dumps(v, ensure_ascii=False)[:1500])

prods = skus_data.get("products") or []
if prods:
    p0 = prods[0]
    print("skus.products[0] keys:", list(p0.keys()))
    for k in p0:
        if k not in ("promotion_view",):
            print(f"  p0.{k}:", json.dumps(p0[k], ensure_ascii=False)[:2000])
