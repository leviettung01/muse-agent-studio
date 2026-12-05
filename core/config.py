import asyncio
import collections
import json
import os
import pathlib
import secrets
import shutil
import subprocess
import threading
import time
from typing import Any

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
ASSETS_DIR = ROOT_DIR / "assets"
CHARACTERS_ASSET_DIR = ASSETS_DIR / "characters"
TEMPLATES_DIR = ROOT_DIR / "templates"
STATIC_DIR = ROOT_DIR / "static"
PROJECTS_DIR = DATA_DIR / "projects"
JOBS_DIR = DATA_DIR / "jobs"
MEDIA_DIR = DATA_DIR / "media"
PROFILES_DIR = DATA_DIR / "chrome_profiles"
OUTPUT_DIR = DATA_DIR / "final_videos"
SETTINGS_FILE = DATA_DIR / "settings.json"
DB_FILE = DATA_DIR / "studio.db"
MCP_AUDIT_FILE = DATA_DIR / "mcp_audit.jsonl"

for _d in (DATA_DIR, PROJECTS_DIR, JOBS_DIR, MEDIA_DIR, MEDIA_DIR / "anchors", MEDIA_DIR / "scenes", MEDIA_DIR / "characters", MEDIA_DIR / "thumbnails", PROFILES_DIR, OUTPUT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

HOST = os.environ.get("MUSE_AGENT_HOST", "127.0.0.1")
PORT = int(os.environ.get("MUSE_AGENT_PORT", "18630"))

DEFAULT_SETTINGS: dict[str, Any] = {
    "api_key": "",
    "mcp_enabled": True,
    "mcp_token": "",
    "execution_backend": "auto",  # "auto" | "multi_profile_cdp" | "muse2api"
    "muse2api_base": "http://127.0.0.1:18610",
    "muse2api_key": "m2a_muse2api_secret_key_2026",
    "global_max_concurrency": 15,
    "img_threads_per_account": 1,
    "vid_threads_per_account": 2,
    "enable_tail_racing": True,
    "clip_max_retries": 3,
    "image_candidates": 1,
    "keepalive_interval_sec": 900,
    "enforce_us_ca_proxy": False,
    "headless_workers": True,
    "video_encoder": "auto",  # "auto" | "h264_nvenc" | "h264_amf" | "libx264"
    "default_fps": 30,
    "default_resolution": "1080x1920",
    "tiktok_chrome_cdp_port": 9222,
    "luuvan_api_key": "",
    "vbee_app_id": "",
    "vbee_token": "",
    "vbee_voice_code": "n_hanoi_female_vanpi_news_vc",
    "output_dir": str(OUTPUT_DIR),
}

_SETTINGS_LOCK = threading.RLock()
_SETTINGS_CACHE: dict[str, Any] | None = None


def _read_sibling_muse2api_key() -> str:
    env_p = ROOT_DIR.parent / "muse2api" / ".env"
    if env_p.is_file():
        for ln in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.strip().startswith("MUSE2API_KEY="):
                val = ln.split("=", 1)[1].strip().strip('"').strip("'")
                if val:
                    return val
    return DEFAULT_SETTINGS["muse2api_key"]


def load_settings() -> dict[str, Any]:
    global _SETTINGS_CACHE
    with _SETTINGS_LOCK:
        if _SETTINGS_CACHE is not None:
            return dict(_SETTINGS_CACHE)
        st = dict(DEFAULT_SETTINGS)
        st["muse2api_key"] = _read_sibling_muse2api_key()
        if SETTINGS_FILE.is_file():
            try:
                saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    st.update(saved)
            except Exception:
                pass
        changed = False
        if not st.get("api_key"):
            st["api_key"] = "mas_" + secrets.token_hex(20)
            changed = True
        if not st.get("mcp_token"):
            st["mcp_token"] = "skv_muse_mcp_" + secrets.token_hex(16)
            changed = True
        if os.environ.get("MUSE_AGENT_API_KEY"):
            st["api_key"] = os.environ["MUSE_AGENT_API_KEY"]
        if os.environ.get("MUSE_MCP_TOKEN"):
            st["mcp_token"] = os.environ["MUSE_MCP_TOKEN"]
        _SETTINGS_CACHE = dict(st)
        if changed or not SETTINGS_FILE.is_file():
            save_settings(st)
        return dict(_SETTINGS_CACHE)


def save_settings(patch: dict[str, Any]) -> dict[str, Any]:
    global _SETTINGS_CACHE
    with _SETTINGS_LOCK:
        cur = load_settings() if _SETTINGS_CACHE is None else dict(_SETTINGS_CACHE)
        for k, v in patch.items():
            if k in DEFAULT_SETTINGS:
                cur[k] = v
        tmp = SETTINGS_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, SETTINGS_FILE)
        _SETTINGS_CACHE = dict(cur)
        return dict(cur)


