import json
import math
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.tiktok_api import CHOCODE

OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_lixi")
cands = json.loads((OUT_DIR / "candidates.json").read_text(encoding="utf-8"))

# Pick top 8 distinct creators by views
selected = []
seen_authors = set()
for c in cands:
    au = (c.get("author") or "").strip().lower()
    if au and au in seen_authors:
        continue
    if au:
        seen_authors.add(au)
    selected.append(c)
    if len(selected) == 8:
        break

print(f"Selected {len(selected)} distinct creator videos:")
for idx, c in enumerate(selected, 1):
    print(f"  l_{idx:02d}: id={c['aweme_id']} @{c['author']} views={c['views']} dur={c['duration_s']}s | {c['desc'][:80]}")


def get_font(size=18):
    for fp in [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
    ]:
        if pathlib.Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


font = get_font(20)
results = []

for idx, c in enumerate(selected, 1):
    tag = f"l_{idx:02d}"
    aid = c["aweme_id"]
    mp4_path = OUT_DIR / f"{tag}.mp4"
    sheet_path = OUT_DIR / f"sheet_{tag}.jpg"

    downloaded = False
    if mp4_path.exists() and mp4_path.stat().st_size > 50_000:
        downloaded = True
        print(f"{tag}: reusing existing {mp4_path.name}")
    else:
        for u in c.get("play_urls") or []:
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
                    downloaded = True
                    print(f"{tag}: downloaded via play_addr ({len(data)/1024/1024:.2f} MB)")
                    break
            except Exception as e:
                print(f"{tag}: play_addr attempt failed: {e}")

        if not downloaded:
            try:
                time.sleep(2)
                dl_res = CHOCODE.download_video_no_watermark(aid, output_path=mp4_path)
                downloaded = mp4_path.exists() and mp4_path.stat().st_size > 50_000
                print(f"{tag}: downloaded via CHOCODE ({dl_res.get('size_mb')} MB)")
            except Exception as e:
                print(f"{tag}: CHOCODE download failed: {e}")

    if not downloaded:
        print(f"{tag}: FAILED TO DOWNLOAD")
        continue

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height:format=duration",
            "-of", "json",
            str(mp4_path),
        ],
        capture_output=True, text=True, check=True,
    )
    pj = json.loads(probe.stdout)
    dur_s = float((pj.get("format") or {}).get("duration") or c["duration_s"])
    st = (pj.get("streams") or [{}])[0]
    w, h = int(st.get("width") or c["width"] or 576), int(st.get("height") or c["height"] or 1024)

    # Extract 1 frame every 2.0s, max 16 frames
    timestamps = []
    t = 0.0
    while t < dur_s - 0.15 and len(timestamps) < 16:
        timestamps.append(round(t, 1))
        t += 2.0
    if not timestamps:
        timestamps = [0.0]

    tiles = []
    with tempfile.TemporaryDirectory() as tmpd:
        tmp_dir = pathlib.Path(tmpd)
        for ti, ts in enumerate(timestamps):
            frame_p = tmp_dir / f"f_{ti:02d}.jpg"
            seek_ts = 0.1 if ts == 0.0 and dur_s > 0.3 else ts
            subprocess.run(
                [
                    "ffmpeg", "-y", "-ss", f"{seek_ts:.2f}", "-i", str(mp4_path),
                    "-frames:v", "1", "-q:v", "2", str(frame_p),
                ],
                capture_output=True, text=True, check=True,
            )
            im = Image.open(frame_p).convert("RGB")
            # Resize tile width to 320 preserving aspect ratio
            tw = 320
            th = int(round(im.height * (tw / im.width)))
            im = im.resize((tw, th), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(im)
            label = f"t={ts:.1f}s | {w}x{h}"
            bbox = draw.textbbox((0, 0), label, font=font)
            lw, lh = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.rectangle([4, 4, 4 + lw + 12, 4 + lh + 10], fill=(0, 0, 0))
            draw.text((10, 8), label, fill=(255, 255, 0), font=font)
            tiles.append(im)

    cols = 4
    rows = math.ceil(len(tiles) / cols)
    tw, th = tiles[0].size
    sheet = Image.new("RGB", (cols * tw, rows * th), (20, 20, 20))
    for i, tile in enumerate(tiles):
        r, col = divmod(i, cols)
        sheet.paste(tile, (col * tw, r * th))
    sheet.save(sheet_path, quality=90)

    rec = {
        "clip": tag,
        "aweme_id": aid,
        "author": f"@{c['author']}",
        "views": c["views"],
        "likes": c["likes"],
        "duration_s": round(dur_s, 2),
        "resolution": f"{w}x{h}",
        "frames_on_sheet": len(tiles),
        "mp4_path": str(mp4_path),
        "mp4_mb": round(mp4_path.stat().st_size / (1024 * 1024), 2),
        "sheet_path": str(sheet_path),
        "desc": c["desc"],
    }
    results.append(rec)
    print(f"{tag}: sheet saved ({len(tiles)} frames, {w}x{h}, {dur_s:.2f}s) -> {sheet_path.name}")

(OUT_DIR / "downloaded_summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\nDONE: {len(results)} clips downloaded and contact sheets generated.")
