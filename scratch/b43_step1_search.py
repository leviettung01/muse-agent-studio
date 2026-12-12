import json
import pathlib
import subprocess
import sys

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE, _extract_aweme_list, extract_shop_anchors

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_watch"
)
OUT_DIR.mkdir(parents=True, exist_ok=True)

PRODUCT_ID = "1738182650542195847"

BASE_VIDEOS = {
    "nv1": STUDIO_DIR / r"data\final_videos\nv1\1738182650542195847_nv1_v1.mp4",
    "nv6": STUDIO_DIR / r"data\final_videos\nv6\1738182650542195847_nv6_v1.mp4",
    "nv2": STUDIO_DIR / r"data\final_videos\nv2\1738182650542195847_nv2_v3.mp4",
}


def probe_video(mp4_path: pathlib.Path) -> dict:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height:format=duration",
        "-of",
        "json",
        str(mp4_path),
    ]
    out = subprocess.check_output(cmd, text=True)
    data = json.loads(out)
    stream = (data.get("streams") or [{}])[0]
    dur = float((data.get("format") or {}).get("duration") or 0)
    return {
        "width": int(stream.get("width") or 0),
        "height": int(stream.get("height") or 0),
        "duration_s": round(dur, 3),
    }


def extract_frame(mp4_path: pathlib.Path, ts: float, out_jpg: pathlib.Path) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{ts:.3f}",
        "-i",
        str(mp4_path),
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(out_jpg),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


print("=== 1. Base Videos ===")
base_info = {}
for key, vpath in BASE_VIDEOS.items():
    if not vpath.exists():
        print(f"MISSING base video {key}: {vpath}")
        base_info[key] = {"exists": False, "path": str(vpath)}
        continue
    info = probe_video(vpath)
    t2_jpg = OUT_DIR / f"base_{key}_t2.jpg"
    t10_jpg = OUT_DIR / f"base_{key}_t10.jpg"
    t2_ts = min(2.5, max(0.1, info["duration_s"] - 0.2))
    t10_ts = min(10.0, max(0.1, info["duration_s"] - 0.2))
    extract_frame(vpath, t2_ts, t2_jpg)
    extract_frame(vpath, t10_ts, t10_jpg)
    info["path"] = str(vpath)
    info["t2_jpg"] = str(t2_jpg)
    info["t10_jpg"] = str(t10_jpg)
    base_info[key] = info
    print(f"  {key}: {info['duration_s']}s | {info['width']}x{info['height']} | frames saved")

(OUT_DIR / "base_info.json").write_text(
    json.dumps(base_info, ensure_ascii=False, indent=2), encoding="utf-8"
)

print("\n=== 2. Search TikTok via CHOCODE ===")
raw_sources = {}


def parse_aweme(a: dict, source: str) -> dict | None:
    aid = str(a.get("aweme_id") or a.get("id") or "").strip()
    if not aid:
        return None
    st = a.get("statistics") or {}
    au = a.get("author") or {}
    vid = a.get("video") or {}
    dur_ms = int(vid.get("duration") or 0)
    anchors = extract_shop_anchors(a)
    anchor_pids = [str(anc.get("product_id") or "") for anc in anchors if anc.get("product_id")]
    return {
        "aweme_id": aid,
        "source": source,
        "author": au.get("unique_id") or au.get("short_id") or "",
        "author_nickname": au.get("nickname") or "",
        "play_count": int(st.get("play_count") or 0),
        "digg_count": int(st.get("digg_count") or 0),
        "comment_count": int(st.get("comment_count") or 0),
        "share_count": int(st.get("share_count") or 0),
        "duration_s": round(dur_ms / 1000.0, 2) if dur_ms else 0.0,
        "width": int(vid.get("width") or 0),
        "height": int(vid.get("height") or 0),
        "desc": (a.get("desc") or "").strip(),
        "anchor_pids": anchor_pids,
        "exact_pid_match": PRODUCT_ID in anchor_pids,
    }


