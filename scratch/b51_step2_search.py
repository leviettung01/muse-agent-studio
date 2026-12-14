import json
import pathlib
import sys
import time
from typing import Any

ROOT = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(ROOT))

from core.tiktok_api import CHOCODE, _extract_aweme_list, extract_shop_anchors

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b51_top3_research"
)
LOCAL_SCRATCH = ROOT / "scratch"
PID = "1734322708029212514"
SELLER_ID = "7494356072045119330"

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
                print(f"[RATE_LIMIT] 429 on {fn.__name__}, sleeping 25s (attempt {attempt+1})...")
                time.sleep(25.0)
                continue
            raise


def collect_candidates():
    raw_results = {}
    calls = [
        ("aff_product_videos", CHOCODE.get_product_affiliate_videos, dict(product_id=PID, seller_id=SELLER_ID, count=30)),
        ("aff_search_freshgia", CHOCODE.search_affiliate_videos, dict(keyword="nước giặt Fresh GIA", count=20)),
        ("aff_search_hoahong", CHOCODE.search_affiliate_videos, dict(keyword="nước giặt hoa hồng Fresh GIA", count=20)),
        ("search_videos_0", CHOCODE.search_videos, dict(keyword="nước giặt Fresh GIA", count=20, sort_type=0)),
        ("search_videos_1", CHOCODE.search_videos, dict(keyword="nước giặt Fresh GIA", count=20, sort_type=1)),
        ("search_videos_hoahong", CHOCODE.search_videos, dict(keyword="nước giặt hoa hồng 2 túi 2kg", count=20, sort_type=0)),
        ("share_group_vid", CHOCODE.get_video_detail, dict(aweme_id="7718374840662543636")),
    ]

    for tag, fn, kw in calls:
        print(f"Calling {tag}...")
        try:
            resp = chocode_call(fn, **kw)
            raw_results[tag] = resp
            awemes = _extract_aweme_list(resp)
            if not awemes and isinstance(resp, dict):
                # check aweme_detail or data.aweme_detail or videos
                if isinstance(resp.get("aweme_detail"), dict):
                    awemes = [resp["aweme_detail"]]
                elif isinstance((resp.get("data") or {}).get("aweme_detail"), dict):
                    awemes = [resp["data"]["aweme_detail"]]
                elif isinstance(resp.get("videos"), list):
                    awemes = resp["videos"]
                elif isinstance((resp.get("data") or {}).get("videos"), list):
                    awemes = resp["data"]["videos"]
            print(f"  -> {tag}: {len(awemes)} items")
        except Exception as e:
            print(f"  -> {tag} ERROR: {e}")
            raw_results[tag] = {"error": str(e)}

    (LOCAL_SCRATCH / "b51_step2_raw_search.json").write_text(
        json.dumps(raw_results, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    by_id: dict[str, dict[str, Any]] = {}
    for tag, resp in raw_results.items():
        if not isinstance(resp, dict) or resp.get("error"):
            continue
        awemes = _extract_aweme_list(resp)
        if not awemes:
            if isinstance(resp.get("aweme_detail"), dict):
                awemes = [resp["aweme_detail"]]
            elif isinstance((resp.get("data") or {}).get("aweme_detail"), dict):
                awemes = [resp["data"]["aweme_detail"]]
            elif isinstance(resp.get("videos"), list):
                awemes = resp["videos"]
            elif isinstance((resp.get("data") or {}).get("videos"), list):
                awemes = resp["data"]["videos"]

        for a in awemes:
            if not isinstance(a, dict):
                continue
            aid = str(a.get("aweme_id") or a.get("id") or "").strip()
            if not aid:
                continue
            if a.get("image_post_info"):
                # skip photo slideshows unless needed, note it
                is_photo = True
            else:
                is_photo = False

            st = a.get("statistics") or {}
            au = a.get("author") or {}
            vid = a.get("video") or {}
            plays = int(st.get("play_count") or a.get("play_count") or 0)
            diggs = int(st.get("digg_count") or a.get("digg_count") or 0)
            comments = int(st.get("comment_count") or a.get("comment_count") or 0)
            shares = int(st.get("share_count") or a.get("share_count") or 0)
            dur_ms = int(vid.get("duration") or a.get("duration") or 0)
            handle = au.get("unique_id") or a.get("author_unique_id") or ""
            nick = au.get("nickname") or a.get("author_nickname") or ""
            desc = (a.get("desc") or a.get("title") or "").strip()

            anchors = extract_shop_anchors(a)
            attached = a.get("attached_products") or []
            prod_titles = [anc.get("title", "") for anc in anchors] + [
                str(p.get("title") or p.get("product_name") or "") for p in attached if isinstance(p, dict)
            ]
            prod_ids = [str(anc.get("product_id") or "") for anc in anchors] + [
                str(p.get("product_id") or "") for p in attached if isinstance(p, dict)
            ]
            prod_ids = [x for x in prod_ids if x]

            exact_pid = (PID in prod_ids) or (tag == "aff_product_videos")
            mentions_fresh_gia = ("fresh gia" in desc.lower()) or any("fresh gia" in t.lower() for t in prod_titles)
            mentions_nuoc_giat = ("nước giặt" in desc.lower() or "nuoc giat" in desc.lower()) or any(
                "nước giặt" in t.lower() for t in prod_titles
            )

            entry = {
                "aweme_id": aid,
                "sources": [tag],
                "is_photo": is_photo,
                "author_handle": f"@{handle}" if handle else "",
                "author_nickname": nick,
                "play_count": plays,
                "digg_count": diggs,
                "comment_count": comments,
                "share_count": shares,
                "duration_s": round(dur_ms / 1000.0, 2) if dur_ms > 100 else float(dur_ms),
                "desc": desc,
                "anchor_product_ids": list(dict.fromkeys(prod_ids)),
                "anchor_titles": [t for t in dict.fromkeys(prod_titles) if t],
                "exact_pid": exact_pid,
                "mentions_fresh_gia": mentions_fresh_gia,
                "mentions_nuoc_giat": mentions_nuoc_giat,
                "has_cla": bool((vid.get("cla_info") or {}).get("caption_infos")),
                "raw_aweme": a,
            }

            if aid not in by_id:
                by_id[aid] = entry
            else:
                if tag not in by_id[aid]["sources"]:
                    by_id[aid]["sources"].append(tag)
                if plays > by_id[aid]["play_count"]:
                    by_id[aid]["play_count"] = plays
                    by_id[aid]["raw_aweme"] = a
                by_id[aid]["exact_pid"] = by_id[aid]["exact_pid"] or exact_pid
                by_id[aid]["mentions_fresh_gia"] = by_id[aid]["mentions_fresh_gia"] or mentions_fresh_gia

    cands = sorted(by_id.values(), key=lambda x: x["play_count"], reverse=True)
    # Save lightweight summary (without huge raw_aweme) + full candidates separately
    summary = [{k: v for k, v in c.items() if k != "raw_aweme"} for c in cands]
    (OUT_DIR / "candidates_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (LOCAL_SCRATCH / "b51_candidates_full.json").write_text(json.dumps(cands, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nTotal unique candidates: {len(cands)}")
    print("=== TOP 20 BY PLAY_COUNT ===")
    for i, c in enumerate(cands[:20], 1):
        print(
            f"{i:2d}. [{c['play_count']:>10,} views] {c['aweme_id']} {c['author_handle']} "
            f"dur={c['duration_s']}s photo={c['is_photo']} exact_pid={c['exact_pid']} "
            f"fresh_gia={c['mentions_fresh_gia']} src={c['sources']} cla={c['has_cla']}"
        )
        print(f"    anchors={c['anchor_product_ids']} titles={c['anchor_titles'][:2]}")
        print(f"    desc={c['desc'][:140]}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    collect_candidates()
