import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.tiktok_api import CHOCODE

raw = json.loads(pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\b29d_aff_videos_raw.json").read_text(encoding="utf-8"))
for k, v in raw.items():
    if isinstance(v, list):
        print(f"{k}: list len={len(v)}")
        if v:
            print(f"  sample keys: {list(v[0].keys()) if isinstance(v[0], dict) else type(v[0])}")
            print(f"  sample[0] snippet: {json.dumps(v[0], ensure_ascii=False)[:600]}")
    elif isinstance(v, dict):
        print(f"{k}: dict keys={list(v.keys())}")
        print(f"  snippet: {json.dumps(v, ensure_ascii=False)[:800]}")
    else:
        print(f"{k}: {type(v)} = {str(v)[:200]}")

# Also fetch product detail / affiliate info for specs
PID = "1735021687052207759"
try:
    detail = CHOCODE.get_product_detail(PID)
    pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\b29d_detail_raw.json").write_text(json.dumps(detail, ensure_ascii=False, indent=2), encoding="utf-8")
    print("DETAIL_KEYS:", list(detail.keys()) if isinstance(detail, dict) else type(detail))
except Exception as e:
    print("DETAIL_ERR:", e)

try:
    aff = CHOCODE.get_product_affiliate_info(PID)
    pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\b29d_aff_info_raw.json").write_text(json.dumps(aff, ensure_ascii=False, indent=2), encoding="utf-8")
    print("AFF_KEYS:", list(aff.keys()) if isinstance(aff, dict) else type(aff))
except Exception as e:
    print("AFF_ERR:", e)
