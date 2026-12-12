import json
import pathlib
import shutil

d = pathlib.Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b43_lixi")
cands = {c["author"]: c for c in json.loads((d / "candidates.json").read_text(encoding="utf-8"))}
summary = json.loads((d / "downloaded_summary.json").read_text(encoding="utf-8"))

replacements = [
    (6, "l_07", "phugiadung79", 59.50, 16),
    (7, "l_08", "choicunghaiuyen", 46.91, 16),
]
for idx, tag, au, dur, frames in replacements:
    shutil.move(str(d / f"cand_{au}.mp4"), str(d / f"{tag}.mp4"))
    shutil.move(str(d / f"cand_{au}.jpg"), str(d / f"sheet_{tag}.jpg"))
    c = cands[au]
    summary[idx] = {
        "clip": tag,
        "aweme_id": c["aweme_id"],
        "author": "@" + c["author"],
        "views": c["views"],
        "likes": c["likes"],
        "duration_s": dur,
        "resolution": f"{c['width']}x{c['height']}",
        "frames_on_sheet": frames,
        "mp4_path": str(d / f"{tag}.mp4"),
        "mp4_mb": round((d / f"{tag}.mp4").stat().st_size / (1024 * 1024), 2),
        "sheet_path": str(d / f"sheet_{tag}.jpg"),
        "desc": c["desc"],
    }

for f in d.glob("cand_*"):
    f.unlink()

(d / "downloaded_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print("FINAL_8_CLIPS:")
for r in summary:
    print(r["clip"], r["author"], r["views"], r["duration_s"], r["resolution"], r["mp4_mb"], r["sheet_path"])
