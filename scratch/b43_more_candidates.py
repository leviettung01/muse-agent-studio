import json
import pathlib
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.tiktok_api import CHOCODE, _extract_aweme_list, extract_no_watermark_url
from b43_download_and_sheet import build_contact_sheet, download_aweme, probe_video

OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_wallet")
data = json.loads(pathlib.Path("scratch/b29e_aff_videos_raw.json").read_text(encoding="utf-8"))
awemes = data.get("aweme_details") or []

by_creator = {}
for a in awemes:
    if a.get("image_post_info"):
        continue
    au = a.get("author") or {}
    uid = str(au.get("uid") or au.get("unique_id") or "")
    if not uid:
        continue
    plays = int((a.get("statistics") or {}).get("play_count") or 0)
    if uid not in by_creator or plays > by_creator[uid]["plays"]:
        by_creator[uid] = {"plays": plays, "aweme": a}

distinct = sorted(by_creator.values(), key=lambda x: x["plays"], reverse=True)
existing_uids = {str((e["aweme"].get("author") or {}).get("uid") or "") for e in distinct}

extra_results = []
for idx, entry in enumerate(distinct[10:], 11):
    a = entry["aweme"]
    aid = str(a.get("aweme_id"))
    au = a.get("author") or {}
    creator = au.get("unique_id") or au.get("nickname") or ""
    mp4 = OUT_DIR / f"_cand_{idx:02d}.mp4"
    sheet = OUT_DIR / f"_sheet_cand_{idx:02d}.jpg"
    print(f"[{idx:02d}] @{creator} ({aid}, {entry['plays']:,} plays)...")
    how = download_aweme(a, mp4)
    dur, w, h = probe_video(mp4)
    build_contact_sheet(mp4, sheet, dur, w, h, f"cand_{idx:02d} @{creator} ({aid})")
    print(f"  OK via {how} -> dur={dur:.2f}s, res={w}x{h}")
    extra_results.append({
        "idx": idx,
        "aweme_id": aid,
        "creator": f"@{creator}",
        "plays": entry["plays"],
        "likes": int((a.get("statistics") or {}).get("digg_count") or 0),
        "dur_s": round(dur, 2),
        "res": f"{w}x{h}",
        "mp4": str(mp4),
        "sheet": str(sheet),
        "desc": (a.get("desc") or "").replace("\n", " "),
    })

# Also do 3 paced ChoCode searches for additional creators (pocket slide / unboxing / GS.V20 metal corner)
search_queries = [
    ("WilsanPOLO ví da nam", "search_videos", {"keyword": "WilsanPOLO ví da nam", "count": 20, "sort_type": 0}),
    ("ví da nam đứng viền góc bạc", "search_videos", {"keyword": "ví da nam đứng viền góc bạc", "count": 20, "sort_type": 0}),
    ("ví da nam WilsanPOLO", "search_affiliate_videos", {"keyword": "ví da nam WilsanPOLO", "count": 20}),
]

new_candidates = {}
for qname, mname, kw in search_queries:
    for attempt in range(2):
        try:
            time.sleep(7.0)
            resp = getattr(CHOCODE, mname)(**kw)
            aw = _extract_aweme_list(resp)
            print(f"Search '{qname}': {len(aw)} items")
            for a in aw:
                if a.get("image_post_info"):
                    continue
                aid = str(a.get("aweme_id") or "")
                au = a.get("author") or {}
                uid = str(au.get("uid") or au.get("unique_id") or "")
                if not aid or not uid or uid in existing_uids:
                    continue
                plays = int((a.get("statistics") or a.get("stats") or {}).get("play_count") or 0)
                if uid not in new_candidates or plays > new_candidates[uid]["plays"]:
                    new_candidates[uid] = {"plays": plays, "aweme": a, "q": qname}
            break
        except Exception as e:
            if "429" in str(e) and attempt == 0:
                print(f"  429 on '{qname}', sleeping 62s...")
                time.sleep(62.0)
                continue
            print(f"Search '{qname}' error: {e}")
            break

top_new = sorted(new_candidates.values(), key=lambda x: x["plays"], reverse=True)
print(f"Found {len(top_new)} NEW distinct creators from ChoCode search.")
for offset, entry in enumerate(top_new[:5], 13):
    a = entry["aweme"]
    aid = str(a.get("aweme_id"))
    au = a.get("author") or {}
    creator = au.get("unique_id") or au.get("nickname") or ""
    mp4 = OUT_DIR / f"_cand_{offset:02d}.mp4"
    sheet = OUT_DIR / f"_sheet_cand_{offset:02d}.jpg"
    print(f"[{offset:02d}] @{creator} ({aid}, {entry['plays']:,} plays, q='{entry['q']}')...")
    try:
        how = download_aweme(a, mp4)
        dur, w, h = probe_video(mp4)
        build_contact_sheet(mp4, sheet, dur, w, h, f"cand_{offset:02d} @{creator} ({aid})")
        print(f"  OK via {how} -> dur={dur:.2f}s, res={w}x{h}")
        extra_results.append({
            "idx": offset,
            "aweme_id": aid,
            "creator": f"@{creator}",
            "plays": entry["plays"],
            "likes": int((a.get("statistics") or a.get("stats") or {}).get("digg_count") or 0),
            "dur_s": round(dur, 2),
            "res": f"{w}x{h}",
            "mp4": str(mp4),
            "sheet": str(sheet),
            "desc": (a.get("desc") or "").replace("\n", " "),
        })
    except Exception as e:
        print(f"  FAILED: {e}")

all_res = json.loads((OUT_DIR / "_cand_results.json").read_text(encoding="utf-8"))
all_res.extend(extra_results)
(OUT_DIR / "_cand_results.json").write_text(json.dumps(all_res, ensure_ascii=False, indent=2), encoding="utf-8")
print("Total candidates saved:", len(all_res))
