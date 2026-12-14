import json, os, pathlib, re, sqlite3, sys, time
BASE = str(pathlib.Path(__file__).resolve().parent.parent)
if BASE not in sys.path:
    sys.path.insert(0, BASE)
from core.tiktok_api import CHOCODE, _extract_aweme_list, extract_shop_anchors, extract_product_record_from_chocode
from core.telegram_bridge import send_text

WATCH_PATH = os.path.join(BASE, "data", "watch_channels.json")
GLOBAL_ALERTED_PATH = os.path.join(BASE, "data", "watch_alerted_global.json")
DAILY_COUNTER_PATH = os.path.join(BASE, "data", "watch_daily_counter.json")
CHAT_ID = None  # auto-loaded from data/telegram_bridge.json
CHECK_INTERVAL_SEC = 1800  # every 30 minutes


def load_global_alerted() -> dict:
    if os.path.exists(GLOBAL_ALERTED_PATH):
        try:
            return json.load(open(GLOBAL_ALERTED_PATH, "r", encoding="utf-8"))
        except Exception:
            pass
    # Seed from any existing per-channel alerted_pids so already-reported products are NEVER sent a 2nd time
    seeded = {}
    if os.path.exists(WATCH_PATH):
        try:
            watch = json.load(open(WATCH_PATH, "r", encoding="utf-8"))
            for ch, info in watch.items():
                for pid, ts in (info.get("alerted_pids") or {}).items():
                    seeded[str(pid)] = {"ts": int(ts or 0), "channel": ch}
        except Exception:
            pass
    return seeded


