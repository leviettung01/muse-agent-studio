import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.telegram_bridge import send_video

VIDEO_PATH = r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\final_videos\nv2\1738302873714328885_nv2_v3.mp4"
JOB_ID = "job_61166275c5ee"
CHAT_ID = None  # auto-loaded from data/telegram_bridge.json
REPLY_TO_MSG_ID = 1284
CAPTION = "[B29E-V3] Ví Da Nam WilsanPOLO GS.V23 (ID: 1738302873714328885)"
SENT_JOBS_PATH = ROOT / "data" / "tg_sent_jobs.json"


def main() -> None:
    res = send_video(
        path=VIDEO_PATH,
        caption=CAPTION,
        chat_id=CHAT_ID,
        reply_to_message_id=REPLY_TO_MSG_ID,
    )
    msg_id = res.get("message_id")
    actual_caption = res.get("caption")
    print(f"SENT_OK message_id={msg_id}")
    print(f"ACTUAL_CAPTION={actual_caption!r}")

    sent_jobs = json.loads(SENT_JOBS_PATH.read_text(encoding="utf-8"))
    if JOB_ID not in sent_jobs:
        sent_jobs.append(JOB_ID)
        SENT_JOBS_PATH.write_text(json.dumps(sent_jobs, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"LOGGED_JOB={JOB_ID} total={len(sent_jobs)}")
    else:
        print(f"ALREADY_LOGGED={JOB_ID} total={len(sent_jobs)}")


if __name__ == "__main__":
    main()
