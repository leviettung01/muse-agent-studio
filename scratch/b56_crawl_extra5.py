import json, os, sys, time, urllib.request
sys.path.insert(0, r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
from core.telegram_bridge import send_text

BASE = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio"
OUT = os.path.join(BASE, "scratch", "b56")
os.makedirs(OUT, exist_ok=True)
settings = json.load(open(os.path.join(BASE, "data", "settings.json"), "r", encoding="utf-8"))
headers = {"Content-Type": "application/json", "Authorization": f"Bearer {settings['api_key']}"}

for i in range(4):
    try:
        send_text(
            "Dạ em đã nhận thêm 5 link sản phẩm mới và ghép tiếp vào hàng đợi cuốn chiếu NV3 (giữ nguyên chuẩn 3 video/SP: 1 theo top nhiều view nhất + 2 trả lời bình luận Template 01, 5 góc quay đa dạng + cận tay nguyên bản + kiểm duyệt 3 tầng) ạ!\n"
            "Em đang dựng SP1 rồi sẽ bàn giao đều tay từng sản phẩm 3/3 liên tiếp cho anh nhé!",
            chat_id=None, reply_to_message_id=1862,
        )
        print("ACK_1862_SENT", flush=True)
        break
    except Exception as e:
        time.sleep(2)

# Load existing PIDs to detect duplicates
existing_pids = {"1738959616586450569"}
b56_full_p = os.path.join(OUT, "b56_full.json")
if os.path.exists(b56_full_p):
    for v in json.load(open(b56_full_p, "r", encoding="utf-8")).values():
        if v.get("pid"):
            existing_pids.add(str(v["pid"]))

URLS = [
    "https://vt.tiktok.com/ZS9aJuRUy46D8-0phAM/",
    "https://vt.tiktok.com/ZS9aJujQwkXqn-NMBiL/",
    "https://vt.tiktok.com/ZS9aJuhttvfuQ-HBn6b/",
    "https://vt.tiktok.com/ZS9aJuArW685J-lvURm/",
    "https://vt.tiktok.com/ZS9aJuPFtur5j-AXRj6/",
]
extra = []
for idx, u in enumerate(URLS, 9):
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:18630/api/v1/products/crawl",
            data=json.dumps({"url": u}).encode("utf-8"),
            headers=headers, method="POST",
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        p = d.get("product") or d
        pid = str(p.get("product_id") or p.get("id") or "").strip()
        title = str(p.get("title") or p.get("name") or "").replace("\ufffc", "").strip()
        dup = pid in existing_pids
        if pid:
            existing_pids.add(pid)
        pdir = os.path.join(BASE, "data", "projects", pid, "product_images")
        imgs = sorted([os.path.join(pdir, f) for f in os.listdir(pdir) if f.lower().endswith((".jpg", ".png", ".webp"))]) if os.path.isdir(pdir) else []
        extra.append({
            "tag": f"P{idx:02d}", "url": u, "pid": pid, "duplicate": dup,
            "title": title, "price": p.get("price"), "sold": p.get("sold_count"),
            "description": str(p.get("description") or "")[:1200], "images": imgs,
        })
        print(f"[P{idx:02d}] {'(DUP) ' if dup else ''}PID={pid} | {p.get('price')} | {title[:75]} | imgs={len(imgs)}", flush=True)
    except Exception as e:
        print(f"[P{idx:02d}] ERR {u}: {e}", flush=True)
    time.sleep(1.5)

with open(os.path.join(OUT, "b56_extra5.json"), "w", encoding="utf-8") as f:
    json.dump(extra, f, ensure_ascii=False, indent=2)
print("EXTRA5_DONE unique=", sum(1 for x in extra if x.get("pid") and not x.get("duplicate")))
