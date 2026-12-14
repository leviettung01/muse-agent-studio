import json, os, sys, time
sys.path.insert(0, r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
from core.tiktok_api import CHOCODE, _extract_aweme_list

BASE = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio"
OUT = os.path.join(BASE, "scratch", "b56")

TARGETS = [
    ("P01", "1731912440297653271", "áo ngực su không gọng"),
    ("P02", "1737732797848717039", "miếng lót thảo dược tuyết liên"),
    ("P03", "1738451138920547636", "giấy rút tặng bình nước"),
    ("P04", "1738721394620270034", "lưới silicon cắm hoa richouse"),
    ("P05", "1736974215787153075", "trà lá ổi lá sen túi lọc"),
    ("P06", "1738800559534802188", "lưới silicon cắm hoa"),
    ("P08", "1738823419630880584", "nước rửa chén ruby"),
]

summary = {}
for tag, pid, q in TARGETS:
    pdir = os.path.join(BASE, "data", "projects", pid, "product_images")
    imgs = sorted([os.path.join(pdir, f) for f in os.listdir(pdir) if f.lower().endswith((".jpg", ".png", ".webp"))]) if os.path.isdir(pdir) else []
    info_p = os.path.join(pdir, "info.json")
    info = json.load(open(info_p, "r", encoding="utf-8")) if os.path.exists(info_p) else {}
    print(f"\n=== {tag} ({pid}) ===")
    print(f"  TITLE: {str(info.get('title') or '').replace(chr(0xfffc), '').strip()}")
    print(f"  PRICE: {info.get('price')} | SOLD: {info.get('sold_count')} | IMGS: {len(imgs)}")
    for im in imgs[:4]:
        print(f"    {im}")
    print(f"  DESC: {str(info.get('description') or '')[:450].replace(chr(10), ' ')}")

    vids_out = []
    try:
        res = CHOCODE.search_general(q, count=15)
        vids = _extract_aweme_list(res)
        seen = set()
        for v in vids:
            aid = str(v.get("aweme_id") or v.get("id") or "")
            if not aid or aid in seen:
                continue
            seen.add(aid)
            st = v.get("statistics") or {}
            views = int(st.get("play_count") or v.get("play_count") or 0)
            author = (v.get("author") or {}).get("unique_id") or ""
            desc = str(v.get("desc") or "").replace("\n", " ").strip()[:180]
            dur = int((v.get("video") or {}).get("duration") or 0)
            vids_out.append({
                "aid": aid, "author": author, "views": views,
                "dur_s": round(dur/1000, 1) if dur > 300 else dur,
                "desc": desc,
                "url": f"https://www.tiktok.com/@{author}/video/{aid}" if author else "",
            })
        vids_out.sort(key=lambda x: x["views"], reverse=True)
        print(f"  TOP VIDS ('{q}' -> {len(vids_out)}):")
        for r_i, tv in enumerate(vids_out[:3], 1):
            print(f"    #{r_i}: {tv['views']:,}v | {tv['dur_s']}s | @{tv['author']} | {tv['desc'][:110]}")
    except Exception as e:
        print(f"  SEARCH ERR: {e}")

    summary[tag] = {
        "pid": pid, "query": q, "title": str(info.get("title") or "").replace("\ufffc", "").strip(),
        "price": info.get("price"), "sold": info.get("sold_count"),
        "description": str(info.get("description") or ""),
        "variations": info.get("variations") or [],
        "images": imgs, "top_vids": vids_out[:5],
    }
    time.sleep(2.0)

with open(os.path.join(OUT, "b56_full.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
print("\nDONE_B56_FULL")
