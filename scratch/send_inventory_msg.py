import sys
import time
from pathlib import Path

ROOT = Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import telegram_bridge  # noqa: E402

MESSAGE = """📋 <b>DANH MỤC KỊCH BẢN &amp; TEMPLATE TRONG BỘ NHỚ STUDIO</b>

⭐ <b>BỘ 3 TEMPLATE KỊCH BẢN TINH HOA CHÍNH THỨC</b>
1. <code>01 comment -gián tiếp</code> — 14 mẫu &amp; 6 công thức đọc comment sốc/thô mộc/khen ngược + thẻ <code>white_pill</code> (<code>pos_y: 1310</code>)
2. <code>02 trực tiếp</code> — 20 công thức bán hàng trực tiếp tinh hoa (@daumegym31, &gt;16,6M view)
3. <code>03 gia dụng</code> — 30 công thức gia dụng thực chiến (@truongdoithuong6688, &gt;7,05M view)

📂 <b>11 TEMPLATE KỊCH BẢN CHUYÊN SÂU KHÁC TRONG STUDIO</b>
• <code>010 - Gia dụng</code> (mã 010): Gộp 010–015, tự động đổi khung theo giá bán thực tế SP
• <code>016 - Lê Anh</code> (mã 016): Sườn Dạng 6 thách đố 4 phần, văn phong nông dân chân chất
• <code>017 - Huế Hay Ho</code> (mã 017): Neo giá đầu bài, ví von dân dã kết hợp công năng
• <code>018 - Hùng Beo</code> (mã 018): Hook đối thoại mua 10 cái, neo chênh giá gốc vs trợ giá
• <code>019 - Bàn Trà Chuyên Gia</code> (mã 019): 5 bước chuyên gia đời thường (Sức khỏe &amp; Mỹ phẩm)
• <code>020 - Chuyên Gia Thủ Thỉ 4 Phần</code> (mã 020): Thủ thỉ 4 phần liền mạch như một hơi thở
• <code>023 - Bắt Mạch Nỗi Đau</code> (mã 023): 6 chặng / 5 cảnh bắt mạch &amp; chốt mềm (@daumegym31, 3,77M view)
• <code>Gia dụng</code> (mã 021): Hệ thống 19 video mẫu thực chiến, 10 hook, 7 archetype góc máy
• <code>SK 1</code> (mã 022): Chuyên gia sức khỏe 4 phần liền mạch, nhịp nhanh 1.22x (~28s), cầm SP 1:1
• <code>Sức khoẻ_TPCN</code> (mã 007): Đọc comment hook nặng đời thường → nỗi đau → giải pháp
• <code>Sức khỏe 4 bước</code> (mã 009): TikTok Affiliate 4 bước (~195 ký tự/bước • ~40s)

🧠 <b>KHO TEMPLATE &amp; QUY CHUẨN KHÁC ĐANG LƯU TRONG BỘ NHỚ</b>
• <b>role_skills (9 file):</b> Đồ Ăn Vặt (POV/2/Sáng tạo), Nhà máy sản xuất, Quần áo thú cưng, MC Giới thiệu, Video Động Vật, FlowFinalPipeline
• <b>saved_workflows (12 workflow):</b> AI fashion (driving, transformation, lookbook, elevator, escalator, subway, ceiling fan), Factory 2K 3 cảnh, Building timelapse, Lipstick promo
• <b>Thumbnail_Templates:</b> 24 mẫu thumbnail (9 nhóm) + 16 phong cách AI (<code>ai_styles.json</code>)
• <b>Subtitle_Templates:</b> 16 mẫu phụ đề (6 nhóm, 8 font, 7 hiệu ứng)
• <b>Character_Sheet_Templates:</b> 7 mẫu character sheet / turnaround
• <b>Fashion_Catalog:</b> 252 mẫu thời trang (7 danh mục)
• <b>Bộ 15 Quy Chuẩn Sản Xuất &amp; 14 Comment Viral:</b> (<code>tts_vietnamese_rules.md</code>, <code>viral_comment_hooks_14.md</code>, <code>daumegym31_pain_trust_template.md</code>) — chuẩn hóa TTS 6 nhóm, 5s đầu rõ nét không nuốt chữ/lặp số (#13), ghép nhãn gốc PIL 100% đúng dấu + soi zoom 4 cảnh (#14), ngắt dấu phẩy/chấm có nhịp thở tự nhiên (#15)."""


def main() -> int:
    print(f"Message length: {len(MESSAGE)} chars")
    if len(MESSAGE) >= 3000:
        raise ValueError(f"Message too long: {len(MESSAGE)} chars")

    last_err = None
    for attempt in range(1, 4):
        try:
            res = telegram_bridge.send_text(
                text=MESSAGE,
                chat_id=None,
                parse_mode="HTML",
                reply_to_message_id=1324,
                agent_type="ops-worker",
                role="inventory_reply",
            )
            if not res or not isinstance(res, list):
                raise RuntimeError(f"Unexpected response: {res}")
            msg = res[0]
            mid = msg.get("message_id")
            if not isinstance(mid, int):
                raise RuntimeError(f"Missing integer message_id in {msg}")
            print({"ok": True, "attempt": attempt, "message_id": mid, "chat_id": msg.get("chat", {}).get("id")})
            return 0
        except Exception as exc:
            last_err = exc
            print(f"Attempt {attempt} failed: {exc}")
            time.sleep(2 * attempt)

    raise RuntimeError(f"Failed after 3 attempts: {last_err}")


if __name__ == "__main__":
    raise SystemExit(main())
