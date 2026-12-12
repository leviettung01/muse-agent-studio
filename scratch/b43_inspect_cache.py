import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.tiktok_api import extract_no_watermark_url

OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_wallet")
OUT_DIR.mkdir(parents=True, exist_ok=True)

data = json.loads(pathlib.Path("scratch/b29e_aff_videos_raw.json").read_text(encoding="utf-8"))
awemes = data.get("aweme_details") or []

items = []
seen_creators = set()
for a in awemes:
    aid = str(a.get("aweme_id") or "")
    st = a.get("statistics") or {}
    au = a.get("author") or {}
    vid = a.get("video") or {}
    creator = str(au.get("unique_id") or au.get("nickname") or "")
    uid = str(au.get("uid") or "")
    plays = int(st.get("play_count") or 0)
    likes = int(st.get("digg_count") or 0)
    dur_s = round(int(vid.get("duration") or 0) / 1000.0, 2)
    w, h = vid.get("width"), vid.get("height")
    is_img = bool(a.get("image_post_info"))
    play_url = extract_no_watermark_url(a) or ((vid.get("play_addr") or {}).get("url_list") or [None])[0]
    items.append({
        "aweme_id": aid,
        "creator": creator,
        "uid": uid,
        "plays": plays,
        "likes": likes,
        "dur_s": dur_s,
        "res": f"{w}x{h}",
        "is_img": is_img,
        "has_play_url": bool(play_url),
        "desc": (a.get("desc") or "").replace("\n", " ")[:120],
    })

items.sort(key=lambda x: x["plays"], reverse=True)
print(f"Total: {len(items)} | Unique creators: {len({x['creator'] for x in items})}")
for i, x in enumerate(items, 1):
    print(f"{i:2d}. {x['aweme_id']} | @{x['creator']:<24} | plays={x['plays']:>9,} | dur={x['dur_s']:>5.1f}s | {x['res']} | img={x['is_img']} | url={x['has_play_url']} | {x['desc'][:65]}")
