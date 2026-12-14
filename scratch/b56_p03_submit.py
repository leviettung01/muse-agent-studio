import json, os, urllib.request

BASE = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio"
PID = "1738451138920547636"
PROJ = os.path.join(BASE, "data", "projects", PID)
OUT = os.path.join(BASE, "scratch", "b56", "p03")
os.makedirs(OUT, exist_ok=True)

settings = json.load(open(os.path.join(BASE, "data", "settings.json"), "r", encoding="utf-8"))
headers = {"Content-Type": "application/json", "Authorization": f"Bearer {settings['api_key']}"}
A = lambda k: os.path.join(PROJ, k)

EYE_LOCK = (
    "STRICT IDENTITY & EYE COLOR LOCK: Preserve this exact young Vietnamese woman's face, silky half-up black hair, "
    "and exact natural very dark brown-black Vietnamese eyes with deep obsidian-brown irises throughout every frame — "
    "NEVER blue, gray, green, hazel, or color-shifting eyes."
)

def make_tabletop_prompt(outfit_room: str, props: str, gesture: str, dialogue: str) -> str:
    return (
        f"Animate this exact young Vietnamese household specialist {outfit_room} from the attached anchor image. {EYE_LOCK} "
        f"STATIC LOCKED TRIPOD CAMERA. TABLETOP STILL-LIFE LOCK: {props} sit 100% motionless and permanently anchored on the tabletop surface "
        f"from frame 1 to the final frame — ZERO items picked up, ZERO disappearing, ZERO morphing or label shifting. "
        f"EMPTY HANDS LOCK: {gesture} (both hands stay completely empty with 5 anatomically normal fingers each). "
        f"Natural Southern Vietnamese female lip-sync and energetic trustworthy expert delivery. "
        f"Vietnamese dialogue: \"{dialogue}\""
    )

def make_preheld_prompt(outfit_room: str, item_desc: str, hand_side: str, free_side: str, free_action: str, dialogue: str) -> str:
    return (
        f"Animate this exact young Vietnamese household specialist {outfit_room} from the attached anchor image. {EYE_LOCK} "
        f"STATIC LOCKED TRIPOD CAMERA. PRE-HELD SINGLE-ITEM LOCK. STEADY HAND-HOLD LOCK: The presenter is ALREADY holding "
        f"ONE single rigid {item_desc} steadily at chest height in her anatomically perfect 5-fingered {hand_side} hand. "
        f"Maintain 100% exact rigid shape, exact packaging artwork/logo, exact 5 normal fingers, and natural arm proportions from frame 1 to the final frame — "
        f"ONLY a calm, subtle 5-8 degree wrist tilt to catch natural daylight; ZERO dropping, ZERO morphing, ZERO vanishing, ZERO hand-switching; "
        f"all items on the desk stay 100% motionless. Her completely empty {free_side} hand {free_action}. "
        f"Natural Southern Vietnamese female lip-sync and warm expert delivery. "
        f"Vietnamese dialogue: \"{dialogue}\""
    )

def base_pp(comment_card=None):
    return {
        "target_resolution": "1080x1920", "fps": 30, "encoder": "auto", "audio_loudnorm": True,
        "subtitle": {"enabled": True, "template_id": "SUB-001"},
        "product_slide_overlay": {"enabled": False, "images": []},
        "broll_overlay": {"enabled": False, "overlays": []},
        "comment_card": comment_card if comment_card else {"enabled": False},
        "health_disclaimer": {"enabled": False, "text": ""},
        "product_dimensions": {"enabled": True, "text": "KT: 170x130mm", "alignment": 2, "font_size": 135},
        "bgm": {"enabled": False, "file": "", "volume": 0.18},
        "playback_speed": 1.03, "trim_scene_silence": True, "max_internal_pause_sec": 0.44,
        "comment_overlay": {"enabled": False}, "product_badge": {"enabled": False},
        "smooth_transitions": False,
        "voice_clone": {"enabled": True, "engine": "seed_vc", "cfg_rate": 0.55, "steps": 24},
    }

