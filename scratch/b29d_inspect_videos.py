import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from core.tiktok_api import CHOCODE

PID = "1735021687052207759"
OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch")

res = CHOCODE.get_product_affiliate_videos(product_id=PID, count=50)
(OUT_DIR / "b29d_aff_videos_raw.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

print("TOP_KEYS:", list(res.keys()) if isinstance(res, dict) else type(res))
vids = res.get("videos") or res.get("aweme_list") or res.get("list") or (res.get("data") if isinstance(res.get("data"), list) else None)
if not vids and isinstance(res.get("data"), dict):
    print("DATA_KEYS:", list(res["data"].keys()))
    vids = res["data"].get("videos") or res["data"].get("aweme_list") or res["data"].get("list") or []

print("VIDEO_COUNT:", len(vids) if isinstance(vids, list) else 0)
if isinstance(vids, list) and vids:
    print("SAMPLE_KEYS:", list(vids[0].keys()))
    print("SAMPLE_0:", json.dumps(vids[0], ensure_ascii=False, indent=2)[:2000])
