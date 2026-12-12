import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from b43_check_pocket import build_contact_sheet, probe_video

OUT_DIR = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_wallet")

SELECTED_CAND_INDICES = [1, 21, 2, 3, 4, 15, 7, 12]

def main():
    cands = {c["idx"]: c for c in json.loads((OUT_DIR / "_cand_results.json").read_text(encoding="utf-8"))}
    final_rows = []
    for w_idx, cand_idx in enumerate(SELECTED_CAND_INDICES, 1):
        c = cands[cand_idx]
        src_mp4 = pathlib.Path(c["mp4"])
        dst_mp4 = OUT_DIR / f"w_{w_idx:02d}.mp4"
        dst_sheet = OUT_DIR / f"sheet_w_{w_idx:02d}.jpg"
        shutil.copy2(src_mp4, dst_mp4)
        dur, w, h = probe_video(dst_mp4)
        build_contact_sheet(dst_mp4, dst_sheet, dur, w, h, f"w_{w_idx:02d} {c['creator']} ({c['aweme_id']})")
        final_rows.append({
            "clip": f"w_{w_idx:02d}.mp4",
            "mp4_path": str(dst_mp4),
            "sheet_path": str(dst_sheet),
            "creator": c["creator"],
            "aweme_id": c["aweme_id"],
            "plays": c["plays"],
            "likes": c["likes"],
            "dur_s": round(dur, 2),
            "res": f"{w}x{h}",
            "size_mb": round(dst_mp4.stat().st_size / (1024 * 1024), 2),
        })

    # Clean temporary files
    for p in OUT_DIR.glob("_cand_*"):
        p.unlink(missing_ok=True)
    for p in OUT_DIR.glob("_sheet_cand_*"):
        p.unlink(missing_ok=True)
    for p in OUT_DIR.glob("_*.json"):
        p.unlink(missing_ok=True)
    tmp_dir = OUT_DIR / "_tmp_frames"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)

    (OUT_DIR / "manifest.json").write_text(json.dumps(final_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(final_rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
