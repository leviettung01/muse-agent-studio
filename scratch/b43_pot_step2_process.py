import json
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

from PIL import Image, ImageDraw, ImageFont

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE, extract_shop_anchors

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_pot"
)
CAND_DIR = OUT_DIR / "_candidates"
CAND_DIR.mkdir(parents=True, exist_ok=True)


def probe_video(mp4_path: pathlib.Path) -> dict:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height:format=duration",
        "-of", "json",
        str(mp4_path),
    ]
    out = subprocess.check_output(cmd, text=True)
    data = json.loads(out)
    dur = float((data.get("format") or {}).get("duration") or 0.0)
    streams = data.get("streams") or [{}]
    w = int(streams[0].get("width") or 0)
    h = int(streams[0].get("height") or 0)
    return {"duration_s": dur, "width": w, "height": h}


def extract_single_frame(mp4_path: pathlib.Path, ts: float, out_jpg: pathlib.Path):
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{ts:.3f}",
        "-i", str(mp4_path),
        "-frames:v", "1",
        "-q:v", "2",
        str(out_jpg),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_contact_sheet(
    mp4_path: pathlib.Path,
    sheet_path: pathlib.Path,
    label: str,
    interval_s: float = 2.0,
    max_frames: int = 16,
) -> dict:
    info = probe_video(mp4_path)
    dur = info["duration_s"]
    w = info["width"]
    h = info["height"]

    # 1 frame every 2.0s, max 16 frames
    timestamps = []
    t = 0.5 if dur > 0.6 else 0.0
    while t < max(dur - 0.05, 0.1) and len(timestamps) < max_frames:
        timestamps.append(round(t, 2))
        t += interval_s
    if not timestamps:
        timestamps = [0.0]

    cols = 4
    rows = (len(timestamps) + cols - 1) // cols
    tile_w, tile_h = 300, 533 if h >= w else 220
    header_h = 46

    canvas = Image.new("RGB", (cols * tile_w, header_h + rows * tile_h), (16, 18, 22))
    draw = ImageDraw.Draw(canvas)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 18)
        font_ts = ImageFont.truetype("arial.ttf", 16)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_ts = ImageFont.load_default()

    draw.text(
        (12, 12),
        f"{label} | {w}x{h} | dur={dur:.2f}s | {len(timestamps)}f @ {interval_s:.1f}s",
        fill=(255, 255, 255),
        font=font_hdr,
    )

    with tempfile.TemporaryDirectory() as tmpd:
        tmp_p = pathlib.Path(tmpd)
        for idx, ts in enumerate(timestamps):
            f_p = tmp_p / f"f_{idx}.jpg"
            extract_single_frame(mp4_path, ts, f_p)
            r_idx, c_idx = divmod(idx, cols)
            x0 = c_idx * tile_w
            y0 = header_h + r_idx * tile_h
            with Image.open(f_p) as fim:
                im = fim.convert("RGB")
                im.thumbnail((tile_w - 6, tile_h - 6))
                px = x0 + (tile_w - im.width) // 2
                py = y0 + (tile_h - im.height) // 2
                canvas.paste(im, (px, py))

            badge = f"t={ts:.1f}s | {w}x{h}"
            draw.rectangle([x0 + 6, y0 + 6, x0 + 185, y0 + 30], fill=(0, 0, 0))
            draw.text((x0 + 10, y0 + 9), badge, fill=(255, 225, 70), font=font_ts)

    canvas.save(sheet_path, format="JPEG", quality=86)
    return info


