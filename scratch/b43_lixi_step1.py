import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.tiktok_api import CHOCODE

OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_lixi")
OUT_DIR.mkdir(parents=True, exist_ok=True)
STUDIO_ROOT = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")

BASE_VIDEOS = [
    ("nv2_v1", STUDIO_ROOT / r"data\final_videos\nv2\1738070662681888301_nv2_v1.mp4"),
    ("nv5_v2", STUDIO_ROOT / r"data\final_videos\nv5\1738070662681888301_nv5_v2.mp4"),
    ("nv1_v3", STUDIO_ROOT / r"data\final_videos\nv1\1738070662681888301_nv1_v3.mp4"),
]

print("=== 1. BASE VIDEOS PROBE & FRAME EXTRACTION ===")
base_info = []
for tag, vpath in BASE_VIDEOS:
    if not vpath.exists():
        print(f"MISSING BASE VIDEO: {vpath}")
        base_info.append({"tag": tag, "path": str(vpath), "exists": False})
        continue
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height:format=duration",
            "-of", "json",
            str(vpath),
        ],
        capture_output=True, text=True, check=True,
    )
    pj = json.loads(probe.stdout)
    dur = float((pj.get("format") or {}).get("duration") or 0.0)
    st = (pj.get("streams") or [{}])[0]
    w, h = st.get("width"), st.get("height")
    frames = []
    for ts in (2.5, 10.0):
        out_jpg = OUT_DIR / f"base_{tag}_t{str(ts).replace('.', '_')}s.jpg"
        if ts < dur:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-ss", str(ts), "-i", str(vpath),
                    "-frames:v", "1", "-q:v", "2", str(out_jpg),
                ],
                capture_output=True, text=True, check=True,
            )
            frames.append(str(out_jpg))
        else:
            frames.append(f"SKIPPED (ts={ts} >= dur={dur:.2f})")
    info = {"tag": tag, "path": str(vpath), "duration_s": round(dur, 3), "resolution": f"{w}x{h}", "frames": frames}
    base_info.append(info)
    print(json.dumps(info, ensure_ascii=False))

(OUT_DIR / "base_videos_info.json").write_text(json.dumps(base_info, ensure_ascii=False, indent=2), encoding="utf-8")

print("\n=== 2. SEARCHING TIKTOK ===")
candidates = {}

def ingest_awemes(source_tag, awemes):
    added = 0
    for a in awemes:
        if not isinstance(a, dict):
            continue
        # Some endpoints wrap inside aweme_info
        if "aweme_info" in a and isinstance(a["aweme_info"], dict):
            a = a["aweme_info"]
        aid = str(a.get("aweme_id") or "").strip()
        if not aid:
            continue
        # Skip photo slideshows
        if a.get("image_post_info"):
            continue
        vid = a.get("video") or {}
        dur_ms = int(vid.get("duration") or 0)
        if dur_ms < 2500:
            continue
        st = a.get("statistics") or {}
        au = a.get("author") or {}
        views = int(st.get("play_count") or 0)
        w = int(vid.get("width") or 0)
        h = int(vid.get("height") or 0)
        rec = candidates.get(aid)
        if not rec:
            candidates[aid] = {
                "aweme_id": aid,
                "sources": [source_tag],
                "views": views,
                "likes": int(st.get("digg_count") or 0),
                "duration_s": round(dur_ms / 1000.0, 2),
                "width": w,
                "height": h,
                "author": au.get("unique_id") or au.get("nickname") or "",
                "desc": (a.get("desc") or "").replace("\n", " ")[:220],
                "has_play_addr": bool((vid.get("play_addr") or {}).get("url_list")),
                "play_urls": ((vid.get("play_addr") or {}).get("url_list") or [])[:3],
            }
            added += 1
        else:
            if source_tag not in rec["sources"]:
                rec["sources"].append(source_tag)
            if views > rec["views"]:
                rec["views"] = views
    print(f"[{source_tag}] extracted={len(awemes)}, new_videos={added}, total_unique={len(candidates)}")

# 2a. Affiliate videos for exact product_id
try:
    res = CHOCODE.get_product_affiliate_videos("1738070662681888301", count=50)
    aw = res.get("aweme_details") or res.get("aweme_list") or (res.get("data") or {}).get("aweme_list") or (res.get("data") or {}).get("aweme_details") or []
    if not aw and isinstance(res.get("data"), list):
        aw = res["data"]
    ingest_awemes("aff_product_1738070662681888301", aw)
except Exception as e:
    print("aff_product error:", e)

# 2b. Keyword searches
keywords = [
    "lì xì tết 2027 dê đinh mùi ép kim",
    "bao lì xì 2027 năm con dê set 6 cái",
    "lì xì đinh mùi 2027",
    "bao lì xì 2027 ép kim sang trọng",
    "lì xì con dê 2027",
    "bao lì xì tết 2027 giấy cứng",
]

for kw in keywords:
    for sort_type in (0, 1):  # 0=relevance, 1=most liked / popular depending on API
        try:
            r = CHOCODE.search_videos(keyword=kw, count=20, sort_type=sort_type)
            aw = r.get("aweme_list") or (r.get("data") or {}).get("aweme_list") or (r.get("data") or {}).get("videos") or []
            if not aw and isinstance(r.get("data"), list):
                aw = r["data"]
            # Also handle search_general style data items
            if not aw and isinstance(r.get("data"), dict):
                for k in ("items", "list", "aweme_details"):
                    if isinstance(r["data"].get(k), list):
                        aw = r["data"][k]
                        break
            ingest_awemes(f"search_v_s{sort_type}:{kw}", aw)
        except Exception as e:
            print(f"search_videos error ({kw}, s={sort_type}): {e}")

    try:
        r2 = CHOCODE.search_affiliate_videos(keyword=kw, count=20)
        aw2 = r2.get("aweme_list") or r2.get("aweme_details") or (r2.get("data") or {}).get("aweme_list") or (r2.get("data") or {}).get("videos") or []
        if not aw2 and isinstance(r2.get("data"), list):
            aw2 = r2["data"]
        ingest_awemes(f"search_aff:{kw}", aw2)
    except Exception as e:
        print(f"search_affiliate_videos error ({kw}): {e}")

sorted_cands = sorted(candidates.values(), key=lambda x: (x["views"], x["likes"]), reverse=True)
(OUT_DIR / "candidates.json").write_text(json.dumps(sorted_cands, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\nSaved {len(sorted_cands)} total unique video candidates.")
for i, c in enumerate(sorted_cands[:30], 1):
    print(f"{i:2d}. id={c['aweme_id']} views={c['views']} likes={c['likes']} dur={c['duration_s']}s {c['width']}x{c['height']} @{c['author']} src={c['sources'][0]} | {c['desc'][:100]}")
