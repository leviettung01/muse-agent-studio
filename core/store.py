import hashlib
import json
import pathlib
import sqlite3
import threading
import time
import uuid
from typing import Any

from .config import CHARACTERS_ASSET_DIR, DB_FILE, ROOT_DIR, push_log

ESSENTIAL_COOKIES = ("hatch_sess", "hatch_vml", "hatch_native_auth_device", "hatch_gw")
VML_TTL = 48 * 3600


def _now() -> int:
    return int(time.time())


def parse_cookie_input(cookies: Any = None, cookie_header: str | None = None) -> tuple[dict[str, str], dict[str, int]]:
    out: dict[str, str] = {}
    exp: dict[str, int] = {}
    if isinstance(cookies, str):
        s = cookies.strip()
        if s.startswith("{") or s.startswith("["):
            try:
                cookies = json.loads(s)
            except Exception:
                cookie_header = s
                cookies = None
        else:
            cookie_header = s
            cookies = None
    if isinstance(cookies, list):
        has_muse_domain = any(
            isinstance(item, dict) and "muse.ai" in str(item.get("domain", "")).lower()
            for item in cookies
        )
        for item in cookies:
            if not isinstance(item, dict) or not item.get("name"):
                continue
            dom = str(item.get("domain", "")).lower()
            if has_muse_domain and dom and "muse.ai" not in dom:
                continue
            name = str(item["name"]).strip()
            val = str(item.get("value", "")).strip()
            if not val:
                continue
            # Prefer .muse.ai over bare muse.ai if both exist and already set, else store
            if name not in out or dom == ".muse.ai":
                out[name] = val
            ex = item.get("expirationDate") or item.get("expires")
            if ex and float(ex) > 0:
                exp[name] = int(float(ex))
    elif isinstance(cookies, dict):
        for k, v in cookies.items():
            if k and v is not None:
                out[str(k).strip()] = str(v).strip()
    if cookie_header:
        for part in cookie_header.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                k, v = k.strip(), v.strip()
                if k:
                    out[k] = v
    return out, exp


def parse_bulk_cookie_lines(text: str) -> list[dict[str, Any]]:
    """
    Parse pipe-delimited account exports such as:
    mail|pass|2fa|invite|tier|uses|rem|vm|[{cookie_json}]|timestamp
    Returns list of dicts with email, label, totp_secret, cookies, cookies_exp, note.
    """
    parsed: list[dict[str, Any]] = []
    for raw_ln in (text or "").splitlines():
        ln = raw_ln.strip()
        if not ln or ln.lower().startswith("mail|"):
            continue
        m_arr = ln.find("[{")
        if m_arr >= 0:
            # Find matching closing bracket of JSON cookie array
            end_arr = ln.rfind("}]")
            if end_arr > m_arr:
                json_part = ln[m_arr : end_arr + 2]
                prefix = ln[:m_arr].rstrip("|")
                parts = [p.strip() for p in prefix.split("|") if p.strip() != ""]
                email = parts[0] if parts and "@" in parts[0] else ""
                totp = ""
                if len(parts) >= 3 and parts[2].upper() not in ("NO_2FA", "NONE", "-", "N/A"):
                    totp = parts[2]
                meta_tags = [p for p in parts[3:] if p]
                ck, cexp = parse_cookie_input(cookies=json_part)
                if ck:
                    parsed.append({
                        "email": email,
                        "label": email or f"Muse_{len(parsed) + 1}",
                        "totp_secret": totp,
                        "cookies": ck,
                        "cookies_exp": cexp,
                        "note": " · ".join(meta_tags[:4]) if meta_tags else "Bulk Cookie Import",
                    })
                    continue
    return parsed


def compute_expires_at(cookies_exp: dict[str, int], anchor_ts: int | None) -> int | None:
    vml = cookies_exp.get("hatch_vml")
    if vml and int(vml) > 0:
        return int(vml)
    if anchor_ts and int(anchor_ts) > 0:
        return int(anchor_ts) + VML_TTL
    pos = [int(cookies_exp[k]) for k in ESSENTIAL_COOKIES if cookies_exp.get(k) and int(cookies_exp[k]) > 0]
    return min(pos) if pos else None


