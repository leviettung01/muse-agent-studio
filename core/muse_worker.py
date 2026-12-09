import base64
import hashlib
import hmac
import json
import mimetypes
import os
import pathlib
import re
import shutil
import socket
import struct
import subprocess
import threading
import time
import urllib.parse
import uuid
from typing import Any

import requests
import websocket

from .config import (
    MEDIA_DIR,
    PROFILES_DIR,
    find_chrome,
    load_settings,
    push_log,
)
from .proxy_forwarder import FORWARDER_MGR, check_proxy_health, parse_proxy_line, proxy_url
from .store import ESSENTIAL_COOKIES, STORE

UA_CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
)


class MuseAuthError(RuntimeError):
    pass


class MuseQuotaError(RuntimeError):
    pass


class MuseGenerationError(RuntimeError):
    pass


class MuseRefusalError(MuseGenerationError):
    """Raised immediately when Muse's agent declines to generate media (text-only reply)."""

    def __init__(self, message: str, account_id: str = "") -> None:
        super().__init__(message)
        self.account_id = account_id


# ---------------- TOTP & Multi-provider OTP ----------------
def get_totp(secret: str) -> str:
    clean = re.sub(r"\s+", "", secret or "").upper()
    if not clean:
        return ""
    pad = len(clean) % 8
    if pad:
        clean += "=" * (8 - pad)
    key = base64.b32decode(clean)
    counter = int(time.time()) // 30
    h = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    off = h[19] & 0x0F
    code = (struct.unpack(">I", h[off : off + 4])[0] & 0x7FFFFFFF) % 1000000
    return f"{code:06d}"


def _fetch_otp_from_mail_providers(email: str, max_wait: int = 55, ignore_ids: set[str] | None = None) -> str:
    """Poll luuvan.site / tuan89.site / fviainboxes.com for 6-digit login OTP."""
    ignore_ids = ignore_ids or set()
    st = load_settings()
    luuvan_key = st.get("luuvan_api_key") or ""
    encoded = urllib.parse.quote(email.strip())
    domain = email.split("@", 1)[1].lower().strip() if "@" in email else ""
    deadline = time.time() + max_wait

    def _extract_code(text: str) -> str:
        m = re.search(r"\b(\d{6})\b", text or "")
        return m.group(1) if m else ""

    while time.time() < deadline:
        # 1. luuvan.site
        if any(k in domain for k in ("luuvan", "animee", "vibecoder", "n0ai", "locpnv", "lhuniverse", "chotroi")):
            try:
                r = requests.get(f"https://luuvan.site/api/public/inbox?address={encoded}", timeout=7)
                msgs = r.json().get("messages", []) if r.status_code == 200 else []
                if not msgs and luuvan_key:
                    rb = requests.get(
                        f"https://luuvan.site/mailboxes/{encoded}/messages",
                        headers={"Authorization": f"Bearer {luuvan_key}"},
                        timeout=7,
                    )
                    msgs = rb.json().get("messages", []) if rb.status_code == 200 else []
                for m in msgs:
                    mid = str(m.get("id", ""))
                    if mid in ignore_ids:
                        continue
                    code = _extract_code(m.get("subject", ""))
                    if code:
                        return code
                    if mid:
                        rd = requests.get(f"https://luuvan.site/api/public/messages/{mid}?address={encoded}", timeout=7)
                        if rd.status_code == 200:
                            md = rd.json().get("message", {})
                            code = _extract_code((md.get("text") or "") + " " + (md.get("html") or ""))
                            if code:
                                return code
            except Exception:
                pass
        # 2. tuan89.site
        try:
            r = requests.get(f"https://tuan89.site/api/temp-mail/inbox?email={encoded}", timeout=7)
            if r.status_code == 200 and r.json().get("success"):
                for m in r.json().get("messages", []):
                    mid = str(m.get("id", ""))
                    if mid in ignore_ids:
                        continue
                    if m.get("otp_code"):
                        return str(m["otp_code"]).strip()
                    code = _extract_code(m.get("subject", ""))
                    if code:
                        return code
                    if mid:
                        rd = requests.get(f"https://tuan89.site/api/temp-mail/message?id={mid}&email={encoded}", timeout=7)
                        if rd.status_code == 200:
                            code = _extract_code(json.dumps(rd.json(), ensure_ascii=False))
                            if code:
                                return code
        except Exception:
            pass
        # 3. fviainboxes.com
        try:
            user, dom = email.split("@", 1)
            r = requests.get(f"https://fviainboxes.com/api/v1/messages?username={urllib.parse.quote(user)}&domain={urllib.parse.quote(dom)}", timeout=7)
            if r.status_code == 200:
                for m in r.json().get("result", []) or []:
                    mid = str(m.get("id", ""))
                    if mid in ignore_ids:
                        continue
                    code = _extract_code((m.get("subject") or "") + " " + (m.get("body") or ""))
                    if code:
                        return code
        except Exception:
            pass
        time.sleep(2.5)
    raise TimeoutError(f"Hết thời gian chờ mã OTP cho {email}")


# ---------------- Minimal CDP Client ----------------
def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class CDPClient:
    def __init__(self, ws_url: str, timeout: float = 120.0):
        self.ws = websocket.create_connection(ws_url, timeout=timeout, suppress_origin=True)
        self._seq = 0
        self._lock = threading.Lock()

    def send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            self._seq += 1
            cid = self._seq
            self.ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
            while True:
                raw = self.ws.recv()
                msg = json.loads(raw)
                if msg.get("id") == cid:
                    if "error" in msg:
                        raise RuntimeError(f"CDP {method} error: {msg['error']}")
                    return msg.get("result", {})

    def js(self, expr: str, await_promise: bool = False) -> Any:
        res = self.send(
            "Runtime.evaluate",
            {
                "expression": expr,
                "returnByValue": True,
                "awaitPromise": await_promise,
            },
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS error: {res['exceptionDetails']}")
        return (res.get("result") or {}).get("value")

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass


# ---------------- HTTP Keepalive (muse.ai/api/session + wake) ----------------
def renew_session_http(
    cookies: dict[str, str],
    expires: dict[str, int] | None = None,
    proxy_raw: str = "",
    wake_vm: bool = True,
) -> dict[str, Any]:
    cur_cookies = dict(cookies or {})
    cur_exp = dict(expires or {})
    headers = {
        "User-Agent": UA_CHROME,
        "Origin": "https://muse.ai",
        "Referer": "https://muse.ai/thread/new",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
        "Cookie": "; ".join(f"{k}={v}" for k, v in cur_cookies.items() if v),
    }
    proxies = None
    if proxy_raw:
        pitem = parse_proxy_line(proxy_raw)
        if pitem:
            pu = proxy_url(pitem)
            proxies = {"http": pu, "https": pu}

    try:
        r = requests.get("https://muse.ai/api/session", headers=headers, proxies=proxies, timeout=14, allow_redirects=False)
    except requests.RequestException as exc:
        raise MuseGenerationError(f"Lỗi mạng/proxy khi gọi /api/session ({type(exc).__name__})") from None

    if r.status_code == 401:
        raise MuseAuthError("HTTP 401 — Cookie đã hết hạn hoặc bị thu hồi.")
    if r.status_code == 403:
        raise MuseGenerationError("HTTP 403 — Bị chặn vùng/IP proxy (KHÔNG xóa cookie, hãy đổi proxy US/CA).")
    if r.status_code != 200:
        raise MuseGenerationError(f"HTTP {r.status_code} từ /api/session — thử lại sau.")

    try:
        sj = r.json()
    except ValueError:
        raise MuseGenerationError("/api/session trả về dữ liệu không phải JSON.") from None

    if not isinstance(sj, dict) or sj.get("status") != "assigned":
        raise MuseGenerationError(f"/api/session status={sj.get('status') if isinstance(sj, dict) else 'unknown'} (chưa assigned).")

    for c in r.cookies:
        if c.value:
            cur_cookies[c.name] = c.value
        if c.expires:
            cur_exp[c.name] = int(float(c.expires))

    vm_id = sj.get("vm_id")
    vm_state = sj.get("vm_state") or "RUNNING"
    wake_ok = False
    if wake_vm and vm_id and vm_state != "DISABLED":
        try:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cur_cookies.items() if v)
            rw = requests.post(
                "https://muse.ai/api/hatch/vm/wake",
                headers=headers,
                proxies=proxies,
                json={"vm_id": vm_id, "retry_count": 0, "connect_attempt_id": str(uuid.uuid4())},
                timeout=10,
            )
            wake_ok = rw.status_code == 200
        except Exception:
            pass

    return {
        "ok": True,
        "status": sj.get("status"),
        "vm_id": vm_id,
        "vm_state": vm_state,
        "wake_ok": wake_ok,
        "cookies": cur_cookies,
        "cookies_exp": cur_exp,
    }


