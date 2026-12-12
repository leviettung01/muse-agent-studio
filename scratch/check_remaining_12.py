import json
import pathlib
import sys

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE, _extract_aweme_list, extract_shop_anchors

PID = "1738182650542195847"
OUT_SCRATCH = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3")

missing_ids = [
    "7708395844969549077",
    "7713223123394448661",
    "7712112870330289428",
    "7715340786090495252",
    "7712874093590170881",
    "7710452976430763284",
    "7712089769114832148",
    "7701649393430121749",
    "7707265284507274514",
    "7711381150924606727",
    "7712089080485694740",
    "7709547498624371988",
]

b = CHOCODE.get_video_batch(missing_ids)
aws = _extract_aweme_list(b)
print(f"Fetched {len(aws)} from get_video_batch")

extra_matched = []
for aw in aws:
    aid = str(aw.get("aweme_id") or "")
    anchors = extract_shop_anchors(aw)
    anchor_pids = [str(a.get("product_id") or "") for a in anchors if a.get("product_id")]
    raw_s = json.dumps(aw, ensure_ascii=False)
    has_exact = (PID in anchor_pids) or (PID in raw_s)
    stats = aw.get("statistics") or {}
    author = aw.get("author") or {}
    vid_info = aw.get("video") or {}
    dur = int(vid_info.get("duration") or 0)
    rec = {
        "aweme_id": aid,
        "author": author.get("unique_id") or "",
        "author_nickname": author.get("nickname") or "",
        "play_count": int(stats.get("play_count") or 0),
        "digg_count": int(stats.get("digg_count") or 0),
        "comment_count": int(stats.get("comment_count") or 0),
        "share_count": int(stats.get("share_count") or 0),
        "duration_s": round(dur / 1000.0, 2) if dur > 200 else dur,
        "desc": aw.get("desc") or "",
        "url": f"https://www.tiktok.com/@{author.get('unique_id') or 'user'}/video/{aid}",
        "anchor_pids": anchor_pids,
        "anchor_titles": [a.get("title") for a in anchors],
        "sources": ["get_video_batch"],
        "exact_pid": has_exact,
    }
    print(f"  {aid} | @{rec['author']} | views={rec['play_count']:,} | exact={has_exact} | {rec['desc'][:60]}")
    if has_exact:
        extra_matched.append(rec)

# Also check 1 search_videos call with sort_type=1
try:
    sv = CHOCODE.search_videos("đồng hồ đồ chơi trẻ em xoay 360", count=30, offset=0, sort_type=1)
    sv_aws = _extract_aweme_list(sv)
    print(f"search_videos returned {len(sv_aws)} items")
    for aw in sv_aws:
        aid = str(aw.get("aweme_id") or "")
        anchors = extract_shop_anchors(aw)
        anchor_pids = [str(a.get("product_id") or "") for a in anchors if a.get("product_id")]
        raw_s = json.dumps(aw, ensure_ascii=False)
        if (PID in anchor_pids) or (PID in raw_s):
            stats = aw.get("statistics") or {}
            author = aw.get("author") or {}
            vid_info = aw.get("video") or {}
            dur = int(vid_info.get("duration") or 0)
            extra_matched.append({
                "aweme_id": aid,
                "author": author.get("unique_id") or "",
                "author_nickname": author.get("nickname") or "",
                "play_count": int(stats.get("play_count") or 0),
                "digg_count": int(stats.get("digg_count") or 0),
                "comment_count": int(stats.get("comment_count") or 0),
                "share_count": int(stats.get("share_count") or 0),
                "duration_s": round(dur / 1000.0, 2) if dur > 200 else dur,
                "desc": aw.get("desc") or "",
                "url": f"https://www.tiktok.com/@{author.get('unique_id') or 'user'}/video/{aid}",
                "anchor_pids": anchor_pids,
                "anchor_titles": [a.get("title") for a in anchors],
                "sources": ["search_videos:sort1"],
                "exact_pid": True,
            })
except Exception as e:
    print("search_videos err:", repr(e))

# Merge with _all_matched_videos.json
prev = json.loads((OUT_SCRATCH / "_all_matched_videos.json").read_text(encoding="utf-8"))
by_id = {x["aweme_id"]: x for x in prev}
for x in extra_matched:
    by_id[x["aweme_id"]] = x
merged = sorted(by_id.values(), key=lambda x: x["play_count"], reverse=True)
(OUT_SCRATCH / "_all_matched_videos.json").write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

print(f"\n=== FINAL MERGED MATCHED COUNT: {len(merged)} ===")
for idx, m in enumerate(merged[:10], 1):
    print(f"#{idx}: {m['aweme_id']} | @{m['author']} | views={m['play_count']:,} | likes={m['digg_count']:,} | dur={m['duration_s']}s")