def process_base_videos():
    bases = [
        ("nv1_v1", STUDIO_DIR / r"data\final_videos\nv1\1732194012054718449_nv1_v1.mp4"),
        ("nv5_v2", STUDIO_DIR / r"data\final_videos\nv5\1732194012054718449_nv5_v2.mp4"),
        ("nv6_v3", STUDIO_DIR / r"data\final_videos\nv6\1732194012054718449_nv6_v3.mp4"),
    ]
    base_meta = []
    for tag, p in bases:
        info = probe_video(p)
        f25 = OUT_DIR / f"base_{tag}_t2.5.jpg"
        f10 = OUT_DIR / f"base_{tag}_t10.0.jpg"
        extract_single_frame(p, min(2.5, max(0.0, info["duration_s"] - 0.1)), f25)
        extract_single_frame(p, min(10.0, max(0.0, info["duration_s"] - 0.1)), f10)
        entry = {
            "tag": tag,
            "path": str(p),
            "duration_s": round(info["duration_s"], 3),
            "width": info["width"],
            "height": info["height"],
            "frame_2_5s": str(f25),
            "frame_10_0s": str(f10),
        }
        base_meta.append(entry)
        print(f"BASE {tag}: {info['width']}x{info['height']}, dur={info['duration_s']:.3f}s")
    (OUT_DIR / "base_videos_meta.json").write_text(json.dumps(base_meta, indent=2), encoding="utf-8")


def download_candidate(cand: dict, out_mp4: pathlib.Path) -> str:
    raw = cand.get("raw") or {}
    vid = raw.get("video") or {}
    # Prefer play_addr without watermark (play_addr / play_addr_h264 / play_addr_bytevc1)
    urls = []
    for key in ("play_addr", "play_addr_h264", "play_addr_bytevc1"):
        obj = vid.get(key) or {}
        for u in (obj.get("url_list") or []):
            if u and u not in urls:
                urls.append(u)

    for u in urls:
        try:
            req = urllib.request.Request(
                u,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Referer": "https://www.tiktok.com/",
                },
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
            if len(data) > 100_000:
                out_mp4.write_bytes(data)
                return f"play_addr({len(data)}B)"
        except Exception:
            pass

    # Fallback to CHOCODE
    dl_res = CHOCODE.download_video_no_watermark(cand["aweme_id"], out_mp4)
    return f"chocode({dl_res.get('size_mb')}MB)"