def next_daily_start_index(n_links: int) -> int:
    """Return 1-based start STT for today's alerts, continuing sequentially across all batches of the day."""
    today = time.strftime("%Y-%m-%d")
    cur_count = 0
    if os.path.exists(DAILY_COUNTER_PATH):
        try:
            st = json.load(open(DAILY_COUNTER_PATH, "r", encoding="utf-8"))
            if str(st.get("date") or "") == today:
                cur_count = int(st.get("count") or 0)
        except Exception:
            pass
    start_idx = cur_count + 1
    try:
        with open(DAILY_COUNTER_PATH, "w", encoding="utf-8") as f:
            json.dump({"date": today, "count": cur_count + int(n_links)}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return start_idx


def save_global_alerted(data: dict) -> None:
    with open(GLOBAL_ALERTED_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def norm_text(s: str) -> str:
    s = str(s or "").lower()
    s = re.sub(r"#\S+", " ", s)
    s = re.sub(r"[^0-9a-zàáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def title_overlap(a: str, b: str) -> float:
    wa, wb = set(a.split()), set(b.split())
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / min(len(wa), len(wb))


def load_filmed_ids() -> set[str]:
    filmed = set()
    fv_dir = os.path.join(BASE, "data", "final_videos")
    if os.path.isdir(fv_dir):
        for root, _, files in os.walk(fv_dir):
            for fn in files:
                if fn.lower().endswith(".mp4"):
                    for m in re.findall(r"(?<!\d)(\d{17,20})(?!\d)", fn):
                        filmed.add(m)
    db_path = os.path.join(BASE, "data", "studio.db")
    if os.path.exists(db_path):
        try:
            conn = sqlite3.connect(db_path)
            for pid, st in conn.execute("SELECT product_id, status FROM jobs").fetchall():
                if st == "completed" and pid and re.fullmatch(r"\d{15,22}", str(pid).strip()):
                    filmed.add(str(pid).strip())
            conn.close()
        except Exception:
            pass
    return filmed


def send_tg_retry(text: str, reply_to: int | None = None) -> None:
    for attempt in range(4):
        try:
            send_text(text, chat_id=CHAT_ID, reply_to_message_id=reply_to)
            return
        except Exception as e:
            print(f"[WATCHER] Telegram retry {attempt+1}: {e}")
            time.sleep(2)


MIN_SOLD_EXCLUSIVE = 100
MAX_SOLD_EXCLUSIVE = 5000


def parse_sold_int(raw) -> int | None:
    if isinstance(raw, (int, float)):
        return int(raw)
    s = str(raw or "").lower().replace(",", ".").replace("đã bán", "").strip()
    if not s:
        return None
    m = re.search(r"([\d.]+)\s*k", s)
    if m:
        return int(float(m.group(1)) * 1000)
    digits = re.sub(r"[^\d]", "", s)
    return int(digits) if digits else None


def fetch_sold_and_price(pid: str) -> tuple[int | None, str, str]:
    """Return (sold_int, sold_str, price_str) for a TikTok Shop product_id."""
    try:
        detail = CHOCODE.get_product_detail(pid)
        rec = extract_product_record_from_chocode(pid, detail_resp=detail) or {}
        sold_str = str(rec.get("sold_count") or "").strip()
        sold_n = parse_sold_int(sold_str)
        if sold_n is None:
            aff = CHOCODE.get_product_affiliate_info(product_id=pid)
            rec2 = extract_product_record_from_chocode(pid, aff_resp=aff) or {}
            sold_str = str(rec2.get("sold_count") or sold_str).strip()
            sold_n = parse_sold_int(sold_str)
            price = str(rec.get("price") or rec2.get("price") or "").strip()
        else:
            price = str(rec.get("price") or "").strip()
        return sold_n, sold_str, price
    except Exception:
        pass

    # Fallback: parse public TikTok Shop VN PDP HTML directly (0 API quota)
    try:
        import requests
        r = requests.get(
            f"https://shop.tiktok.com/vn/pdp/{pid}",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/135.0.0.0 Safari/537.36"},
            timeout=12,
        )
        if r.status_code == 200 and r.text:
            m_pi = re.search(r'"product_info"\s*:\s*\{.{0,800}?"sold_count"\s*:\s*"([^"]+)"', r.text)
            sold_str = m_pi.group(1).strip() if m_pi else ""
            sold_n = parse_sold_int(sold_str)
            m_pr = re.search(r'(\d{1,3}(?:\.\d{3})+\s*₫)', r.text)
            price = m_pr.group(1).replace(" ", "") if m_pr else ""
            return sold_n, sold_str, price
    except Exception as e:
        print(f"[WATCHER] pdp fallback err {pid}: {e}")
    return None, "", ""


def resolve_product_via_tiktok_html(ch: str, aweme_id: str) -> list[dict]:
    """Extract shop product_id + title directly from TikTok video page JSON (0 API quota)."""
    if not ch or not aweme_id:
        return []
    try:
        import requests
        r = requests.get(
            f"https://www.tiktok.com/@{ch}/video/{aweme_id}",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/135.0.0.0 Safari/537.36"},
            timeout=14,
        )
        if r.status_code != 200:
            return []
        m = re.search(r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', r.text)
        if not m:
            return []
        ds = json.loads(m.group(1)).get("__DEFAULT_SCOPE__", {})
        item = ((ds.get("webapp.video-detail", {}).get("itemInfo") or {}).get("itemStruct") or {})
        out: list[dict] = []
        seen: set[str] = set()
        for a in (item.get("anchors") or []):
            ex = a.get("extra")
            candidates = []
            if isinstance(ex, str) and ex.startswith("["):
                try:
                    candidates.extend(json.loads(ex))
                except Exception:
                    pass
            candidates.append(a)
            for sub in candidates:
                if not isinstance(sub, dict):
                    continue
                if str(sub.get("type") or "") != "33":
                    continue
                pid = str(sub.get("id") or "").strip()
                title = ""
                sub_ex = sub.get("extra")
                if isinstance(sub_ex, str) and sub_ex.startswith("{"):
                    try:
                        se = json.loads(sub_ex)
                        pid = str(se.get("product_id") or pid).strip()
                        title = str(se.get("title") or "").strip()
                    except Exception:
                        pass
                if not title:
                    title = str(sub.get("keyword") or "").strip()
                if pid and pid not in seen:
                    seen.add(pid)
                    out.append({
                        "product_id": pid,
                        "title": title.replace("\ufffc", "").strip(),
                        "shop_url": f"https://shop.tiktok.com/view/product/{pid}",
                    })
        return out
    except Exception as e:
        print(f"[WATCHER] html resolve err @{ch}/{aweme_id}: {e}")
        return []


def resolve_product_for_video(v: dict) -> list[dict]:
    # 1. Try direct TikTok shop anchors first
    anchors = extract_shop_anchors(v)
    out = []
    seen = set()
    for a in anchors:
        pid = str(a.get("product_id") or "").strip()
        if pid and pid not in seen:
            seen.add(pid)
            out.append({
                "product_id": pid,
                "title": str(a.get("title") or a.get("keyword") or "").replace("\ufffc", "").strip(),
                "shop_url": f"https://shop.tiktok.com/view/product/{pid}",
            })
    if out:
        return out

    # 2. Fallback: resolve via ChoCode shop product search from clean video description
    raw_desc = str(v.get("desc") or "").strip()
    clean_desc = re.sub(r"#\S+", "", raw_desc).replace("\n", " ").strip()
    clean_desc = re.sub(r"\s+", " ", clean_desc)
    nd = norm_text(clean_desc)
    if len(nd.split()) < 3:
        return []
    q = clean_desc[:70].strip(" ,.-|")
    try:
        time.sleep(6.5)
        res = CHOCODE.search_shop_products(q, count=3)
        prods = (((res.get("product_info") or {}).get("data") or {}).get("products") or [])
        best, best_sc = None, -1.0
        for p in prods:
            pb = p.get("product_base") or {}
            sc = title_overlap(nd, norm_text(str(pb.get("title") or "")))
            if sc > best_sc:
                best_sc = sc
                best = p
        if best and best_sc >= 0.30:
            pid = str(best.get("product_id") or "").strip()
            pt = str((best.get("product_base") or {}).get("title") or clean_desc).replace("\ufffc", "").strip()
            if pid:
                return [{"product_id": pid, "title": pt, "shop_url": f"https://shop.tiktok.com/view/product/{pid}"}]
    except Exception as e:
        print(f"[WATCHER] shop search fallback err: {e}")
    return []


def init_baseline() -> None:
    watch = json.load(open(WATCH_PATH, "r", encoding="utf-8"))
    now = int(time.time())
    changed = False
    for ch, info in watch.items():
        if not info.get("alert_since_ts"):
            info["alert_since_ts"] = now
            changed = True
    if changed:
        with open(WATCH_PATH, "w", encoding="utf-8") as f:
            json.dump(watch, f, ensure_ascii=False, indent=2)
    print(f"[WATCHER] Started 24/7 0-token monitor for {len(watch)} channels: {list(watch.keys())} (since={time.strftime('%d/%m/%Y %H:%M', time.localtime(now))})")
    sys.stdout.flush()


def ytdlp_fallback_videos(ch: str, limit: int = 6) -> list[dict]:
    import subprocess
    try:
        p = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--flat-playlist", "--playlist-end", str(limit), "--dump-single-json", "--no-warnings", f"https://www.tiktok.com/@{ch}"],
            capture_output=True, text=True, timeout=40
        )
        if p.returncode != 0 or not p.stdout.strip():
            return []
        entries = (json.loads(p.stdout) or {}).get("entries") or []
        out = []
        for e in entries:
            vid = str(e.get("id") or "").strip()
            if vid:
                out.append({
                    "aweme_id": vid,
                    "create_time": int(e.get("timestamp") or 0),
                    "desc": str(e.get("title") or e.get("description") or "").strip(),
                    "stats": {"play_count": int(e.get("view_count") or 0)},
                    "anchors": [],
                })
        return out
    except Exception:
        return []


def check_once() -> None:
    if not os.path.exists(WATCH_PATH):
        return
    watch = json.load(open(WATCH_PATH, "r", encoding="utf-8"))
    global_alerted = load_global_alerted()
    filmed_ids = load_filmed_ids()
    now = int(time.time())
    updated = False
    global_changed = False

    # Collect unique newly discovered product links across ALL channels in this cycle.
    # Dedup strictly by exact product_id (= same product + same shop -> report ONCE only).
    # Same product type from a DIFFERENT shop has a different product_id -> STILL reported!
    cycle_unique_prods: list[dict] = []
    cycle_seen_pids: set[str] = set()

    for idx, (ch, info) in enumerate(list(watch.items())):
        if idx > 0:
            time.sleep(3.5)
        seen = set(str(x) for x in (info.get("seen_aweme_ids") or []))
        since_ts = int(info.get("alert_since_ts") or info.get("created_at") or now)
        used_ytdlp = False
        try:
            resp = CHOCODE.get_creator_videos(ch, limit=8)
            vids = _extract_aweme_list(resp)
            vids.sort(key=lambda x: int(x.get("create_time") or 0), reverse=True)
        except Exception as e:
            print(f"[WATCHER] @{ch} ChoCode err ({e}), falling back to yt-dlp...")
            sys.stdout.flush()
            vids = ytdlp_fallback_videos(ch, limit=6)
            used_ytdlp = True
            if not vids:
                continue

        info["last_checked_at"] = now
        updated = True
        fresh_alerts = []
        for v in vids:
            aid = str(v.get("aweme_id") or v.get("id") or "").strip()
            ct = int(v.get("create_time") or 0)
            if not aid or aid in seen:
                continue
            # Always record seen so we don't re-process, but ONLY alert if posted >= alert_since_ts (blocks old pinned posts!)
            seen.add(aid)
            if ct >= since_ts:
                fresh_alerts.append(v)

        seen_pids_ch = dict(info.get("alerted_pids") or {})

        if fresh_alerts:
            fresh_alerts.sort(key=lambda x: int(x.get("create_time") or 0))
            for nv in fresh_alerts:
                ct = int(nv.get("create_time") or 0)
                dt = time.strftime("%d/%m %H:%M", time.localtime(ct)) if ct > 0 else ""
                aid_s = str(nv.get("aweme_id") or "")
                prods = resolve_product_via_tiktok_html(ch, aid_s) if used_ytdlp else resolve_product_for_video(nv)
                if used_ytdlp:
                    time.sleep(0.8)
                for p in prods:
                    pid = str(p["product_id"]).strip()
                    # STRICT PRODUCT_ID DEDUP: same product + same shop (= exact same product_id) is reported ONCE only;
                    # same product type from a DIFFERENT shop has a different product_id so it is STILL reported!
                    if not pid or pid in global_alerted or pid in seen_pids_ch or pid in cycle_seen_pids:
                        continue
                    sold_n, sold_str, price_str = fetch_sold_and_price(pid)
                    sold_disp = f"{sold_n:,} đã bán" if sold_n is not None else (sold_str or "Chưa rõ lượt bán")
                    cycle_seen_pids.add(pid)
                    seen_pids_ch[pid] = now
                    global_alerted[pid] = {"ts": now, "channel": ch, "title": p.get("title", "")[:100]}
                    global_changed = True
                    cycle_unique_prods.append({
                        "product_id": pid,
                        "title": p.get("title", "")[:100],
                        "shop_url": p["shop_url"],
                        "channel": ch,
                        "dt": dt,
                        "sold_disp": sold_disp,
                        "_sold_n": sold_n,
                        "price": price_str,
                    })

            newest = fresh_alerts[-1]
            info["latest_aweme_id"] = str(newest.get("aweme_id") or newest.get("id") or "")
            info["latest_create_time"] = int(newest.get("create_time") or 0)
            info["latest_desc"] = str(newest.get("desc") or "").replace("\n", " ").strip()[:100]

        info["alerted_pids"] = seen_pids_ch
        # Keep most recent 60 seen IDs
        info["seen_aweme_ids"] = list(seen)[-60:]

    if cycle_unique_prods:
        # Sort by sold descending (unknown sold at bottom) and report LINKS ONLY per owner instruction (2165)
        cycle_unique_prods.sort(key=lambda p: (p.get("_sold_n") is not None, p.get("_sold_n") or -1), reverse=True)
        n_links = len(cycle_unique_prods)
        start_stt = next_daily_start_index(n_links)
        blocks = [f"{i}. @{p['channel']} | {p['sold_disp']} — {p['shop_url']}" for i, p in enumerate(cycle_unique_prods, start_stt)]
        cur_chunk: list[str] = []
        for blk in blocks:
            if sum(len(x) + 1 for x in cur_chunk) + len(blk) > 3800:
                send_tg_retry("\n".join(cur_chunk))
                cur_chunk = [blk]
            else:
                cur_chunk.append(blk)
        if cur_chunk:
            send_tg_retry("\n".join(cur_chunk))
        print(f"[WATCHER] ALERTED {n_links} unique product link(s) [links-only]")
        sys.stdout.flush()

    if updated:
        with open(WATCH_PATH, "w", encoding="utf-8") as f:
            json.dump(watch, f, ensure_ascii=False, indent=2)
    if global_changed:
        save_global_alerted(global_alerted)


if __name__ == "__main__":
    init_baseline()
    while True:
        time.sleep(CHECK_INTERVAL_SEC)
        try:
            check_once()
        except Exception as e:
            print(f"[WATCHER] Loop err: {e}")
            sys.stdout.flush()
