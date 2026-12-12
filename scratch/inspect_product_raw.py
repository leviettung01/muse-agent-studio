import json
import pathlib

p = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3\_product_raw_debug.json")
data = json.loads(p.read_text(encoding="utf-8"))

detail = data.get("chocode_detail") or {}
aff = data.get("chocode_aff") or {}
skus = data.get("chocode_skus") or {}

print("=== DETAIL product_info ===")
pi = detail.get("product_info")
print(json.dumps(pi, ensure_ascii=False, indent=2)[:4000])

print("\n=== AFF product_info ===")
api_info = aff.get("product_info")
print(json.dumps(api_info, ensure_ascii=False, indent=2)[:4000])

print("\n=== AFF creator_videos count ===", len(aff.get("creator_videos") or []))
if aff.get("creator_videos"):
    print("First creator video keys:", list(aff["creator_videos"][0].keys()))

print("\n=== SKUS ===")
print(json.dumps(skus, ensure_ascii=False, indent=2)[:3000])

print("\n=== DETAIL review_list count ===", len(detail.get("review_list") or []))
print("=== DETAIL homepage_header ===")
print(json.dumps(detail.get("homepage_header"), ensure_ascii=False, indent=2)[:1500])