# V1 (4.72M-View Viral Style — Gia Gia 4 Packs + FREE 1000ml CHILL Tumbler)
v1_room = "in her deep navy-blue off-shoulder dress inside the bright sunlit modern home-living studio"
v1_props = "All 4 tall cream-yellow GiaGia capybara tissue packs and the lime-green 1000ml CHILL frog tumbler cup on the oak desk"
v1_s1 = "Mua một thùng bốn bịch giấy rút đáy Gia Gia mà được tặng hẳn chiếc bình nước một nghìn mi li lít siêu xinh này nè mấy chị! Cả thùng dùng mấy tháng mới hết cực kỳ tiết kiệm luôn."
v1_s2 = "Mỗi bịch giấy rút đáy có ba trăm năm mươi sáu tờ hai lớp, kích thước khổ giấy một trăm bảy mươi nhân một trăm ba mươi mi li mét, bốn bịch tổng cộng tới bảy trăm mười hai lần rút luôn ạ."
v1_s3 = "Giấy làm từ bột giấy thiên nhiên đạt quy chuẩn Bộ Công Thương, bề mặt mềm mịn thấm hút tốt, đặc biệt siêu dai không bụi giấy nên dùng lau mặt, lau bàn ăn hay cho bé nhỏ đều rất yên tâm."
v1_s4 = "Mua giấy tiện ích hằng ngày lại rinh thêm bình nước một nghìn mi li lít có quai xách kèm ống hút mang đi làm cực gọn. Mấy chị tranh thủ bấm giỏ hàng góc trái chọn màu bình mình thích nhé!"

job_v1 = {
    "product_id": PID, "character_id": "nv3", "template_id": "03_gia_dung_30_cong_thuc",
    "job_name": "B56 P03 V1 (Viral 4.7M Style NV3) — 1738451138920547636",
    "aspect_ratio": "9:16", "continuity_mode": "anchor_locked",
    "anchor": {"reuse_shared_anchor": False, "image_path": A("anchor_p03_v1_s1.jpg")},
    "scenes": [
        {"scene_number": 1, "anchor_path": A("anchor_p03_v1_s1.jpg"), "use_product_ref": False, "voice_text": v1_s1,
         "subtitle_phrases": [["Mua thùng 4 bịch giấy rút Gia Gia", 8], ["tặng hẳn bình nước CHILL 1000ml siêu xinh!", 9], ["cả thùng dùng mấy tháng mới hết siêu tiết kiệm!", 10]],
         "video_prompt": make_tabletop_prompt(v1_room, v1_props, "Left hand rests calmly on the oak desk edge; ONLY the empty open right hand gestures gracefully in mid-air at chest height", v1_s1)},
        {"scene_number": 2, "anchor_path": A("anchor_p03_v1_s2.jpg"), "use_product_ref": False, "voice_text": v1_s2,
         "subtitle_phrases": [["Mỗi bịch 356 tờ 2 lớp khổ 170x130mm", 9], ["4 bịch tổng cộng tới 712 lần rút siêu nhiều", 10], ["thiết kế rút đáy treo tường cực kỳ gọn sạch!", 10]],
         "video_prompt": make_preheld_prompt(v1_room, "tall cream-yellow GiaGia capybara tissue pack", "right", "left", "gestures smoothly near desk level while explaining", v1_s2)},
        {"scene_number": 3, "anchor_path": A("anchor_p03_v1_s3.jpg"), "use_product_ref": False, "voice_text": v1_s3,
         "subtitle_phrases": [["Bột giấy thiên nhiên đạt quy chuẩn Bộ Công Thương", 10], ["bề mặt mềm mịn thấm hút tốt, siêu dai không bụi", 11], ["lau mặt, lau bàn ăn hay dùng cho bé đều yên tâm!", 12]],
         "video_prompt": make_tabletop_prompt(v1_room, v1_props, "Left hand rests calmly near the oak desk edge; ONLY the empty open right hand gestures counting benefits naturally", v1_s3)},
        {"scene_number": 4, "anchor_path": A("anchor_p03_v1_s4.jpg"), "use_product_ref": False, "voice_text": v1_s4,
         "subtitle_phrases": [["Mua giấy lại rinh thêm bình 1000ml có quai và ống hút", 13], ["mang đi làm đi chơi siêu gọn xinh luôn", 9], ["bấm giỏ hàng góc trái chọn màu bình ngay nhé!", 10]],
         "video_prompt": make_preheld_prompt(v1_room, "pastel lime-green 1000ml CHILL frog tumbler cup with straw", "left", "right", "gestures warmly toward the lower-left cart area in the final 3 seconds", v1_s4)},
    ],
    "post_production": base_pp(),
}

