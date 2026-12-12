import json
import pathlib
import re

OUT_SCRATCH = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3")
rd = json.loads((OUT_SCRATCH / "_html___MODERN_ROUTER_DATA__.json").read_text(encoding="utf-8"))

loader = rd.get("loaderData") or {}
print("loaderData keys:", list(loader.keys()))
for k, v in loader.items():
    print(f"\n--- loaderData[{k!r}] ---")
    s = json.dumps(v, ensure_ascii=False)
    print("len:", len(s))
    if len(s) > 200:
        # Check keys
        if isinstance(v, dict):
            print("keys:", list(v.keys()))
            for k2, v2 in v.items():
                if isinstance(v2, dict):
                    print(f"  {k2} keys:", list(v2.keys())[:25])
                elif isinstance(v2, list):
                    print(f"  {k2} list len:", len(v2))
        (OUT_SCRATCH / f"_loader_{re.sub(r'[^a-zA-Z0-9_-]', '_', k)}.json").write_text(
            json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8"
        )
