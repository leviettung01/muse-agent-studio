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


def extract_any_awemes(resp: Any) -> list[dict[str, Any]]:
    awemes = _extract_aweme_list(resp)
    if awemes:
        return awemes
    found = []
    def walk(o):
        if isinstance(o, dict):
            if "aweme_id" in o and ("video" in o or "statistics" in o or "desc" in o):
                found.append(o)
                return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for it in o:
                walk(it)
    walk(resp)
    return found


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    existing = json.loads((LOCAL_SCRATCH / "b51_candidates_full.json").read_text(encoding="utf-8"))
    by_id = {str(c["aweme_id"]): c for c in existing}

    calls = [
        ("aff_freshgia_only", CHOCODE.search_affiliate_videos, dict(keyword="Fresh GIA", count=30)),
        ("aff_nuocgiat_hoahong_2kg", CHOCODE.search_affiliate_videos, dict(keyword="nước giặt hoa hồng 2 túi 2kg", count=20)),
        ("general_freshgia", CHOCODE.search_general, dict(keyword="nước giặt Fresh GIA", count=20, sort_type=0)),
        ("general_freshgia_top", CHOCODE.search_general, dict(keyword="Fresh GIA nước giặt", count=20, sort_type=1)),
        ("creator_shopgiatott", CHOCODE.get_creator_videos, dict(username="shopgiatott", limit=20)),
    ]

    extra_raw = {}
    for tag, fn, kw in calls:
        print(f"Calling {tag}...")
        try:
            resp = chocode_call(fn, **kw)
            extra_raw[tag] = resp
            awemes = extract_any_awemes(resp)
            print(f"  -> {tag}: {len(awemes)} awemes")
            for a in awemes:
                aid = str(a.get("aweme_id") or "").strip()
                if not aid:
                    continue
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
                exact_pid = PID in prod_ids
                mentions_fresh_gia = ("fresh gia" in desc.lower() or "freshgia" in desc.lower()) or any(
                    "fresh gia" in t.lower() or "freshgia" in t.lower() for t in prod_titles
                )
                mentions_nuoc_giat = ("nước giặt" in desc.lower() or "nuoc giat" in desc.lower()) or any(
                    "nước giặt" in t.lower() for t in prod_titles
                )
                if aid not in by_id:
                    by_id[aid] = {
                        "aweme_id": aid,
                        "sources": [tag],
                        "is_photo": bool(a.get("image_post_info")),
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
                else:
                    if tag not in by_id[aid]["sources"]:
                        by_id[aid]["sources"].append(tag)
                    if plays > by_id[aid]["play_count"]:
                        by_id[aid]["play_count"] = plays
                        by_id[aid]["raw_aweme"] = a
        except Exception as e:
            print(f"  -> {tag} ERROR: {e}")
            extra_raw[tag] = {"error": str(e)}

    (LOCAL_SCRATCH / "b51_step2b_raw_search.json").write_text(
        json.dumps(extra_raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    cands = sorted(by_id.values(), key=lambda x: x["play_count"], reverse=True)
    summary = [{k: v for k, v in c.items() if k != "raw_aweme"} for c in cands]
    (OUT_DIR / "candidates_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (LOCAL_SCRATCH / "b51_candidates_full.json").write_text(json.dumps(cands, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nTotal unique candidates now: {len(cands)}")
    print("=== TOP 20 BY PLAY_COUNT ===")
    for i, c in enumerate(cands[:20], 1):
        print(
            f"{i:2d}. [{c['play_count']:>10,} views] {c['aweme_id']} {c['author_handle']} "
            f"dur={c['duration_s']}s photo={c['is_photo']} exact_pid={c['exact_pid']} "
            f"fresh_gia={c['mentions_fresh_gia']} nuoc_giat={c['mentions_nuoc_giat']} src={c['sources']} cla={c['has_cla']}"
        )
        print(f"    anchors={c['anchor_product_ids']} titles={c['anchor_titles'][:2]}")
        print(f"    desc={c['desc'][:140]}")


if __name__ == "__main__":
    main()
