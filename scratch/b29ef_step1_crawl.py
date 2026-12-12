import json
import pathlib
import sys
import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.telegram_bridge import send_text
from core.tiktok_api import CHOCODE

SCRATCH = ROOT / "scratch"
CHAT_ID = None  # auto-loaded from data/telegram_bridge.json

BATCHES = [
    {
        "batch": "29E",
        "msg_id": 1284,
        "url": "https://vt.tiktok.com/ZS953aA48agfC-Aly4e/",
        "ack_text": (
            "Đã nhận đơn Batch 29E! Shop đã đưa sản phẩm vào hàng chờ sản xuất "
            "(3 video mẫu 03 Gia Dụng), đang tiến hành tải thông tin sản phẩm & lọc video mẫu tham chiếu nhé."
        ),
    },
    {
        "batch": "29F",
        "msg_id": 1286,
        "url": "https://vt.tiktok.com/ZS953ausJur7n-agKOL/",
        "ack_text": (
            "Đã nhận đơn Batch 29F! Shop đã đưa sản phẩm vào hàng chờ sản xuất "
            "(3 video mẫu 03 Gia Dụng), đang tiến hành tải thông tin sản phẩm & lọc video mẫu tham chiếu nhé."
        ),
    },
]


def main():
    settings = load_settings()
    headers = {"X-API-Key": settings["api_key"], "Content-Type": "application/json"}
    base_url = "http://127.0.0.1:18630"

    summary = {}
    for b in BATCHES:
        tag = b["batch"].lower()
        print(f"\n=== BATCH {b['batch']} (msg_id={b['msg_id']}) ===")

        # 1. Send Telegram Ack
        ack_res = send_text(
            text=b["ack_text"],
            chat_id=CHAT_ID,
            reply_to_message_id=b["msg_id"],
            agent_type="ops-worker",
            role="ack",
        )
        ack_msg_id = ack_res[0].get("message_id") if ack_res else None
        print("ACK_MESSAGE_ID:", ack_msg_id)

        # 2. Crawl into Studio
        r = requests.post(
            f"{base_url}/api/v1/products/crawl",
            headers=headers,
            json={"product_input": b["url"], "method": "auto", "max_images": 20},
            timeout=120,
        )
        print("CRAWL_STATUS:", r.status_code)
        crawl_data = r.json()
        (SCRATCH / f"b{tag}_crawl_raw.json").write_text(
            json.dumps(crawl_data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        prod = crawl_data.get("product") or {}
        pid = str(prod.get("product_id") or "")
        print("PRODUCT_ID:", pid)
        print("TITLE:", prod.get("title"))
        print("SHOP:", prod.get("shop_name") or prod.get("seller_name"))
        print("PRICE:", prod.get("price"), "ORIG:", prod.get("original_price"), "SOLD:", prod.get("sold_count"))

        imgs = []
        if pid:
            img_dir = ROOT / "data" / "projects" / pid / "product_images"
            if img_dir.exists():
                imgs = sorted([str(p.resolve()) for p in img_dir.iterdir() if p.is_file()])
        print(f"SAVED_IMAGES ({len(imgs)}):", imgs)

        # 3. ChoCode detail & affiliate videos
        detail = None
        aff_videos = None
        if pid:
            try:
                detail = CHOCODE.get_product_detail(pid)
                (SCRATCH / f"b{tag}_detail_raw.json").write_text(
                    json.dumps(detail, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                print("DETAIL_SAVED:", f"b{tag}_detail_raw.json")
            except Exception as e:
                print("DETAIL_ERR:", e)

            try:
                aff_videos = CHOCODE.get_product_affiliate_videos(product_id=pid, count=50)
                (SCRATCH / f"b{tag}_aff_videos_raw.json").write_text(
                    json.dumps(aff_videos, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                awemes = (aff_videos or {}).get("aweme_details") or []
                print("AFF_VIDEOS_COUNT:", len(awemes))
            except Exception as e:
                print("AFF_VIDEOS_ERR:", e)

        summary[b["batch"]] = {
            "reply_to_msg_id": b["msg_id"],
            "ack_msg_id": ack_msg_id,
            "product_id": pid,
            "crawl_status": r.status_code,
            "images_count": len(imgs),
        }

    print("\nSTEP1_SUMMARY:")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
