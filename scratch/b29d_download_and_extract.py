import json
import pathlib
import subprocess
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.tiktok_api import CHOCODE

SCRATCH = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch")
OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\study_b29d")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 1. Inspect specs from detail_raw
detail_raw = json.loads((SCRATCH / "b29d_detail_raw.json").read_text(encoding="utf-8"))
pi_data = (detail_raw.get("product_info") or {}).get("data") or {}
print("PI_DATA_KEYS:", list(pi_data.keys()))

# Extract product_base / specs / desc_detail from product_info.data.products[0] or product_info.data
def walk_find(obj, keys_of_interest, path=""):
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if any(t in k.lower() for t in keys_of_interest):
                found.append((p, v))
            if isinstance(v, (dict, list)):
                found.extend(walk_find(v, keys_of_interest, p))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj[:5]):
            found.extend(walk_find(item, keys_of_interest, f"{path}[{idx}]"))
    return found

hits = walk_find(pi_data, ["spec", "desc", "attr", "sold", "price", "brand", "material", "size", "detail"])
for p, v in hits[:30]:
    s = json.dumps(v, ensure_ascii=False)
    if len(s) > 400:
        s = s[:400] + "..."
    print(f"SPEC_HIT {p}: {s}")

# 2. Download Top 3 videos & extract grid + mp3
aff_raw = json.loads((SCRATCH / "b29d_aff_videos_raw.json").read_text(encoding="utf-8"))
awemes = aff_raw.get("aweme_details") or []
sorted_vids = sorted(awemes, key=lambda a: int((a.get("statistics") or {}).get("play_count") or 0), reverse=True)
top3 = sorted_vids[:3]

results = []
for rank, a in enumerate(top3, 1):
    aid = str(a.get("aweme_id"))
    st = a.get("statistics") or {}
    au = a.get("author") or {}
    vid = a.get("video") or {}
    dur_ms = int(vid.get("duration") or 0)
    handle = f"@{au.get('unique_id')}" if au.get("unique_id") else ""
    nick = au.get("nickname") or ""
    clean_url = f"https://www.tiktok.com/{handle}/video/{aid}" if handle else (a.get("share_url") or "")

    mp4_path = OUT_DIR / f"vid{rank}.mp4"
    grid_path = OUT_DIR / f"vid{rank}_grid.jpg"
    mp3_path = OUT_DIR / f"vid{rank}.mp3"

    # Try direct play_addr url_list first (already no watermark in play_addr if play_addr_h264/bytevc1 or without_watermark)
    downloaded_ok = False
    play_urls = (vid.get("play_addr") or {}).get("url_list") or []
    for u in play_urls:
        try:
            req = urllib.request.Request(
                u,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                    "Referer": "https://www.tiktok.com/",
                },
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            if len(data) > 50_000:
                mp4_path.write_bytes(data)
                downloaded_ok = True
                print(f"vid{rank}: downloaded via play_addr ({len(data)} bytes)")
                break
        except Exception as e:
            print(f"vid{rank}: play_addr attempt failed: {e}")

    if not downloaded_ok:
        dl_res = CHOCODE.download_video_no_watermark(aid, mp4_path)
        print(f"vid{rank}: downloaded via CHOCODE: {dl_res}")

    # Probe exact duration via ffprobe
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(mp4_path),
        ],
        capture_output=True, text=True, check=True
    )
    dur_s = float(probe.stdout.strip() or (dur_ms / 1000.0) or 15.0)

    # Extract 12-frame 4x3 contact sheet
    # Use fps=11.5/dur_s or select frames evenly across duration; fps=12/dur_s with frames=1 ensures 12 tiles if duration covers it.
    # Better: extract 12 timestamps explicitly using -vf "fps=12/{dur_s},scale=360:-1,tile=4x3"
    # To guarantee all 12 slots are filled even with rounding, use fps=12.5/dur_s and frames:v 1
    fps_val = 12.2 / max(dur_s, 1.0)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(mp4_path),
            "-vf", f"fps={fps_val:.6f},scale=360:-1,tile=4x3",
            "-frames:v", "1", "-q:v", "2",
            str(grid_path),
        ],
        capture_output=True, text=True, check=True
    )

    # Extract full mp3
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(mp4_path),
            "-vn", "-acodec", "libmp3lame", "-q:a", "2",
            str(mp3_path),
        ],
        capture_output=True, text=True, check=True
    )

    results.append({
        "rank": rank,
        "aweme_id": aid,
        "views": int(st.get("play_count") or 0),
        "likes": int(st.get("digg_count") or 0),
        "comments": int(st.get("comment_count") or 0),
        "shares": int(st.get("share_count") or 0),
        "creator_handle": handle,
        "creator_nickname": nick,
        "duration_s": round(dur_s, 2),
        "url": clean_url,
        "desc": a.get("desc") or "",
        "mp4_path": str(mp4_path),
        "mp4_bytes": mp4_path.stat().st_size,
        "grid_path": str(grid_path),
        "grid_bytes": grid_path.stat().st_size,
        "mp3_path": str(mp3_path),
        "mp3_bytes": mp3_path.stat().st_size,
    })

print("\nTOP3_SUMMARY:")
print(json.dumps(results, ensure_ascii=False, indent=2))
