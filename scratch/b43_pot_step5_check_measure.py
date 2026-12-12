import json
import pathlib
import sys
import time

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))
sys.path.insert(0, str(STUDIO_DIR / "scratch"))

from core.tiktok_api import CHOCODE, extract_shop_anchors
from b43_pot_step2_process import make_contact_sheet, download_candidate
from b43_pot_step3_more import walk_awemes, make_tail_sheet

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_pot"
)
CAND_DIR = OUT_DIR / "_candidates"

for idx in [25, 28]:
    mp4_p = CAND_DIR / f"cand_{idx:02d}.mp4"
    tail_p = CAND_DIR / f"sheet_tail_cand_{idx:02d}.jpg"
    if mp4_p.exists():
        make_tail_sheet(mp4_p, tail_p, f"cand_{idx:02d}", start_s=31.5)
        print(f"Tail sheet saved: {tail_p.name}")

raw_cands = json.loads((OUT_DIR / "_candidates_raw.json").read_text(encoding="utf-8"))
by_id = {c["aweme_id"]: c for c in raw_cands}

new_hits = []
for kw in ["chậu nhựa T38 hoa hồng hoa giấy", "chậu T38 36cm", "chậu nhựa T38 trồng rau"]:
    try:
        resp = CHOCODE.search_videos(kw, count=20, sort_type=0)
        items = []
        walk_awemes(resp, items)
        print(f"[search:{kw}] got {len(items)} awemes")
        for a in items:
            aid = str(a.get("aweme_id") or "").strip()
            if not aid or aid in by_id:
                continue
            st = a.get("statistics") or {}
            au = a.get("author") or {}
            vid = a.get("video") or {}
            anchors = extract_shop_anchors(a)
            rec = {
                "aweme_id": aid,
                "source": f"s5:{kw}",
                "views": int(st.get("play_count") or 0),
                "likes": int(st.get("digg_count") or 0),
                "duration_s": round(int(vid.get("duration") or 0) / 1000.0, 2),
                "width": int(vid.get("width") or 0),
                "height": int(vid.get("height") or 0),
                "author": str(au.get("unique_id") or "").strip(),
                "nickname": str(au.get("nickname") or "").strip(),
                "desc": str(a.get("desc") or "").replace("\n", " ").strip(),
                "anchor_pids": [str(x.get("product_id") or "") for x in anchors if x.get("product_id")],
                "url": f"https://www.tiktok.com/@{au.get('unique_id')}/video/{aid}" if au.get("unique_id") else "",
                "raw": a,
            }
            by_id[aid] = rec
            new_hits.append(rec)
    except Exception as e:
        print(f"[search:{kw}] ERR: {e}")

new_hits.sort(key=lambda x: x["views"], reverse=True)
print("\nNEW HITS (step 5):")
for c in new_hits[:15]:
    print(f"  [{c['aweme_id']}] views={c['views']:,} dur={c['duration_s']}s @{c['author']} | {c['desc'][:90]}")

# Download top 4 relevant new hits (not from tham2105/thantai AI)
dl_cands = [
    c for c in new_hits
    if c["author"] not in {"thantai779779"}
    and any(k in c["desc"].lower() for k in ["t38", "36", "chậu", "hoa", "cây", "rau"])
][:4]

idx = 29
for cand in dl_cands:
    mp4_p = CAND_DIR / f"cand_{idx:02d}.mp4"
    sheet_p = CAND_DIR / f"sheet_cand_{idx:02d}.jpg"
    try:
        download_candidate(cand, mp4_p)
        info = make_contact_sheet(
            mp4_p,
            sheet_p,
            f"cand_{idx:02d} @{cand['author']} {cand['views']:,}v",
            interval_s=2.0,
            max_frames=16,
        )
        print(f"OK cand_{idx:02d} [{cand['aweme_id']}] @{cand['author']} {cand['views']:,}v {info['width']}x{info['height']} {info['duration_s']:.2f}s")
        idx += 1
    except Exception as e:
        print(f"FAIL [{cand['aweme_id']}]: {e}")
    time.sleep(0.2)

(OUT_DIR / "_candidates_raw.json").write_text(json.dumps(list(by_id.values()), ensure_ascii=False, indent=2), encoding="utf-8")