# ---------------- Isolated Chrome per Account (multi_profile_cdp) ----------------
_ATT_JS = r"""
(function(){
  var list = [], seen = new Set();
  function addEl(el, tid){
    if(!el || seen.has(el)) return;
    seen.add(el);
    if(el.closest('form, [class*=chat-user-bubble], [class*="group/msg"]')) return;
    var v = el.querySelector('video') || (el.tagName === 'VIDEO' ? el : null);
    var img = el.querySelector('img') || (el.tagName === 'IMG' ? el : null);
    var isVid = (tid || '').includes('video') || !!v;
    var primary = isVid ? (v || img) : (img || v);
    var src = primary ? (primary.currentSrc || primary.src || '') : '';
    if(src && !seen.has(src)){
      seen.add(src);
      list.push({
        tid: tid || el.getAttribute('data-testid') || (isVid ? 'video' : 'image'),
        hasVideo: !!v,
        hasImg: !!img,
        src: src,
        vSrc: v ? (v.currentSrc || v.src || '') : '',
        iSrc: img ? (img.currentSrc || img.src || '') : '',
        w: primary ? (primary.videoWidth || primary.naturalWidth || 0) : 0,
        h: primary ? (primary.videoHeight || primary.naturalHeight || 0) : 0
      });
    }
  }
  document.querySelectorAll('[data-testid^="hatch-chat-attachment-presentation-"]').forEach(function(a){
    addEl(a, a.getAttribute('data-testid'));
  });
  document.querySelectorAll('div[class*="hatch-agent-bubble-bg"] img, div[class*="hatch-agent-bubble-bg"] video').forEach(function(m){
    var s = m.currentSrc || m.src || '';
    if(s && !s.includes('avatar') && !s.includes('emoji')) addEl(m.parentElement || m, 'agent-media');
  });
  return JSON.stringify(list);
})()
"""


