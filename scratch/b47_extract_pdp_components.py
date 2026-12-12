import json
import pathlib
import re

PID = "1734836009488975774"
OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b47_duo_ref"
)

rd = json.loads((OUT_DIR / "_pdp___MODERN_ROUTER_DATA__.json").read_text(encoding="utf-8"))
pg = (rd.get("loaderData") or {}).get("(region)/pdp/(product_name_slug$)/(product_id)/page") or {}
pc = pg.get("page_config") or {}

for topk in ("components_map", "global_data", "global_api_data"):
    val = pc.get(topk)
    print(f"\n=== {topk} ({type(val).__name__}) ===")
    if isinstance(val, list):
        print("len:", len(val))
        for i, item in enumerate(val):
            s = json.dumps(item, ensure_ascii=False)
            print(f"  [{i}] len={len(s)} preview={s[:200]}")
    elif isinstance(val, dict):
        print("keys:", list(val.keys()))
        for k, v in val.items():
            s = json.dumps(v, ensure_ascii=False)
            print(f"  {k}: len={len(s)} preview={s[:220]}")
    else:
        print(val)

# Dump formatted page_config to inspect
(OUT_DIR / "_pdp_page_config.json").write_text(json.dumps(pc, ensure_ascii=False, indent=2), encoding="utf-8")

# Find all image URLs in page_config
pc_str = json.dumps(pc, ensure_ascii=False)
urls = sorted(set(re.findall(r'https://[^"\\]+', pc_str)))
print(f"\nAll URLs in page_config ({len(urls)}):")
for u in urls:
    if any(ext in u.lower() for ext in ("ibyteimg", "tiktokcdn", "jpeg", "jpg", "png", "webp")):
        print(" ", u)
