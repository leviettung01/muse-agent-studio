import json
import pathlib
import sys
import time

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))
sys.path.insert(0, str(STUDIO_DIR / "scratch"))

from b43_pot_step2_process import make_contact_sheet, download_candidate

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_pot"
)
CAND_DIR = OUT_DIR / "_candidates"

raw_cands = json.loads((OUT_DIR / "_candidates_raw.json").read_text(encoding="utf-8"))
by_id = {c["aweme_id"]: c for c in raw_cands}

target_ids = [
    "7710907722732031252",  # @huynhtaphoa68 31k
    "7439248769079577874",  # @dinhthihangxinhtuoi 28k
    "7704347238495128850",  # @diem.bentre.71 15.6k
    "7708631345928408327",  # @hoa.mai.nh7 9.3k (miệng 36cm x cao 20cm)
    "7676288718172343560",  # @usert0gtpxrtm6 3.5k (vạn thọ Tết)
]

idx = 33
for aid in target_ids:
    cand = by_id.get(aid)
    if not cand:
        print(f"MISSING {aid}")
        continue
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
        print(f"OK cand_{idx:02d} [{aid}] @{cand['author']} {cand['views']:,}v {info['width']}x{info['height']} {info['duration_s']:.2f}s")
    except Exception as e:
        print(f"FAIL cand_{idx:02d} [{aid}]: {e}")
    idx += 1
    time.sleep(0.2)