class AccountChromeWorker:
    """Dedicated isolated Chrome process for one Muse account with its own profile & proxy tunnel."""

    def __init__(self, account_id: str, proxy_raw: str = "", headless: bool = True):
        self.account_id = account_id
        self.proxy_raw = proxy_raw
        self.headless = headless
        self.cdp_port = 0
        self.proc: subprocess.Popen | None = None
        self.profile_dir = PROFILES_DIR / f"acc_{account_id}"
        self._lock = threading.Lock()
        self.last_used = time.time()

    def ensure_running(self) -> int:
        with self._lock:
            self.last_used = time.time()
            if self.proc and self.proc.poll() is None and self.cdp_port:
                try:
                    if requests.get(f"http://127.0.0.1:{self.cdp_port}/json/version", timeout=2).status_code == 200:
                        return self.cdp_port
                except Exception:
                    pass
            # Reuse an already-live Chrome attached to this profile dir (e.g. after server restart)
            dap = self.profile_dir / "DevToolsActivePort"
            if dap.is_file():
                try:
                    p_str = dap.read_text(encoding="utf-8", errors="ignore").splitlines()[0].strip()
                    if p_str.isdigit():
                        p_num = int(p_str)
                        if requests.get(f"http://127.0.0.1:{p_num}/json/version", timeout=1.5).status_code == 200:
                            self.cdp_port = p_num
                            return self.cdp_port
                except Exception:
                    pass
            # Clean up any orphaned Chrome holding this exact profile directory lock
            if os.name == "nt":
                try:
                    tag = f"acc_{self.account_id}"
                    subprocess.run(
                        [
                            "powershell", "-NoProfile", "-Command",
                            f"Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
                            f"Where-Object {{ $_.CommandLine -like '*{tag}*' }} | "
                            f"ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}",
                        ],
                        capture_output=True,
                        timeout=8,
                    )
                    time.sleep(0.4)
                except Exception:
                    pass
            chrome = find_chrome()
            if not chrome:
                raise MuseGenerationError("Không tìm thấy trình duyệt Chrome/Edge trên máy.")
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            for lk in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
                lp = self.profile_dir / lk
                if lp.exists():
                    try:
                        lp.unlink()
                    except Exception:
                        pass
            self.cdp_port = _pick_free_port()
            args = [
                chrome,
                f"--remote-debugging-port={self.cdp_port}",
                "--remote-allow-origins=*",
                f"--user-data-dir={self.profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--autoplay-policy=no-user-gesture-required",
                "--window-size=1440,2200",
            ]
            if self.headless:
                args.append("--headless=new")
            if self.proxy_raw:
                pserver = FORWARDER_MGR.ensure_for_raw(self.proxy_raw)
                if pserver:
                    args.append(f"--proxy-server={pserver}")
            args.append("about:blank")
            self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(45):
                try:
                    r = requests.get(f"http://127.0.0.1:{self.cdp_port}/json/version", timeout=1.5)
                    if r.status_code == 200:
                        return self.cdp_port
                except Exception:
                    time.sleep(0.4)
            raise MuseGenerationError(f"Không khởi động được Chrome profile cho tài khoản {self.account_id}")

    def stop(self) -> None:
        with self._lock:
            if self.proc and self.proc.poll() is None:
                try:
                    self.proc.terminate()
                    self.proc.wait(timeout=5)
                except Exception:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
            self.proc = None
            self.cdp_port = 0

    def _open_tab(self) -> tuple[CDPClient, str]:
        port = self.ensure_running()
        tab = requests.put(f"http://127.0.0.1:{port}/json/new?about:blank", timeout=10).json()
        page = CDPClient(tab["webSocketDebuggerUrl"], timeout=180.0)
        page.send("Network.enable")
        page.send("Page.enable")
        page.send("Runtime.enable")
        page.send("DOM.enable")
        return page, str(tab.get("id") or "")

    def _close_tab(self, page: CDPClient | None, tab_id: str) -> None:
        if page:
            page.close()
        if tab_id and self.cdp_port:
            try:
                requests.get(f"http://127.0.0.1:{self.cdp_port}/json/close/{tab_id}", timeout=3)
            except Exception:
                pass

    def generate_media(
        self,
        cookies: dict[str, str],
        cookies_exp: dict[str, int],
        prompt: str,
        expect: str,
        ref_images: list[str] | None = None,
        timeout: int = 360,
        stop_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        page: CDPClient | None = None
        tab_id = ""
        try:
            page, tab_id = self._open_tab()
            now = time.time()
            for name, value in (cookies or {}).items():
                if not value:
                    continue
                exp = (cookies_exp or {}).get(name)
                exp_val = float(exp) if exp and float(exp) > now + 3600 else (now + 7 * 86400)
                if name.startswith("__Host-"):
                    try:
                        page.send(
                            "Network.setCookie",
                            {"name": name, "value": value, "url": "https://muse.ai/", "path": "/", "secure": True, "expires": exp_val},
                        )
                    except Exception:
                        pass
                    continue
                for dom in (".muse.ai", "muse.ai"):
                    try:
                        page.send(
                            "Network.setCookie",
                            {"name": name, "value": value, "domain": dom, "path": "/", "secure": True, "expires": exp_val},
                        )
                    except Exception:
                        pass

            page.send("Page.navigate", {"url": "https://muse.ai/thread/new"})
            # Wait for composer textarea + file input AND Muse VM finished warming up ("Connected")!
            nav_t0 = time.time()
            ready_deadline = nav_t0 + 90.0
            while time.time() < ready_deadline:
                if stop_event and stop_event.is_set():
                    raise MuseGenerationError("Tác vụ đã bị dừng.")
                url_now = str(page.js("location.href") or "")
                if "/login" in url_now or "/signin" in url_now:
                    raise MuseAuthError("Trang chuyển hướng về /login — phiên Muse hết hạn.")
                st_ready = json.loads(
                    page.js(
                        """(function(){
                          var txt = (document.body ? document.body.innerText : '') || '';
                          var hasTa = !!document.querySelector('textarea');
                          var hasFi = !!document.querySelector('input[type="file"]');
                          var warming = /warming up|connecting\\.\\.\\./i.test(txt);
                          var connected = /connected|已连接/i.test(txt);
                          return JSON.stringify({hasTa: hasTa, hasFi: hasFi, warming: warming, connected: connected});
                        })()"""
                    )
                    or "{}"
                )
                elapsed_nav = time.time() - nav_t0
                if st_ready.get("hasTa") and st_ready.get("hasFi") and (st_ready.get("connected") or (elapsed_nav > 28.0 and not st_ready.get("warming"))):
                    time.sleep(1.8)
                    break
                time.sleep(0.8)
            else:
                raise MuseGenerationError("Không tải được hoặc VM chưa kết nối tại muse.ai/thread/new.")

            # Attach reference images natively via CDP DOM.setFileInputFiles (retry up to 3 times on React remount)
            local_files: list[str] = []
            temp_files: list[pathlib.Path] = []
            for idx_ref, img in enumerate(ref_images or [], 1):
                if not img:
                    continue
                if os.path.isfile(img):
                    local_files.append(os.path.abspath(img))
                elif isinstance(img, str) and img.startswith("data:"):
                    head, b64 = img.split(",", 1)
                    ext = ".png" if "png" in head else ".jpg"
                    tf = MEDIA_DIR / f"_tmp_ref_{uuid.uuid4().hex[:8]}_{idx_ref}{ext}"
                    tf.write_bytes(base64.b64decode(b64))
                    local_files.append(str(tf.resolve()))
                    temp_files.append(tf)

            if local_files:
                expected_n = len(local_files)
                attached_n = 0
                for _up_try in range(3):
                    try:
                        doc = page.send("DOM.getDocument", {"depth": -1})
                        root_id = doc["root"]["nodeId"]
                        nodes = page.send("DOM.querySelectorAll", {"nodeId": root_id, "selector": 'input[type="file"]'})
                        nids = (nodes or {}).get("nodeIds") or []
                        if not nids:
                            time.sleep(1.0)
                            continue
                        page.send("DOM.setFileInputFiles", {"nodeId": int(nids[-1]), "files": local_files})
                    except Exception:
                        time.sleep(1.0)
                        continue

                    up_dead = time.time() + 14.0
                    while time.time() < up_dead:
                        attached_n = int(
                            page.js(
                                """(function(){
                                  return Array.from(document.querySelectorAll('button[aria-label]')).filter(function(b){
                                    return /remove\\s*attachment|移除附件|删除附件/i.test(b.getAttribute('aria-label')||'');
                                  }).length;
                                })()"""
                            )
                            or 0
                        )
                        if attached_n >= expected_n:
                            break
                        time.sleep(0.4)
                    if attached_n >= expected_n:
                        break
                    time.sleep(2.5)
                if attached_n < expected_n:
                    raise MuseGenerationError(f"Xác nhận tải ảnh tham chiếu thất bại ({attached_n}/{expected_n} ảnh).")
                time.sleep(1.2)
            for tf in temp_files:
                tf.unlink(missing_ok=True)

            baseline_atts = json.loads(page.js(_ATT_JS) or "[]")
            baseline_srcs = {a.get(k) for a in baseline_atts for k in ("src", "vSrc", "iSrc") if a.get(k)}

            # Set prompt via React prototype setter + click send
            setter_js = (
                """(function(t){
                  var ta = document.querySelector('textarea');
                  if(!ta) return 0;
                  ta.focus();
                  var s = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
                  s.call(ta, t);
                  ta.dispatchEvent(new Event('input', {bubbles:true}));
                  ta.dispatchEvent(new Event('change', {bubbles:true}));
                  return (ta.value||'').length;
                })(%s)"""
                % json.dumps(prompt)
            )
            if not (page.js(setter_js) or 0):
                raise MuseGenerationError("Không thể điền prompt vào textarea Muse.")

            sent = False
            for _ in range(100):
                st_btn = page.js(
                    """(function(){
                      var b = [...document.querySelectorAll('button,[role=button]')]
                        .filter(function(x){return x.offsetParent!==null;})
                        .find(function(x){return /send|发送/i.test((x.getAttribute('aria-label')||'')+' '+(x.getAttribute('data-testid')||''));});
                      if(!b) return 'none';
                      if(b.disabled) return 'disabled';
                      b.click();
                      return 'clicked';
                    })()"""
                )
                if st_btn == "clicked":
                    sent = True
                    break
                time.sleep(0.2)
            if not sent:
                page.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})
                page.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})

            # Poll for new attachment strictly matching modality (no image poster spoofing for video!)
            deadline = time.time() + timeout
            matched: dict[str, Any] | None = None
            t0 = time.time()
            last_agent_txt = ""
            txt_stable_ticks = 0
            while time.time() < deadline:
                if stop_event and stop_event.is_set():
                    raise MuseGenerationError("Tác vụ đã bị dừng.")
                time.sleep(1.0)
                page.js(
                    "(function(){var els=[...document.querySelectorAll('*')].filter(e=>{var s=getComputedStyle(e);return (s.overflowY==='auto'||s.overflowY==='scroll')&&e.scrollHeight>e.clientHeight+100;});"
                    "els.sort((a,b)=>b.scrollHeight-a.scrollHeight);if(els[0])els[0].scrollTop=els[0].scrollHeight;})()"
                )
                atts = json.loads(page.js(_ATT_JS) or "[]")
                for a in reversed(atts):
                    tid = (a.get("tid") or "").lower()
                    src = a.get("src") or ""
                    v_src = a.get("vSrc") or ""
                    if expect == "video":
                        is_vid = bool(a.get("hasVideo")) or bool(v_src) or src.endswith((".mp4", ".webm", ".mov"))
                        if not is_vid:
                            continue
                        chk = v_src or (src if src.endswith((".mp4", ".webm", ".mov")) else "")
                    else:
                        if a.get("hasVideo") or src.endswith((".mp4", ".webm", ".mov")):
                            continue
                        chk = src
                    if chk and chk not in baseline_srcs:
                        matched = {**a, "selected_src": chk}
                        break
                if matched:
                    break
                st_info = json.loads(
                    page.js(
                        """(function(){
                          var bs = [].slice.call(document.querySelectorAll('div[class*="hatch-chat-groupable-bubble"]'))
                            .filter(function(b){return /hatch-agent-bubble-bg/.test(b.className||'');});
                          var lastTxt = bs.length ? (bs[bs.length-1].innerText||'').trim() : '';
                          var hasStop = !!(document.querySelector('[data-testid="hatch-composer-stop-button"]')
                            || document.querySelector('button[aria-label*="Stop" i]')
                            || document.querySelector('button[aria-label*="停止"]'));
                          var tail = document.body ? (document.body.innerText||'').slice(-700) : '';
                          return JSON.stringify({cnt: bs.length, txt: lastTxt, stop: hasStop, tail: tail});
                        })()"""
                    )
                    or "{}"
                )
                tail = st_info.get("tail") or ""
                if re.search(r"out of credits|token limit|额度不足|积分不足|达到上限", tail, re.I):
                    raise MuseQuotaError("Tài khoản Muse đã hết hạn mức (token limit / out of credits).")
                if time.time() - t0 > 60 and re.search(r"Still sending|Delivery not confirmed", tail, re.I):
                    raise MuseGenerationError("Tin nhắn không gửi được lên VM Muse (Still sending).")
                cur_txt = st_info.get("txt") or ""
                has_stop = bool(st_info.get("stop"))
                if cur_txt and not has_stop and not re.search(r"\.(?:webp|png|jpe?g|mp4|webm)|generating|creating|rendering|imagine_media", cur_txt, re.I):
                    if cur_txt == last_agent_txt:
                        txt_stable_ticks += 1
                    else:
                        last_agent_txt, txt_stable_ticks = cur_txt, 0
                    # Fast 2-second refusal detection when Muse explicitly declines video generation
                    is_explicit_refusal = bool(
                        re.search(
                            r"I\s+(?:can't|couldn't|cannot|wasn't\s+able\s+to)\s+(?:generate|make|create)|different\s+direction|neutral\s+naming\s+only|product-only\s+showcase|clean\s+still\s+(?:image|portrait)|quiet,\s*text-free|spoken\s+claims?",
                            cur_txt,
                            re.I,
                        )
                    )
                    if (is_explicit_refusal and txt_stable_ticks >= 2 and (time.time() - t0) > 4) or (
                        txt_stable_ticks >= 8 and (time.time() - t0) > 12
                    ):
                        raise MuseRefusalError(f"Muse chỉ trả lời văn bản (không xuất {expect}): {cur_txt[:150]}", account_id=self.account_id)
                else:
                    txt_stable_ticks = 0

            if not matched:
                raise MuseGenerationError(f"Hết thời gian chờ ({timeout}s) tạo {expect} trên Muse.")

            # Extract binary bytes via fetch() inside page context
            ext_js = (
                """(async function(u){
                  try{
                    var r = await fetch(u);
                    if(!r.ok) return JSON.stringify({ok:false, err:'http-'+r.status});
                    var b = await r.blob();
                    var ab = await b.arrayBuffer();
                    var bytes = new Uint8Array(ab);
                    var s = '';
                    for(var i=0;i<bytes.length;i+=65536){
                      s += String.fromCharCode.apply(null, bytes.subarray(i, i+65536));
                    }
                    return JSON.stringify({ok:true, mime:b.type||'', size:b.size, b64:btoa(s)});
                  }catch(e){return JSON.stringify({ok:false, err:String(e)});}
                })(%s)"""
                % json.dumps(matched["selected_src"])
            )
            dl = json.loads(page.js(ext_js, await_promise=True) or "{}")
            if not dl.get("ok") or not dl.get("b64"):
                raise MuseGenerationError(f"Không tải được dữ liệu media từ Muse: {dl.get('err')}")
            raw_bytes = base64.b64decode(dl["b64"])
            mime = dl.get("mime") or ("video/mp4" if expect == "video" else "image/png")
            if expect == "video":
                if "image/" in mime:
                    raise MuseGenerationError(f"Từ chối ảnh bìa ({mime}) giả dạng video.")
                ext = ".mp4" if "mp4" in mime else (".webm" if "webm" in mime else ".mp4")
                sub_dir = MEDIA_DIR / "scenes"
            else:
                ext = ".jpg" if "jpeg" in mime else (".webp" if "webp" in mime else ".png")
                sub_dir = MEDIA_DIR / "anchors"
            sub_dir.mkdir(parents=True, exist_ok=True)
            out_path = sub_dir / f"{uuid.uuid4().hex}{ext}"
            out_path.write_bytes(raw_bytes)
            return {
                "path": str(out_path),
                "mime": mime,
                "size": len(raw_bytes),
                "account_id": self.account_id,
                "backend": "multi_profile_cdp",
            }
        finally:
            self._close_tab(page, tab_id)