# V2 (Template 01 Comment 01-A — Mắng Yêu Nghi Ngờ Ghi Nhầm Giá!)
v2_room = "in her ivory-cream blazer over a deep navy top inside the sunlit Nordic oak-slat studio"
v2_props = "All 4 tall cream-yellow GiaGia capybara tissue packs and the sky-blue 1000ml CHILL whale tumbler cup on the walnut-oak desk"
v2_cmt = "Shop ghi nhầm giá sao mà mua giấy tặng bình một lít to vậy?"
v2_s1 = "Shop ghi nhầm giá sao mà mua giấy tặng bình một lít to vậy? Ôi trời ơi không nhầm đâu chị ơi, mua đúng thùng bốn bịch giấy rút Gia Gia là được tặng ngay bình nước một nghìn mi li lít đó ạ!"
v2_s2 = "Tờ giấy kích thước chuẩn một trăm bảy mươi nhân một trăm ba mươi mi li mét, bốn bịch rút đáy treo tường tiện gọn với tổng cộng bảy trăm mười hai lần rút, treo bếp hay phòng khách đều siêu sạch sẽ."
v2_s3 = "Chất giấy làm từ bột nguyên sinh mềm mịn, dai chắc, không để lại vụn bụi khi lau tay hay lau mặt, đạt quy chuẩn chất lượng nên cả nhà từ người lớn tới trẻ nhỏ đều dùng cực kỳ thoải mái."
v2_s4 = "Bình nước đi kèm dung tích một nghìn mi li lít có nắp đậy, ống hút và quai cầm chắc chắn mang đi làm đi học rất tiện. Chị em bấm giỏ hàng góc trái đặt liền kẻo hết màu đẹp nhé!"

job_v2 = {
    "product_id": PID, "character_id": "nv3", "template_id": "01_comment_gian_tiep",
    "job_name": "B56 P03 V2 (Template 01 Comment 01-A NV3) — 1738451138920547636",
    "aspect_ratio": "9:16", "continuity_mode": "anchor_locked",
    "anchor": {"reuse_shared_anchor": False, "image_path": A("anchor_p03_v2_s1.jpg")},
    "scenes": [
        {"scene_number": 1, "anchor_path": A("anchor_p03_v2_s1.jpg"), "use_product_ref": False, "voice_text": v2_s1,
         "subtitle_phrases": [["\"Shop ghi nhầm giá sao mua giấy tặng bình 1 lít to vậy?\"", 13], ["Ôi trời ơi không nhầm đâu chị ơi!", 9], ["Mua thùng 4 bịch Gia Gia tặng ngay bình 1000ml đó ạ!", 13]],
         "video_prompt": make_tabletop_prompt(v2_room, v2_props, "She glances down briefly for 3 seconds reading the viewer comment with amused surprise then looks straight into camera reacting warmly; left hand rests calmly on the walnut desk edge while ONLY the empty open right hand gestures expressively", v2_s1)},
        {"scene_number": 2, "anchor_path": A("anchor_p03_v2_s2.jpg"), "use_product_ref": False, "voice_text": v2_s2,
         "subtitle_phrases": [["Khổ giấy chuẩn 170x130mm dày dặn siêu tiện", 9], ["4 bịch rút đáy tổng 712 lần rút thoải mái", 10], ["treo tường nhà bếp hay phòng khách cực gọn sạch!", 10]],
         "video_prompt": make_preheld_prompt(v2_room, "tall cream-yellow GiaGia capybara tissue pack", "right", "left", "gestures gently near desk level while explaining", v2_s2)},
        {"scene_number": 3, "anchor_path": A("anchor_p03_v2_s3.jpg"), "use_product_ref": False, "voice_text": v2_s3,
         "subtitle_phrases": [["Bột giấy nguyên sinh mềm mịn, dai chắc không bụi", 10], ["đạt quy chuẩn chất lượng an toàn cho cả nhà", 10], ["từ người lớn tới trẻ nhỏ dùng đều rất êm!", 10]],
         "video_prompt": make_tabletop_prompt(v2_room, v2_props, "Left hand rests calmly on the walnut desk edge; ONLY the empty open right hand gestures counting 1-2-3 features", v2_s3)},
        {"scene_number": 4, "anchor_path": A("anchor_p03_v2_s4.jpg"), "use_product_ref": False, "voice_text": v2_s4,
         "subtitle_phrases": [["Bình tặng 1000ml kèm nắp đậy, ống hút và quai xách", 12], ["mang đi làm đi học đựng nước siêu tiện", 9], ["bấm giỏ hàng góc trái đặt liền kẻo hết màu nhé!", 11]],
         "video_prompt": make_preheld_prompt(v2_room, "pastel sky-blue 1000ml CHILL whale tumbler cup with straw", "left", "right", "gestures warmly toward the lower-left cart area in the final 3 seconds", v2_s4)},
    ],
    "post_production": base_pp({"enabled": True, "style": "white_pill", "author": "my_linh_bepnha", "text": v2_cmt, "start_sec": 0.0, "end_sec": 5.5, "pos_y": 1310}),
}

