import json
import pathlib

OUT_SCRATCH = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3")
p = OUT_SCRATCH / "_loader__product_name_slug____product_id__page.json"
v = json.loads(p.read_text(encoding="utf-8"))
cm = (v.get("page_config") or {}).get("components_map") or []
print("components_map type:", type(cm).__name__, "len:", len(cm))
if isinstance(cm, list):
    for i, item in enumerate(cm):
        if isinstance(item, dict):
            print(i, item.get("component_name") or item.get("component_type") or list(item.keys()))
elif isinstance(cm, dict):
    for k, item in cm.items():
        s = json.dumps(item, ensure_ascii=False)
        print(f"key={k} len={len(s)} preview={s[:180]}")
