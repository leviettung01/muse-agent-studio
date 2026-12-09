import argparse
import json
import pathlib
import sys
import time
from typing import Any

import requests

from .config import DATA_DIR, MEDIA_DIR

BRIDGE_CFG_FILE = DATA_DIR / "telegram_bridge.json"
TG_IN_DIR = MEDIA_DIR / "telegram_in"


def load_bridge_config() -> dict[str, Any]:
    if not BRIDGE_CFG_FILE.is_file():
        return {}
    return json.loads(BRIDGE_CFG_FILE.read_text(encoding="utf-8"))


def save_bridge_config(cfg: dict[str, Any]) -> None:
    BRIDGE_CFG_FILE.parent.mkdir(parents=True, exist_ok=True)
    BRIDGE_CFG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def _api_url(token: str, method: str) -> str:
    return f"https://api.telegram.org/bot{token}/{method}"


def _require_cfg(need_chat: bool = True) -> dict[str, Any]:
    cfg = load_bridge_config()
    if not cfg.get("bot_token"):
        raise RuntimeError(f"Thiếu bot_token trong {BRIDGE_CFG_FILE}")
    if need_chat and not cfg.get("chat_id"):
        raise RuntimeError("Chưa có chat_id. Hãy nhắn /start cho bot Telegram trước.")
    return cfg


def send_chat_action(action: str = "typing", chat_id: int | None = None) -> None:
    cfg = _require_cfg(need_chat=(chat_id is None))
    cid = chat_id or cfg["chat_id"]
    try:
        requests.post(
            _api_url(cfg["bot_token"], "sendChatAction"),
            json={"chat_id": cid, "action": action},
            timeout=8,
        )
    except Exception:
        pass


def send_text(text: str, chat_id: int | None = None, parse_mode: str | None = None) -> list[dict[str, Any]]:
    cfg = _require_cfg(need_chat=(chat_id is None))
    cid = chat_id or cfg["chat_id"]
    token = cfg["bot_token"]
    chunks = [text[i : i + 3900] for i in range(0, len(text), 3900)] or [""]
    results = []
    for chunk in chunks:
        payload: dict[str, Any] = {"chat_id": cid, "text": chunk}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        r = requests.post(_api_url(token, "sendMessage"), json=payload, timeout=20)
        data = r.json()
        if not data.get("ok") and parse_mode:
            payload.pop("parse_mode", None)
            r = requests.post(_api_url(token, "sendMessage"), json=payload, timeout=20)
            data = r.json()
        if not data.get("ok"):
            raise RuntimeError(f"Telegram sendMessage lỗi: {data}")
        results.append(data["result"])
    return results


def send_photo(path: str, caption: str = "", chat_id: int | None = None) -> dict[str, Any]:
    cfg = _require_cfg(need_chat=(chat_id is None))
    cid = chat_id or cfg["chat_id"]
    p = pathlib.Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Không tìm thấy ảnh: {path}")
    send_chat_action("upload_photo", cid)
    with p.open("rb") as f:
        r = requests.post(
            _api_url(cfg["bot_token"], "sendPhoto"),
            data={"chat_id": str(cid), "caption": caption[:1000]},
            files={"photo": (p.name, f)},
            timeout=60,
        )
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram sendPhoto lỗi: {data}")
    return data["result"]


def _format_video_caption(p: pathlib.Path, caption: str, cfg: dict[str, Any]) -> str:
    mode = cfg.get("video_caption_mode")
    if mode == "filename_only":
        return p.name
    if mode == "filename_pid_title":
        pid = p.name.split("_", 1)[0] if "_" in p.name else ""
        title = ""
        if pid and pid.isdigit():
            try:
                import sqlite3
                db_p = DATA_DIR / "studio.db"
                if db_p.is_file():
                    with sqlite3.connect(str(db_p)) as conn:
                        row = conn.execute("SELECT title FROM products WHERE product_id=?", (pid,)).fetchone()
                        if row and row[0]:
                            title = str(row[0]).strip()
            except Exception:
                pass
        lines = [p.name]
        if pid and pid.isdigit():
            lines.append(f"🆔 ID: {pid}")
        if title:
            lines.append(f"📦 Sản phẩm: {title[:300]}")
        elif caption and caption != p.name:
            lines.append(caption)
        return "\n".join(lines)[:1000]
    return (caption or p.name)[:1000]


def send_video(path: str, caption: str = "", chat_id: int | None = None) -> dict[str, Any]:
    cfg = _require_cfg(need_chat=(chat_id is None))
    cid = chat_id or cfg["chat_id"]
    p = pathlib.Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Không tìm thấy video: {path}")
    caption = _format_video_caption(p, caption, cfg)
    send_chat_action("upload_video", cid)
    size_mb = p.stat().st_size / (1024 * 1024)
    method = "sendVideo" if size_mb <= 49.0 else "sendDocument"
    field = "video" if method == "sendVideo" else "document"
    extra = {"supports_streaming": "true"} if method == "sendVideo" else {}
    with p.open("rb") as f:
        r = requests.post(
            _api_url(cfg["bot_token"], method),
            data={"chat_id": str(cid), "caption": caption[:1000], **extra},
            files={field: (p.name, f)},
            timeout=180,
        )
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method} lỗi: {data}")
    return data["result"]