# ---------------- Multi-Account Pool & Unified Muse Worker ----------------
class MuseWorkerPool:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._slot_cond = threading.Condition(self._lock)
        self._active_per_acc: dict[str, int] = {}
        self._acc_refusal_score: dict[str, int] = {}
        self._workers: dict[str, AccountChromeWorker] = {}
        self._manual_browsers: dict[str, dict[str, Any]] = {}
        self._keepalive_thread: threading.Thread | None = None
        self._stop_bg = threading.Event()
        self._global_sem = threading.Semaphore(max(15, int(load_settings().get("global_max_concurrency") or 15)))
        self.keepalive_state: dict[str, Any] = {"running": False, "last_run": 0, "last_summary": None}

    def start_background_daemons(self) -> None:
        if self._keepalive_thread and self._keepalive_thread.is_alive():
            return
        self._stop_bg.clear()
        self._keepalive_thread = threading.Thread(target=self._bg_loop, daemon=True)
        self._keepalive_thread.start()

    def stop_background_daemons(self) -> None:
        self._stop_bg.set()
        with self._lock:
            for w in list(self._workers.values()):
                w.stop()
            self._workers.clear()

    def _bg_loop(self) -> None:
        time.sleep(8)
        while not self._stop_bg.is_set():
            st = load_settings()
            interval = max(180, int(st.get("keepalive_interval_sec") or 900))
            try:
                if STORE.list_accounts():
                    self.keepalive_all(force=False)
            except Exception:
                pass
            # Close idle account Chrome workers (> 10 minutes)
            now = time.time()
            with self._lock:
                for aid, w in list(self._workers.items()):
                    if self._active_per_acc.get(aid, 0) == 0 and (now - w.last_used) > 600:
                        w.stop()
                        del self._workers[aid]
            self._stop_bg.wait(interval)

    def active_slots_total(self) -> int:
        with self._lock:
            return sum(self._active_per_acc.values())

    def muse2api_healthy(self) -> bool:
        now = time.time()
        cached_ts = getattr(self, "_m2a_health_ts", 0.0)
        if now - cached_ts < 15.0:
            return bool(getattr(self, "_m2a_health_ok", False))
        st = load_settings()
        base = (st.get("muse2api_base") or "http://127.0.0.1:18610").rstrip("/")
        ok = False
        if base:
            try:
                r = requests.get(f"{base}/readyz", timeout=0.6)
                ok = r.status_code == 200
            except Exception:
                ok = False
        self._m2a_health_ts = now
        self._m2a_health_ok = ok
        return ok

    def resolve_backend(self) -> str:
        st = load_settings()
        mode = str(st.get("execution_backend") or "auto")
        if mode == "muse2api":
            return "muse2api"
        if mode == "multi_profile_cdp":
            return "multi_profile_cdp"
        return "muse2api" if self.muse2api_healthy() else "multi_profile_cdp"

    def _acquire_account(
        self,
        kind: str,
        exclude_ids: set[str] | None = None,
        wait_timeout: float = 900.0,
        stop_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        exclude_ids = exclude_ids or set()
        deadline = time.time() + wait_timeout
        with self._slot_cond:
            while True:
                if stop_event and stop_event.is_set():
                    raise MuseGenerationError("Tác vụ đã bị dừng khi chờ slot tài khoản.")
                now = int(time.time())
                viable = []
                ready = []
                for a in STORE.list_accounts(include_secrets=True):
                    if a["id"] in exclude_ids:
                        continue
                    if not a["enabled"] or a["ok"] is False or not a["has_session"]:
                        continue
                    viable.append(a)
                    if a.get("vid_rest_until") and int(a["vid_rest_until"]) > now:
                        continue
                    cap = int(a.get("vid_threads") if kind == "video" else a.get("img_threads")) or 3
                    busy = self._active_per_acc.get(a["id"], 0)
                    if busy >= cap:
                        continue
                    ref_pen = int(self._acc_refusal_score.get(a["id"], 0))
                    ready.append((busy, ref_pen, float(a.get("last_used") or 0), a))
                if not viable:
                    raise MuseGenerationError("Không còn tài khoản Muse sống khả dụng. Hãy kiểm tra/nạp thêm tài khoản.")
                if ready:
                    ready.sort(key=lambda x: (x[0], x[1], x[2]))
                    chosen = ready[0][3]
                    self._active_per_acc[chosen["id"]] = self._active_per_acc.get(chosen["id"], 0) + 1
                    STORE.patch_account(chosen["id"], {"last_used": time.time(), "use_count": int(chosen.get("use_count") or 0) + 1})
                    return chosen
                if time.time() >= deadline:
                    raise MuseGenerationError("Hết thời gian chờ slot tài khoản Muse rảnh.")
                self._slot_cond.wait(timeout=2.0)

    def _release_account(self, aid: str) -> None:
        with self._slot_cond:
            cur = self._active_per_acc.get(aid, 0)
            if cur <= 1:
                self._active_per_acc.pop(aid, None)
            else:
                self._active_per_acc[aid] = cur - 1
            self._slot_cond.notify_all()

    def _generate_via_muse2api(
        self,
        expect: str,
        prompt: str,
        ref_images: list[str] | None = None,
        aspect_ratio: str = "9:16",
        duration: int = 10,
        timeout: int = 420,
        stop_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        st = load_settings()
        base = (st.get("muse2api_base") or "http://127.0.0.1:18610").rstrip("/")
        key = st.get("muse2api_key") or ""
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

        encoded_refs: list[str] = []
        for p in ref_images or []:
            if p and os.path.isfile(p):
                mime = mimetypes.guess_type(p)[0] or "image/jpeg"
                b64 = base64.b64encode(pathlib.Path(p).read_bytes()).decode("ascii")
                encoded_refs.append(f"data:{mime};base64,{b64}")
            elif isinstance(p, str) and (p.startswith("http") or p.startswith("data:")):
                encoded_refs.append(p)

        if expect == "image":
            payload: dict[str, Any] = {
                "model": "muse-image",
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "response_format": "url",
                "timeout": min(timeout, 300),
            }
            if len(encoded_refs) == 1:
                payload["reference_image"] = encoded_refs[0]
            elif len(encoded_refs) > 1:
                payload["reference_images"] = encoded_refs
            r = requests.post(f"{base}/v1/images/generations", headers=headers, json=payload, timeout=timeout + 20)
            if r.status_code != 200:
                raise MuseGenerationError(f"muse2api image HTTP {r.status_code}: {r.text[:250]}")
            data = r.json().get("data") or []
            if not data:
                raise MuseGenerationError("muse2api không trả về ảnh nào.")
            url = data[0].get("url") or ""
            if url.startswith("/"):
                url = base + url
            raw = requests.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=30).content
            out_dir = MEDIA_DIR / "anchors"
            out_dir.mkdir(parents=True, exist_ok=True)
            ext = ".jpg" if url.lower().endswith(".jpg") else ".png"
            out_path = out_dir / f"{uuid.uuid4().hex}{ext}"
            out_path.write_bytes(raw)
            return {"path": str(out_path), "size": len(raw), "backend": "muse2api", "account_id": "muse2api_pool"}

        # Video async creation + polling
        payload = {
            "model": "muse-video",
            "prompt": prompt,
            "duration": duration,
            "aspect_ratio": aspect_ratio,
            "timeout": timeout,
        }
        if len(encoded_refs) == 1:
            payload["reference_image"] = encoded_refs[0]
        elif len(encoded_refs) > 1:
            payload["reference_images"] = encoded_refs
        r = requests.post(f"{base}/v1/videos/generations", headers=headers, json=payload, timeout=30)
        if r.status_code != 200:
            raise MuseGenerationError(f"muse2api video create HTTP {r.status_code}: {r.text[:250]}")
        tid = r.json().get("id") or r.json().get("task_id")
        if not tid:
            raise MuseGenerationError("muse2api không trả về task_id video.")
        deadline = time.time() + timeout + 30
        while time.time() < deadline:
            if stop_event and stop_event.is_set():
                raise MuseGenerationError("Tác vụ đã bị hủy.")
            time.sleep(2.5)
            pr = requests.get(f"{base}/v1/videos/{tid}", headers=headers, timeout=15)
            if pr.status_code != 200:
                continue
            info = pr.json()
            stt = str(info.get("status") or "").lower()
            if stt == "completed":
                vurl = info.get("url") or (info.get("video") or {}).get("url") or ""
                if vurl.startswith("/"):
                    vurl = base + vurl
                raw = requests.get(vurl, headers={"Authorization": f"Bearer {key}"}, timeout=60).content
                out_dir = MEDIA_DIR / "scenes"
                out_dir.mkdir(parents=True, exist_ok=True)
                out_path = out_dir / f"{uuid.uuid4().hex}.mp4"
                out_path.write_bytes(raw)
                return {
                    "path": str(out_path),
                    "size": len(raw),
                    "backend": "muse2api",
                    "account_id": info.get("account") or "muse2api_pool",
                }
            if stt == "failed":
                raise MuseGenerationError(f"muse2api video failed: {info.get('error', 'unknown')}")
        raise MuseGenerationError(f"muse2api video task {tid} quá thời gian ({timeout}s).")

    def generate(
        self,
        expect: str,
        prompt: str,
        ref_images: list[str] | None = None,
        aspect_ratio: str = "9:16",
        duration: int = 10,
        timeout: int = 420,
        exclude_accounts: set[str] | None = None,
        stop_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        backend = self.resolve_backend()
        with self._global_sem:
            if backend == "muse2api":
                return self._generate_via_muse2api(
                    expect=expect,
                    prompt=prompt,
                    ref_images=ref_images,
                    aspect_ratio=aspect_ratio,
                    duration=duration,
                    timeout=timeout,
                    stop_event=stop_event,
                )

            tried = set(exclude_accounts or set())
            last_err: Exception | None = None
            for _attempt in range(5):
                acc = self._acquire_account(expect, exclude_ids=tried, stop_event=stop_event)
                aid = acc["id"]
                tried.add(aid)
                try:
                    st = load_settings()
                    with self._lock:
                        worker = self._workers.get(aid)
                        if worker is None:
                            worker = AccountChromeWorker(aid, proxy_raw=acc.get("proxy", ""), headless=bool(st.get("headless_workers", True)))
                            self._workers[aid] = worker
                    res = worker.generate_media(
                        cookies=acc.get("cookies") or {},
                        cookies_exp=acc.get("cookies_exp") or {},
                        prompt=prompt,
                        expect=expect,
                        ref_images=ref_images,
                        timeout=timeout,
                        stop_event=stop_event,
                    )
                    with self._lock:
                        self._acc_refusal_score[aid] = max(0, self._acc_refusal_score.get(aid, 0) - 2)
                    return res
                except MuseRefusalError as exc:
                    # Do NOT repeat the exact same refused prompt on 2 more accounts!
                    # Immediately bubble up so Orchestrator escalates to a cleaner prompt tier on another account.
                    exc.account_id = aid
                    with self._lock:
                        self._acc_refusal_score[aid] = min(6, self._acc_refusal_score.get(aid, 0) + 1)
                    STORE.patch_account(aid, {"note": f"Từ chối prompt (tự đổi câu): {str(exc)[:160]}"})
                    raise
                except MuseAuthError as exc:
                    STORE.patch_account(aid, {"ok": False, "note": str(exc)[:220]})
                    push_log(f"Tài khoản {acc['label']} hết phiên (401), failover sang acc khác.", "warn", "accounts")
                    last_err = exc
                except MuseQuotaError as exc:
                    STORE.patch_account(aid, {"vid_rest_until": int(time.time()) + 300, "note": str(exc)[:220]})
                    push_log(f"Tài khoản {acc['label']} chạm hạn mức — nghỉ 5 phút, chuyển acc khác.", "warn", "accounts")
                    last_err = exc
                except Exception as exc:
                    last_err = exc
                    msg = str(exc)
                    cool = 8 if ("tải ảnh tham chiếu" in msg or "Still sending" in msg) else 35
                    STORE.patch_account(aid, {"vid_rest_until": int(time.time()) + cool, "note": f"Lỗi tạm thời: {msg[:180]}"})
                finally:
                    self._release_account(aid)
            raise MuseGenerationError(f"Tạo {expect} thất bại sau nhiều tài khoản: {last_err}")

    # ---------------- Keepalive ----------------
    def keepalive_account(self, aid: str) -> dict[str, Any]:
        acc = STORE.get_account(aid, include_secrets=True)
        if not acc:
            return {"ok": False, "id": aid, "error": "Tài khoản không tồn tại."}
        if not acc.get("cookies"):
            return {"ok": False, "id": aid, "label": acc["label"], "error": "Chưa có cookie."}
        try:
            res = renew_session_http(acc["cookies"], acc.get("cookies_exp"), proxy_raw=acc.get("proxy", ""), wake_vm=True)
            now = int(time.time())
            STORE.upsert_account(
                label=acc["label"],
                cookies=res["cookies"],
                cookies_exp=res["cookies_exp"],
                email=acc.get("email", ""),
                proxy=acc.get("proxy", ""),
                aid=aid,
                ok=True,
                note=f"Keepalive OK · VM {res.get('vm_state')}",
            )
            STORE.patch_account(aid, {"last_keepalive": now})
            return {"ok": True, "id": aid, "label": acc["label"], "vm_state": res.get("vm_state"), "wake_ok": res.get("wake_ok")}
        except MuseAuthError as exc:
            STORE.patch_account(aid, {"ok": False, "last_keepalive": int(time.time()), "note": str(exc)[:220]})
            return {"ok": False, "id": aid, "label": acc["label"], "error": str(exc)}
        except Exception as exc:
            # Never wipe cookie / ok on 403/network error!
            STORE.patch_account(aid, {"last_keepalive": int(time.time()), "note": f"Chưa xác nhận ({str(exc)[:160]})"})
            return {"ok": False, "id": aid, "label": acc["label"], "error": str(exc)}

    def keepalive_all(self, force: bool = True) -> dict[str, Any]:
        self.keepalive_state["running"] = True
        now = int(time.time())
        results, skipped = [], []
        try:
            for acc in STORE.list_accounts(include_secrets=False):
                if not acc["enabled"]:
                    continue
                exp_at = acc.get("expires_at") or 0
                last_ka = acc.get("last_keepalive") or 0
                need = force or (not exp_at) or (exp_at - now < 36 * 3600) or (now - last_ka > 900) or (acc.get("ok") is not True)
                if not need:
                    skipped.append(acc["id"])
                    continue
                results.append(self.keepalive_account(acc["id"]))
            summary = {"checked_at": now, "refreshed": results, "refreshed_count": len(results), "skipped_count": len(skipped)}
            self.keepalive_state["last_run"] = now
            self.keepalive_state["last_summary"] = summary
            push_log(f"Keepalive xong: {sum(1 for r in results if r.get('ok'))}/{len(results)} tài khoản sống", "info", "accounts")
            return summary
        finally:
            self.keepalive_state["running"] = False

    # ---------------- Manual Chrome + Sync Cookie ----------------
    def open_manual_chrome(self, aid: str) -> dict[str, Any]:
        acc = STORE.get_account(aid, include_secrets=True)
        if not acc:
            raise ValueError("Tài khoản không tồn tại.")
        chrome = find_chrome()
        if not chrome:
            raise RuntimeError("Không tìm thấy trình duyệt Chrome/Edge trên hệ thống.")
        self.close_manual_chrome(aid)
        port = _pick_free_port()
        prof = PROFILES_DIR / f"manual_{aid}"
        prof.mkdir(parents=True, exist_ok=True)
        args = [
            chrome,
            f"--remote-debugging-port={port}",
            "--remote-allow-origins=*",
            f"--user-data-dir={prof}",
            "--no-first-run",
            "--no-default-browser-check",
        ]
        if acc.get("proxy"):
            ps = FORWARDER_MGR.ensure_for_raw(acc["proxy"])
            if ps:
                args.append(f"--proxy-server={ps}")
        args.append("https://muse.ai/")
        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._manual_browsers[aid] = {"proc": proc, "port": port, "profile": str(prof)}
        push_log(f"Đã mở Chrome thủ công cho '{acc['label']}' (CDP :{port})", "info", "accounts")
        return {"ok": True, "account_id": aid, "cdp_port": port, "message": "Đăng nhập xong bấm 'Sync Cookie'."}

    def sync_manual_chrome_cookies(self, aid: str) -> dict[str, Any]:
        info = self._manual_browsers.get(aid)
        if not info:
            raise ValueError("Chưa mở Chrome thủ công cho tài khoản này.")
        port = info["port"]
        tabs = requests.get(f"http://127.0.0.1:{port}/json", timeout=5).json()
        target = next((t for t in tabs if "muse.ai" in str(t.get("url", ""))), tabs[0] if tabs else None)
        if not target or not target.get("webSocketDebuggerUrl"):
            raise RuntimeError("Không tìm thấy tab Muse trên Chrome đang mở.")
        cdp = CDPClient(target["webSocketDebuggerUrl"], timeout=15.0)
        try:
            res = cdp.send("Storage.getCookies")
            cookies: dict[str, str] = {}
            cexp: dict[str, int] = {}
            for c in res.get("cookies") or []:
                if "muse.ai" in str(c.get("domain", "")):
                    cookies[c["name"]] = c["value"]
                    if c.get("expires") and float(c["expires"]) > 0:
                        cexp[c["name"]] = int(float(c["expires"]))
        finally:
            cdp.close()
        if not cookies.get("hatch_sess"):
            raise RuntimeError("Chưa thấy cookie 'hatch_sess'. Hãy đảm bảo bạn đã đăng nhập xong trên muse.ai.")
        acc = STORE.get_account(aid, include_secrets=False) or {"label": aid}
        updated = STORE.upsert_account(
            label=acc["label"],
            cookies=cookies,
            cookies_exp=cexp,
            aid=aid,
            ok=True,
            note=f"Sync Cookie thủ công ({len(cookies)} cookies)",
        )
        push_log(f"Sync Cookie thành công cho '{acc['label']}' ({len(cookies)} cookies)", "info", "accounts")
        return {"ok": True, "account": updated, "cookie_count": len(cookies)}

    def close_manual_chrome(self, aid: str) -> dict[str, Any]:
        info = self._manual_browsers.pop(aid, None)
        if info and info.get("proc") and info["proc"].poll() is None:
            try:
                info["proc"].terminate()
            except Exception:
                pass
        return {"ok": True, "account_id": aid}

    # ---------------- Bulk Auto Login (Email + OTP + TOTP; stops cleanly on CAPTCHA) ----------------
    def auto_login_single(self, email: str, totp_secret: str = "", proxy_raw: str = "", enforce_us_ca: bool = False, headless: bool = False) -> dict[str, Any]:
        """
        Launch isolated Chrome profile, enter email + OTP + TOTP on muse.ai.
        IMPORTANT: Never bypasses CAPTCHA/human-verification gates; stops immediately with NEED_USER_VERIFY.
        """
        chrome = find_chrome()
        if not chrome:
            raise RuntimeError("Không tìm thấy trình duyệt Chrome/Edge.")
        if enforce_us_ca and proxy_raw:
            pitem = parse_proxy_line(proxy_raw)
            if pitem:
                chk = check_proxy_health(pitem)
                if chk.get("status") != "live" or chk.get("country_code") not in ("US", "CA"):
                    return {
                        "ok": False,
                        "email": email,
                        "status": "PROXY_REGION_MISMATCH",
                        "message": f"Proxy không thuộc US/CA (status={chk.get('status')}, country={chk.get('country_code')}).",
                    }

        aid = uuid.uuid4().hex[:12]
        prof = PROFILES_DIR / f"login_{aid}"
        prof.mkdir(parents=True, exist_ok=True)
        port = _pick_free_port()
        args = [
            chrome,
            f"--remote-debugging-port={port}",
            "--remote-allow-origins=*",
            f"--user-data-dir={prof}",
            "--no-first-run",
            "--no-default-browser-check",
            "--window-size=1280,900",
        ]
        if headless:
            args.append("--headless=new")
        if proxy_raw:
            ps = FORWARDER_MGR.ensure_for_raw(proxy_raw)
            if ps:
                args.append(f"--proxy-server={ps}")
        args.append("https://muse.ai/")
        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        cdp: CDPClient | None = None
        keep_open_for_user = False
        try:
            ws_url = ""
            for _ in range(40):
                try:
                    tabs = requests.get(f"http://127.0.0.1:{port}/json", timeout=1.5).json()
                    if tabs and tabs[0].get("webSocketDebuggerUrl"):
                        ws_url = tabs[0]["webSocketDebuggerUrl"]
                        break
                except Exception:
                    time.sleep(0.4)
            if not ws_url:
                return {"ok": False, "email": email, "status": "CHROME_FAIL", "message": "Không kết nối được Chrome CDP."}

            cdp = CDPClient(ws_url, timeout=30.0)
            cdp.send("Page.enable")
            cdp.send("Runtime.enable")
            time.sleep(3.5)

            # Check for human verification gate before touching form
            gate = cdp.js(
                """(function(){
                  var txt = (document.body ? document.body.innerText : '').toLowerCase();
                  var hasCap = !!document.querySelector('iframe[src*="recaptcha"], iframe[src*="turnstile"], iframe[src*="hcaptcha"], [class*="captcha"]');
                  return hasCap || txt.includes('verify you are human') || txt.includes('checking your browser');
                })()"""
            )
            if gate:
                keep_open_for_user = True
                acc = STORE.upsert_account(label=email, cookies={}, email=email, totp_secret=totp_secret, proxy=proxy_raw, aid=aid, ok=None, note="Chờ người dùng xác minh trực tiếp trên Chrome")
                self._manual_browsers[acc["id"]] = {"proc": proc, "port": port, "profile": str(prof)}
                return {
                    "ok": False,
                    "status": "NEED_USER_VERIFY",
                    "account_id": acc["id"],
                    "email": email,
                    "cdp_port": port,
                    "message": "Trang đăng nhập xuất hiện cổng xác minh người dùng. Hãy xác nhận trực tiếp trên cửa sổ Chrome đang mở rồi nhấn 'Sync Cookie'.",
                }

            # Fill email input if present
            filled = cdp.js(
                """(function(em){
                  var inp = document.querySelector('input[type="email"], input[name="email"]');
                  if(!inp) return false;
                  inp.focus();
                  var s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                  s.call(inp, em);
                  inp.dispatchEvent(new Event('input', {bubbles:true}));
                  var btn = document.querySelector('button[type="submit"]');
                  if(btn) btn.click();
                  return true;
                })(%s)"""
                % json.dumps(email)
            )
            if not filled:
                keep_open_for_user = True
                acc = STORE.upsert_account(label=email, cookies={}, email=email, totp_secret=totp_secret, proxy=proxy_raw, aid=aid, ok=None, note="Cần đăng nhập thủ công trên Chrome")
                self._manual_browsers[acc["id"]] = {"proc": proc, "port": port, "profile": str(prof)}
                return {"ok": False, "status": "NEED_USER_VERIFY", "account_id": acc["id"], "email": email, "message": "Không thấy ô nhập email tiêu chuẩn; giữ cửa sổ Chrome mở để đăng nhập thủ công."}

            time.sleep(3.5)
            # Re-check verification gate after submitting email
            gate2 = cdp.js(
                """(function(){
                  return !!document.querySelector('iframe[src*="recaptcha"], iframe[src*="turnstile"], iframe[src*="hcaptcha"], [class*="captcha"]');
                })()"""
            )
            if gate2:
                keep_open_for_user = True
                acc = STORE.upsert_account(label=email, cookies={}, email=email, totp_secret=totp_secret, proxy=proxy_raw, aid=aid, ok=None, note="Chờ người dùng xác minh rồi bấm Sync Cookie")
                self._manual_browsers[acc["id"]] = {"proc": proc, "port": port, "profile": str(prof)}
                return {"ok": False, "status": "NEED_USER_VERIFY", "account_id": acc["id"], "email": email, "message": "Muse yêu cầu xác minh trên trình duyệt. Hãy hoàn tất trên Chrome rồi bấm Sync Cookie."}

            # Wait for OTP email and fill
            otp = _fetch_otp_from_mail_providers(email, max_wait=45)
            cdp.js(
                """(function(code){
                  var inp = document.querySelector('input[inputmode="numeric"], input[autocomplete="one-time-code"], input[name*="code"], input[type="text"]');
                  if(!inp) return false;
                  inp.focus();
                  var s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                  s.call(inp, code);
                  inp.dispatchEvent(new Event('input', {bubbles:true}));
                  var btn = document.querySelector('button[type="submit"]');
                  if(btn) btn.click();
                  return true;
                })(%s)"""
                % json.dumps(otp)
            )
            time.sleep(4.0)

            # Optional TOTP 2FA step
            if totp_secret:
                need_2fa = cdp.js("!!document.querySelector('input[inputmode=\"numeric\"], input[name*=\"totp\"], input[name*=\"otp\"]')")
                if need_2fa:
                    tcode = get_totp(totp_secret)
                    cdp.js(
                        """(function(code){
                          var inp = document.querySelector('input[inputmode="numeric"], input[name*="totp"], input[name*="otp"], input[type="text"]');
                          if(!inp) return false;
                          inp.focus();
                          var s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                          s.call(inp, code);
                          inp.dispatchEvent(new Event('input', {bubbles:true}));
                          var btn = document.querySelector('button[type="submit"]');
                          if(btn) btn.click();
                          return true;
                        })(%s)"""
                        % json.dumps(tcode)
                    )
                    time.sleep(4.0)

            # Extract HttpOnly cookies
            res = cdp.send("Storage.getCookies")
            cookies, cexp = {}, {}
            for c in res.get("cookies") or []:
                if "muse.ai" in str(c.get("domain", "")):
                    cookies[c["name"]] = c["value"]
                    if c.get("expires") and float(c["expires"]) > 0:
                        cexp[c["name"]] = int(float(c["expires"]))
            if not cookies.get("hatch_sess"):
                keep_open_for_user = True
                acc = STORE.upsert_account(label=email, cookies=cookies, cookies_exp=cexp, email=email, totp_secret=totp_secret, proxy=proxy_raw, aid=aid, ok=None, note="Chưa bắt được hatch_sess — bấm Sync Cookie sau khi vào trang chính")
                self._manual_browsers[acc["id"]] = {"proc": proc, "port": port, "profile": str(prof)}
                return {"ok": False, "status": "NEED_USER_VERIFY", "account_id": acc["id"], "email": email, "message": "Chưa hoàn tất đăng nhập; giữ cửa sổ Chrome mở để người dùng hoàn tất rồi Sync Cookie."}

            acc = STORE.upsert_account(
                label=email,
                cookies=cookies,
                cookies_exp=cexp,
                email=email,
                totp_secret=totp_secret,
                proxy=proxy_raw,
                aid=aid,
                ok=True,
                note=f"Auto-Login thành công ({len(cookies)} cookies)",
            )
            push_log(f"Auto-Login thành công tài khoản {email} ({len(cookies)} cookies)", "info", "accounts")
            return {"ok": True, "status": "LOGGED_IN", "account": acc}
        except Exception as exc:
            return {"ok": False, "email": email, "status": "ERROR", "message": str(exc)}
        finally:
            if cdp:
                cdp.close()
            if not keep_open_for_user and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass


MUSE_POOL = MuseWorkerPool()
