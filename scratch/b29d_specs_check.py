import json, pathlib

scratch = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch")
detail_raw = json.loads((scratch / "b29d_detail_raw.json").read_text(encoding="utf-8"))
prod0 = ((detail_raw.get("product_info") or {}).get("data") or {}).get("products", [{}])[0]
print("PROD0_KEYS:", list(prod0.keys()))
for k in ["product_base", "sale_props", "skus", "desc_detail", "components"]:
    if k in prod0:
        print(f"--- {k} ---")
        print(json.dumps(prod0[k], ensure_ascii=False)[:1500])

# Also check if components has product_description or specifications
for comp in (prod0.get("components") or []):
    if isinstance(comp, dict):
        ctype = comp.get("component_type") or comp.get("component_name") or comp.get("type")
        txt = json.dumps(comp, ensure_ascii=False)
        if any(w in txt.lower() for w in ["mô tả", "thông số", "chất liệu", "pin", "độ tuổi", "specification", "desc", "text"]):
            print(f"COMP({ctype}): {txt[:1200]}")
