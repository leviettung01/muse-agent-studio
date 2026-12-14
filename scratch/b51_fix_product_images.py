import json
import math
import pathlib
import sys
import time
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(ROOT))

from core.config import PROJECTS_DIR
from core.product_crawler import _crawl_via_spaiauto, _download_and_normalize_images
from core.store import STORE

PID = "1734322708029212514"
OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b51_top3_research"
)
PROJ_IMG_DIR = PROJECTS_DIR / PID / "product_images"


def build_prod_contact_sheet(img_paths: list[str], out_path: pathlib.Path, title: str) -> str | None:
    imgs = []
    for p in img_paths:
        pp = pathlib.Path(p)
        if not pp.is_file():
            continue
        im = Image.open(pp).convert("RGB")
        tw, th = 360, 360
        im.thumbnail((tw, th), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (tw, th), (245, 245, 245))
        tile.paste(im, ((tw - im.width) // 2, (th - im.height) // 2))
        draw = ImageDraw.Draw(tile)
        try:
            font = ImageFont.truetype("arial.ttf", 20)
        except Exception:
            font = ImageFont.load_default()
        lbl = pp.name
        bbox = draw.textbbox((0, 0), lbl, font=font)
        draw.rectangle([4, 4, 14 + (bbox[2] - bbox[0]), 14 + (bbox[3] - bbox[1])], fill=(0, 0, 0))
        draw.text((9, 8), lbl, fill=(255, 230, 0), font=font)
        imgs.append(tile)
    if not imgs:
        return None
    cols = min(4, len(imgs))
    rows = math.ceil(len(imgs) / cols)
    tw, th = 360, 360
    header_h = 46
    canvas = Image.new("RGB", (cols * tw, header_h + rows * th), (25, 25, 30))
    cdraw = ImageDraw.Draw(canvas)
    try:
        hfont = ImageFont.truetype("arial.ttf", 20)
    except Exception:
        hfont = ImageFont.load_default()
    cdraw.text((10, 12), f"{title[:75]} ({len(imgs)} imgs)", fill=(255, 255, 255), font=hfont)
    for idx, tile in enumerate(imgs):
        r = idx // cols
        c = idx % cols
        canvas.paste(tile, (c * tw, header_h + r * th))
    canvas.save(out_path, quality=92)
    return str(out_path)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sp = _crawl_via_spaiauto(PID)
    if not sp:
        raise RuntimeError("SPAIAuto failed")

    urls = list(sp.get("image_urls") or [])
    for grp in sp.get("variations") or []:
        if isinstance(grp, dict):
            for opt in grp.get("options") or []:
                if isinstance(opt, dict) and opt.get("image"):
                    urls.append(opt["image"])

    # Clean old prod_*.jpg
    if PROJ_IMG_DIR.exists():
        for old in PROJ_IMG_DIR.glob("prod_*.jpg"):
            old.unlink(missing_ok=True)

    saved_imgs = _download_and_normalize_images(urls, PROJ_IMG_DIR, max_images=20)
    old_info = json.loads((OUT_DIR / "product_info.json").read_text(encoding="utf-8"))

    info_path = PROJ_IMG_DIR / "info.json"
    merged = {
        "product_id": PID,
        "title": sp.get("title") or old_info.get("title") or "",
        "shop_name": sp.get("shop_name") or old_info.get("shop_name") or "",
        "price": old_info.get("price") or sp.get("price") or "",
        "original_price": old_info.get("original_price") or sp.get("original_price") or "",
        "sold_count": old_info.get("sold_count") or sp.get("sold_count") or "",
        "description": sp.get("description") or old_info.get("description") or "",
        "variations": sp.get("variations") or old_info.get("variations") or [],
        "images": saved_imgs,
        "pdp_url": f"https://shop.tiktok.com/vn/pdp/{PID}",
        "source": "spaiauto+chocode",
        "info_path": str(info_path),
        "fetched_at": int(time.time()),
    }
    info_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    STORE.upsert_product(merged)
    (OUT_DIR / "product_info.json").write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    sheet_path = build_prod_contact_sheet(saved_imgs, OUT_DIR / "prod_sheet.jpg", f"PID {PID} | {merged['title']}")
    print("SAVED_IMAGES:", len(saved_imgs))
    print("PROD_SHEET:", sheet_path)


if __name__ == "__main__":
    main()
