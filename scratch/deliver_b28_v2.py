import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from core.telegram_bridge import send_video

VIDEO_PATH = r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\final_videos\nv2\1735645382954353787_nv2_v2.mp4"
JOB_ID = "job_2490ef4f843d"
CHAT_ID = None  # auto-loaded from data/telegram_bridge.json
REPLY_TO_MSG_ID = 1266
CAPTION = "[Batch 28 — Video 2/4] Sáp Wax Lông Lành 350g — Học #2 (107K view) Đập Hộp Trọn Bộ Quà Tặng Hời (NV2)"
SENT_JOBS_PATH = pathlib.Path("data/tg_sent_jobs.json")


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
