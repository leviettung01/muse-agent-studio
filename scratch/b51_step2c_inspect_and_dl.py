import json
import math
import pathlib
import subprocess
import sys
import time
import urllib.request
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(ROOT))

from core.tiktok_api import CHOCODE, extract_no_watermark_url

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b51_top3_research"
)
LOCAL_SCRATCH = ROOT / "scratch"
FRAMES_TMP = OUT_DIR / "_tmp_frames"
FRAMES_TMP.mkdir(parents=True, exist_ok=True)

_LAST_TS = 0.0


def chocode_call(fn, *args, **kwargs):
    global _LAST_TS
    for attempt in range(4):
        elapsed = time.time() - _LAST_TS
        if elapsed < 6.8:
            time.sleep(6.8 - elapsed)
        _LAST_TS = time.time()
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            if "429" in str(e) and attempt < 3:
                print(f"[RATE_LIMIT] 429 on {fn.__name__}, sleeping 25s...")
                time.sleep(25.0)
                continue
            raise


def is_fresh_gia_candidate(c: dict) -> bool:
    if c.get("is_photo"):
        return False
    if c.get("exact_pid"):
        return True
    text = (c.get("desc") or "") + " " + " ".join(c.get("anchor_titles") or [])
    low = text.lower()
    if "fresh gia" in low or "freshgia" in low:
        return True
    return False


def download_aweme_mp4(raw_aweme: dict, aid: str, out_path: pathlib.Path) -> str:
    urls = []
    nw = extract_no_watermark_url(raw_aweme)
    if nw:
        urls.append(nw)
    vid = raw_aweme.get("video") or {}
    for u in (vid.get("play_addr") or {}).get("url_list") or []:
        if u and u not in urls:
            urls.append(u)
    if raw_aweme.get("no_watermark_play_url"):
        urls.insert(0, raw_aweme["no_watermark_play_url"])

    for u in urls:
        try:
            req = urllib.request.Request(
                u,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                    "Referer": "https://www.tiktok.com/",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                blob = r.read()
            if len(blob) > 50_000 and blob[:4] != b"<!DO" and blob[:5] != b"<html":
                out_path.write_bytes(blob)
                return f"direct_url ({len(blob)//1024} KB)"
        except Exception:
            pass

    res = chocode_call(CHOCODE.download_video_no_watermark, aid, output_path=out_path)
    return f"chocode ({res['size_mb']} MB)"


def probe_video(mp4_path: pathlib.Path) -> tuple[float, int, int]:
    p = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=width,height",
            "-select_streams", "v:0",
            "-of", "json",
            str(mp4_path),
        ],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(p.stdout)
    dur = float((info.get("format") or {}).get("duration") or 0)
    st = (info.get("streams") or [{}])[0]
    return dur, int(st.get("width") or 0), int(st.get("height") or 0)


def build_8frame_sheet(mp4_path: pathlib.Path, sheet_path: pathlib.Path, dur: float, w: int, h: int, label_prefix: str):
    # Extract 8 evenly spaced frames (4x2 grid) from t=0.3s to dur-0.3s
    n_frames = 8
    start_t = 0.2
    end_t = max(start_t + 0.5, dur - 0.3)
    timestamps = [round(start_t + (end_t - start_t) * i / (n_frames - 1), 2) for i in range(n_frames)]
    tiles = []
    for idx, ts in enumerate(timestamps):
        fpath = FRAMES_TMP / f"{mp4_path.stem}_f{idx:02d}.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(mp4_path), "-frames:v", "1", "-q:v", "2", str(fpath)],
            capture_output=True, text=True, check=True,
        )
        if fpath.exists():
            im = Image.open(fpath).convert("RGB")
            tw = 360
            th = max(1, int(round(im.height * (tw / im.width))))
            im = im.resize((tw, th), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(im)
            text = f"#{idx+1} t={ts:.1f}s"
            try:
                font = ImageFont.truetype("arial.ttf", 20)
            except Exception:
                font = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), text, font=font)
            draw.rectangle([4, 4, 14 + (bbox[2] - bbox[0]), 14 + (bbox[3] - bbox[1])], fill=(0, 0, 0))
            draw.text((9, 8), text, fill=(255, 230, 0), font=font)
            tiles.append(im)

    cols = 4
    rows = 2
    tw, th = tiles[0].size
    header_h = 44
    canvas = Image.new("RGB", (cols * tw, header_h + rows * th), (20, 20, 24))
    cdraw = ImageDraw.Draw(canvas)
    try:
        hfont = ImageFont.truetype("arial.ttf", 20)
    except Exception:
        hfont = ImageFont.load_default()
    cdraw.text((10, 10), f"{label_prefix} | dur={dur:.2f}s | {w}x{h}", fill=(255, 255, 255), font=hfont)
    for idx, tile in enumerate(tiles[:8]):
        r = idx // cols
        c = idx % cols
        canvas.paste(tile, (c * tw, header_h + r * th))
    canvas.save(sheet_path, quality=90)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    cands = json.loads((LOCAL_SCRATCH / "b51_candidates_full.json").read_text(encoding="utf-8"))
    fg = [c for c in cands if is_fresh_gia_candidate(c)]
    print(f"Filtered Fresh GIA candidates: {len(fg)}")
    for i, c in enumerate(fg[:15], 1):
        print(
            f"{i:2d}. [{c['play_count']:>9,} views] {c['aweme_id']} {c['author_handle']} "
            f"dur={c['duration_s']}s exact_pid={c['exact_pid']} cla={c['has_cla']} | {c['desc'][:75]}"
        )

    # Download top 5 candidates into _cand1.._cand5 for visual verification so we can lock exact Top 3
    probe_meta = []
    for idx, c in enumerate(fg[:5], 1):
        aid = str(c["aweme_id"])
        mp4 = OUT_DIR / f"_cand{idx}_{aid}.mp4"
        sheet = OUT_DIR / f"_sheet_cand{idx}_{aid}.jpg"
        print(f"\nDownloading cand #{idx}: {aid} ({c['author_handle']}, {c['play_count']:,} views)...")
        src = download_aweme_mp4(c["raw_aweme"], aid, mp4)
        dur, w, h = probe_video(mp4)
        build_8frame_sheet(mp4, sheet, dur, w, h, f"CAND #{idx} {c['author_handle']} ({c['play_count']:,} views)")
        print(f"  -> {src}, dur={dur:.2f}s, {w}x{h}, sheet={sheet.name}")
        probe_meta.append({
            "cand_rank": idx,
            "aweme_id": aid,
            "author_handle": c["author_handle"],
            "author_nickname": c["author_nickname"],
            "play_count": c["play_count"],
            "digg_count": c["digg_count"],
            "comment_count": c["comment_count"],
            "share_count": c["share_count"],
            "duration_s": round(dur, 2),
            "width": w,
            "height": h,
            "exact_pid": c["exact_pid"],
            "anchor_product_ids": c["anchor_product_ids"],
            "anchor_titles": c["anchor_titles"],
            "desc": c["desc"],
            "mp4": str(mp4),
            "sheet": str(sheet),
        })

    (OUT_DIR / "cand5_probe.json").write_text(json.dumps(probe_meta, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
