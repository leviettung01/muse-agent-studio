import json
import pathlib
import sys
import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from core.config import load_settings
from core.telegram_bridge import send_text


def main():
    ack_text = (
        "Đã nhận đơn hàng thứ 4! Shop đang tải thông tin sản phẩm, lọc Top 3 video bán hàng "
        "nhiều view nhất để phân tích chuyên sâu & lên 3 video học theo 3 góc viral đỉnh nhất "
        "(chuẩn 15 quy chuẩn) nhé."
    )
    ack_res = send_text(
        text=ack_text,
        chat_id=None,
        reply_to_message_id=1282,
        agent_type="ops-worker",
        role="ack",
    )
    ack_msg_id = ack_res[0].get("message_id") if ack_res else None
    print("ACK_MESSAGE_ID:", ack_msg_id)

    settings = load_settings()
    api_key = settings["api_key"]
    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    base_url = "http://127.0.0.1:18630"

    r = requests.post(
        f"{base_url}/api/v1/products/crawl",
        headers=headers,
        json={
            "product_input": "https://vt.tiktok.com/ZS953aYB6VBe8-E4nBb/",
            "method": "auto",
            "max_images": 20,
        },
        timeout=120,
    )
    print("CRAWL_STATUS:", r.status_code)
    data = r.json()
    print(json.dumps(data, ensure_ascii=False, indent=2))

    prod = data.get("product") or {}
    pid = prod.get("product_id")
    if pid:
        img_dir = pathlib.Path("data/projects") / str(pid) / "product_images"
        if img_dir.exists():
            imgs = sorted([str(p.resolve()) for p in img_dir.iterdir() if p.is_file()])
            print("SAVED_PRODUCT_IMAGES:", json.dumps(imgs, ensure_ascii=False))
        else:
            print("SAVED_PRODUCT_IMAGES: [] (dir not found:", img_dir, ")")


if __name__ == "__main__":
    main()
