import json
import pathlib
import shutil
import sys

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))
sys.path.insert(0, str(STUDIO_DIR / "scratch"))

from b43_pot_step2_process import make_contact_sheet, probe_video
from b43_pot_step3_more import make_tail_sheet

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_pot"
)
CAND_DIR = OUT_DIR / "_candidates"

# Inspect tails for cand_33 & cand_37 first
for idx in [33, 37]:
    mp4_p = CAND_DIR / f"cand_{idx:02d}.mp4"
    tail_p = CAND_DIR / f"sheet_tail_cand_{idx:02d}.jpg"
    if mp4_p.exists():
        make_tail_sheet(mp4_p, tail_p, f"cand_{idx:02d}", start_s=31.5)

raw_cands = json.loads((OUT_DIR / "_candidates_raw.json").read_text(encoding="utf-8"))
by_id = {c["aweme_id"]: c for c in raw_cands}

SELECTED = [
    ("p_01", "cand_01", "7601481392215592212", "Full 10-pot red+black granite stack, lifting & black pot bottom holes"),
    ("p_02", "cand_03", "7691183966157589768", "Unboxing 10-pot black bag, red stack, bottom drainage holes & embossed rim"),
    ("p_03", "cand_04", "7690092551616990482", "Garden planted marigolds (red+black), row of 10 pots, close-up granite & red emboss"),
    ("p_04", "cand_24", "7422826381278579986", "Outdoor row of 10 red pots + blooming hydrangea planted in T38 pot"),
    ("p_05", "cand_25", "7636653038823951637", "Close-up macro black granite speckle & embossed rim, hand grip/rim strength"),
    ("p_06", "cand_33", "7710907722732031252", "Studio close-up rim flex/tap durability test, embossed motif & inner drainage holes"),
    ("p_07", "cand_11", "7680026888772783367", "Exact PID red+black granite stack, crisp close-up black & red bottom drainage holes"),
    ("p_08", "cand_37", "7676288718172343560", "Metal tape measure showing 36cm rim diameter + 4 drainage holes & embossed side"),
]

final_clips = []
for pname, cand_name, aid, angle_notes in SELECTED:
    src_mp4 = CAND_DIR / f"{cand_name}.mp4"
    dst_mp4 = OUT_DIR / f"{pname}.mp4"
    dst_sheet = OUT_DIR / f"sheet_{pname}.jpg"

    shutil.copy2(src_mp4, dst_mp4)
    cand = by_id[aid]
    info = make_contact_sheet(
        dst_mp4,
        dst_sheet,
        f"{pname} @{cand['author']} {cand['views']:,}v",
        interval_s=2.0,
        max_frames=16,
    )
    final_clips.append({
        "clip": pname,
        "aweme_id": aid,
        "author": f"@{cand['author']}",
        "views": cand["views"],
        "likes": cand["likes"],
        "duration_s": round(info["duration_s"], 2),
        "resolution": f"{info['width']}x{info['height']}",
        "mp4_path": str(dst_mp4),
        "sheet_path": str(dst_sheet),
        "url": cand["url"],
        "anchor_pids": cand["anchor_pids"],
        "angle_notes": angle_notes,
    })
    print(f"FINAL {pname}: {dst_mp4.name} | {cand['views']:,}v | {info['duration_s']:.2f}s | {info['width']}x{info['height']} | @{cand['author']}")

base_meta = json.loads((OUT_DIR / "base_videos_meta.json").read_text(encoding="utf-8"))
manifest = {
    "product_id": "1732194012054718449",
    "output_dir": str(OUT_DIR),
    "clips": final_clips,
    "base_videos": base_meta,
}
(OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
print("\nSaved manifest.json successfully!")
