import json
import math
import pathlib
import re
import subprocess
import sys
import time
import urllib.parse

import cv2
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import PROJECTS_DIR
from core.product_crawler import _download_and_normalize_images, crawl_product, to_pdp_url
from core.store import STORE
from core.tiktok_api import (
    CHOCODE,
    extract_aweme_id,
    extract_product_record_from_chocode,
    extract_shop_anchors,
)

SHORT_URL = "https://vt.tiktok.com/ZSGMhPUSf/"
OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b47_duo_ref"
)
OUT_DIR.mkdir(parents=True, exist_ok=True)
TMP_FRAMES = OUT_DIR / "_tmp_frames"
TMP_FRAMES.mkdir(parents=True, exist_ok=True)


def chocode_call_with_retry(fn, *args, wait_before: float = 0.0, **kwargs):
    if wait_before > 0:
        time.sleep(wait_before)
    for attempt in range(5):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            msg = str(exc)
            if "429" in msg and attempt < 4:
                print(f"[429] Rate limited on {fn.__name__}, sleeping 62s...")
                time.sleep(62.0)
                continue
            if any(k in msg.lower() for k in ("getaddrinfo", "urlopen error", "timed out", "connection", "remotedisconnected")) and attempt < 4:
                wait_s = 5.0 * (attempt + 1)
                print(f"[NET] Transient error on {fn.__name__} ({msg[:120]}), retrying in {wait_s}s...")
                time.sleep(wait_s)
                continue
            raise


def resolve_short_url(url: str) -> tuple[str, str]:
    # Check if video_detail.json already exists with aweme_id
    detail_json_path = OUT_DIR / "video_detail.json"
    if detail_json_path.is_file():
        try:
            d = json.loads(detail_json_path.read_text(encoding="utf-8"))
            aw = unwrap_aweme(d)
            aid = str(aw.get("aweme_id") or "").strip()
            if aid:
                handle = (aw.get("author") or {}).get("unique_id") or ""
                full_u = f"https://www.tiktok.com/@{handle}/video/{aid}" if handle else str(aw.get("share_url") or url)
                return full_u, aid
        except Exception:
            pass

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    resp = requests.head(url, headers=headers, allow_redirects=False, timeout=20)
    loc = resp.headers.get("Location") or resp.url
    aid = extract_aweme_id(loc)
    if not aid:
        resp = requests.get(url, headers=headers, allow_redirects=False, timeout=20)
        loc = resp.headers.get("Location") or resp.url
        aid = extract_aweme_id(loc)
    if not aid:
        resp = requests.get(url, headers=headers, allow_redirects=True, timeout=25, stream=True)
        loc = resp.url
        aid = extract_aweme_id(loc)
        resp.close()
    return loc, aid


def unwrap_aweme(detail_resp: dict) -> dict:
    if not isinstance(detail_resp, dict):
        return {}
    if isinstance(detail_resp.get("aweme_detail"), dict):
        return detail_resp["aweme_detail"]
    data = detail_resp.get("data")
    if isinstance(data, dict):
        if isinstance(data.get("aweme_detail"), dict):
            return data["aweme_detail"]
        if data.get("aweme_id") or data.get("anchors") or data.get("video"):
            return data
    return detail_resp


