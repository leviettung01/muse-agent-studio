import json
import pathlib
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.tiktok_api import CHOCODE

SCRATCH = ROOT / "scratch"
PARENT_SCRATCH = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch")

TARGETS = [
    ("29E", "b29e", PARENT_SCRATCH / "study_b29e"),
    ("29F", "b29f", PARENT_SCRATCH / "study_b29f"),
]


def extract_specs(crawl_raw: dict, detail_raw: dict) -> dict:
    prod = crawl_raw.get("product") or {}
    pi_data = (detail_raw.get("product_info") or {}).get("data") or {}
    prod0 = (pi_data.get("products") or [{}])[0] if isinstance(pi_data.get("products"), list) and pi_data.get("products") else {}
    pb = prod0.get("product_base") or {}

    specs = {}
    # specifications / attrs
    if pb.get("specifications"):
        specs["specifications"] = pb.get("specifications")
    if pb.get("desc_detail"):
        specs["desc_detail"] = pb.get("desc_detail")

    # check sale_props (variants like colors/sizes)
    sale_props = []
    for sp in (prod0.get("sale_props") or []):
        if isinstance(sp, dict):
            pname = sp.get("prop_name")
            vals = [v.get("prop_value") for v in (sp.get("sale_prop_values") or []) if isinstance(v, dict) and v.get("prop_value")]
            if pname:
                sale_props.append({pname: vals})
    if sale_props:
        specs["variants"] = sale_props

    # check description from crawl_raw or components
    if prod.get("description"):
        specs["crawl_description"] = prod.get("description")

    comp_texts = []
    for comp in (prod0.get("components") or []):
        if not isinstance(comp, dict):
            continue
        ctype = comp.get("component_type") or comp.get("component_name") or ""
        if "description" in str(ctype).lower() or "spec" in str(ctype).lower() or "attr" in str(ctype).lower():
            comp_texts.append({"type": ctype, "data": comp.get("component_data") or comp})
    if comp_texts:
        specs["components"] = comp_texts

    # Also check pdp_data / static_data if specs still sparse
    for k in ["description", "product_detail", "attributes"]:
        if prod0.get(k):
            specs[k] = prod0[k]

    return {
        "product_id": prod.get("product_id"),
        "title": prod.get("title") or pb.get("title"),
        "shop_name": prod.get("shop_name") or prod.get("seller_name") or (prod0.get("seller") or {}).get("name"),
        "price": prod.get("price"),
        "original_price": prod.get("original_price"),
        "sold_count": prod.get("sold_count") or pb.get("sold_count"),
        "rating": prod.get("rating"),
        "specs": specs,
    }


def download_and_extract(aweme: dict, rank: int, out_dir: pathlib.Path) -> dict:
    aid = str(aweme.get("aweme_id"))
    st = aweme.get("statistics") or {}
    au = aweme.get("author") or {}
    vid = aweme.get("video") or {}
    dur_ms = int(vid.get("duration") or 0)
    handle = f"@{au.get('unique_id')}" if au.get("unique_id") else ""
    nick = au.get("nickname") or ""
    clean_url = f"https://www.tiktok.com/{handle}/video/{aid}" if handle else (aweme.get("share_url") or "")

    mp4_path = out_dir / f"vid{rank}.mp4"
    grid_path = out_dir / f"vid{rank}_grid.jpg"
    mp3_path = out_dir / f"vid{rank}.mp3"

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
                break
        except Exception as e:
            print(f"  vid{rank} play_addr failed: {e}")

    if not downloaded_ok:
        dl_res = CHOCODE.download_video_no_watermark(aid, mp4_path)
        print(f"  vid{rank} CHOCODE fallback: {dl_res}")

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(mp4_path),
        ],
        capture_output=True, text=True, check=True,
    )
    dur_s = float(probe.stdout.strip() or (dur_ms / 1000.0) or 15.0)

    fps_val = 12.2 / max(dur_s, 1.0)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(mp4_path),
            "-vf", f"fps={fps_val:.6f},scale=360:-1,tile=4x3",
            "-frames:v", "1", "-q:v", "2",
            str(grid_path),
        ],
        capture_output=True, text=True, check=True,
    )

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(mp4_path),
            "-vn", "-acodec", "libmp3lame", "-q:a", "2",
            str(mp3_path),
        ],
        capture_output=True, text=True, check=True,
    )

    return {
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
        "desc": aweme.get("desc") or "",
        "mp4_path": str(mp4_path),
        "mp4_bytes": mp4_path.stat().st_size,
        "grid_path": str(grid_path),
        "grid_bytes": grid_path.stat().st_size,
        "mp3_path": str(mp3_path),
        "mp3_bytes": mp3_path.stat().st_size,
    }


def main():
    report = {}
    for batch, tag, out_dir in TARGETS:
        out_dir.mkdir(parents=True, exist_ok=True)
        crawl_raw = json.loads((SCRATCH / f"{tag}_crawl_raw.json").read_text(encoding="utf-8"))
        detail_raw = json.loads((SCRATCH / f"{tag}_detail_raw.json").read_text(encoding="utf-8"))
        aff_raw = json.loads((SCRATCH / f"{tag}_aff_videos_raw.json").read_text(encoding="utf-8"))

        prod_info = extract_specs(crawl_raw, detail_raw)
        awemes = aff_raw.get("aweme_details") or []
        sorted_vids = sorted(awemes, key=lambda a: int((a.get("statistics") or {}).get("play_count") or 0), reverse=True)

        top3_meta = []
        for idx, a in enumerate(sorted_vids[:3], 1):
            st = a.get("statistics") or {}
            au = a.get("author") or {}
            aid = str(a.get("aweme_id"))
            handle = f"@{au.get('unique_id')}" if au.get("unique_id") else ""
            top3_meta.append({
                "rank": idx,
                "aweme_id": aid,
                "views": int(st.get("play_count") or 0),
                "likes": int(st.get("digg_count") or 0),
                "comments": int(st.get("comment_count") or 0),
                "shares": int(st.get("share_count") or 0),
                "handle": handle,
                "nickname": au.get("nickname") or "",
                "duration_s": round(int((a.get("video") or {}).get("duration") or 0) / 1000.0, 2),
                "url": f"https://www.tiktok.com/{handle}/video/{aid}" if handle else (a.get("share_url") or ""),
                "desc": a.get("desc") or "",
            })

        downloaded = []
        for rank, a in enumerate(sorted_vids[:2], 1):
            print(f"[{batch}] Downloading & extracting rank #{rank} ({a.get('aweme_id')})...")
            downloaded.append(download_and_extract(a, rank, out_dir))

        report[batch] = {
            "product": prod_info,
            "top3_affiliate_videos": top3_meta,
            "downloaded_top2": downloaded,
        }

    out_json = SCRATCH / "b29ef_step2_report.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nFINAL_REPORT_JSON:", out_json)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
