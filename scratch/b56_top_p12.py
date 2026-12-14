import json, os, sys, time
sys.path.insert(0, r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
from core.tiktok_api import CHOCODE, _extract_aweme_list

OUT = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\b56"
os.makedirs(OUT, exist_ok=True)

def search_top(tag, queries):
    found, seen = [], set()
    for qi, q in enumerate(queries):
        time.sleep(7.0 if qi > 0 else 1.0)
        try:
            res = CHOCODE.search_general(q, count=20)
            vids = _extract_aweme_list(res)
            print(f"[{tag}] '{q}' -> {len(vids)} vids", flush=True)
            for v in vids:
                item = (v.get("item") or v.get("aweme_info") or v) if isinstance(v, dict) else {}
                aid = str(item.get("aweme_id") or item.get("id") or "")
                if not aid or aid in seen:
                    continue
                seen.add(aid)
                st = item.get("statistics") or {}
                views = int(st.get("play_count") or item.get("play_count") or 0)
                author = (item.get("author") or {}).get("unique_id") or ""
                desc = str(item.get("desc") or "").replace("\n", " ").strip()[:200]
                dur = int((item.get("video") or {}).get("duration") or 0)
                found.append({"aid": aid, "author": author, "views": views, "dur_s": round(dur/1000,1) if dur>300 else dur, "desc": desc, "url": f"https://www.tiktok.com/@{author}/video/{aid}" if author else ""})
        except Exception as e:
            print(f"[{tag}] '{q}' ERR: {e}", flush=True)
    found.sort(key=lambda x: x["views"], reverse=True)
    with open(os.path.join(OUT, f"top_{tag}.json"), "w", encoding="utf-8") as f:
        json.dump(found[:10], f, ensure_ascii=False, indent=2)
    print(f"=== TOP {tag} ({len(found)}) ===")
    for i, x in enumerate(found[:5], 1):
        print(f"  #{i}: {x['views']:,}v | {x['dur_s']}s | @{x['author']} | {x['desc'][:120]}")

search_top("P01", ["áo ngực su không gọng", "áo nâng ngực mặc áo dài"])
time.sleep(7.0)
search_top("P02", ["miếng lót thảo dược tuyết liên", "miếng lót tuyết liên"])