def probe_video(mp4_path: pathlib.Path) -> dict:
    p = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size,bit_rate:stream=codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames",
            "-select_streams",
            "v:0",
            "-of",
            "json",
            str(mp4_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(p.stdout)
    fmt = info.get("format") or {}
    st = (info.get("streams") or [{}])[0]

    def parse_fps(s: str) -> float:
        if not s or "/" not in s:
            try:
                return float(s or 0)
            except Exception:
                return 0.0
        num, den = s.split("/", 1)
        d = float(den)
        return float(num) / d if d else 0.0

    return {
        "duration_s": round(float(fmt.get("duration") or 0), 3),
        "size_bytes": int(fmt.get("size") or mp4_path.stat().st_size),
        "bit_rate": int(fmt.get("bit_rate") or 0),
        "width": int(st.get("width") or 0),
        "height": int(st.get("height") or 0),
        "codec": st.get("codec_name") or "",
        "r_frame_rate": st.get("r_frame_rate") or "",
        "avg_frame_rate": st.get("avg_frame_rate") or "",
        "fps": round(parse_fps(st.get("avg_frame_rate") or st.get("r_frame_rate") or "0"), 3),
        "nb_frames": int(st.get("nb_frames") or 0),
    }


def detect_visual_cuts(mp4_path: pathlib.Path) -> dict:
    # Method 1: ffmpeg scene filter at thresholds 0.25, 0.30, 0.35
    ffmpeg_cuts = {}
    for thresh in (0.25, 0.30, 0.35):
        p = subprocess.run(
            [
                "ffmpeg",
                "-i",
                str(mp4_path),
                "-vf",
                f"select='gt(scene,{thresh})',showinfo",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
        )
        pts_list = []
        for m in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", p.stderr):
            pts_list.append(round(float(m.group(1)), 2))
        ffmpeg_cuts[f"thresh_{thresh:.2f}"] = pts_list

    # Method 2: OpenCV frame-to-frame HSV histogram Bhattacharyya distance + luma MAD
    cap = cv2.VideoCapture(str(mp4_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    prev_hist = None
    prev_gray = None
    frame_idx = 0
    cv_cuts = []
    min_gap_s = 0.35
    last_cut_t = -999.0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (160, 284))
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [32, 32], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)

        t = frame_idx / fps
        if prev_hist is not None and prev_gray is not None:
            bhatt = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
            mad = float(np.mean(np.abs(gray - prev_gray))) / 255.0
            if (bhatt > 0.38 or (bhatt > 0.28 and mad > 0.16)) and (t - last_cut_t >= min_gap_s):
                cv_cuts.append({"t": round(t, 2), "bhatt": round(bhatt, 3), "mad": round(mad, 3)})
                last_cut_t = t
        prev_hist = hist
        prev_gray = gray
        frame_idx += 1
    cap.release()

    return {
        "ffmpeg": ffmpeg_cuts,
        "opencv": cv_cuts,
        "opencv_cut_count": len(cv_cuts),
        "ffmpeg_030_cut_count": len(ffmpeg_cuts["thresh_0.30"]),
    }


def extract_audio(mp4_path: pathlib.Path, wav_path: pathlib.Path, mp3_path: pathlib.Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(mp4_path),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            str(wav_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(mp4_path),
            "-vn",
            "-acodec",
            "libmp3lame",
            "-q:a",
            "2",
            str(mp3_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )


def check_transcribers() -> dict:
    available = {}
    for mod in ("faster_whisper", "whisper", "speech_recognition", "vosk", "transformers"):
        try:
            __import__(mod)
            available[mod] = True
        except Exception:
            available[mod] = False
    return available


def build_contact_sheet(
    mp4_path: pathlib.Path,
    sheet_path: pathlib.Path,
    dur: float,
    w: int,
    h: int,
    fps: float,
    cuts_count: int,
    aweme_id: str,
    step_s: float = 1.5,
    max_frames: int = 24,
    tag: str = "step=1.5s",
) -> list[float]:
    timestamps = []
    t = 0.0
    while t < max(dur - 0.05, 0.1) and len(timestamps) < max_frames:
        timestamps.append(round(t, 2))
        t += step_s

    tiles = []
    for idx, ts in enumerate(timestamps):
        fpath = TMP_FRAMES / f"{sheet_path.stem}_f{idx:02d}.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(mp4_path), "-frames:v", "1", "-q:v", "2", str(fpath)],
            capture_output=True,
            text=True,
            check=True,
        )
        if fpath.exists():
            im = Image.open(fpath).convert("RGB")
            tw = 360
            th = max(1, int(round(im.height * (tw / im.width))))
            im = im.resize((tw, th), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(im)
            label = f"t={ts:.1f}s | {w}x{h}"
            try:
                font = ImageFont.truetype("arial.ttf", 20)
            except Exception:
                font = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), label, font=font)
            pad = 6
            draw.rectangle(
                [4, 4, 4 + (bbox[2] - bbox[0]) + pad * 2, 4 + (bbox[3] - bbox[1]) + pad * 2],
                fill=(0, 0, 0),
            )
            draw.text((4 + pad, 4 + pad), label, fill=(255, 230, 0), font=font)
            tiles.append(im)

    if not tiles:
        return timestamps

    cols = 4 if len(tiles) >= 4 else len(tiles)
    rows = math.ceil(len(tiles) / cols)
    tw, th = tiles[0].size
    header_h = 46
    canvas = Image.new("RGB", (cols * tw, header_h + rows * th), (18, 18, 22))
    cdraw = ImageDraw.Draw(canvas)
    try:
        hfont = ImageFont.truetype("arial.ttf", 21)
    except Exception:
        hfont = ImageFont.load_default()
    cdraw.text(
        (12, 11),
        f"ref {aweme_id} | dur={dur:.2f}s | {w}x{h} | {fps:.2f}fps | cuts={cuts_count} | {tag} ({len(tiles)}f)",
        fill=(255, 255, 255),
        font=hfont,
    )
    for idx, tile in enumerate(tiles):
        r = idx // cols
        c = idx % cols
        canvas.paste(tile, (c * tw, header_h + r * th))
    canvas.save(sheet_path, quality=92)
    return timestamps


def extract_product_specs(prod_detail_raw: dict | None, info_json: dict | None) -> dict:
    specs = {}
    if isinstance(info_json, dict):
        for k in ("product_id", "title", "shop_name", "price", "original_price", "sold_count", "description", "variations"):
            if info_json.get(k):
                specs[f"info_{k}"] = info_json[k]

    if isinstance(prod_detail_raw, dict):
        data = prod_detail_raw.get("data") if isinstance(prod_detail_raw.get("data"), dict) else prod_detail_raw
        prods = data.get("products") if isinstance(data, dict) else None
        prod0 = prods[0] if isinstance(prods, list) and prods else (data if isinstance(data, dict) else {})
        pb = prod0.get("product_base") or {}
        if pb.get("specifications"):
            specs["specifications"] = pb.get("specifications")
        if pb.get("desc_detail"):
            specs["desc_detail"] = pb.get("desc_detail")
        if pb.get("title"):
            specs["detail_title"] = pb.get("title")
        if pb.get("sold_count"):
            specs["detail_sold_count"] = pb.get("sold_count")
        seller = prod0.get("seller") or data.get("seller") or {}
        if isinstance(seller, dict) and (seller.get("name") or seller.get("seller_id")):
            specs["seller"] = {"name": seller.get("name"), "seller_id": seller.get("seller_id")}

        sale_props = []
        for sp in prod0.get("sale_props") or []:
            if isinstance(sp, dict):
                pname = sp.get("prop_name")
                vals = [
                    v.get("prop_value")
                    for v in (sp.get("sale_prop_values") or [])
                    if isinstance(v, dict) and v.get("prop_value")
                ]
                if pname:
                    sale_props.append({pname: vals})
        if sale_props:
            specs["sale_props"] = sale_props

        # Collect any attributes/dimensions inside components
        comp_specs = []
        for comp in prod0.get("components") or []:
            if not isinstance(comp, dict):
                continue
            ctype = str(comp.get("component_type") or comp.get("component_name") or "")
            if any(tok in ctype.lower() for tok in ("desc", "spec", "attr", "detail", "info", "prop")):
                comp_specs.append({"type": ctype, "data": comp.get("component_data") or comp})
        if comp_specs:
            specs["components"] = comp_specs
    return specs


def main():
    print("=== Step 1: Resolve short URL ===")
    full_url, aweme_id = resolve_short_url(SHORT_URL)
    print(f"Short URL: {SHORT_URL}")
    print(f"Full URL:  {full_url}")
    print(f"Aweme ID:  {aweme_id}")
    if not aweme_id:
        raise RuntimeError(f"Could not extract aweme_id from resolved URL: {full_url}")

    print("\n=== Step 2: Fetch video detail & download no-watermark ===")
    detail_json_path = OUT_DIR / "video_detail.json"
    if detail_json_path.is_file():
        detail_resp = json.loads(detail_json_path.read_text(encoding="utf-8"))
        print(f"Reused cached {detail_json_path}")
    else:
        detail_resp = chocode_call_with_retry(CHOCODE.get_video_detail, aweme_id)
        detail_json_path.write_text(json.dumps(detail_resp, ensure_ascii=False, indent=2), encoding="utf-8")
    aweme = unwrap_aweme(detail_resp)

    ref_video_path = OUT_DIR / "ref_video.mp4"
    if ref_video_path.is_file() and ref_video_path.stat().st_size > 50_000:
        print(f"Reused cached {ref_video_path} ({ref_video_path.stat().st_size} bytes)")
    else:
        try:
            dl_res = chocode_call_with_retry(
                CHOCODE.download_video_no_watermark,
                aweme_id,
                output_path=ref_video_path,
                wait_before=6.5,
            )
            print(f"Downloaded via ChoCode: {dl_res}")
        except Exception as exc:
            print(f"ChoCode download failed ({exc}), trying play_addr fallback...")
            urls = ((aweme.get("video") or {}).get("play_addr") or {}).get("url_list") or []
            ok_dl = False
            for u in urls:
                try:
                    r = requests.get(
                        u,
                        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.tiktok.com/"},
                        timeout=60,
                    )
                    if r.status_code == 200 and len(r.content) > 50_000:
                        ref_video_path.write_bytes(r.content)
                        print(f"Downloaded via play_addr fallback: {len(r.content)} bytes")
                        ok_dl = True
                        break
                except Exception:
                    pass
            if not ok_dl:
                raise

    print("\n=== Step 3: Extract shop anchors & crawl product ===")
    anchors = extract_shop_anchors(aweme)
    print(f"Shop anchors found: {len(anchors)}")
    for a in anchors:
        print(" ", json.dumps(a, ensure_ascii=False))

    crawled_products = []
    for a in anchors:
        pid = a["product_id"]
        seller_id = a.get("seller_id")
        proj_dir = PROJECTS_DIR / pid / "product_images"
        info_path = proj_dir / "info.json"

        print(f"Crawling product {pid} via crawl_product()...")
        prod_info = None
        try:
            prod_info = chocode_call_with_retry(crawl_product, pid, wait_before=6.5)
        except Exception as exc:
            print(f"crawl_product({pid}) failed: {exc}")

        print(f"Fetching CHOCODE.get_product_detail({pid}) for full specs...")
        prod_detail_raw = None
        prod_detail_path = OUT_DIR / f"product_{pid}_detail_raw.json"
        if prod_detail_path.is_file():
            prod_detail_raw = json.loads(prod_detail_path.read_text(encoding="utf-8"))
        else:
            try:
                prod_detail_raw = chocode_call_with_retry(
                    CHOCODE.get_product_detail,
                    pid,
                    seller_id=seller_id,
                    aweme_id=aweme_id,
                    wait_before=6.5,
                )
                prod_detail_path.write_text(
                    json.dumps(prod_detail_raw, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            except Exception as exc:
                print(f"Warning: get_product_detail failed: {exc}")

        prod_skus_raw = None
        prod_aff_raw = None
        if prod_info is None:
            print(f"Falling back to paced ChoCode product crawl -> {proj_dir}...")
            try:
                prod_skus_raw = chocode_call_with_retry(
                    CHOCODE.get_product_skus, pid, seller_id=seller_id, aweme_id=aweme_id, wait_before=6.5
                )
                (OUT_DIR / f"product_{pid}_skus_raw.json").write_text(
                    json.dumps(prod_skus_raw, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except Exception as exc:
                print(f"Warning: get_product_skus failed: {exc}")
            try:
                prod_aff_raw = chocode_call_with_retry(
                    CHOCODE.get_product_affiliate_info, pid, seller_id=seller_id, aweme_id=aweme_id, wait_before=6.5
                )
                (OUT_DIR / f"product_{pid}_aff_raw.json").write_text(
                    json.dumps(prod_aff_raw, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except Exception as exc:
                print(f"Warning: get_product_affiliate_info failed: {exc}")

            rec = extract_product_record_from_chocode(
                pid, detail_resp=prod_detail_raw, skus_resp=prod_skus_raw, aff_resp=prod_aff_raw
            )
            if rec:
                img_urls = list(rec.get("image_urls") or [])
                if a.get("cover_url") and a["cover_url"] not in img_urls:
                    img_urls.insert(0, a["cover_url"])
                saved_imgs = _download_and_normalize_images(img_urls, proj_dir, max_images=12)
                prod_info = {
                    "product_id": pid,
                    "title": rec.get("title") or a.get("title") or "",
                    "shop_name": rec.get("shop_name") or "",
                    "price": rec.get("price") or "",
                    "original_price": rec.get("original_price") or "",
                    "sold_count": rec.get("sold_count") or "",
                    "description": rec.get("description") or "",
                    "variations": rec.get("variations") or [],
                    "images": saved_imgs,
                    "pdp_url": rec.get("pdp_url") or to_pdp_url(pid),
                    "source": rec.get("source") or "chocode_paced",
                    "info_path": str(info_path),
                    "fetched_at": int(time.time()),
                }
                proj_dir.mkdir(parents=True, exist_ok=True)
                info_path.write_text(json.dumps(prod_info, ensure_ascii=False, indent=2), encoding="utf-8")
                STORE.upsert_product(prod_info)

        prod_imgs = sorted(str(p) for p in proj_dir.glob("prod_*.jpg"))
        specs = extract_product_specs(prod_detail_raw, prod_info)
        crawled_products.append(
            {
                "anchor": a,
                "crawl_result": prod_info,
                "info_json_path": str(info_path),
                "prod_images": prod_imgs,
                "extracted_specs": specs,
            }
        )

    print("\n=== Step 4: Audio extraction & transcriber check ===")
    wav_path = OUT_DIR / "ref_audio.wav"
    mp3_path = OUT_DIR / "ref_audio.mp3"
    extract_audio(ref_video_path, wav_path, mp3_path)
    transcribers = check_transcribers()
    print(f"Audio extracted: {wav_path} ({wav_path.stat().st_size} bytes), {mp3_path} ({mp3_path.stat().st_size} bytes)")
    print(f"Transcriber availability: {transcribers}")

    print("\n=== Step 5: Probe video, detect cuts, build contact sheet ===")
    vmeta = probe_video(ref_video_path)
    cuts = detect_visual_cuts(ref_video_path)
    sheet_path = OUT_DIR / "ref_sheet.jpg"
    timestamps = build_contact_sheet(
        ref_video_path,
        sheet_path,
        dur=vmeta["duration_s"],
        w=vmeta["width"],
        h=vmeta["height"],
        fps=vmeta["fps"],
        cuts_count=cuts["opencv_cut_count"],
        aweme_id=aweme_id,
        step_s=1.5,
        max_frames=24,
        tag="step=1.5s",
    )
    full_sheet_path = None
    full_timestamps = None
    if vmeta["duration_s"] > 36.0:
        full_step = max(1.5, vmeta["duration_s"] / 24.0)
        full_sheet_path = OUT_DIR / "ref_sheet_full.jpg"
        full_timestamps = build_contact_sheet(
            ref_video_path,
            full_sheet_path,
            dur=vmeta["duration_s"],
            w=vmeta["width"],
            h=vmeta["height"],
            fps=vmeta["fps"],
            cuts_count=cuts["opencv_cut_count"],
            aweme_id=aweme_id,
            step_s=full_step,
            max_frames=24,
            tag=f"full step={full_step:.2f}s",
        )

    author = aweme.get("author") or {}
    stats = aweme.get("statistics") or {}
    summary = {
        "short_url": SHORT_URL,
        "full_url": full_url,
        "aweme_id": aweme_id,
        "author": {
            "unique_id": author.get("unique_id"),
            "nickname": author.get("nickname"),
            "uid": author.get("uid"),
        },
        "desc": aweme.get("desc"),
        "statistics": {
            "play_count": stats.get("play_count"),
            "digg_count": stats.get("digg_count"),
            "comment_count": stats.get("comment_count"),
            "share_count": stats.get("share_count"),
        },
        "video_meta": vmeta,
        "visual_cuts": cuts,
        "contact_sheet_timestamps": timestamps,
        "full_sheet_timestamps": full_timestamps,
        "files": {
            "ref_video_mp4": str(ref_video_path),
            "ref_audio_wav": str(wav_path),
            "ref_audio_mp3": str(mp3_path),
            "ref_sheet_jpg": str(sheet_path),
            "ref_sheet_full_jpg": str(full_sheet_path) if full_sheet_path else None,
            "video_detail_json": str(OUT_DIR / "video_detail.json"),
        },
        "transcribers": transcribers,
        "products": crawled_products,
    }
    summary_path = OUT_DIR / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved full summary to: {summary_path}")


if __name__ == "__main__":
    main()