class StudioStore:
    def __init__(self, db_path: pathlib.Path = DB_FILE):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()
        self._seed_repo_characters()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    email TEXT DEFAULT '',
                    totp_secret TEXT DEFAULT '',
                    cookies_json TEXT DEFAULT '{}',
                    cookies_exp_json TEXT DEFAULT '{}',
                    expires_at INTEGER,
                    expiry_anchor INTEGER,
                    enabled INTEGER DEFAULT 1,
                    ok INTEGER,
                    note TEXT DEFAULT '',
                    proxy TEXT DEFAULT '',
                    proxy_country TEXT DEFAULT '',
                    img_threads INTEGER DEFAULT 1,
                    vid_threads INTEGER DEFAULT 2,
                    weekly_used_pct REAL DEFAULT 0.0,
                    weekly_reset_at TEXT DEFAULT '',
                    vid_rest_until INTEGER DEFAULT 0,
                    use_count INTEGER DEFAULT 0,
                    last_used REAL DEFAULT 0,
                    last_keepalive INTEGER DEFAULT 0,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS proxies (
                    id TEXT PRIMARY KEY,
                    raw TEXT NOT NULL,
                    protocol TEXT DEFAULT 'http',
                    host TEXT NOT NULL,
                    port INTEGER NOT NULL,
                    username TEXT DEFAULT '',
                    password TEXT DEFAULT '',
                    status TEXT DEFAULT 'unknown',
                    country TEXT DEFAULT '',
                    country_code TEXT DEFAULT '',
                    latency_ms INTEGER DEFAULT 0,
                    local_port INTEGER DEFAULT 0,
                    assigned_count INTEGER DEFAULT 0,
                    checked_at INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS characters (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    gender TEXT DEFAULT '',
                    region TEXT DEFAULT '',
                    tone TEXT DEFAULT '',
                    appearance_en TEXT DEFAULT '',
                    voice_name TEXT DEFAULT '',
                    voice_prompt_en TEXT DEFAULT '',
                    subtitle_preset TEXT DEFAULT 'SUB-001',
                    ref_images_json TEXT DEFAULT '[]',
                    source TEXT DEFAULT 'repo',
                    enabled INTEGER DEFAULT 1,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS products (
                    product_id TEXT PRIMARY KEY,
                    title TEXT DEFAULT '',
                    shop_name TEXT DEFAULT '',
                    price TEXT DEFAULT '',
                    original_price TEXT DEFAULT '',
                    sold_count TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    variations_json TEXT DEFAULT '[]',
                    images_json TEXT DEFAULT '[]',
                    pdp_url TEXT DEFAULT '',
                    source TEXT DEFAULT '',
                    info_path TEXT DEFAULT '',
                    fetched_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    batch_id TEXT DEFAULT '',
                    job_name TEXT NOT NULL,
                    template_id TEXT DEFAULT '001_nha_xuong',
                    product_id TEXT DEFAULT '',
                    character_id TEXT DEFAULT '',
                    status TEXT DEFAULT 'queued',
                    progress REAL DEFAULT 0.0,
                    stage_msg TEXT DEFAULT '',
                    config_json TEXT DEFAULT '{}',
                    anchor_path TEXT DEFAULT '',
                    scenes_json TEXT DEFAULT '[]',
                    final_video_path TEXT DEFAULT '',
                    final_srt_path TEXT DEFAULT '',
                    error TEXT DEFAULT '',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS idempotency (
                    key_hash TEXT PRIMARY KEY,
                    request_hash TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS research_history (
                    id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    action TEXT DEFAULT '',
                    query TEXT DEFAULT '',
                    task_id TEXT DEFAULT '',
                    status TEXT DEFAULT 'completed',
                    summary TEXT DEFAULT '',
                    payload_json TEXT DEFAULT '{}',
                    meta_info TEXT DEFAULT '',
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tg_tasks (
                    id TEXT PRIMARY KEY,
                    agent_type TEXT NOT NULL,
                    intent TEXT DEFAULT '',
                    parent_task_id TEXT DEFAULT '',
                    chat_id INTEGER DEFAULT 0,
                    user_msg_id INTEGER DEFAULT 0,
                    prompt_text TEXT DEFAULT '',
                    status TEXT DEFAULT 'queued',
                    stage_msg TEXT DEFAULT '',
                    context_json TEXT DEFAULT '{}',
                    result_summary TEXT DEFAULT '',
                    error TEXT DEFAULT '',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tg_msg_links (
                    message_id INTEGER PRIMARY KEY,
                    chat_id INTEGER DEFAULT 0,
                    task_id TEXT NOT NULL,
                    agent_type TEXT NOT NULL,
                    role TEXT DEFAULT 'bot_result',
                    extra_json TEXT DEFAULT '{}',
                    created_at INTEGER NOT NULL
                );
                """
            )
            self._conn.commit()

    def _seed_repo_characters(self) -> None:
        vc_path = CHARACTERS_ASSET_DIR / "voices_and_characters.json"
        if not vc_path.is_file():
            return
        try:
            vc = json.loads(vc_path.read_text(encoding="utf-8"))
        except Exception:
            return
        chars = vc.get("characters") or {}
        with self._lock:
            existing = {r[0] for r in self._conn.execute("SELECT id FROM characters").fetchall()}
            if existing:
                return
            for cid, c in chars.items():
                if not isinstance(c, dict) or cid in existing:
                    continue
                ref_file = pathlib.Path(str(c.get("ref_image_file") or "")).name
                refs = []
                if ref_file and (CHARACTERS_ASSET_DIR / ref_file).is_file():
                    refs.append(str(CHARACTERS_ASSET_DIR / ref_file))
                else:
                    for ext in (".jpg", ".png", ".webp"):
                        cand = CHARACTERS_ASSET_DIR / f"{cid}_ref{ext}"
                        if cand.is_file():
                            refs.append(str(cand))
                            break
                sub_val = c.get("subtitle")
                if isinstance(sub_val, dict):
                    sub_preset = sub_val.get("template_id") or sub_val.get("id") or "SUB-001"
                else:
                    sub_preset = str(sub_val or "SUB-001")
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO characters
                    (id, name, gender, region, tone, appearance_en, voice_name, voice_prompt_en, subtitle_preset, ref_images_json, source, enabled, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'skill-video-veo', ?, ?)
                    """,
                    (
                        cid,
                        c.get("name") or cid.upper(),
                        c.get("voice_gender") or "",
                        c.get("voice_region") or "",
                        c.get("voice_tone") or "",
                        c.get("appearance_en") or "",
                        c.get("voice_name") or "",
                        c.get("voice_prompt_en") or "",
                        sub_preset,
                        json.dumps(refs, ensure_ascii=False),
                        1,
                        _now(),
                    ),
                )
            self._conn.commit()

    # ---------------- Accounts ----------------
    def _row_to_account(self, row: sqlite3.Row, include_secrets: bool = False) -> dict[str, Any]:
        d = dict(row)
        cookies = json.loads(d.pop("cookies_json", "{}") or "{}")
        cexp = json.loads(d.pop("cookies_exp_json", "{}") or "{}")
        d["enabled"] = bool(d["enabled"])
        d["ok"] = None if d["ok"] is None else bool(d["ok"])
        d["cookie_count"] = len(cookies)
        d["essential_ok"] = all(bool(cookies.get(k)) for k in ESSENTIAL_COOKIES)
        d["has_session"] = bool(cookies.get("hatch_sess"))
        d["expires_estimated"] = not bool(cexp.get("hatch_vml"))
        d["remaining_sec"] = max(0, int(d["expires_at"] - _now())) if d.get("expires_at") else 0
        d["resting"] = bool(d.get("vid_rest_until") and d["vid_rest_until"] > _now())
        if include_secrets:
            d["cookies"] = cookies
            d["cookies_exp"] = cexp
        else:
            d.pop("totp_secret", None)
        return d

    def list_accounts(self, include_secrets: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM accounts ORDER BY created_at ASC").fetchall()
            return [self._row_to_account(r, include_secrets=include_secrets) for r in rows]

    def get_account(self, aid: str, include_secrets: bool = True) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
            return self._row_to_account(row, include_secrets=include_secrets) if row else None

    def upsert_account(
        self,
        label: str,
        cookies: dict[str, str],
        cookies_exp: dict[str, int] | None = None,
        email: str = "",
        totp_secret: str = "",
        proxy: str = "",
        aid: str | None = None,
        enabled: bool = True,
        ok: bool | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        now = _now()
        cexp = dict(cookies_exp or {})
        anchor = None if cexp.get("hatch_vml") else now
        exp_at = compute_expires_at(cexp, anchor)
        with self._lock:
            existing = None
            if aid:
                existing = self._conn.execute("SELECT id FROM accounts WHERE id=?", (aid,)).fetchone()
            elif email:
                existing = self._conn.execute("SELECT id FROM accounts WHERE email=? AND email!=''", (email,)).fetchone()
            elif label:
                existing = self._conn.execute("SELECT id FROM accounts WHERE label=?", (label,)).fetchone()
            if existing:
                real_id = existing["id"]
                self._conn.execute(
                    """
                    UPDATE accounts SET label=?, email=COALESCE(NULLIF(?,''), email),
                    totp_secret=COALESCE(NULLIF(?,''), totp_secret),
                    cookies_json=?, cookies_exp_json=?, expires_at=?, expiry_anchor=?,
                    proxy=COALESCE(NULLIF(?,''), proxy), ok=?, note=?
                    WHERE id=?
                    """,
                    (
                        label or real_id,
                        email,
                        totp_secret,
                        json.dumps(cookies, ensure_ascii=False),
                        json.dumps(cexp, ensure_ascii=False),
                        exp_at,
                        anchor,
                        proxy,
                        None if ok is None else (1 if ok else 0),
                        note[:300],
                        real_id,
                    ),
                )
            else:
                real_id = aid or uuid.uuid4().hex[:12]
                self._conn.execute(
                    """
                    INSERT INTO accounts (id, label, email, totp_secret, cookies_json, cookies_exp_json, expires_at, expiry_anchor, enabled, ok, note, proxy, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        real_id,
                        label or email or f"acc_{real_id[:6]}",
                        email,
                        totp_secret,
                        json.dumps(cookies, ensure_ascii=False),
                        json.dumps(cexp, ensure_ascii=False),
                        exp_at,
                        anchor,
                        1 if enabled else 0,
                        None if ok is None else (1 if ok else 0),
                        note[:300],
                        proxy,
                        now,
                    ),
                )
            self._conn.commit()
            return self.get_account(real_id, include_secrets=False)  # type: ignore

    def patch_account(self, aid: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "label", "enabled", "ok", "note", "proxy", "proxy_country",
            "img_threads", "vid_threads", "weekly_used_pct", "weekly_reset_at",
            "vid_rest_until", "last_used", "use_count", "last_keepalive",
            "cookies_json", "cookies_exp_json", "expires_at", "expiry_anchor",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_account(aid, include_secrets=False)
        if "enabled" in updates and isinstance(updates["enabled"], bool):
            updates["enabled"] = 1 if updates["enabled"] else 0
        if "ok" in updates and isinstance(updates["ok"], bool):
            updates["ok"] = 1 if updates["ok"] else 0
        cols = ", ".join(f"{k}=?" for k in updates)
        with self._lock:
            self._conn.execute(f"UPDATE accounts SET {cols} WHERE id=?", (*updates.values(), aid))
            self._conn.commit()
            return self.get_account(aid, include_secrets=False)

    def delete_account(self, aid: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM accounts WHERE id=?", (aid,))
            self._conn.commit()
            return cur.rowcount > 0

    def import_legacy_accounts_and_proxies(self) -> dict[str, int]:
        """Non-destructively import existing Muse accounts & proxies from sibling tools in d:\\Muse AI."""
        added_acc = 0
        added_prx = 0
        parent = ROOT_DIR.parent
        # 1. Proxies from muse_studio/data/proxies.json
        prx_file = parent / "muse_studio" / "data" / "proxies.json"
        if prx_file.is_file():
            try:
                raw_prx = json.loads(prx_file.read_text(encoding="utf-8"))
                items = raw_prx if isinstance(raw_prx, list) else raw_prx.get("proxies", [])
                for p in items:
                    if isinstance(p, dict) and p.get("host") and p.get("port"):
                        pid = f"{p['host']}:{p['port']}"
                        self.upsert_proxy({
                            "id": pid,
                            "raw": p.get("raw") or f"{p.get('protocol','http')}://{p['host']}:{p['port']}",
                            "protocol": p.get("protocol", "http"),
                            "host": p["host"],
                            "port": int(p["port"]),
                            "username": p.get("username", ""),
                            "password": p.get("password", ""),
                            "status": p.get("status", "unknown"),
                            "country": p.get("country", ""),
                            "country_code": p.get("country_code", ""),
                            "latency_ms": int(p.get("latency_ms") or 0),
                        })
                        added_prx += 1
            except Exception:
                pass
        # 2. Accounts from muse_studio & muse2api
        for src_p in (parent / "muse_studio" / "data" / "accounts.json", parent / "muse2api" / "data" / "accounts.json"):
            if not src_p.is_file():
                continue
            try:
                raw_a = json.loads(src_p.read_text(encoding="utf-8"))
                items = raw_a if isinstance(raw_a, list) else raw_a.get("accounts", [])
                for a in items:
                    if not isinstance(a, dict):
                        continue
                    ck = a.get("cookies") or {}
                    if not isinstance(ck, dict) or not ck.get("hatch_sess"):
                        continue
                    cexp = a.get("cookies_exp") or a.get("expires") or {}
                    label = a.get("label") or a.get("email") or a.get("id") or "Imported Account"
                    self.upsert_account(
                        label=label,
                        cookies=ck,
                        cookies_exp={k: int(v) for k, v in cexp.items() if str(v).isdigit()} if isinstance(cexp, dict) else {},
                        email=a.get("email", ""),
                        totp_secret=a.get("totp_secret") or a.get("two_fa") or "",
                        proxy=a.get("proxy", ""),
                        enabled=bool(a.get("enabled", True)),
                        ok=a.get("ok"),
                        note=f"Imported from {src_p.parent.parent.name}",
                    )
                    added_acc += 1
            except Exception:
                pass
        push_log(f"Đồng bộ tài nguyên cũ: +{added_acc} tài khoản Muse, +{added_prx} proxy", "info", "accounts")
        return {"accounts_synced": added_acc, "proxies_synced": added_prx}

    # ---------------- Proxies ----------------
    def list_proxies(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute("SELECT * FROM proxies ORDER BY id ASC").fetchall()]

    def upsert_proxy(self, item: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO proxies (id, raw, protocol, host, port, username, password, status, country, country_code, latency_ms, local_port, assigned_count, checked_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    raw=excluded.raw, protocol=excluded.protocol, username=excluded.username, password=excluded.password,
                    status=excluded.status, country=excluded.country, country_code=excluded.country_code,
                    latency_ms=excluded.latency_ms, local_port=COALESCE(NULLIF(excluded.local_port,0), proxies.local_port),
                    assigned_count=excluded.assigned_count, checked_at=excluded.checked_at
                """,
                (
                    item["id"],
                    item["raw"],
                    item.get("protocol", "http"),
                    item["host"],
                    int(item["port"]),
                    item.get("username", ""),
                    item.get("password", ""),
                    item.get("status", "unknown"),
                    item.get("country", ""),
                    item.get("country_code", ""),
                    int(item.get("latency_ms", 0)),
                    int(item.get("local_port", 0)),
                    int(item.get("assigned_count", 0)),
                    int(item.get("checked_at", 0)),
                ),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM proxies WHERE id=?", (item["id"],)).fetchone()
            return dict(row)

    def delete_proxy(self, pid: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM proxies WHERE id=?", (pid,))
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------- Characters ----------------
    def _row_to_char(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["ref_images"] = json.loads(d.pop("ref_images_json", "[]") or "[]")
        d["enabled"] = bool(d["enabled"])
        return d

    def list_characters(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM characters ORDER BY id ASC").fetchall()
            return [self._row_to_char(r) for r in rows]

    def get_character(self, cid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM characters WHERE id=?", (cid,)).fetchone()
            return self._row_to_char(row) if row else None

    def upsert_character(self, data: dict[str, Any]) -> dict[str, Any]:
        cid = (data.get("id") or "").strip() or f"char_{uuid.uuid4().hex[:8]}"
        refs = data.get("ref_images") or []
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO characters (id, name, gender, region, tone, appearance_en, voice_name, voice_prompt_en, subtitle_preset, ref_images_json, source, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, gender=excluded.gender, region=excluded.region, tone=excluded.tone,
                    appearance_en=excluded.appearance_en, voice_name=excluded.voice_name,
                    voice_prompt_en=excluded.voice_prompt_en, subtitle_preset=excluded.subtitle_preset,
                    ref_images_json=excluded.ref_images_json, enabled=excluded.enabled
                """,
                (
                    cid,
                    data.get("name") or cid,
                    data.get("gender", ""),
                    data.get("region", ""),
                    data.get("tone", ""),
                    data.get("appearance_en", ""),
                    data.get("voice_name", ""),
                    data.get("voice_prompt_en", ""),
                    data.get("subtitle_preset", "SUB-001"),
                    json.dumps(refs, ensure_ascii=False),
                    data.get("source", "custom"),
                    1 if data.get("enabled", True) else 0,
                    _now(),
                ),
            )
            self._conn.commit()
            return self.get_character(cid)  # type: ignore

    def delete_character(self, cid: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM characters WHERE id=?", (cid,))
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------- Products ----------------
    def _row_to_product(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["variations"] = json.loads(d.pop("variations_json", "[]") or "[]")
        d["images"] = json.loads(d.pop("images_json", "[]") or "[]")
        return d

    def list_products(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM products ORDER BY fetched_at DESC").fetchall()
            return [self._row_to_product(r) for r in rows]

    def get_product(self, pid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM products WHERE product_id=?", (pid,)).fetchone()
            return self._row_to_product(row) if row else None

    def upsert_product(self, data: dict[str, Any]) -> dict[str, Any]:
        pid = str(data["product_id"]).strip()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO products (product_id, title, shop_name, price, original_price, sold_count, description, variations_json, images_json, pdp_url, source, info_path, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(product_id) DO UPDATE SET
                    title=excluded.title, shop_name=excluded.shop_name, price=excluded.price,
                    original_price=excluded.original_price, sold_count=excluded.sold_count,
                    description=excluded.description, variations_json=excluded.variations_json,
                    images_json=excluded.images_json, pdp_url=excluded.pdp_url,
                    source=excluded.source, info_path=excluded.info_path, fetched_at=excluded.fetched_at
                """,
                (
                    pid,
                    data.get("title", ""),
                    data.get("shop_name", ""),
                    str(data.get("price", "")),
                    str(data.get("original_price", "")),
                    str(data.get("sold_count", "")),
                    data.get("description", ""),
                    json.dumps(data.get("variations") or [], ensure_ascii=False),
                    json.dumps(data.get("images") or [], ensure_ascii=False),
                    data.get("pdp_url", ""),
                    data.get("source", ""),
                    data.get("info_path", ""),
                    int(data.get("fetched_at") or _now()),
                ),
            )
            self._conn.commit()
            return self.get_product(pid)  # type: ignore

    def delete_product(self, pid: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM products WHERE product_id=?", (pid,))
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------- Jobs ----------------
    def _row_to_job(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["config"] = json.loads(d.pop("config_json", "{}") or "{}")
        d["scenes"] = json.loads(d.pop("scenes_json", "[]") or "[]")
        return d

    def create_job(self, data: dict[str, Any]) -> dict[str, Any]:
        jid = data.get("id") or f"job_{uuid.uuid4().hex[:12]}"
        now = _now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO jobs (id, batch_id, job_name, template_id, product_id, character_id, status, progress, stage_msg, config_json, anchor_path, scenes_json, final_video_path, final_srt_path, error, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    jid,
                    data.get("batch_id", ""),
                    data.get("job_name") or jid,
                    data.get("template_id", "001_nha_xuong"),
                    str(data.get("product_id", "")),
                    str(data.get("character_id", "")),
                    data.get("status", "queued"),
                    float(data.get("progress", 0.0)),
                    data.get("stage_msg", "Đang chờ xử lý"),
                    json.dumps(data.get("config") or {}, ensure_ascii=False),
                    data.get("anchor_path", ""),
                    json.dumps(data.get("scenes") or [], ensure_ascii=False),
                    data.get("final_video_path", ""),
                    data.get("final_srt_path", ""),
                    data.get("error", ""),
                    now,
                    now,
                ),
            )
            self._conn.commit()
            return self.get_job(jid)  # type: ignore

    def get_job(self, jid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
            return self._row_to_job(row) if row else None

    def list_jobs(self, status: str | None = None, batch_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        clauses, params = [], []
        if status:
            clauses.append("status=?")
            params.append(status)
        if batch_id:
            clauses.append("batch_id=?")
            params.append(batch_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(f"SELECT * FROM jobs {where} ORDER BY created_at DESC LIMIT ?", (*params, limit)).fetchall()
            return [self._row_to_job(r) for r in rows]

    def update_job(self, jid: str, **fields: Any) -> dict[str, Any] | None:
        if "config" in fields:
            fields["config_json"] = json.dumps(fields.pop("config"), ensure_ascii=False)
        if "scenes" in fields:
            fields["scenes_json"] = json.dumps(fields.pop("scenes"), ensure_ascii=False)
        fields["updated_at"] = _now()
        allowed = {"status", "progress", "stage_msg", "config_json", "anchor_path", "scenes_json", "final_video_path", "final_srt_path", "error", "updated_at", "product_id", "character_id", "template_id", "job_name"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_job(jid)
        cols = ", ".join(f"{k}=?" for k in updates)
        with self._lock:
            self._conn.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*updates.values(), jid))
            self._conn.commit()
            return self.get_job(jid)

    def delete_job(self, jid: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM jobs WHERE id=?", (jid,))
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------- Idempotency ----------------
    def check_idempotency(self, key: str, payload: Any) -> tuple[str, dict[str, Any] | None]:
        """Returns ('miss', None) | ('hit', saved_response) | ('conflict', None)."""
        kh = hashlib.sha256(key.encode("utf-8")).hexdigest()
        rh = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        with self._lock:
            row = self._conn.execute("SELECT request_hash, response_json FROM idempotency WHERE key_hash=?", (kh,)).fetchone()
            if not row:
                return "miss", None
            if row["request_hash"] != rh:
                return "conflict", None
            return "hit", json.loads(row["response_json"])

    def save_idempotency(self, key: str, payload: Any, response: dict[str, Any]) -> None:
        kh = hashlib.sha256(key.encode("utf-8")).hexdigest()
        rh = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO idempotency (key_hash, request_hash, response_json, created_at) VALUES (?, ?, ?, ?)",
                (kh, rh, json.dumps(response, ensure_ascii=False), _now()),
            )
            self._conn.commit()

    # ---------------- TikTok API Research History ----------------
    def _row_to_research(self, row: sqlite3.Row, include_payload: bool = True) -> dict[str, Any]:
        d = dict(row)
        raw_p = d.pop("payload_json", "{}") or "{}"
        if include_payload:
            try:
                d["payload"] = json.loads(raw_p)
            except Exception:
                d["payload"] = {}
        return d

    def save_research_item(self, data: dict[str, Any]) -> dict[str, Any]:
        rid = str(data.get("id") or "").strip() or f"res_{uuid.uuid4().hex[:12]}"
        now = _now()
        payload_str = json.dumps(data.get("payload") or {}, ensure_ascii=False)
        # Keep DB tidy: cap stored raw payload to 180 KB per record
        if len(payload_str) > 180_000:
            payload_str = json.dumps(
                {"truncated": True, "preview": payload_str[:160_000]},
                ensure_ascii=False,
            )
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO research_history (id, platform, action, query, task_id, status, summary, payload_json, meta_info, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status=excluded.status, summary=excluded.summary, payload_json=excluded.payload_json,
                    meta_info=excluded.meta_info, task_id=COALESCE(NULLIF(excluded.task_id,''), research_history.task_id)
                """,
                (
                    rid,
                    str(data.get("platform") or "chocode"),
                    str(data.get("action") or ""),
                    str(data.get("query") or "")[:1000],
                    str(data.get("task_id") or ""),
                    str(data.get("status") or "completed"),
                    str(data.get("summary") or "")[:800],
                    payload_str,
                    str(data.get("meta_info") or "")[:300],
                    int(data.get("created_at") or now),
                ),
            )
            self._conn.commit()
            return self.get_research_item(rid)  # type: ignore

    def get_research_item(self, rid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM research_history WHERE id=?", (rid,)).fetchone()
            return self._row_to_research(row, include_payload=True) if row else None

    def get_research_by_task_id(self, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM research_history WHERE task_id=? ORDER BY created_at DESC LIMIT 1",
                (task_id,),
            ).fetchone()
            return self._row_to_research(row, include_payload=True) if row else None

    def list_research_history(
        self,
        platform: str | None = None,
        limit: int = 40,
        include_payload: bool = False,
    ) -> list[dict[str, Any]]:
        with self._lock:
            if platform:
                rows = self._conn.execute(
                    "SELECT * FROM research_history WHERE platform=? ORDER BY created_at DESC LIMIT ?",
                    (platform, max(1, min(200, limit))),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM research_history ORDER BY created_at DESC LIMIT ?",
                    (max(1, min(200, limit)),),
                ).fetchall()
            return [self._row_to_research(r, include_payload=include_payload) for r in rows]

    def delete_research_item(self, rid: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM research_history WHERE id=?", (rid,))
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------- Telegram Multi-Subagent Tasks & Reply Links ----------------
    def _row_to_tg_task(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        try:
            d["context"] = json.loads(d.pop("context_json", "{}") or "{}")
        except Exception:
            d["context"] = {}
        return d

    def create_tg_task(self, data: dict[str, Any]) -> dict[str, Any]:
        agent = str(data.get("agent_type") or "research").lower()
        prefix = "RES" if agent == "research" else ("RND" if agent == "render" else "SYS")
        tid = str(data.get("id") or "").strip() or f"{prefix}-{uuid.uuid4().hex[:6]}"
        now = _now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO tg_tasks (
                    id, agent_type, intent, parent_task_id, chat_id, user_msg_id,
                    prompt_text, status, stage_msg, context_json, result_summary, error, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    agent,
                    str(data.get("intent") or ""),
                    str(data.get("parent_task_id") or ""),
                    int(data.get("chat_id") or 0),
                    int(data.get("user_msg_id") or 0),
                    str(data.get("prompt_text") or "")[:2000],
                    str(data.get("status") or "queued"),
                    str(data.get("stage_msg") or "Đang xếp hàng")[:400],
                    json.dumps(data.get("context") or {}, ensure_ascii=False),
                    str(data.get("result_summary") or "")[:2000],
                    str(data.get("error") or "")[:1000],
                    now,
                    now,
                ),
            )
            self._conn.commit()
            return self.get_tg_task(tid)  # type: ignore

    def get_tg_task(self, tid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM tg_tasks WHERE id=?", (tid,)).fetchone()
            return self._row_to_tg_task(row) if row else None

    def update_tg_task(self, tid: str, **fields: Any) -> dict[str, Any] | None:
        if "context" in fields:
            # Merge context cleanly when updating
            cur = self.get_tg_task(tid)
            merged = dict((cur or {}).get("context") or {})
            if isinstance(fields["context"], dict):
                merged.update(fields["context"])
            fields["context_json"] = json.dumps(merged, ensure_ascii=False)
            fields.pop("context")
        fields["updated_at"] = _now()
        allowed = {"status", "stage_msg", "context_json", "result_summary", "error", "updated_at", "intent", "parent_task_id"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_tg_task(tid)
        cols = ", ".join(f"{k}=?" for k in updates)
        with self._lock:
            self._conn.execute(f"UPDATE tg_tasks SET {cols} WHERE id=?", (*updates.values(), tid))
            self._conn.commit()
            return self.get_tg_task(tid)

    def list_tg_tasks(
        self,
        agent_type: str | None = None,
        status: str | None = None,
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if agent_type:
            clauses.append("agent_type=?")
            params.append(agent_type)
        if status:
            clauses.append("status=?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM tg_tasks {where} ORDER BY created_at DESC LIMIT ?",
                (*params, max(1, min(200, limit))),
            ).fetchall()
            return [self._row_to_tg_task(r) for r in rows]

    def delete_tg_task(self, tid: str) -> bool:
        with self._lock:
            self._conn.execute("DELETE FROM tg_msg_links WHERE task_id=?", (tid,))
            cur = self._conn.execute("DELETE FROM tg_tasks WHERE id=?", (tid,))
            self._conn.commit()
            return cur.rowcount > 0

    def link_tg_message(
        self,
        message_id: int,
        task_id: str,
        agent_type: str,
        chat_id: int = 0,
        role: str = "bot_result",
        extra: dict[str, Any] | None = None,
    ) -> None:
        if not message_id or not task_id:
            return
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO tg_msg_links (message_id, chat_id, task_id, agent_type, role, extra_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(message_id),
                    int(chat_id or 0),
                    str(task_id),
                    str(agent_type or "research"),
                    str(role or "bot_result"),
                    json.dumps(extra or {}, ensure_ascii=False),
                    _now(),
                ),
            )
            self._conn.commit()

    def get_tg_msg_link(self, message_id: int) -> dict[str, Any] | None:
        if not message_id:
            return None
        with self._lock:
            row = self._conn.execute("SELECT * FROM tg_msg_links WHERE message_id=?", (int(message_id),)).fetchone()
            if not row:
                return None
            d = dict(row)
            try:
                d["extra"] = json.loads(d.pop("extra_json", "{}") or "{}")
            except Exception:
                d["extra"] = {}
            task = self.get_tg_task(d["task_id"])
            if task:
                d["task"] = task
            return d


STORE = StudioStore()
