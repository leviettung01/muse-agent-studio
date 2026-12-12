import json
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE

OUT_SCRATCH = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3")
matched_path = OUT_SCRATCH / "_all_matched_videos.json"
matched = json.loads(matched_path.read_text(encoding="utf-8"))

# Pick TOP 3 highest-view distinct videos (distinct aweme_id, non-empty, verified product)
top3 = []
seen_ids = set()
for item in matched:
    aid = item["aweme_id"]
    if aid in seen_ids:
        continue
    if int(item.get("play_count") or 0) <= 0:
        continue
    seen_ids.add(aid)
    top3.append(item)
    if len(top3) == 3:
        break

assert len(top3) == 3, f"Expected 3 videos, got {len(top3)}"

def probe_duration(mp4_path: pathlib.Path) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(mp4_path)
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)

def extract_audio(mp4_path: pathlib.Path, mp3_path: pathlib.Path):
    cmd = [
        "ffmpeg", "-y", "-i", str(mp4_path),
        "-vn", "-acodec", "libmp3lame", "-q:a", "2", str(mp3_path)
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def make_3x3_sheet(mp4_path: pathlib.Path, sheet_path: pathlib.Path, header_label: str):
    dur = probe_duration(mp4_path)
    # 9 timestamps evenly distributed from 5% to 95% of duration
    timestamps = [max(0.05, min(dur - 0.1, dur * (0.05 + 0.90 * i / 8.0))) for i in range(9)]
    tile_w, tile_h = 360, 640  # 9:16 friendly; will preserve aspect inside tile
    header_h = 44
    cols, rows = 3, 3
    canvas = Image.new("RGB", (cols * tile_w, header_h + rows * tile_h), (18, 18, 22))
    draw = ImageDraw.Draw(canvas)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 20)
        font_ts = ImageFont.truetype("arial.ttf", 18)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_ts = ImageFont.load_default()

    draw.text((14, 10), f"{header_label} | dur={dur:.2f}s", fill=(255, 255, 255), font=font_hdr)

    with tempfile.TemporaryDirectory() as tmpd:
        tmpd_p = pathlib.Path(tmpd)
        for idx, ts in enumerate(timestamps):
            frame_p = tmpd_p / f"f_{idx}.jpg"
            cmd = [
                "ffmpeg", "-y", "-ss", f"{ts:.3f}", "-i", str(mp4_path),
                "-frames:v", "1", "-q:v", "2", str(frame_p)
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            r_idx, c_idx = divmod(idx, cols)
            x_cell = c_idx * tile_w
            y_cell = header_h + r_idx * tile_h
            with Image.open(frame_p) as fim:
                im_rgb = fim.convert("RGB")
                im_rgb.thumbnail((tile_w - 6, tile_h - 6))
                px = x_cell + (tile_w - im_rgb.width) // 2
                py = y_cell + (tile_h - im_rgb.height) // 2
                canvas.paste(im_rgb, (px, py))
            # Timestamp badge
            ts_txt = f"#{idx+1}  {ts:05.2f}s"
            draw.rectangle([x_cell + 8, y_cell + 8, x_cell + 135, y_cell + 34], fill=(0, 0, 0))
            draw.text((x_cell + 14, y_cell + 11), ts_txt, fill=(255, 220, 60), font=font_ts)

    canvas.save(sheet_path, format="JPEG", quality=88)

meta_out = []
for idx, item in enumerate(top3, 1):
    aid = item["aweme_id"]
    mp4_path = OUT_SCRATCH / f"top_{idx}.mp4"
    mp3_path = OUT_SCRATCH / f"top_{idx}_audio.mp3"
    sheet_path = OUT_SCRATCH / f"top_{idx}_sheet.jpg"

    print(f"Downloading top_{idx}: {aid} (@{item['author']}, {item['play_count']:,} views)...")
    dl_res = CHOCODE.download_video_no_watermark(aid, mp4_path)
    actual_dur = probe_duration(mp4_path)
    extract_audio(mp4_path, mp3_path)
    make_3x3_sheet(mp4_path, sheet_path, f"TOP {idx} | @{item['author']} | {item['play_count']:,} views")

    meta_out.append({
        "rank": idx,
        "aweme_id": aid,
        "author": item["author"],
        "author_nickname": item.get("author_nickname", ""),
        "views": item["play_count"],
        "likes": item["digg_count"],
        "comments": item.get("comment_count", 0),
        "shares": item.get("share_count", 0),
        "duration_s": round(actual_dur, 2),
        "desc": item["desc"],
        "url": item["url"],
        "no_watermark_url": dl_res.get("no_watermark_url"),
        "mp4_path": str(mp4_path),
        "mp4_size_mb": dl_res.get("size_mb"),
        "audio_path": str(mp3_path),
        "sheet_path": str(sheet_path),
        "anchor_pids": item.get("anchor_pids", []),
    })
    print(f"  -> Saved mp4 ({dl_res.get('size_mb')} MB), audio, 3x3 sheet (dur={actual_dur:.2f}s)")

(OUT_SCRATCH / "top3_meta.json").write_text(json.dumps(meta_out, ensure_ascii=False, indent=2), encoding="utf-8")
print("Saved top3_meta.json successfully!")
