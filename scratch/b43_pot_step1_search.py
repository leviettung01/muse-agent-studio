import json
import pathlib
import sys

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE, extract_shop_anchors

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_pot"
)
OUT_DIR.mkdir(parents=True, exist_ok=True)

PRODUCT_ID = "1732194012054718449"


def walk_awemes(obj, out_list, seen_obj_ids=None):
    if seen_obj_ids is None:
        seen_obj_ids = set()
    oid = id(obj)
    if oid in seen_obj_ids:
        return
    seen_obj_ids.add(oid)

    if isinstance(obj, dict):
        if "aweme_info" in obj and isinstance(obj["aweme_info"], dict):
            walk_awemes(obj["aweme_info"], out_list, seen_obj_ids)
        if obj.get("aweme_id") and (obj.get("video") or obj.get("statistics") or obj.get("author")):
            out_list.append(obj)
            return
        for v in obj.values():
            if isinstance(v, (dict, list)):
                walk_awemes(v, out_list, seen_obj_ids)
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                walk_awemes(item, out_list, seen_obj_ids)


candidates = {}  # aweme_id -> dict


def add_results(source_tag, resp):
    found = []
    walk_awemes(resp, found)
    print(f"[{source_tag}] extracted {len(found)} awemes (quota={CHOCODE.last_quota_remaining})")
    for a in found:
        aid = str(a.get("aweme_id") or "").strip()
        if not aid:
            continue
        st = a.get("statistics") or {}
        au = a.get("author") or {}
        vid = a.get("video") or {}
        views = int(st.get("play_count") or 0)
        likes = int(st.get("digg_count") or 0)
        dur_ms = int(vid.get("duration") or 0)
        w = int(vid.get("width") or 0)
        h = int(vid.get("height") or 0)
        handle = str(au.get("unique_id") or "").strip()
        nick = str(au.get("nickname") or "").strip()
        desc = str(a.get("desc") or "").replace("\n", " ").strip()
        anchors = extract_shop_anchors(a)
        anchor_pids = [str(x.get("product_id") or "") for x in anchors if x.get("product_id")]

        prev = candidates.get(aid)
        if not prev or views > prev["views"]:
            candidates[aid] = {
                "aweme_id": aid,
                "source": source_tag if not prev else f"{prev['source']}+{source_tag}",
                "views": views,
                "likes": likes,
                "duration_s": round(dur_ms / 1000.0, 2) if dur_ms else 0.0,
                "width": w,
                "height": h,
                "author": handle,
                "nickname": nick,
                "desc": desc,
                "anchor_pids": anchor_pids,
                "url": f"https://www.tiktok.com/@{handle}/video/{aid}" if handle else (a.get("share_url") or ""),
                "raw": a,
            }
        elif prev and source_tag not in prev["source"]:
            prev["source"] += f"+{source_tag}"


def main():
    # 1. Product affiliate videos
    try:
        r_aff = CHOCODE.get_product_affiliate_videos(PRODUCT_ID, count=20)
        add_results("prod_aff", r_aff)
    except Exception as e:
        print(f"[prod_aff] ERROR: {e}")

    # 2. Search videos & search_affiliate_videos with diverse keywords
    queries = [
        "chậu nhựa trồng cây T38",
        "chậu nhựa giả đá trồng cây",
        "10 chậu nhựa trồng hoa T38",
        "chậu trồng hoa nhựa PP đỏ đen",
        "chậu nhựa trồng hoa hồng giá rẻ",
        "chậu nhựa trồng cây 36cm",
    ]
    for idx, kw in enumerate(queries, 1):
        try:
            r_sv = CHOCODE.search_videos(kw, count=20, sort_type=0)
            add_results(f"sv_{idx}", r_sv)
        except Exception as e:
            print(f"[sv_{idx}] ERROR: {e}")

        try:
            r_sav = CHOCODE.search_affiliate_videos(kw, count=20)
            add_results(f"sav_{idx}", r_sav)
        except Exception as e:
            print(f"[sav_{idx}] ERROR: {e}")

    # 3. Also check search_general for top relevance if needed
    for idx, kw in enumerate(["chậu nhựa T38", "chậu nhựa giả đá đỏ đen"], 1):
        try:
            r_sg = CHOCODE.search_general(kw, count=20, sort_type=1)
            add_results(f"sg_{idx}", r_sg)
        except Exception as e:
            print(f"[sg_{idx}] ERROR: {e}")

    sorted_cands = sorted(candidates.values(), key=lambda x: x["views"], reverse=True)
    raw_out = OUT_DIR / "_candidates_raw.json"
    raw_out.write_text(json.dumps(sorted_cands, ensure_ascii=False, indent=2), encoding="utf-8")

    # Compact summary without raw
    summary = []
    for c in sorted_cands:
        summary.append({k: v for k, v in c.items() if k != "raw"})
    sum_out = OUT_DIR / "_candidates_summary.json"
    sum_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nTOTAL UNIQUE CANDIDATES: {len(summary)}")
    for i, c in enumerate(summary[:40], 1):
        print(
            f"{i:2d}. [{c['aweme_id']}] views={c['views']:,} dur={c['duration_s']}s "
            f"{c['width']}x{c['height']} @{c['author']} src={c['source']} "
            f"pids={c['anchor_pids']} | {c['desc'][:100]}"
        )


if __name__ == "__main__":
    main()
