import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.tiktok_api import CHOCODE, _extract_aweme_list

OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_wallet")

queries = [
    ("search_affiliate_videos", {"keyword": "ví da nam đứng WilsanPOLO", "count": 20}),
    ("search_affiliate_videos", {"keyword": "ví nam mỏng bỏ túi", "count": 20}),
    ("search_videos", {"keyword": "ví da nam GS.V23", "count": 20, "sort_type": 0}),
]

seen = set()
found = []
for mname, kw in queries:
    time.sleep(7.0)
    try:
        resp = getattr(CHOCODE, mname)(**kw)
        aw = _extract_aweme_list(resp)
        print(f"{mname} '{kw['keyword']}': {len(aw)} items")
        for a in aw:
            if a.get("image_post_info"):
                continue
            aid = str(a.get("aweme_id") or "")
            if not aid or aid in seen:
                continue
            seen.add(aid)
            st = a.get("statistics") or {}
            au = a.get("author") or {}
            vid = a.get("video") or {}
            found.append({
                "aweme_id": aid,
                "creator": f"@{au.get('unique_id') or au.get('nickname') or ''}",
                "plays": int(st.get("play_count") or 0),
                "dur_s": round(int(vid.get("duration") or 0) / 1000.0, 2),
                "res": f"{vid.get('width')}x{vid.get('height')}",
                "desc": (a.get("desc") or "").replace("\n", " ")[:100],
                "aweme": a,
            })
    except Exception as e:
        print(f"err {mname} '{kw['keyword']}': {e}")

found.sort(key=lambda x: x["plays"], reverse=True)
(OUT_DIR / "_pocket_search.json").write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
for i, f in enumerate(found[:15], 1):
    print(f"{i:2d}. {f['aweme_id']} | {f['creator']:<24} | plays={f['plays']:>9,} | dur={f['dur_s']:>5.1f}s | {f['res']} | {f['desc']}")
