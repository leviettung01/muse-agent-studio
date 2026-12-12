import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.store import STORE

PID = "1738070662681888301"

jobs = STORE.list_jobs(limit=5000)
matching_jobs = [
    j for j in jobs
    if str(j.get("product_id", "")) == PID or PID in str(j.get("final_video_path", "")) or PID in str(j.get("id", ""))
]
print(f"Total jobs in DB: {len(jobs)}, matching PID {PID}: {len(matching_jobs)}")
for j in matching_jobs:
    fvp = j.get("final_video_path") or ""
    p = pathlib.Path(fvp) if fvp else None
    dims = ""
    if p and p.is_file():
        try:
            dims = subprocess.check_output(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(p)],
                text=True, timeout=8,
            ).strip()
        except Exception as e:
            dims = f"err:{e}"
    cfg = j.get("config") or {}
    print(json.dumps({
        "id": j.get("id"),
        "job_name": j.get("job_name"),
        "status": j.get("status"),
        "stage_msg": j.get("stage_msg"),
        "character_id": j.get("character_id"),
        "template_id": j.get("template_id"),
        "angle": cfg.get("angle") or cfg.get("hook_angle") or cfg.get("script_angle"),
        "config_keys": list(cfg.keys()) if isinstance(cfg, dict) else [],
        "final_video_path": fvp,
        "exists": bool(p and p.is_file()),
        "dims": dims,
        "created_at": j.get("created_at"),
        "updated_at": j.get("updated_at"),
    }, ensure_ascii=False))

sent_jobs_file = ROOT / "data" / "tg_sent_jobs.json"
if sent_jobs_file.is_file():
    sj = json.loads(sent_jobs_file.read_text(encoding="utf-8"))
    print("tg_sent_jobs matches:", [j["id"] for j in matching_jobs if j["id"] in sj])
else:
    print("tg_sent_jobs.json missing")
