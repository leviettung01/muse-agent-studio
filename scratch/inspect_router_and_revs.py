import json
import pathlib
import re
import sys

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE

OUT_SCRATCH = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b35_top3")

# 1. Check __MODERN_ROUTER_DATA__
rd = json.loads((OUT_SCRATCH / "_html___MODERN_ROUTER_DATA__.json").read_text(encoding="utf-8"))
rd_str = json.dumps(rd, ensure_ascii=False)
print("ROUTER_DATA keys:", list(rd.keys()))
# Find any urls or product info
urls = set(re.findall(r'https://[^\s"\\]+(?:ibyteimg|tiktokcdn)[^\s"\\]+', rd_str))
print("CDN URLs in ROUTER_DATA:", len(urls))
for u in sorted(urls)[:20]:
    print(" ", u[:140])

# Search for FUNGUS or 1738182650542195847 in rd_str
for m in re.finditer(r'1738182650542195847|FUNGUS|Đồng Hồ', rd_str):
    start = max(0, m.start() - 100)
    end = min(len(rd_str), m.end() + 200)
    print("MATCH:", rd_str[start:end])
    break

# 2. Check review_list in d2 and creator_videos in aff
more = json.loads((OUT_SCRATCH / "_more_product_debug.json").read_text(encoding="utf-8"))
revs = ((more.get("d2") or {}).get("review_list") or {}).get("data") or {}
print("\n=== d2 review_list keys ===", list(revs.keys()))
for i, ri in enumerate(revs.get("review_items") or []):
    rv = (ri.get("review_item") or {}).get("review") or {}
    sku_spec = ri.get("sku_specification")
    imgs = rv.get("images") or []
    img_urls = []
    for im in imgs:
        ul = im.get("url_list") or []
        if ul:
            img_urls.append(ul[0])
    print(f"rev[{i}] rating={rv.get('rating')} sku={sku_spec} imgs={len(img_urls)} text={rv.get('text','')[:120]}")
    for iu in img_urls[:2]:
        print("   img:", iu[:130])

# 3. Check creator_videos from aff
raw = json.loads((OUT_SCRATCH / "_product_raw_debug.json").read_text(encoding="utf-8"))
aff_vids = ((raw.get("chocode_aff") or {}).get("creator_videos") or {})
print("\n=== aff creator_videos keys ===", list(aff_vids.keys()))
aw_list = aff_vids.get("aweme_details") or []
print("aweme_details count:", len(aw_list))
for a in aw_list:
    print("  aweme_id:", a.get("aweme_id"), "author:", (a.get("author") or {}).get("unique_id"), "play_count:", (a.get("statistics") or {}).get("play_count"))

# Check sea_card_data videos too!
sea_vids = (((aff_vids.get("pdp_creator_video_recommend_card") or {}).get("data") or {}).get("sea_card_data") or {}).get("videos") or []
print("sea_card_data videos count:", len(sea_vids))
for sv in sea_vids[:10]:
    print("  sea video:", sv.get("video_id") or sv.get("aweme_id") or list(sv.keys()), str(sv)[:200])
