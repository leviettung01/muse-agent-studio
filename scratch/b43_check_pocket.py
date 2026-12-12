import json
import math
import pathlib
import subprocess
import sys
import time
import urllib.request
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.tiktok_api import CHOCODE, extract_no_watermark_url

OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_wallet")
FRAMES_TMP = OUT_DIR / "_tmp_frames"
FRAMES_TMP.mkdir(parents=True, exist_ok=True)


def download_aweme(a: dict, out_path: pathlib.Path) -> str:
    aid = str(a.get("aweme_id"))
    vid = a.get("video") or {}
    urls = []
    nw = extract_no_watermark_url(a)
    if nw:
        urls.append(nw)
    for u in (vid.get("play_addr") or {}).get("url_list") or []:
        if u and u not in urls:
            urls.append(u)
    for u in urls:
        try:
            req = urllib.request.Request(
                u,
                headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.tiktok.com/"},
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                blob = r.read()
            if len(blob) > 50_000 and blob[:4] != b"<!DO" and blob[:5] != b"<html":
                out_path.write_bytes(blob)
                return f"cached_url ({len(blob)//1024} KB)"
        except Exception:
            pass
    time.sleep(7.0)
    res = CHOCODE.download_video_no_watermark(aid, output_path=out_path)
    return f"chocode ({res['size_mb']} MB)"


def probe_video(mp4_path: pathlib.Path) -> tuple[float, int, int]:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height", "-select_streams", "v:0", "-of", "json", str(mp4_path)],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(p.stdout)
    dur = float((info.get("format") or {}).get("duration") or 0)
    st = (info.get("streams") or [{}])[0]
    return dur, int(st.get("width") or 0), int(st.get("height") or 0)


def build_contact_sheet(mp4_path: pathlib.Path, sheet_path: pathlib.Path, dur: float, w: int, h: int, label_prefix: str):
    timestamps = []
    t = 0.0
    while t < max(dur - 0.15, 0.1) and len(timestamps) < 16:
        timestamps.append(round(t, 1))
        t += 2.0
    tiles = []
    for idx, ts in enumerate(timestamps):
        fpath = FRAMES_TMP / f"{mp4_path.stem}_f{idx:02d}.jpg"
        subprocess.run(["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(mp4_path), "-frames:v", "1", "-q:v", "2", str(fpath)], capture_output=True, text=True, check=True)
        if fpath.exists():
            im = Image.open(fpath).convert("RGB")
            tw = 360
            th = max(1, int(round(im.height * (tw / im.width))))
            im = im.resize((tw, th), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(im)
            text = f"t={ts:.1f}s | {w}x{h}"
            try:
                font = ImageFont.truetype("arial.ttf", 20)
            except Exception:
                font = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), text, font=font)
            pad = 6
            draw.rectangle([4, 4, 4 + (bbox[2] - bbox[0]) + pad * 2, 4 + (bbox[3] - bbox[1]) + pad * 2], fill=(0, 0, 0))
            draw.text((4 + pad, 4 + pad), text, fill=(255, 230, 0), font=font)
            tiles.append(im)
    if not tiles:
        return
    cols = 4
    rows = math.ceil(len(tiles) / cols)
    tw, th = tiles[0].size
    header_h = 40
    canvas = Image.new("RGB", (cols * tw, header_h + rows * th), (20, 20, 24))
    cdraw = ImageDraw.Draw(canvas)
    try:
        hfont = ImageFont.truetype("arial.ttf", 22)
    except Exception:
        hfont = ImageFont.load_default()
    cdraw.text((10, 8), f"{label_prefix} | dur={dur:.2f}s | res={w}x{h} | frames={len(tiles)}", fill=(255, 255, 255), font=hfont)
    for idx, tile in enumerate(tiles):
        r = idx // cols
        c = idx % cols
        canvas.paste(tile, (c * tw, header_h + r * th))
    canvas.save(sheet_path, quality=90)


def main():
    items = json.loads((OUT_DIR / "_pocket_search.json").read_text(encoding="utf-8"))
    # Pick indices 0 (#1), 1 (#2), 6 (#7 thuha_moon98), 7 (#8 hoangthuhang25), 12 (#13 chanebui)
    picks = [items[0], items[1], items[6], items[7], items[12]]
    out = []
    for k, item in enumerate(picks, 18):
        aid = item["aweme_id"]
        creator = item["creator"]
        mp4 = OUT_DIR / f"_cand_{k:02d}.mp4"
        sheet = OUT_DIR / f"_sheet_cand_{k:02d}.jpg"
        print(f"[{k:02d}] {creator} ({aid}, {item['plays']:,} plays)...")
        how = download_aweme(item["aweme"], mp4)
        dur, w, h = probe_video(mp4)
        build_contact_sheet(mp4, sheet, dur, w, h, f"cand_{k:02d} {creator} ({aid})")
        print(f"  OK via {how} -> dur={dur:.2f}s, res={w}x{h}")
        out.append({
            "idx": k,
            "aweme_id": aid,
            "creator": creator,
            "plays": item["plays"],
            "likes": int((item["aweme"].get("statistics") or {}).get("digg_count") or 0),
            "dur_s": round(dur, 2),
            "res": f"{w}x{h}",
            "mp4": str(mp4),
            "sheet": str(sheet),
            "desc": item["desc"],
        })
    all_res = json.loads((OUT_DIR / "_cand_results.json").read_text(encoding="utf-8"))
    all_res.extend(out)
    (OUT_DIR / "_cand_results.json").write_text(json.dumps(all_res, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
