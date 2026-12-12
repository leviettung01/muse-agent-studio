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
    "7645231426731789575",  # @ngoc.tayninh 175k #chaut38
    "7422826381278579986",  # @phanboncay 133k Combo 10 chậu T38
    "7636653038823951637",  # @thanhty226.dlk 113k combo 5 chậu nhựa t38
    "7695263407766768904",  # @tham2105 221k
    "7693548872890600725",  # @hongthuy25.10 3.8k
    "7709678032042118420",  # @cotam64vinhlong 3.6k
]

idx = 23
for aid in target_ids:
    cand = by_id.get(aid)
    if not cand:
        print(f"MISSING {aid}")
        continue
    mp4_p = CAND_DIR / f"cand_{idx:02d}.mp4"
    sheet_p = CAND_DIR / f"sheet_cand_{idx:02d}.jpg"
    try:
        dl = download_candidate(cand, mp4_p)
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
