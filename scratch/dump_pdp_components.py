import json
import pathlib

OUT_SCRATCH = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3")
p = OUT_SCRATCH / "_loader__product_name_slug____product_id__page.json"
v = json.loads(p.read_text(encoding="utf-8"))
cm = (v.get("page_config") or {}).get("components_map") or []

for item in cm:
    name = item.get("component_name")
    if name in ("product_detail", "product_info", "category_info", "reviews"):
        print(f"=== {name} ===")
        print(json.dumps(item, ensure_ascii=False, indent=2)[:8000])
