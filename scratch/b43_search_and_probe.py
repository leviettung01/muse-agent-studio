import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.tiktok_api import CHOCODE, _extract_aweme_list, extract_no_watermark_url

OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_wallet")
OUT_DIR.mkdir(parents=True, exist_ok=True)
REPO = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")

# 1. Measure & extract frames from the 3 base videos
base_videos = [
    ("nv6", REPO / "data/final_videos/nv6/1738302873714328885_nv6_v1.mp4"),
    ("nv5", REPO / "data/final_videos/nv5/1738302873714328885_nv5_v2.mp4"),
    ("nv2", REPO / "data/final_videos/nv2/1738302873714328885_nv2_v3.mp4"),
]

base_info = {}
for tag, vpath in base_videos:
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=width,height",
            "-select_streams", "v:0",
            "-of", "json",
            str(vpath),
        ],
        capture_output=True, text=True, check=True,
    )
    pdata = json.loads(probe.stdout)
    dur = float((pdata.get("format") or {}).get("duration") or 0)
    st0 = (pdata.get("streams") or [{}])[0]
    w, h = st0.get("width"), st0.get("height")
    base_info[tag] = {"path": str(vpath), "duration_s": round(dur, 3), "width": w, "height": h}

    # Extract t=10.0s and t=2.5s
    out10 = OUT_DIR / f"base_{tag}.jpg"
    out2 = OUT_DIR / f"base_{tag}_t2.jpg"
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "10.0", "-i", str(vpath), "-frames:v", "1", "-q:v", "2", str(out10)],
        capture_output=True, text=True, check=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "2.5", "-i", str(vpath), "-frames:v", "1", "-q:v", "2", str(out2)],
        capture_output=True, text=True, check=True,
    )

print("BASE_VIDEOS:", json.dumps(base_info, ensure_ascii=False, indent=2))

# 2. Search TikTok via ChoCode
candidates = {}

def add_awemes(source_tag, items):
    for a in items:
        aid = str(a.get("aweme_id") or a.get("id") or "").strip()
        if not aid:
            continue
        if aid not in candidates:
            candidates[aid] = {"sources": [], "aweme": a}
        if source_tag not in candidates[aid]["sources"]:
            candidates[aid]["sources"].append(source_tag)

# Product affiliate videos
try:
    aff = CHOCODE.get_product_affiliate_videos("1738302873714328885", count=30)
    (OUT_DIR / "_raw_aff.json").write_text(json.dumps(aff, ensure_ascii=False), encoding="utf-8")
    aw = aff.get("aweme_details") or _extract_aweme_list(aff)
    print(f"aff_videos: {len(aw)}")
    add_awemes("product_aff", aw)
except Exception as e:
    print(f"aff_videos error: {e}")

queries = [
    ("aff_q1", "search_affiliate_videos", {"keyword": "WilsanPOLO", "count": 20}),
    ("aff_q2", "search_affiliate_videos", {"keyword": "ví da nam đứng WilsanPOLO", "count": 20}),
    ("vid_q1", "search_videos", {"keyword": "WilsanPOLO GS.V23", "count": 20, "sort_type": 0}),
    ("vid_q2", "search_videos", {"keyword": "ví da nam WilsanPOLO", "count": 20, "sort_type": 0}),
    ("vid_q3", "search_videos", {"keyword": "ví da nam đứng mỏng gọn viền góc bạc", "count": 20, "sort_type": 0}),
    ("vid_q4", "search_videos", {"keyword": "ví nam đựng tiền thẻ CCCD", "count": 20, "sort_type": 0}),
    ("gen_q1", "search_general", {"keyword": "WilsanPOLO ví da nam", "count": 20, "sort_type": 0}),
]

for tag, method_name, kwargs in queries:
    try:
        resp = getattr(CHOCODE, method_name)(**kwargs)
        # search_general can nest aweme_info inside data items
        aw = _extract_aweme_list(resp)
        if not aw and isinstance(resp, dict):
            data = resp.get("data")
            if isinstance(data, list):
                aw = [x.get("aweme_info") for x in data if isinstance(x, dict) and isinstance(x.get("aweme_info"), dict)]
            elif isinstance(data, dict) and isinstance(data.get("data"), list):
                aw = [x.get("aweme_info") for x in data["data"] if isinstance(x, dict) and isinstance(x.get("aweme_info"), dict)]
        print(f"{tag} ({method_name} '{kwargs['keyword']}'): {len(aw)} items")
        add_awemes(tag, aw)
    except Exception as e:
        print(f"{tag} error: {e}")

print(f"Total unique candidate awemes: {len(candidates)}")

summary = []
for aid, entry in candidates.items():
    a = entry["aweme"]
    st = a.get("statistics") or a.get("stats") or {}
    au = a.get("author") or {}
    vid = a.get("video") or {}
    plays = int(st.get("play_count") or a.get("play_count") or 0)
    likes = int(st.get("digg_count") or a.get("digg_count") or 0)
    dur_ms = int(vid.get("duration") or 0)
    w = vid.get("width")
    h = vid.get("height")
    is_images = bool(a.get("image_post_info"))
    has_play = bool(extract_no_watermark_url(a) or ((vid.get("play_addr") or {}).get("url_list")))
    summary.append({
        "aweme_id": aid,
        "creator": au.get("unique_id") or au.get("nickname") or "",
        "uid": str(au.get("uid") or ""),
        "plays": plays,
        "likes": likes,
        "dur_s": round(dur_ms / 1000.0, 2) if dur_ms else 0,
        "res": f"{w}x{h}",
        "is_images": is_images,
        "has_play": has_play,
        "sources": entry["sources"],
        "desc": (a.get("desc") or "").replace("\n", " ")[:140],
    })

summary.sort(key=lambda x: x["plays"], reverse=True)
(OUT_DIR / "_candidates_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
(OUT_DIR / "_candidates_raw.json").write_text(json.dumps(candidates, ensure_ascii=False), encoding="utf-8")

for i, s in enumerate(summary[:40], 1):
    print(f"{i:2d}. {s['aweme_id']} | @{s['creator']} | plays={s['plays']:,} | dur={s['dur_s']}s | {s['res']} | img={s['is_images']} | src={','.join(s['sources'])} | {s['desc'][:80]}")
