import json
import math
import pathlib
import subprocess
import tempfile
import urllib.request
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_lixi")
cands = json.loads((OUT_DIR / "candidates.json").read_text(encoding="utf-8"))

# Pick 4 extra distinct-author candidates (indices 14, 16, 19, 24 in 0-based or match by author)
target_authors = ["nnqa208", "phugiadung79", "uynboctem", "choicunghaiuyen"]
picks = []
for au in target_authors:
    for c in cands:
        if (c.get("author") or "").lower() == au:
            picks.append(c)
            break

font = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 20) if pathlib.Path(r"C:\Windows\Fonts\arialbd.ttf").exists() else ImageFont.load_default()

for c in picks:
    au = c["author"]
    mp4_path = OUT_DIR / f"cand_{au}.mp4"
    sheet_path = OUT_DIR / f"cand_{au}.jpg"
    ok = False
    for u in c.get("play_urls") or []:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.tiktok.com/"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            if len(data) > 50_000:
                mp4_path.write_bytes(data)
                ok = True
                break
        except Exception as e:
            print(au, "failed:", e)
    if not ok:
        continue
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(mp4_path)],
        capture_output=True, text=True, check=True,
    )
    pj = json.loads(probe.stdout)
    dur_s = float((pj.get("format") or {}).get("duration") or c["duration_s"])
    st = (pj.get("streams") or [{}])[0]
    w, h = int(st.get("width") or 576), int(st.get("height") or 1024)
    timestamps = []
    t = 0.0
    while t < dur_s - 0.15 and len(timestamps) < 16:
        timestamps.append(round(t, 1))
        t += 2.0
    tiles = []
    with tempfile.TemporaryDirectory() as tmpd:
        for ti, ts in enumerate(timestamps):
            fp = pathlib.Path(tmpd) / f"f_{ti:02d}.jpg"
            seek_ts = 0.1 if ts == 0.0 and dur_s > 0.3 else ts
            subprocess.run(["ffmpeg", "-y", "-ss", f"{seek_ts:.2f}", "-i", str(mp4_path), "-frames:v", "1", "-q:v", "2", str(fp)], capture_output=True, check=True)
            im = Image.open(fp).convert("RGB")
            tw = 320
            th = int(round(im.height * (tw / im.width)))
            im = im.resize((tw, th), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(im)
            label = f"t={ts:.1f}s | {w}x{h}"
            bbox = draw.textbbox((0, 0), label, font=font)
            draw.rectangle([4, 4, 4 + (bbox[2]-bbox[0]) + 12, 4 + (bbox[3]-bbox[1]) + 10], fill=(0, 0, 0))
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
    print(f"{au}: id={c['aweme_id']} views={c['views']} dur={dur_s:.2f}s {w}x{h} frames={len(tiles)}")