def main():
    process_base_videos()

    # Do 2 extra targeted searches (only 2 API calls) to get stone-finish / rose / bougainvillea clips
    raw_cands = json.loads((OUT_DIR / "_candidates_raw.json").read_text(encoding="utf-8"))
    by_id = {c["aweme_id"]: c for c in raw_cands}

    extra_kws = [
        "chậu nhựa giả đá trồng hoa",
        "chậu nhựa trồng hoa hồng hoa giấy",
    ]
    for kw in extra_kws:
        try:
            resp = CHOCODE.search_videos(kw, count=20, sort_type=0)
            items = []
            # reuse simple walk
            def _walk(o):
                if isinstance(o, dict):
                    if "aweme_info" in o and isinstance(o["aweme_info"], dict):
                        _walk(o["aweme_info"])
                    if o.get("aweme_id") and (o.get("video") or o.get("statistics")):
                        items.append(o)
                        return
                    for v in o.values():
                        if isinstance(v, (dict, list)):
                            _walk(v)
                elif isinstance(o, list):
                    for it in o:
                        if isinstance(it, (dict, list)):
                            _walk(it)
            _walk(resp)
            print(f"[extra:{kw}] extracted {len(items)} awemes")
            for a in items:
                aid = str(a.get("aweme_id") or "").strip()
                if not aid or aid in by_id:
                    continue
                st = a.get("statistics") or {}
                au = a.get("author") or {}
                vid = a.get("video") or {}
                anchors = extract_shop_anchors(a)
                by_id[aid] = {
                    "aweme_id": aid,
                    "source": f"extra:{kw}",
                    "views": int(st.get("play_count") or 0),
                    "likes": int(st.get("digg_count") or 0),
                    "duration_s": round(int(vid.get("duration") or 0) / 1000.0, 2),
                    "width": int(vid.get("width") or 0),
                    "height": int(vid.get("height") or 0),
                    "author": str(au.get("unique_id") or "").strip(),
                    "nickname": str(au.get("nickname") or "").strip(),
                    "desc": str(a.get("desc") or "").replace("\n", " ").strip(),
                    "anchor_pids": [str(x.get("product_id") or "") for x in anchors if x.get("product_id")],
                    "url": f"https://www.tiktok.com/@{au.get('unique_id')}/video/{aid}" if au.get("unique_id") else "",
                    "raw": a,
                }
        except Exception as e:
            print(f"[extra:{kw}] ERROR: {e}")

    all_sorted = sorted(by_id.values(), key=lambda x: x["views"], reverse=True)
    (OUT_DIR / "_candidates_raw.json").write_text(json.dumps(all_sorted, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\nTOP EXTRA MATCHES (if any):")
    for c in all_sorted:
        if c["source"].startswith("extra:") and c["views"] >= 1000:
            print(f"  [{c['aweme_id']}] views={c['views']:,} dur={c['duration_s']}s @{c['author']} | {c['desc'][:90]}")

    # Select 12 diverse top candidates to download & inspect contact sheets
    target_ids = [
        "7601481392215592212",  # @tongkhogiadung.hoangthao 6.49M
        "7601764150641036552",  # @hoangnguyen.kb 1.00M
        "7691183966157589768",  # @tham2105 499k
        "7690092551616990482",  # @thamlamvuon 257k (planting 5 marigolds)
        "7693077448967097607",  # @tham2105 135k (36cm)
        "7538495290597215495",  # @loan_chau_nhua 109k
        "7715684478022143253",  # @shopchaunhua5 30.9k (exact PID)
        "7591485567141956885",  # @tongkhogiadung.hoangthao 26.7k (exact PID)
        "7597089301221952776",  # @thantai779779 15.9k (36x20cm red)
        "7370101173921058066",  # @hungtrang688 14.7k
        "7680026888772783367",  # @huyendotot 13.5k (exact PID)
        "7681175539524160776",  # @usert0gtpxrtm6 9.5k
    ]
    # Also add top 2 from extra if high-view & relevant
    extra_top = [c for c in all_sorted if c["source"].startswith("extra:") and ("chậu" in c["desc"].lower() or "hoa" in c["desc"].lower())]
    for ec in extra_top[:2]:
        if ec["aweme_id"] not in target_ids:
            target_ids.append(ec["aweme_id"])

    cand_meta = []
    for idx, aid in enumerate(target_ids, 1):
        cand = by_id.get(aid)
        if not cand:
            continue
        mp4_p = CAND_DIR / f"cand_{idx:02d}.mp4"
        sheet_p = CAND_DIR / f"sheet_cand_{idx:02d}.jpg"
        try:
            dl_info = download_candidate(cand, mp4_p)
            info = make_contact_sheet(
                mp4_p,
                sheet_p,
                f"cand_{idx:02d} @{cand['author']} {cand['views']:,}v",
                interval_s=2.0,
                max_frames=16,
            )
            entry = {
                "idx": idx,
                "aweme_id": aid,
                "author": cand["author"],
                "views": cand["views"],
                "likes": cand["likes"],
                "duration_s": round(info["duration_s"], 2),
                "width": info["width"],
                "height": info["height"],
                "desc": cand["desc"],
                "anchor_pids": cand["anchor_pids"],
                "url": cand["url"],
                "dl_info": dl_info,
                "mp4_path": str(mp4_p),
                "sheet_path": str(sheet_p),
            }
            cand_meta.append(entry)
            print(f"OK cand_{idx:02d} [{aid}] @{cand['author']} {cand['views']:,}v {info['width']}x{info['height']} {info['duration_s']:.2f}s via {dl_info}")
        except Exception as e:
            print(f"FAIL cand_{idx:02d} [{aid}]: {e}")
        time.sleep(0.3)

    (CAND_DIR / "cand_meta.json").write_text(json.dumps(cand_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDownloaded {len(cand_meta)} candidates into {CAND_DIR}")


if __name__ == "__main__":
    main()
