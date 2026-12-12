import json
import math
import pathlib
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageDraw, ImageFont

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_watch"
)
CANDS_PATH = OUT_DIR / "candidates.json"

cands = json.loads(CANDS_PATH.read_text(encoding="utf-8"))

# Pick top 8 DISTINCT creators (highest views per unique author, exact_pid_match preferred)
selected = []
seen_authors = set()
for c in cands:
    au = (c.get("author") or "").strip().lower()
    if not au or au in seen_authors:
        continue
    if int(c.get("play_count") or 0) <= 0:
        continue
    seen_authors.add(au)
    selected.append(c)
    if len(selected) == 8:
        break

assert len(selected) == 8, f"Expected 8 distinct creators, got {len(selected)}"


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
        "duration_s": round(dur, 2),
    }


def make_contact_sheet(
    mp4_path: pathlib.Path,
    sheet_path: pathlib.Path,
    width: int,
    height: int,
    dur: float,
    header_text: str,
) -> int:
    # 1 frame every 2.0s, max 16 frames
    timestamps = [round(i * 2.0, 1) for i in range(16) if i * 2.0 < max(dur - 0.05, 0.1)]
    if not timestamps:
        timestamps = [0.0]

    cols = 4
    rows = math.ceil(len(timestamps) / cols)
    tile_w, tile_h = 270, 480
    header_h = 42

    canvas = Image.new("RGB", (cols * tile_w, header_h + rows * tile_h), (16, 16, 20))
    draw = ImageDraw.Draw(canvas)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 18)
        font_ts = ImageFont.truetype("arial.ttf", 15)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_ts = ImageFont.load_default()

    draw.text((12, 10), header_text, fill=(255, 255, 255), font=font_hdr)

    with tempfile.TemporaryDirectory() as tmpd:
        tmpd_p = pathlib.Path(tmpd)
        for idx, ts in enumerate(timestamps):
            frame_p = tmpd_p / f"f_{idx}.jpg"
            cmd = [
                "ffmpeg",
                "-y",
                "-ss",
                f"{ts:.2f}",
                "-i",
                str(mp4_path),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(frame_p),
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            r_idx, c_idx = divmod(idx, cols)
            x_cell = c_idx * tile_w
            y_cell = header_h + r_idx * tile_h
            if frame_p.exists():
                with Image.open(frame_p) as fim:
                    im_rgb = fim.convert("RGB")
                    im_rgb.thumbnail((tile_w - 4, tile_h - 4))
                    px = x_cell + (tile_w - im_rgb.width) // 2
                    py = y_cell + (tile_h - im_rgb.height) // 2
                    canvas.paste(im_rgb, (px, py))

            badge = f"t={ts:.1f}s | {width}x{height}"
            draw.rectangle([x_cell + 6, y_cell + 6, x_cell + 178, y_cell + 29], fill=(0, 0, 0))
            draw.text((x_cell + 10, y_cell + 9), badge, fill=(255, 225, 60), font=font_ts)

    canvas.save(sheet_path, format="JPEG", quality=88)
    return len(timestamps)


def download_with_retry(aweme_id: str, mp4_path: pathlib.Path) -> dict:
    for attempt in range(4):
        try:
            return CHOCODE.download_video_no_watermark(aweme_id, mp4_path)
        except Exception as e:
            if "429" in str(e) and attempt < 3:
                wait_s = 65
                print(f"  Rate limit 429 hit, sleeping {wait_s}s before retry...")
                time.sleep(wait_s)
                continue
            raise


results = []
for idx, item in enumerate(selected, 1):
    aid = item["aweme_id"]
    tag = f"f_{idx:02d}"
    mp4_path = OUT_DIR / f"{tag}.mp4"
    sheet_path = OUT_DIR / f"sheet_{tag}.jpg"

    if mp4_path.exists() and mp4_path.stat().st_size > 100_000:
        print(f"[{idx}/8] Reusing existing {tag}: {mp4_path.name}")
        size_mb = round(mp4_path.stat().st_size / (1024 * 1024), 2)
    else:
        print(f"[{idx}/8] Downloading {tag}: {aid} (@{item['author']}, {item['play_count']:,} views)...")
        dl_res = download_with_retry(aid, mp4_path)
        size_mb = dl_res.get("size_mb")
        time.sleep(6.5)

    probe = probe_video(mp4_path)
    hdr = f"{tag} | @{item['author']} | {item['play_count']:,} views | {probe['duration_s']}s | {probe['width']}x{probe['height']}"
    n_frames = make_contact_sheet(
        mp4_path, sheet_path, probe["width"], probe["height"], probe["duration_s"], hdr
    )
    rec = {
        "tag": tag,
        "aweme_id": aid,
        "author": f"@{item['author']}",
        "author_nickname": item.get("author_nickname", ""),
        "views": item["play_count"],
        "likes": item["digg_count"],
        "duration_s": probe["duration_s"],
        "resolution": f"{probe['width']}x{probe['height']}",
        "size_mb": size_mb,
        "mp4_path": str(mp4_path),
        "sheet_path": str(sheet_path),
        "sheet_frames": n_frames,
        "desc": item.get("desc", ""),
        "url": f"https://www.tiktok.com/@{item['author']}/video/{aid}",
    }
    results.append(rec)
    print(f"  -> {mp4_path.name} ({rec['size_mb']} MB, {rec['duration_s']}s, {rec['resolution']}), {sheet_path.name} ({n_frames} frames)")

(OUT_DIR / "downloaded_meta.json").write_text(
    json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
)
print("\nDONE! Saved downloaded_meta.json")
