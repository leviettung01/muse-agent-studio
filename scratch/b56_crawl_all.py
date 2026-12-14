import json, os, re, sys, time, urllib.request
sys.path.insert(0, r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
from core.tiktok_api import CHOCODE, _extract_aweme_list
from core.telegram_bridge import send_text

BASE = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio"
OUT = os.path.join(BASE, "scratch", "b56")
os.makedirs(OUT, exist_ok=True)

settings = json.load(open(os.path.join(BASE, "data", "settings.json"), "r", encoding="utf-8"))
headers = {"Content-Type": "application/json", "Authorization": f"Bearer {settings['api_key']}"}

URLS = [
    "https://vt.tiktok.com/ZS9aJ5upa3kT3-EOJV9/",
    "https://vt.tiktok.com/ZS9aJ546HUpmR-XsWtz/",
    "https://vt.tiktok.com/ZS9aJ5bmyWjdk-3nGqL/",
    "https://vt.tiktok.com/ZS9aJ5sXX2WyL-k0QMG/",
    "https://vt.tiktok.com/ZS9aJ57DpU8GV-kX7sB/",
    "https://vt.tiktok.com/ZS9aJ53NgRQGE-K4zmd/",
    "https://vt.tiktok.com/ZS9aJ5E4DwMjA-m7ddh/",
    "https://vt.tiktok.com/ZS9aJadbrp2ay-Rm4lC/",
]
ALREADY_DONE_PID = "1738959616586450569"

# 1. Acknowledge immediately
ack = (
    "Dạ em đã nhận trọn bộ đơn 8 link sản phẩm mới của anh rồi ạ! "
    "(Link thứ 9 là Lưới Silicon Cắm Hoa em vừa giao đủ 3/3 video ngay phía trên nên em chạy tập trung 8 sản phẩm mới = 24 video cho gọn, tránh làm trùng nhé anh.)\n\n"
    "Em giữ nguyên chuẩn siêu nét vừa rồi cho từng sản phẩm:\n"
    "• 100% NV3 bối cảnh chuyên gia sang gọn (3 phong cách khác nhau/SP)\n"
    "• Đa góc quay 5 góc cầm lên – cận tay nguyên bản – đặt xuống (0% clip kênh khác, 0% biến mất sản phẩm)\n"
    "• Video 1: Học đúng mạch video nhiều lượt xem nhất của chính SP đó\n"
    "• Video 2 & 3: Trả lời bình luận thật bất ngờ, giật gân, cực chất chuẩn Template 01\n"
    "• Kiểm duyệt kỹ hình ảnh, mắt nâu đen & âm thanh từng clip rồi giao cuốn chiếu xong sản phẩm nào gửi đủ 3/3 video ngay sản phẩm đó ạ!"
)
for i in range(4):
    try:
        send_text(ack, chat_id=None, reply_to_message_id=1856)
        print("ACK_1856_SENT", flush=True)
        break
    except Exception as e:
        print(f"Ack retry {i+1}: {e}", flush=True)
        time.sleep(2)

# 2. Crawl all 8 URLs sequentially
queue = []
seen_pids = {ALREADY_DONE_PID}
for idx, url in enumerate(URLS, 1):
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:18630/api/v1/products/crawl",
            data=json.dumps({"url": url}).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        prod = data.get("product") or data
        pid = str(prod.get("product_id") or prod.get("id") or "").strip()
        title = str(prod.get("title") or prod.get("name") or "").replace("\ufffc", "").strip()
        price = str(prod.get("price") or "")
        desc = str(prod.get("description") or "")
        imgs = prod.get("local_images") or []
        vars_ = prod.get("variations") or []
        dup = pid in seen_pids
        if pid:
            seen_pids.add(pid)
        dims = list(dict.fromkeys(re.findall(r"\d+(?:[.,]\d+)?\s*(?:cm|mm|m|ml|l|g|kg|viên|gói|miếng|tờ|cái|hộp|túi|lít|w|mah)", f"{title} {desc}", re.I)))[:15]
        item = {
            "index": idx,
            "url": url,
            "pid": pid,
            "duplicate": dup,
            "title": title,
            "price": price,
            "sold": prod.get("sold_count") or "",
            "shop": prod.get("shop_name") or "",
            "dims_detected": dims,
            "images": imgs[:6],
            "variations": vars_,
            "description": desc[:1500],
            "top_vids": [],
        }
        queue.append(item)
        print(f"[P{idx:02d}] {'(DUP) ' if dup else ''}PID={pid} | {price} | {title[:75]} | imgs={len(imgs)} | dims={dims[:6]}", flush=True)
    except Exception as e:
        print(f"[P{idx:02d}] CRAWL ERR {url}: {e}", flush=True)
        queue.append({"index": idx, "url": url, "pid": "", "error": str(e), "top_vids": []})
    time.sleep(1.5)

# 3. Search top-viewed TikTok videos for each unique product
for item in queue:
    if not item.get("pid") or item.get("duplicate"):
        continue
    title = item["title"]
    clean = re.sub(r"\[[^\]]*\]|\([^\)]*\)", " ", title)
    clean = re.sub(r"[^0-9A-Za-zÀ-ỹ\s]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    words = clean.split()
    q = " ".join(words[:5]) if len(words) >= 5 else clean
    try:
        res = CHOCODE.search_general(q, count=15)
        vids = _extract_aweme_list(res)
        parsed = []
        seen_a = set()
        for v in vids:
            aid = str(v.get("aweme_id") or v.get("id") or "")
            if not aid or aid in seen_a:
                continue
            seen_a.add(aid)
            st = v.get("statistics") or {}
            views = int(st.get("play_count") or v.get("play_count") or 0)
            likes = int(st.get("digg_count") or 0)
            author = (v.get("author") or {}).get("unique_id") or ""
            desc = str(v.get("desc") or "").replace("\n", " ").strip()[:200]
            dur = int((v.get("video") or {}).get("duration") or 0)
            parsed.append({
                "aid": aid, "author": author, "views": views, "likes": likes,
                "dur_s": round(dur/1000, 1) if dur > 300 else dur,
                "desc": desc,
                "url": f"https://www.tiktok.com/@{author}/video/{aid}" if author else "",
            })
        parsed.sort(key=lambda x: x["views"], reverse=True)
        item["top_vids"] = parsed[:5]
        top_str = f"#{1}: {parsed[0]['views']:,}v @{parsed[0]['author']}" if parsed else "0 vids"
        print(f"  [TOP P{item['index']:02d}] q='{q}' -> {len(parsed)} vids | {top_str}", flush=True)
    except Exception as e:
        print(f"  [TOP P{item['index']:02d}] ERR: {e}", flush=True)
    time.sleep(2.0)

qpath = os.path.join(OUT, "b56_queue.json")
with open(qpath, "w", encoding="utf-8") as f:
    json.dump(queue, f, ensure_ascii=False, indent=2)
print("SAVED_QUEUE:", qpath, "UNIQUE_COUNT:", sum(1 for x in queue if x.get("pid") and not x.get("duplicate")))
