import pathlib
import sys
import time

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.store import STORE
from core.telegram_bridge import _format_video_caption, load_bridge_config, send_text, send_video

PID = "1738070662681888301"
CHAT_ID = None  # auto-loaded from data/telegram_bridge.json
REPLY_TO_MSG_ID = 1412


def with_retry(fn, label: str, attempts: int = 3):
    last_err = None
    for i in range(1, attempts + 1):
        try:
            return fn()
        except (requests.RequestException, OSError, TimeoutError, RuntimeError) as exc:
            last_err = exc
            # Do not retry clearly non-transient validation errors like FileNotFoundError
            if isinstance(exc, FileNotFoundError):
                raise
            print(f"[RETRY {i}/{attempts}] {label} failed: {exc}", flush=True)
            if i < attempts:
                time.sleep(2 * i)
    raise RuntimeError(f"{label} failed after {attempts} attempts: {last_err}")


def main() -> None:
    prod = STORE.get_product(PID)
    if not prod or not prod.get("title"):
        raise RuntimeError(f"Product {PID} not found in STORE")
    title = str(prod["title"]).strip()
    exact_caption = f"🆔 ID: {PID}\n📦 Sản phẩm: {title}"

    # Collect completed jobs for this product, deduplicated by resolved final_video_path
    jobs = STORE.list_jobs(limit=5000)
    by_path: dict[str, dict] = {}
    for j in jobs:
        if str(j.get("product_id", "")) != PID:
            continue
        if j.get("status") != "completed":
            continue
        fvp = j.get("final_video_path") or ""
        if not fvp:
            continue
        p = pathlib.Path(fvp)
        if not p.is_file():
            continue
        key = str(p.resolve()).lower()
        prev = by_path.get(key)
        if prev is None or (j.get("updated_at") or 0) > (prev.get("updated_at") or 0):
            by_path[key] = j

    # Cross-check disk scan under data/final_videos
    disk_files = sorted((ROOT / "data" / "final_videos").rglob(f"{PID}*.mp4"))
    for df in disk_files:
        key = str(df.resolve()).lower()
        if key not in by_path:
            by_path[key] = {
                "id": "",
                "job_name": df.stem,
                "character_id": df.parent.name,
                "final_video_path": str(df),
            }

    # Sort deterministically by version suffix (_v1, _v2, _v3, ...)
    def _sort_key(x: dict) -> tuple[int, str]:
        stem = pathlib.Path(x["final_video_path"]).stem
        tail = stem.rsplit("_v", 1)[-1] if "_v" in stem else ""
        return (int(tail) if tail.isdigit() else 999, stem)

    items = sorted(by_path.values(), key=_sort_key)
    if not items:
        raise RuntimeError(f"No completed final videos found for {PID}")

    cfg = load_bridge_config()
    for it in items:
        formatted = _format_video_caption(pathlib.Path(it["final_video_path"]), exact_caption, cfg)
        if formatted != exact_caption:
            raise RuntimeError(f"Caption mismatch! Expected:\n{exact_caption!r}\nGot:\n{formatted!r}")

    print(f"PRODUCT_TITLE={title}")
    print(f"VIDEO_COUNT={len(items)}")

    sent_results = []
    for idx, it in enumerate(items, 1):
        vpath = str(it["final_video_path"])
        res = with_retry(
            lambda p=vpath: send_video(
                path=p,
                caption=exact_caption,
                chat_id=CHAT_ID,
                reply_to_message_id=REPLY_TO_MSG_ID,
            ),
            label=f"sendVideo #{idx} ({pathlib.Path(vpath).name})",
            attempts=3,
        )
        mid = res.get("message_id")
        vid_meta = res.get("video") or {}
        print(
            f"VIDEO_{idx}_SENT path={vpath} message_id={mid} "
            f"dims={vid_meta.get('width')}x{vid_meta.get('height')} "
            f"caption_ok={res.get('caption') == exact_caption}",
            flush=True,
        )
        sent_results.append((it, res))

    n = len(sent_results)
    lines = [
        f"✅ Đã tổng hợp và gửi đủ {n}/{n} video hoàn chỉnh cho sản phẩm {title} (ID: {PID}).",
        "",
    ]
    for idx, (it, res) in enumerate(sent_results, 1):
        char = str(it.get("character_id") or "").upper() or pathlib.Path(it["final_video_path"]).parent.name.upper()
        jname = str(it.get("job_name") or pathlib.Path(it["final_video_path"]).stem)
        # Extract angle description after em-dash if present
        angle = jname.split("—", 1)[1].strip() if "—" in jname else jname
        lines.append(f"{idx}. {char} — {angle}")
    wrap_text = "\n".join(lines)

    wrap_res = with_retry(
        lambda: send_text(
            text=wrap_text,
            chat_id=CHAT_ID,
            reply_to_message_id=REPLY_TO_MSG_ID,
        ),
        label="sendText wrap-up",
        attempts=3,
    )
    wrap_mids = [m.get("message_id") for m in wrap_res]
    print(f"WRAPUP_SENT message_ids={wrap_mids}")


if __name__ == "__main__":
    main()
