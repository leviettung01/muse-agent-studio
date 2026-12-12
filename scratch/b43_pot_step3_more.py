import json
import pathlib
import sys
import time
import urllib.request

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))
sys.path.insert(0, str(STUDIO_DIR / "scratch"))

from core.tiktok_api import CHOCODE, extract_shop_anchors
from b43_pot_step2_process import make_contact_sheet, probe_video, download_candidate

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_pot"
)
CAND_DIR = OUT_DIR / "_candidates"


def walk_awemes(o, out):
    if isinstance(o, dict):
        if "aweme_info" in o and isinstance(o["aweme_info"], dict):
            walk_awemes(o["aweme_info"], out)
        if o.get("aweme_id") and (o.get("video") or o.get("statistics")):
            out.append(o)
            return
        for v in o.values():
            if isinstance(v, (dict, list)):
                walk_awemes(v, out)
    elif isinstance(o, list):
        for it in o:
            if isinstance(it, (dict, list)):
                walk_awemes(it, out)


def make_tail_sheet(mp4_path: pathlib.Path, sheet_path: pathlib.Path, label: str, start_s: float = 32.5):
    from PIL import Image, ImageDraw, ImageFont
    import tempfile
    from b43_pot_step2_process import extract_single_frame

    info = probe_video(mp4_path)
    dur = info["duration_s"]
    w, h = info["width"], info["height"]
    if dur <= start_s + 1.0:
        return
    timestamps = []
    t = start_s
    while t < dur - 0.1 and len(timestamps) < 16:
        timestamps.append(round(t, 2))
        t += 2.0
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
    draw.text((12, 12), f"{label} TAIL | {w}x{h} | dur={dur:.2f}s", fill=(255, 255, 255), font=font_hdr)
    with tempfile.TemporaryDirectory() as tmpd:
        tmp_p = pathlib.Path(tmpd)
        for idx, ts in enumerate(timestamps):
            f_p = tmp_p / f"f_{idx}.jpg"
            extract_single_frame(mp4_path, ts, f_p)
            r_idx, c_idx = divmod(idx, cols)
            x0, y0 = c_idx * tile_w, header_h + r_idx * tile_h
            with Image.open(f_p) as fim:
                im = fim.convert("RGB")
                im.thumbnail((tile_w - 6, tile_h - 6))
                canvas.paste(im, (x0 + (tile_w - im.width) // 2, y0 + (tile_h - im.height) // 2))
            draw.rectangle([x0 + 6, y0 + 6, x0 + 185, y0 + 30], fill=(0, 0, 0))
            draw.text((x0 + 10, y0 + 9), f"t={ts:.1f}s | {w}x{h}", fill=(255, 225, 70), font=font_ts)
    canvas.save(sheet_path, format="JPEG", quality=85)


def main():
    # 1. Tail sheets for our top clean long candidates (cand_01, cand_03, cand_06, cand_08, cand_11)
    for idx in [1, 3, 6, 8, 11]:
        mp4_p = CAND_DIR / f"cand_{idx:02d}.mp4"
        tail_p = CAND_DIR / f"sheet_tail_cand_{idx:02d}.jpg"
        if mp4_p.exists():
            make_tail_sheet(mp4_p, tail_p, f"cand_{idx:02d}", start_s=32.5)
            print(f"Tail sheet saved: {tail_p.name}")

    # 2. Run 3 targeted searches
    raw_cands = json.loads((OUT_DIR / "_candidates_raw.json").read_text(encoding="utf-8"))
    by_id = {c["aweme_id"]: c for c in raw_cands}

    new_hits = []
    for kw in [
        "chậu nhựa T38 trồng hoa",
        "chậu nhựa giả đá trồng cây",
        "chậu nhựa trồng hoa hồng",
    ]:
        try:
            resp = CHOCODE.search_videos(kw, count=20, sort_type=0)
            items = []
            walk_awemes(resp, items)
            print(f"[search:{kw}] got {len(items)} awemes (quota={CHOCODE.last_quota_remaining})")
            for a in items:
                aid = str(a.get("aweme_id") or "").strip()
                if not aid:
                    continue
                st = a.get("statistics") or {}
                au = a.get("author") or {}
                vid = a.get("video") or {}
                anchors = extract_shop_anchors(a)
                rec = {
                    "aweme_id": aid,
                    "source": f"s3:{kw}",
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
                if aid not in by_id or rec["views"] > by_id[aid]["views"]:
                    by_id[aid] = rec
                    new_hits.append(rec)
        except Exception as e:
            print(f"[search:{kw}] ERR: {e}")

    new_hits.sort(key=lambda x: x["views"], reverse=True)
    print("\nTOP NEW HITS:")
    for c in new_hits[:20]:
        print(f"  [{c['aweme_id']}] views={c['views']:,} dur={c['duration_s']}s @{c['author']} src={c['source']} | {c['desc'][:90]}")

    # 3. Download 6 more promising distinct candidates (mix of existing PID/garden ones + top new hits)
    extra_ids = [
        "7680836814676053256",  # @ngoc.tam704 (exact PID, plant/veg/flower)
        "7678149045247823112",  # @ngoc.tam704 (exact PID, 96s)
        "7716121692925349126",  # @xuongchaunhua (exact PID)
        "7701964186166807815",  # @tham2105 (trồng hoa Tết)
        "7711984859140459783",  # @nhii.le999 (exact PID)
        "7684540717317819655",  # @thamlamvuon ("Chậu nhựa cứng T38 trồng được 5 cây vạn thọ")
    ]
    # Add top 3 new_hits mentioning T38 or chậu nhựa giả đá / hoa hồng / hoa giấy
    for c in new_hits:
        dl = c["desc"].lower()
        if any(k in dl for k in ["t38", "giả đá", "hoa hồng", "hoa giấy", "chậu nhựa"]) and c["aweme_id"] not in extra_ids:
            extra_ids.append(c["aweme_id"])
            if len(extra_ids) >= 10:
                break

    next_idx = 13
    more_meta = []
    for aid in extra_ids:
        cand = by_id.get(aid)
        if not cand:
            continue
        mp4_p = CAND_DIR / f"cand_{next_idx:02d}.mp4"
        sheet_p = CAND_DIR / f"sheet_cand_{next_idx:02d}.jpg"
        try:
            dl_info = download_candidate(cand, mp4_p)
            info = make_contact_sheet(
                mp4_p,
                sheet_p,
                f"cand_{next_idx:02d} @{cand['author']} {cand['views']:,}v",
                interval_s=2.0,
                max_frames=16,
            )
            more_meta.append({
                "idx": next_idx,
                "aweme_id": aid,
                "author": cand["author"],
                "views": cand["views"],
                "duration_s": round(info["duration_s"], 2),
                "width": info["width"],
                "height": info["height"],
                "desc": cand["desc"],
                "anchor_pids": cand["anchor_pids"],
                "url": cand["url"],
                "mp4_path": str(mp4_p),
                "sheet_path": str(sheet_p),
            })
            print(f"OK cand_{next_idx:02d} [{aid}] @{cand['author']} {cand['views']:,}v {info['width']}x{info['height']} {info['duration_s']:.2f}s")
            next_idx += 1
        except Exception as e:
            print(f"FAIL [{aid}]: {e}")
        time.sleep(0.2)

    (OUT_DIR / "_candidates_raw.json").write_text(json.dumps(list(by_id.values()), ensure_ascii=False, indent=2), encoding="utf-8")
    (CAND_DIR / "cand_more_meta.json").write_text(json.dumps(more_meta, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