def send_videos_batch(paths: list[str], chat_id: int | None = None) -> list[Any]:
    """Send all videos for a completed product together in one burst (sendMediaGroup <=22MB chunks, with send_video fallback)."""
    cfg = _require_cfg(need_chat=(chat_id is None))
    cid = chat_id or cfg["chat_id"]
    valid = [pathlib.Path(p) for p in paths if p and pathlib.Path(p).is_file()]
    if not valid:
        return []
    if len(valid) == 1 or any(p.stat().st_size / (1024 * 1024) > 49.0 for p in valid):
        return [send_video(str(p), caption=p.name, chat_id=cid) for p in valid]

    # Partition into chunks of <= 10 files AND <= 22 MB total payload to prevent Telegram connection resets
    chunks: list[list[pathlib.Path]] = []
    cur: list[pathlib.Path] = []
    cur_bytes = 0
    max_bytes = 22 * 1024 * 1024
    for p in valid:
        sz = p.stat().st_size
        if cur and (len(cur) >= 10 or cur_bytes + sz > max_bytes):
            chunks.append(cur)
            cur, cur_bytes = [], 0
        cur.append(p)
        cur_bytes += sz
    if cur:
        chunks.append(cur)

    results: list[Any] = []
    send_chat_action("upload_video", cid)
    for batch in chunks:
        if len(batch) == 1:
            results.append(send_video(str(batch[0]), caption=batch[0].name, chat_id=cid))
            continue
        media = []
        files = {}
        handles = []
        try:
            for idx, p in enumerate(batch):
                key = f"vid_{idx}"
                f = p.open("rb")
                handles.append(f)
                files[key] = (p.name, f)
                media.append({
                    "type": "video",
                    "media": f"attach://{key}",
                    "caption": _format_video_caption(p, p.name, cfg),
                    "supports_streaming": True,
                })
            r = requests.post(
                _api_url(cfg["bot_token"], "sendMediaGroup"),
                data={"chat_id": str(cid), "media": json.dumps(media, ensure_ascii=False)},
                files=files,
                timeout=300,
            )
            data = r.json()
            if not data.get("ok"):
                raise RuntimeError(f"Telegram sendMediaGroup lỗi: {data}")
            results.extend(data["result"])
        except Exception:
            for p in batch:
                results.append(send_video(str(p), caption=p.name, chat_id=cid))
        finally:
            for h in handles:
                try:
                    h.close()
                except Exception:
                    pass
    return results


def send_document(path: str, caption: str = "", chat_id: int | None = None) -> dict[str, Any]:
    cfg = _require_cfg(need_chat=(chat_id is None))
    cid = chat_id or cfg["chat_id"]
    p = pathlib.Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Không tìm thấy tệp: {path}")
    send_chat_action("upload_document", cid)
    with p.open("rb") as f:
        r = requests.post(
            _api_url(cfg["bot_token"], "sendDocument"),
            data={"chat_id": str(cid), "caption": caption[:1000]},
            files={"document": (p.name, f)},
            timeout=120,
        )
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram sendDocument lỗi: {data}")
    return data["result"]


def _download_tg_file(token: str, file_id: str, prefix: str, default_ext: str) -> str:
    r = requests.get(_api_url(token, "getFile"), params={"file_id": file_id}, timeout=20).json()
    if not r.get("ok"):
        return ""
    fp = r["result"]["file_path"]
    ext = pathlib.Path(fp).suffix or default_ext
    TG_IN_DIR.mkdir(parents=True, exist_ok=True)
    dst = TG_IN_DIR / f"{prefix}_{int(time.time())}{ext}"
    raw = requests.get(f"https://api.telegram.org/file/bot{token}/{fp}", timeout=60).content
    dst.write_bytes(raw)
    return str(dst)