# V3 (Template 01 Comment 01-C — Tả Thực Quà Tặng Đẹp Hơn Mua Riêng!)
v3_room = "in her champagne-beige silk collared long-sleeve blouse inside the sunlit travertine living-room studio"
v3_props = "All 4 tall cream-yellow GiaGia capybara tissue packs and the baby-pink 1000ml CHILL cat tumbler cup on the travertine table"
v3_cmt = "Giấy dai không bụi, bình tặng còn đẹp hơn bình mua riêng!"
v3_s1 = "Giấy dai không bụi, bình tặng còn đẹp hơn bình mua riêng! Nghe chị khen mà em mát ruột quá trời luôn! Mua thùng bốn bịch giấy rút Gia Gia mà rinh luôn bình nước một nghìn mi li lít cực hời ạ."
v3_s2 = "Thiết kế rút đáy thông minh treo gọn lên tường không tốn diện tích mặt bàn, khổ giấy một trăm bảy mươi nhân một trăm ba mươi mi li mét dày dặn hai lớp, rút từng tờ gọn gàng không bị kéo chùm."
v3_s3 = "Một thùng bốn bịch có tới bảy trăm mười hai lần rút, dùng thoải mái cho phòng khách, gian bếp lẫn bàn làm việc suốt mấy tháng liền, chất giấy bột thiên nhiên mềm dịu an toàn với mọi làn da."
v3_s4 = "Vừa có đủ giấy cao cấp dùng cả quý lại có thêm chiếc bình một nghìn mi li lít siêu xinh để uống đủ nước mỗi ngày. Các chị bấm giỏ hàng góc trái chốt ngay combo ưu đãi hôm nay nhé!"

job_v3 = {
    "product_id": PID, "character_id": "nv3", "template_id": "01_comment_gian_tiep",
    "job_name": "B56 P03 V3 (Template 01 Comment 01-C NV3) — 1738451138920547636",
    "aspect_ratio": "9:16", "continuity_mode": "anchor_locked",
    "anchor": {"reuse_shared_anchor": False, "image_path": A("anchor_p03_v3_s1.jpg")},
    "scenes": [
        {"scene_number": 1, "anchor_path": A("anchor_p03_v3_s1.jpg"), "use_product_ref": False, "voice_text": v3_s1,
         "subtitle_phrases": [["\"Giấy dai không bụi, bình tặng còn đẹp hơn mua riêng!\"", 11], ["Nghe chị khen mà em mát ruột quá trời luôn!", 10], ["Mua 4 bịch Gia Gia rinh luôn bình 1000ml siêu hời!", 12]],
         "video_prompt": make_tabletop_prompt(v3_room, v3_props, "She glances down briefly for 3 seconds reading the viewer comment then looks straight into camera with delighted warm reaction; left hand rests calmly on the travertine edge while ONLY the empty open right hand gestures warmly", v3_s1)},
        {"scene_number": 2, "anchor_path": A("anchor_p03_v3_s2.jpg"), "use_product_ref": False, "voice_text": v3_s2,
         "subtitle_phrases": [["Rút đáy treo tường thông minh siêu gọn bàn", 9], ["khổ giấy 170x130mm dày dặn 2 lớp cực dai", 10], ["rút từng tờ gọn gàng không bị kéo chùm!", 9]],
         "video_prompt": make_preheld_prompt(v3_room, "tall cream-yellow GiaGia capybara tissue pack", "right", "left", "gestures smoothly near table level while explaining", v3_s2)},
        {"scene_number": 3, "anchor_path": A("anchor_p03_v3_s3.jpg"), "use_product_ref": False, "voice_text": v3_s3,
         "subtitle_phrases": [["4 bịch tới 712 lần rút dùng suốt mấy tháng", 10], ["tiện cho phòng khách, gian bếp lẫn bàn làm việc", 10], ["bột giấy thiên nhiên mềm dịu an toàn làn da!", 10]],
         "video_prompt": make_tabletop_prompt(v3_room, v3_props, "Left hand rests calmly on the travertine edge; ONLY the empty open right hand gestures gracefully highlighting benefits", v3_s3)},
        {"scene_number": 4, "anchor_path": A("anchor_p03_v3_s4.jpg"), "use_product_ref": False, "voice_text": v3_s4,
         "subtitle_phrases": [["Vừa có đủ giấy dùng cả quý lại thêm bình 1000ml", 12], ["thiết kế trẻ trung nhắc uống đủ nước mỗi ngày", 10], ["bấm giỏ hàng góc trái chốt ngay combo hôm nay nhé!", 11]],
         "video_prompt": make_preheld_prompt(v3_room, "pastel baby-pink 1000ml CHILL cat tumbler cup with straw", "left", "right", "gestures warmly toward the lower-left cart area in the final 3 seconds", v3_s4)},
    ],
    "post_production": base_pp({"enabled": True, "style": "white_pill", "author": "ha_phuong_me2be", "text": v3_cmt, "start_sec": 0.0, "end_sec": 5.5, "pos_y": 1310}),
}