candidates_by_id: dict[str, dict] = {}


def add_results(resp: dict, source: str) -> int:
    items = _extract_aweme_list(resp)
    if not items and isinstance(resp, dict):
        # Some ChoCode endpoints return aweme_details or data.videos etc.
        for k in ("aweme_details", "data"):
            v = resp.get(k)
            if isinstance(v, list):
                items = [x for x in v if isinstance(x, dict)]
                break
            elif isinstance(v, dict):
                for kk in ("aweme_details", "video_list", "list", "results"):
                    vv = v.get(kk)
                    if isinstance(vv, list):
                        items = [x for x in vv if isinstance(x, dict)]
                        break
    added = 0
    for a in items:
        # Sometimes search_general wraps aweme_info
        if "aweme_info" in a and isinstance(a["aweme_info"], dict):
            a = a["aweme_info"]
        rec = parse_aweme(a, source)
        if not rec:
            continue
        aid = rec["aweme_id"]
        if aid not in candidates_by_id:
            candidates_by_id[aid] = rec
            added += 1
        else:
            if source not in candidates_by_id[aid]["source"]:
                candidates_by_id[aid]["source"] += f",{source}"
            if rec["exact_pid_match"]:
                candidates_by_id[aid]["exact_pid_match"] = True
    return added


# A. Product affiliate videos for exact product_id
try:
    r_aff = CHOCODE.get_product_affiliate_videos(PRODUCT_ID, count=30)
    raw_sources["product_affiliate_videos"] = r_aff
    n = add_results(r_aff, "aff_pid")
    print(f"  aff_pid ({PRODUCT_ID}): +{n} items (keys={list(r_aff.keys()) if isinstance(r_aff, dict) else type(r_aff)})")
except Exception as e:
    print(f"  aff_pid error: {e}")

# B. Search queries
queries = [
    ("search_aff_1", "aff", "đồng hồ xoay 360 độ trẻ em phát sáng"),
    ("search_aff_2", "aff", "đồng hồ đồ chơi trẻ em xoay 360"),
    ("search_vid_1", "vid", "đồng hồ đồ chơi trẻ em xoay 360 phát sáng có nhạc"),
    ("search_vid_2", "vid", "đồng hồ xoay 360 độ đèn led bé gái bé trai"),
    ("search_vid_3", "vid", "đồng hồ xoay 360 FUNGUS"),
    ("search_vid_4", "vid", "đồng hồ trẻ em xoay 360 phát sáng"),
]

for tag, kind, kw in queries:
    try:
        if kind == "aff":
            resp = CHOCODE.search_affiliate_videos(kw, count=20)
        else:
            resp = CHOCODE.search_videos(kw, count=20, sort_type=0)
        raw_sources[tag] = resp
        n = add_results(resp, tag)
        print(f"  {tag} ('{kw}'): +{n} items")
    except Exception as e:
        print(f"  {tag} error: {e}")

# Also try search_videos with sort_type=1 (likes/most popular) on main keyword
try:
    resp = CHOCODE.search_videos("đồng hồ đồ chơi trẻ em xoay 360", count=20, sort_type=1)
    raw_sources["search_vid_top"] = resp
    n = add_results(resp, "search_vid_top")
    print(f"  search_vid_top: +{n} items")
except Exception as e:
    print(f"  search_vid_top error: {e}")

all_cands = sorted(
    candidates_by_id.values(),
    key=lambda x: (x["exact_pid_match"], x["play_count"], x["digg_count"]),
    reverse=True,
)
(OUT_DIR / "candidates.json").write_text(
    json.dumps(all_cands, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"\nTotal distinct candidates: {len(all_cands)}")
for i, c in enumerate(all_cands[:25], 1):
    print(
        f"{i:2d}. {c['aweme_id']} | @{c['author']} | views={c['play_count']:,} | "
        f"dur={c['duration_s']}s | pid_match={c['exact_pid_match']} | src={c['source']} | "
        f"{c['desc'][:70]}"
    )