def wait_next_message(ack: bool = True) -> dict[str, Any]:
    """Long-poll Telegram getUpdates until an authorized message arrives, then return it."""
    cfg = _require_cfg(need_chat=False)
    token = cfg["bot_token"]
    # Ensure webhook is cleared so getUpdates works reliably
    try:
        requests.post(_api_url(token, "deleteWebhook"), json={"drop_pending_updates": False}, timeout=10)
    except Exception:
        pass

    offset = int(cfg.get("last_update_id") or 0) + 1
    while True:
        try:
            resp = requests.get(
                _api_url(token, "getUpdates"),
                params={"offset": offset, "timeout": 45, "allowed_updates": json.dumps(["message", "edited_message"])},
                timeout=55,
            )
            data = resp.json()
        except Exception:
            time.sleep(3)
            continue

        if not data.get("ok"):
            time.sleep(3)
            continue

        updates = data.get("result") or []
        if not updates:
            continue

        for upd in updates:
            uid = int(upd["update_id"])
            offset = uid + 1
            cfg["last_update_id"] = uid
            save_bridge_config(cfg)

            msg = upd.get("message") or upd.get("edited_message")
            if not msg:
                continue

            sender = msg.get("from") or {}
            chat = msg.get("chat") or {}
            sender_id = sender.get("id")
            chat_id = chat.get("id")
            sender_name = " ".join(x for x in [sender.get("first_name"), sender.get("last_name")] if x).strip()

            # Bind first caller as owner if unbound
            first_bind = False
            if not cfg.get("chat_id"):
                cfg["chat_id"] = chat_id
                cfg["allowed_user_id"] = sender_id
                cfg["owner_name"] = sender_name or sender.get("username") or str(sender_id)
                save_bridge_config(cfg)
                first_bind = True
            elif cfg.get("allowed_user_id") and sender_id != cfg["allowed_user_id"]:
                # Ignore unauthorized strangers
                continue

            attachments: list[dict[str, str]] = []
            if msg.get("photo"):
                best = msg["photo"][-1]
                lp = _download_tg_file(token, best["file_id"], f"photo_{uid}", ".jpg")
                if lp:
                    attachments.append({"type": "photo", "path": lp})
            if msg.get("document"):
                doc = msg["document"]
                fname = doc.get("file_name") or "file.bin"
                ext = pathlib.Path(fname).suffix or ".bin"
                lp = _download_tg_file(token, doc["file_id"], f"doc_{uid}", ext)
                if lp:
                    attachments.append({"type": "document", "name": fname, "path": lp})
            if msg.get("video"):
                vid = msg["video"]
                lp = _download_tg_file(token, vid["file_id"], f"video_{uid}", ".mp4")
                if lp:
                    attachments.append({"type": "video", "path": lp})

            text = (msg.get("text") or msg.get("caption") or "").strip()
            if ack:
                if first_bind:
                    send_text(
                        f"✅ Đã kết nối 2 chiều giữa Telegram (@{cfg.get('bot_username')}) "
                        f"và cuộc trò chuyện Muse Agent Studio!\n"
                        f"👤 Chủ phiên: {cfg['owner_name']} (chat_id: {chat_id})\n"
                        f"⏳ Đang chuyển tin nhắn đầu tiên vào xử lý...",
                        chat_id=chat_id,
                    )
                else:
                    send_chat_action("typing", chat_id=chat_id)

            reply_info = None
            rtm = msg.get("reply_to_message")
            if isinstance(rtm, dict):
                reply_info = {
                    "message_id": rtm.get("message_id"),
                    "text": (rtm.get("text") or rtm.get("caption") or "").strip(),
                    "video_file_name": (rtm.get("video") or {}).get("file_name", ""),
                    "document_file_name": (rtm.get("document") or {}).get("file_name", ""),
                }

            return {
                "update_id": uid,
                "chat_id": chat_id,
                "user_id": sender_id,
                "username": sender.get("username", ""),
                "sender_name": sender_name,
                "first_bind": first_bind,
                "text": text,
                "reply_to": reply_info,
                "attachments": attachments,
                "timestamp": msg.get("date"),
            }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Two-way Telegram bridge for Muse Agent Studio")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_wait = sub.add_parser("wait-next")
    p_wait.add_argument("--no-ack", action="store_true")

    p_txt = sub.add_parser("send-text")
    p_txt.add_argument("text", nargs="?", default="")
    p_txt.add_argument("--file", default="")

    p_ph = sub.add_parser("send-photo")
    p_ph.add_argument("path")
    p_ph.add_argument("--caption", default="")

    p_vd = sub.add_parser("send-video")
    p_vd.add_argument("path")
    p_vd.add_argument("--caption", default="")

    p_vb = sub.add_parser("send-videos-batch")
    p_vb.add_argument("paths", nargs="+")

    p_dc = sub.add_parser("send-doc")
    p_dc.add_argument("path")
    p_dc.add_argument("--caption", default="")

    args = parser.parse_args()
    if args.cmd == "wait-next":
        res = wait_next_message(ack=not args.no_ack)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif args.cmd == "send-text":
        body = pathlib.Path(args.file).read_text(encoding="utf-8") if args.file else args.text
        send_text(body)
        print("SENT_TEXT_OK")
    elif args.cmd == "send-photo":
        send_photo(args.path, caption=args.caption)
        print("SENT_PHOTO_OK")
    elif args.cmd == "send-video":
        send_video(args.path, caption=args.caption)
        print("SENT_VIDEO_OK")
    elif args.cmd == "send-videos-batch":
        send_videos_batch(args.paths)
        print("SENT_VIDEOS_BATCH_OK")
    elif args.cmd == "send-doc":
        send_document(args.path, caption=args.caption)
        print("SENT_DOC_OK")


if __name__ == "__main__":
    main()
