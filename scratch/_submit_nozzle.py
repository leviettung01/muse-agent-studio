import json, urllib.request

API = "http://127.0.0.1:18630/api/v1/jobs"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")

def post_job(payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(API, data=data, headers={"Content-Type": "application/json", "X-API-Key": KEY})
    with urllib.request.urlopen(req, timeout=20) as r:
        j = json.loads(r.read().decode("utf-8"))["job"]
        print("SUBMITTED:", j["id"], j["job_name"])
        return j["id"]

ndir = r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\new_1737922"

post_job({
    "product_id": "1737922754316830483",
    "character_id": "nv3",
    "template_id": "01_comment_gian_tiep",
    "job_name": "Nozzle V1 Terracotta Talk S1-S4",
    "aspect_ratio": "9:16",
    "continuity_mode": "independent",
    "anchor": {"reuse_shared_anchor": False, "image_path": f"{ndir}\\v1\\s1.jpg"},
    "scenes": [
        {
            "scene_number": 1, "duration_sec": 10, "anchor_path": f"{ndir}\\v1\\s1.jpg", "use_product_ref": False,
            "voice_text": "Bồn rửa bát hay vòi nước nhà hay bắn tung tóe nước thế em! Dạ chị lắp ngay đầu vòi tăng áp một nghìn lỗ này nhé!",
            "video_prompt": "Animate this exact AI studio character image neatly in bright natural kitchen daylight. Keep dark eyes, modest covered-shoulder short-sleeve terracotta-coral wrap midi dress, modern kitchen sink background, and the exact red-black-green 1000-hole faucet nozzle in her right hand unchanged. Warm helpful smile and conversational hand gesture. Vietnamese dialogue: \"Bồn rửa bát hay vòi nước nhà hay bắn tung tóe nước thế em! Dạ chị lắp ngay đầu vòi tăng áp một nghìn lỗ này nhé!\""
        },
        {
            "scene_number": 2, "duration_sec": 10, "anchor_path": f"{ndir}\\v1\\s2.jpg", "use_product_ref": False,
            "voice_text": "Thiết kế nhỏ gọn với nhựa cứng cáp, mặt phun inox một nghìn lỗ siêu mịn giúp dòng nước êm mà vẫn gom tia rất đều.",
            "video_prompt": "Animate this exact AI studio character image smoothly. Keep modest terracotta-coral wrap dress and the compact red-black-silver-green 1000-hole booster nozzle resting cleanly on her palm unchanged as she rotates it gently so viewers see the details. Vietnamese dialogue: \"Thiết kế nhỏ gọn với nhựa cứng cáp, mặt phun inox một nghìn lỗ siêu mịn giúp dòng nước êm mà vẫn gom tia rất đều.\""
        },
        {
            "scene_number": 3, "duration_sec": 10, "anchor_path": f"{ndir}\\v1\\s1.jpg", "use_product_ref": False,
            "voice_text": "Vặn nhẹ vào ren hai bảy vài giây là dùng liền, tia nước mịn đều giúp tiết kiệm nước mà không bắn ướt áo.",
            "video_prompt": "Animate this exact AI studio character image smoothly explaining installation. Keep modest terracotta-coral wrap dress and nozzle unchanged. Vietnamese dialogue: \"Vặn nhẹ vào ren hai bảy vài giây là dùng liền, tia nước mịn đều giúp tiết kiệm nước mà không bắn ướt áo.\""
        },
        {
            "scene_number": 4, "duration_sec": 10, "anchor_path": f"{ndir}\\v1\\s4.jpg", "use_product_ref": False,
            "voice_text": "Giá chỉ mười mấy nghìn một chiếc cực kỳ hời, mọi người bấm giỏ vàng bên dưới sắm vài cái dùng quanh nhà nha!",
            "video_prompt": "Animate this exact AI studio character image smiling brightly while holding the red-black-green nozzle cleanly and gesturing gracefully downward-left toward the basket. Keep modest terracotta-coral dress unchanged. Vietnamese dialogue: \"Giá chỉ mười mấy nghìn một chiếc cực kỳ hời, mọi người bấm giỏ vàng bên dưới sắm vài cái dùng quanh nhà nha!\""
        },
    ],
    "post_production": {"subtitle": {"enabled": False}, "product_slide_overlay": {"enabled": False}, "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False}, "ambient_bed": {"enabled": False}}
})

post_job({
    "product_id": "1737922754316830483",
    "character_id": "nv3",
    "template_id": "MACRO-HAND-SILENT",
    "job_name": "Nozzle V1 Macro Spray",
    "aspect_ratio": "9:16",
    "continuity_mode": "independent",
    "anchor": {"reuse_shared_anchor": False, "image_path": f"{ndir}\\v1\\s3_macro.jpg"},
    "scenes": [
        {
            "scene_number": 1, "duration_sec": 8, "anchor_path": f"{ndir}\\v1\\s3_macro.jpg", "use_product_ref": False,
            "voice_text": "",
            "video_prompt": "MACRO-HAND-SILENT. Pure silent close-up hands-only macro (STRICTLY NO human face, NO head, NO torso, NO speech). Keep ONLY the two clean hands gripping and adjusting the exact red-black-silver-green 1000-hole faucet booster nozzle attached to the sink tap while silky-fine dense parallel micro-streams flow evenly downward into the stainless sink basin with zero splashing."
        }
    ],
    "post_production": {"subtitle": {"enabled": False}, "product_slide_overlay": {"enabled": False}, "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False}, "ambient_bed": {"enabled": False}}
})

post_job({
    "product_id": "1737922754316830483",
    "character_id": "nv3",
    "template_id": "03_gia_dung",
    "job_name": "Nozzle V2 Teal Utility Talk S1-S4",
    "aspect_ratio": "9:16",
    "continuity_mode": "independent",
    "anchor": {"reuse_shared_anchor": False, "image_path": f"{ndir}\\v2\\s1.jpg"},
    "scenes": [
        {
            "scene_number": 1, "duration_sec": 10, "anchor_path": f"{ndir}\\v2\\s1.jpg", "use_product_ref": False,
            "voice_text": "Rửa rau hay cọ bồn rửa mà vòi nước chảy yếu lại bắn tèm lem thì chị em đổi ngay sang đầu vòi này nha!",
            "video_prompt": "Animate this exact AI studio character image cleanly in sunlit utility kitchen daylight. Keep dark eyes, modest covered-shoulder short-sleeve deep sage-teal wrap midi dress, and BOTH compact red-black-silver-green 1000-hole faucet nozzles held in her palm unchanged. Expressive helpful expression. Vietnamese dialogue: \"Rửa rau hay cọ bồn rửa mà vòi nước chảy yếu lại bắn tèm lem thì chị em đổi ngay sang đầu vòi này nha!\""
        },
        {
            "scene_number": 2, "duration_sec": 10, "anchor_path": f"{ndir}\\v2\\s2.jpg", "use_product_ref": False,
            "voice_text": "Đầu vòi phun sương một nghìn lỗ ren chuẩn hai bảy, nhà nào dùng ren hai mốt chỉ cần gắn thêm cút nối là vừa khít ạ.",
            "video_prompt": "Animate this exact AI studio character image smoothly showing the exact red-black-green 1000-hole nozzle angled cleanly to display the green top collar and silver spray plate. Keep modest sage-teal wrap dress unchanged. Vietnamese dialogue: \"Đầu vòi phun sương một nghìn lỗ ren chuẩn hai bảy, nhà nào dùng ren hai mốt chỉ cần gắn thêm cút nối là vừa khít ạ.\""
        },
        {
            "scene_number": 3, "duration_sec": 10, "anchor_path": f"{ndir}\\v2\\s1.jpg", "use_product_ref": False,
            "voice_text": "Tia nước tơi mịn xòe rộng trên từng lá rau xanh, làm sạch bùn đất nhanh hơn mà lá rau không bị dập nát.",
            "video_prompt": "Animate this exact AI studio character image warmly speaking with calm clear voice. Keep modest sage-teal wrap dress unchanged. Vietnamese dialogue: \"Tia nước tơi mịn xòe rộng trên từng lá rau xanh, làm sạch bùn đất nhanh hơn mà lá rau không bị dập nát.\""
        },
        {
            "scene_number": 4, "duration_sec": 10, "anchor_path": f"{ndir}\\v2\\s4.jpg", "use_product_ref": False,
            "voice_text": "Combo hai ba chiếc giá siêu rẻ dùng cho cả bếp và sân vườn, bấm giỏ hàng bên dưới đặt liền tay mọi người nhé!",
            "video_prompt": "Animate this exact AI studio character image smiling brightly while holding the red-black-green nozzle cleanly and pointing smoothly downward-left to bottom-left corner. Keep modest sage-teal dress unchanged. Vietnamese dialogue: \"Combo hai ba chiếc giá siêu rẻ dùng cho cả bếp và sân vườn, bấm giỏ hàng bên dưới đặt liền tay mọi người nhé!\""
        },
    ],
    "post_production": {"subtitle": {"enabled": False}, "product_slide_overlay": {"enabled": False}, "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False}, "ambient_bed": {"enabled": False}}
})

post_job({
    "product_id": "1737922754316830483",
    "character_id": "nv3",
    "template_id": "MACRO-HAND-SILENT",
    "job_name": "Nozzle V2 Macro Veggies",
    "aspect_ratio": "9:16",
    "continuity_mode": "independent",
    "anchor": {"reuse_shared_anchor": False, "image_path": f"{ndir}\\v2\\s3_macro.jpg"},
    "scenes": [
        {
            "scene_number": 1, "duration_sec": 8, "anchor_path": f"{ndir}\\v2\\s3_macro.jpg", "use_product_ref": False,
            "voice_text": "",
            "video_prompt": "MACRO-HAND-SILENT. Pure silent close-up hands-only macro (STRICTLY NO human face, NO head, NO torso, NO speech). Keep ONLY the two clean hands gently tossing and rinsing crisp green lettuce leaves inside a perforated stainless colander beneath soft wide silky 1000-hole rain micro-streams flowing cleanly out of the red-and-black booster nozzle above."
        }
    ],
    "post_production": {"subtitle": {"enabled": False}, "product_slide_overlay": {"enabled": False}, "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False}, "ambient_bed": {"enabled": False}}
})
