import json
import pathlib

OUT_SCRATCH = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3")
p = OUT_SCRATCH / "_loader__product_name_slug____product_id__page.json"
v = json.loads(p.read_text(encoding="utf-8"))
cm = (v.get("page_config") or {}).get("components_map") or []

pi = None
for item in cm:
    if item.get("component_name") == "product_info":
        pi = (item.get("component_data") or {}).get("product_info")
        break

print("product_info keys:", list(pi.keys()))
for k, val in pi.items():
    if k in ("images",):
        print(f"{k}: {len(val)} images")
        for idx, im in enumerate(val, 1):
            print(f"  img {idx}: {(im.get('url_list') or [''])[0]}")
    else:
        s = json.dumps(val, ensure_ascii=False)
        print(f"{k}: {s[:1500]}")
