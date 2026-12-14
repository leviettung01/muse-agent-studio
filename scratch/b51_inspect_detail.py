import json
import pathlib
import re

ROOT = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
SCRATCH = ROOT / "scratch"
PID = "1734322708029212514"

detail_path = SCRATCH / f"b51_{PID}_detail_raw.json"
studio_path = SCRATCH / f"b51_{PID}_studio_crawl.json"
skus_path = SCRATCH / f"b51_{PID}_skus_raw.json"
aff_path = SCRATCH / f"b51_{PID}_aff_raw.json"

detail = json.loads(detail_path.read_text(encoding="utf-8")) if detail_path.exists() else {}
print("DETAIL TOP KEYS:", list(detail.keys()))

# Walk detail to find all image URLs, specs, descriptions, sale_props, skus
imgs = []
specs = []
descs = []
sale_props = []

def walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            kl = k.lower()
            if any(x in kl for x in ("spec", "attr", "desc", "size", "weight", "brand", "material", "sale_prop", "sku_prop", "pdp_desc")):
                if isinstance(v, (str, int, float, list, dict)):
                    s = json.dumps(v, ensure_ascii=False)
                    if len(s) > 2:
                        specs.append((p, v))
            if isinstance(v, str) and v.startswith("http") and ("ibyteimg" in v or "tiktokcdn" in v):
                imgs.append((p, v))
            walk(v, p)
    elif isinstance(obj, list):
        for i, it in enumerate(obj):
            walk(it, f"{path}[{i}]")

walk(detail)
print(f"\nFound {len(imgs)} image URLs in detail_raw:")
seen = set()
for p, u in imgs:
    base = re.sub(r"~tplv-[^/?]+", "", u.split("?")[0])
    if base not in seen:
        seen.add(base)
        print(f"  [{p}] {u}")

print(f"\nFound {len(specs)} spec/desc hits in detail_raw:")
for p, v in specs[:40]:
    s = json.dumps(v, ensure_ascii=False)
    print(f"  {p}: {s[:400]}")

if studio_path.exists():
    st = json.loads(studio_path.read_text(encoding="utf-8"))
    print("\nSTUDIO CRAWL source:", st.get("source"), "images:", len(st.get("images") or []))
    print("STUDIO desc:", st.get("description"))
    print("STUDIO variations:", st.get("variations"))
