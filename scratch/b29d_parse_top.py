import json
import pathlib

scratch = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch")
aff_raw = json.loads((scratch / "b29d_aff_videos_raw.json").read_text(encoding="utf-8"))
detail_raw = json.loads((scratch / "b29d_detail_raw.json").read_text(encoding="utf-8"))

# 1. Inspect product specs / description from detail_raw
pi = detail_raw.get("product_info") or {}
print("PRODUCT_INFO_KEYS:", list(pi.keys()))
for k in ["title", "desc_detail", "description", "specifications", "attrs", "product_base", "skus", "sale_props", "sold_count", "price"]:
    if k in pi:
        val = pi[k]
        print(f"  pi[{k}]:", json.dumps(val, ensure_ascii=False)[:1000])

# Also check pdp_data / product_base inside product_info
pb = pi.get("product_base") or {}
if isinstance(pb, dict):
    print("PRODUCT_BASE_KEYS:", list(pb.keys()))
    for k in ["title", "desc_detail", "specs", "specifications", "sold_count", "price"]:
        if k in pb:
            print(f"  pb[{k}]:", json.dumps(pb[k], ensure_ascii=False)[:1000])

# 2. Sort aweme_details by play_count
awemes = aff_raw.get("aweme_details") or []
print(f"\nTotal aweme_details: {len(awemes)}")

def get_views(a):
    st = a.get("statistics") or {}
    return int(st.get("play_count") or 0)

sorted_vids = sorted(awemes, key=get_views, reverse=True)
for idx, a in enumerate(sorted_vids[:10], 1):
    st = a.get("statistics") or {}
    au = a.get("author") or {}
    vid = a.get("video") or {}
    dur_ms = vid.get("duration") or 0
    play_urls = (vid.get("play_addr") or {}).get("url_list") or []
    print(
        f"#{idx}: aweme_id={a.get('aweme_id')} views={st.get('play_count')} "
        f"likes={st.get('digg_count')} comments={st.get('comment_count')} shares={st.get('share_count')} "
        f"handle=@{au.get('unique_id')} nick={au.get('nickname')!r} "
        f"dur_s={round(dur_ms/1000, 2)} "
        f"share_url={a.get('share_url')} "
        f"has_play_url={bool(play_urls)} "
        f"desc={str(a.get('desc') or '')[:80]!r}"
    )