def find_ffmpeg() -> str:
    return shutil.which("ffmpeg") or "ffmpeg"


def find_ffprobe() -> str:
    return shutil.which("ffprobe") or "ffprobe"


def find_chrome() -> str:
    env_p = os.environ.get("MUSE_CHROME_PATH", "")
    if env_p and pathlib.Path(env_p).is_file():
        return env_p
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(pathlib.Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome") or "",
        shutil.which("chromium") or "",
    ]
    for c in candidates:
        if c and pathlib.Path(c).is_file():
            return c
    return ""


_DETECTED_ENCODER: str | None = None


def detect_gpu_encoder() -> str:
    global _DETECTED_ENCODER
    if _DETECTED_ENCODER is not None:
        return _DETECTED_ENCODER
    ff = find_ffmpeg()
    try:
        out = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=6).stdout
    except Exception:
        _DETECTED_ENCODER = "libx264"
        return _DETECTED_ENCODER
    for enc in ("h264_nvenc", "h264_amf", "h264_qsv"):
        if enc in out:
            # Verify encoder can actually initialize with a 1-frame null test
            try:
                test = subprocess.run(
                    [ff, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.05", "-frames:v", "1", "-c:v", enc, "-f", "null", "-"],
                    capture_output=True,
                    timeout=8,
                )
                if test.returncode == 0:
                    _DETECTED_ENCODER = enc
                    return enc
            except Exception:
                continue
    _DETECTED_ENCODER = "libx264"
    return _DETECTED_ENCODER


# Live log ring buffer + WebSocket broadcaster
_LOG_LOCK = threading.Lock()
_LOG_SEQ = 0
LOG_HISTORY: collections.deque[dict[str, Any]] = collections.deque(maxlen=400)
_WS_CLIENTS: set[Any] = set()
_MAIN_LOOP: asyncio.AbstractEventLoop | None = None


def set_main_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _MAIN_LOOP
    _MAIN_LOOP = loop


def register_ws(ws: Any) -> None:
    _WS_CLIENTS.add(ws)


def unregister_ws(ws: Any) -> None:
    _WS_CLIENTS.discard(ws)


def push_log(msg: str, level: str = "info", category: str = "system") -> dict[str, Any]:
    global _LOG_SEQ
    with _LOG_LOCK:
        _LOG_SEQ += 1
        entry = {
            "id": _LOG_SEQ,
            "time": time.strftime("%H:%M:%S"),
            "ts": int(time.time()),
            "level": level,
            "category": category,
            "msg": str(msg),
        }
        LOG_HISTORY.append(entry)
    if _MAIN_LOOP is not None and _WS_CLIENTS:
        payload = json.dumps(entry, ensure_ascii=False)
        for ws in list(_WS_CLIENTS):
            try:
                asyncio.run_coroutine_threadsafe(ws.send_text(payload), _MAIN_LOOP)
            except Exception:
                pass
    return entry


def get_logs(limit: int = 120) -> list[dict[str, Any]]:
    with _LOG_LOCK:
        items = list(LOG_HISTORY)
    return items[-max(1, min(400, limit)):]