# Macro 6s Silent Cutaway
job_macro = {
    "product_id": PID, "character_id": "nv3", "template_id": "03_gia_dung_30_cong_thuc",
    "job_name": "B56 P03 Macro CHILL Tumbler + GiaGia Cutaway",
    "aspect_ratio": "9:16", "continuity_mode": "anchor_locked",
    "anchor": {"reuse_shared_anchor": False, "image_path": A("anchor_p03_macro.jpg")},
    "scenes": [{
        "scene_number": 1, "duration_sec": 6, "anchor_path": A("anchor_p03_macro.jpg"), "use_product_ref": False,
        "voice_text": "", "subtitle_phrases": [],
        "video_prompt": (
            "MACRO-HAND-SILENT. Pure silent macro close-up product showcase (NO face, NO speech, silent ambient room tone ONLY). "
            "Animate this exact sunlit close-up from the attached anchor image: a neat 5-fingered hand holding the pastel lime-green 1000ml "
            "'CHILL' frog tumbler cup with clear lid and green straw in front of two tall cream-yellow GiaGia KHĂN GIẤY ĐA NĂNG capybara tissue packs. "
            "Perform ONLY a slow, smooth, gentle 5-8 degree wrist tilt so daylight glides across the tumbler and crisp 'CHILL' logo; "
            "100% rigid tumbler shape, 5 normal fingers, ZERO morphing, ZERO text overlays."
        ),
    }],
    "post_production": {
        "target_resolution": "1080x1920", "fps": 30, "encoder": "auto", "audio_loudnorm": False,
        "subtitle": {"enabled": False}, "product_slide_overlay": {"enabled": False, "images": []},
        "broll_overlay": {"enabled": False, "overlays": []}, "comment_card": {"enabled": False},
        "health_disclaimer": {"enabled": False, "text": ""}, "product_dimensions": {"enabled": False, "text": ""},
        "bgm": {"enabled": False, "file": "", "volume": 0.0}, "playback_speed": 1.0,
        "trim_scene_silence": False, "voice_clone": {"enabled": False}, "smooth_transitions": False,
    },
}

submitted = {}
for key, payload in [("v1", job_v1), ("v2", job_v2), ("v3", job_v3), ("macro", job_macro)]:
    req = urllib.request.Request("http://127.0.0.1:18630/api/v1/jobs", data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    jid = res.get("job_id") or res.get("id") or (res.get("job") or {}).get("id")
    submitted[key] = jid
    print(f"SUBMITTED P03 {key}: {jid}", flush=True)

with open(os.path.join(OUT, "submitted_jobs.json"), "w", encoding="utf-8") as f:
    json.dump(submitted, f, ensure_ascii=False, indent=2)
