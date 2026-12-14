import json, urllib.request, pathlib

API = "http://127.0.0.1:18630/api/v1/jobs"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")

def post_job(payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(API, data=data, headers={"Content-Type": "application/json", "X-API-Key": KEY})
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.loads(r.read().decode("utf-8"))
        j = res["job"]
        print("SUBMITTED:", j["id"], j["job_name"], len(j.get("scenes") or []))
        return j["id"]

tic_dir = r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\new_1737732\anchors"
ot4_dir = r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\fix_ongtay\v4"
ot5_dir = r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\fix_ongtay\v5"

post_job({
    "product_id": "1737732797848717039",
    "character_id": "nv3",
    "template_id": "01_comment_gian_tiep",
    "job_name": "Ticcis V1 Talk S1-S4",
    "aspect_ratio": "9:16",
    "continuity_mode": "independent",
    "anchor": {"reuse_shared_anchor": False, "image_path": f"{tic_dir}\\s1.jpg"},
    "scenes": [
        {
            "scene_number": 1, "duration_sec": 10, "anchor_path": f"{tic_dir}\\s1.jpg", "use_product_ref": False,
            "voice_text": "Chị ngồi văn phòng cả ngày bí quá, có loại lót nào thoáng nhẹ không em! Dạ chị xem thử miếng lót Ticcis này nhé!",
            "video_prompt": "Animate this exact AI studio character image (fictional character, not a real person) in crisp soft studio daylight. Keep dark eyes, modest covered-shoulder short-sleeve dusty sage-green wrap dress, wellness shelf background, and frosted lavender-blue Ticcis box in hand completely unchanged. Warm friendly specialist expression with gentle hand gesture. Vietnamese dialogue: \"Chị ngồi văn phòng cả ngày bí quá, có loại lót nào thoáng nhẹ không em! Dạ chị xem thử miếng lót Ticcis này nhé!\""
        },
        {
            "scene_number": 2, "duration_sec": 10, "anchor_path": f"{tic_dir}\\s2.jpg", "use_product_ref": False,
            "voice_text": "Bên ngoài hộp giấy tím sương nhẹ gọn gàng, mỗi gói hai miếng đóng tách riêng sạch sẽ, mang đi làm rất tiện ạ.",
            "video_prompt": "Animate this exact AI studio character image seamlessly in crisp daylight. Keep dark eyes, modest dusty sage-green wrap dress, and the exact frosted lavender-blue Ticcis 2-piece box and opened curved white pantyliner completely unchanged. Smooth gentle product presentation. Vietnamese dialogue: \"Bên ngoài hộp giấy tím sương nhẹ gọn gàng, mỗi gói hai miếng đóng tách riêng sạch sẽ, mang đi làm rất tiện ạ.\""
        },
        {
            "scene_number": 3, "duration_sec": 10, "anchor_path": f"{tic_dir}\\s1.jpg", "use_product_ref": False,
            "voice_text": "Chất vải mềm mịn chạm vào rất êm, kết hợp hương tuyết liên dịu nhẹ giúp chị em thấy thoáng mát dễ chịu suốt cả ngày.",
            "video_prompt": "Animate this exact AI studio character image smoothly with calm reassuring specialist tone. Keep modest dusty sage-green dress and Ticcis box unchanged. Vietnamese dialogue: \"Chất vải mềm mịn chạm vào rất êm, kết hợp hương tuyết liên dịu nhẹ giúp chị em thấy thoáng mát dễ chịu suốt cả ngày.\""
        },
        {
            "scene_number": 4, "duration_sec": 10, "anchor_path": f"{tic_dir}\\s4.jpg", "use_product_ref": False,
            "voice_text": "Combo hai gói nhỏ gọn giá đang rất hời, chị bấm giỏ vàng bên dưới đặt ngay về dùng thử cho thoải mái nhé!",
            "video_prompt": "Animate this exact AI studio character image warmly smiling and gesturing gracefully downward-left toward the basket while holding the exact frosted lavender-blue Ticcis box. Keep modest sage-green dress unchanged. Vietnamese dialogue: \"Combo hai gói nhỏ gọn giá đang rất hời, chị bấm giỏ vàng bên dưới đặt ngay về dùng thử cho thoải mái nhé!\""
        },
    ],
    "post_production": {"subtitle": {"enabled": False}, "product_slide_overlay": {"enabled": False}, "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False}, "ambient_bed": {"enabled": False}}
})

post_job({
    "product_id": "1737732797848717039",
    "character_id": "nv3",
    "template_id": "MACRO-HAND-SILENT",
    "job_name": "Ticcis V1 Macro Softness",
    "aspect_ratio": "9:16",
    "continuity_mode": "independent",
    "anchor": {"reuse_shared_anchor": False, "image_path": f"{tic_dir}\\s3_macro.jpg"},
    "scenes": [
        {
            "scene_number": 1, "duration_sec": 8, "anchor_path": f"{tic_dir}\\s3_macro.jpg", "use_product_ref": False,
            "voice_text": "",
            "video_prompt": "MACRO-HAND-SILENT. Pure silent top-down hands-only macro close-up (STRICTLY NO human face, NO head, NO torso, NO speech). Keep ONLY the clean hand gently pressing and touching the soft breathable quilted cotton surface of the unwrapped white curved Ticcis liner next to the frosted lavender-blue Ticcis box on bright wooden table."
        }
    ],
    "post_production": {"subtitle": {"enabled": False}, "product_slide_overlay": {"enabled": False}, "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False}, "ambient_bed": {"enabled": False}}
})

post_job({
    "product_id": "1737452524153047008",
    "character_id": "nv3",
    "template_id": "01_comment_gian_tiep",
    "job_name": "OngTay V4 Beige Wrap Talk S1-S4",
    "aspect_ratio": "9:16",
    "continuity_mode": "independent",
    "anchor": {"reuse_shared_anchor": False, "image_path": f"{ot4_dir}\\s1.jpg"},
    "scenes": [
        {
            "scene_number": 1, "duration_sec": 10, "anchor_path": f"{ot4_dir}\\s1.jpg", "use_product_ref": False,
            "voice_text": "Đeo ống tay chống nắng chạy xe có bị tuột không em! Dạ bản xỏ ngón co giãn ôm tay cực chắc luôn ạ!",
            "video_prompt": "Animate this exact AI studio character image cleanly in sunlit bright daylight. Keep modest covered-shoulder cream-beige wrap dress, sunny porch setting, and ice-silk sleeves completely unchanged. Friendly confident smile and subtle hand gesture. Vietnamese dialogue: \"Đeo ống tay chống nắng chạy xe có bị tuột không em! Dạ bản xỏ ngón co giãn ôm tay cực chắc luôn ạ!\""
        },
        {
            "scene_number": 2, "duration_sec": 10, "anchor_path": f"{ot4_dir}\\s2.jpg", "use_product_ref": False,
            "voice_text": "Chất thun lạnh mềm mịn sờ rất mát da, thiết kế xỏ ngón che luôn mu bàn tay giúp mình chạy nắng thoải mái hơn nhiều.",
            "video_prompt": "Animate this exact AI studio character image smoothly. Keep modest cream-beige wrap dress and worn thumbhole cooling sleeve completely unchanged while showing natural hand flex. Vietnamese dialogue: \"Chất thun lạnh mềm mịn sờ rất mát da, thiết kế xỏ ngón che luôn mu bàn tay giúp mình chạy nắng thoải mái hơn nhiều.\""
        },
        {
            "scene_number": 3, "duration_sec": 10, "anchor_path": f"{ot4_dir}\\s1.jpg", "use_product_ref": False,
            "voice_text": "Độ đàn hồi bốn chiều kéo nhẹ thoải mái mà vẫn ôm gọn bắp tay, đường may chắc chắn không lo xù lông sau nhiều lần giặt.",
            "video_prompt": "Animate this exact AI studio character image speaking smoothly with calm explanatory tone. Keep modest cream-beige wrap dress unchanged. Vietnamese dialogue: \"Độ đàn hồi bốn chiều kéo nhẹ thoải mái mà vẫn ôm gọn bắp tay, đường may chắc chắn không lo xù lông sau nhiều lần giặt.\""
        },
        {
            "scene_number": 4, "duration_sec": 10, "anchor_path": f"{ot4_dir}\\s4.jpg", "use_product_ref": False,
            "voice_text": "Một set gồm đủ màu dễ phối đồ đi làm đi chơi, chị em bấm giỏ vàng góc trái chốt ngay combo hời nhé!",
            "video_prompt": "Animate this exact AI studio character image smiling warmly and pointing smoothly downward-left to bottom-left corner while holding cooling arm sleeves. Keep modest cream-beige wrap dress unchanged. Vietnamese dialogue: \"Một set gồm đủ màu dễ phối đồ đi làm đi chơi, chị em bấm giỏ vàng góc trái chốt ngay combo hời nhé!\""
        },
    ],
    "post_production": {"subtitle": {"enabled": False}, "product_slide_overlay": {"enabled": False}, "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False}, "ambient_bed": {"enabled": False}}
})

post_job({
    "product_id": "1737452524153047008",
    "character_id": "nv3",
    "template_id": "01_comment_gian_tiep",
    "job_name": "OngTay V5 SkyBlue Wrap Talk S1-S4",
    "aspect_ratio": "9:16",
    "continuity_mode": "independent",
    "anchor": {"reuse_shared_anchor": False, "image_path": f"{ot5_dir}\\s1.jpg"},
    "scenes": [
        {
            "scene_number": 1, "duration_sec": 10, "anchor_path": f"{ot5_dir}\\s1.jpg", "use_product_ref": False,
            "voice_text": "Cùng ống tay lụa băng mà mẫu này nhìn gọn thế em! Dạ chất vải dày dặn giữ form cực đẹp luôn chị ơi!",
            "video_prompt": "Animate this exact AI studio character image clearly in warm daylight. Keep modest covered-shoulder dusty sky-blue wrap dress and cooling arm sleeves unchanged. Natural friendly smile and conversational gesture. Vietnamese dialogue: \"Cùng ống tay lụa băng mà mẫu này nhìn gọn thế em! Dạ chất vải dày dặn giữ form cực đẹp luôn chị ơi!\""
        },
        {
            "scene_number": 2, "duration_sec": 10, "anchor_path": f"{ot5_dir}\\s2.jpg", "use_product_ref": False,
            "voice_text": "Bảng màu pastel hồng phấn, tím nhạt với trắng kem lên tay rất xinh, thấm hút mồ hôi nhanh nên mặc ngoài trời không hề bí rít.",
            "video_prompt": "Animate this exact AI studio character image gracefully showing the pastel thumbhole arm sleeve and folded lavender pack. Keep modest dusty sky-blue wrap dress unchanged. Vietnamese dialogue: \"Bảng màu pastel hồng phấn, tím nhạt với trắng kem lên tay rất xinh, thấm hút mồ hôi nhanh nên mặc ngoài trời không hề bí rít.\""
        },
        {
            "scene_number": 3, "duration_sec": 10, "anchor_path": f"{ot5_dir}\\s1.jpg", "use_product_ref": False,
            "voice_text": "Kéo giãn mạnh tay cũng không mất dáng, bản chun phía trên mềm êm không hằn đỏ bắp tay khi đeo liên tục nhiều tiếng.",
            "video_prompt": "Animate this exact AI studio character image speaking warmly with reassuring posture. Keep modest dusty sky-blue wrap dress unchanged. Vietnamese dialogue: \"Kéo giãn mạnh tay cũng không mất dáng, bản chun phía trên mềm êm không hằn đỏ bắp tay khi đeo liên tục nhiều tiếng.\""
        },
        {
            "scene_number": 4, "duration_sec": 10, "anchor_path": f"{ot5_dir}\\s4.jpg", "use_product_ref": False,
            "voice_text": "Combo tiện lợi cả gia đình đều dùng được khi ra đường, mọi người ghé giỏ hàng bên dưới tham khảo và đặt liền nhé!",
            "video_prompt": "Animate this exact AI studio character image smiling brightly and pointing gently downward-left toward the basket while holding stacked pastel sleeves. Keep modest dusty sky-blue wrap dress unchanged. Vietnamese dialogue: \"Combo tiện lợi cả gia đình đều dùng được khi ra đường, mọi người ghé giỏ hàng bên dưới tham khảo và đặt liền nhé!\""
        },
    ],
    "post_production": {"subtitle": {"enabled": False}, "product_slide_overlay": {"enabled": False}, "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False}, "ambient_bed": {"enabled": False}}
})
