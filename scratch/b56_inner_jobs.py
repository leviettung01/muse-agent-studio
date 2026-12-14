import json, os, urllib.request

BASE = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio"
OUT = os.path.join(BASE, "scratch", "b56", "inner_upgrade")
os.makedirs(OUT, exist_ok=True)
settings = json.load(open(os.path.join(BASE, "data", "settings.json"), "r", encoding="utf-8"))
headers = {"Content-Type": "application/json", "Authorization": f"Bearer {settings['api_key']}"}

P02_PROJ = os.path.join(BASE, "data", "projects", "1737732797848717039")
P03_PROJ = os.path.join(BASE, "data", "projects", "1738451138920547636")

EYE_LOCK = (
    "STRICT IDENTITY & EYE COLOR LOCK: Preserve this exact young Vietnamese woman's face, silky half-up black hair, "
    "and exact natural very dark brown-black Vietnamese eyes with deep obsidian-brown irises throughout every frame — "
    "NEVER blue, gray, green, hazel, or color-shifting eyes."
)

def silent_macro(pid, name, anchor_path, prompt):
    return {
        "product_id": pid, "character_id": "nv3", "template_id": "03_gia_dung_30_cong_thuc",
        "job_name": name, "aspect_ratio": "9:16", "continuity_mode": "anchor_locked",
        "anchor": {"reuse_shared_anchor": False, "image_path": anchor_path},
        "scenes": [{
            "scene_number": 1, "duration_sec": 6, "anchor_path": anchor_path, "use_product_ref": False,
            "voice_text": "", "subtitle_phrases": [], "video_prompt": prompt,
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

job_p03_sheet = silent_macro(
    "1738451138920547636",
    "B56 P03 Inner Tissue Sheet Macro Cutaway",
    os.path.join(P03_PROJ, "anchor_p03_macro_sheet.jpg"),
    (
        "MACRO-HAND-SILENT. Pure silent macro close-up product showcase (NO face, NO speech, silent ambient room tone ONLY). "
        "Animate this exact sunlit close-up from the attached anchor image: a neat 5-fingered hand holding ONE crisp thick snow-white "
        "embossed 2-ply paper tissue sheet directly in front of the tall GiaGia KHĂN GIẤY ĐA NĂNG capybara tissue pack and lime-green 1000ml CHILL frog tumbler. "
        "The hand gently tilts and sways the thick soft quilted tissue sheet softly in natural sunlight so viewers see the smooth, tear-resistant, zero-dust paper texture; "
        "5 normal fingers, ZERO morphing, ZERO tearing, ZERO text overlays."
    ),
)

job_p02_pad_macro = silent_macro(
    "1737732797848717039",
    "B56 P02-PRO Inner Ticcis Pad Macro Cutaway",
    os.path.join(P02_PROJ, "anchor_p02_inner_macro.jpg"),
    (
        "MACRO-HAND-SILENT. Pure silent macro close-up product showcase (NO face, NO speech, silent ambient room tone ONLY). "
        "Animate this exact sunlit close-up from the attached anchor image: a neat 5-fingered hand holding ONE clean curved snow-white "
        "quilted cotton herbal liner pad showing its soft breathable embossed cotton surface and neat herbal center layer beside the pastel-blue Ticcis Hoa Tuyết Liên box and white lotus petals. "
        "Perform ONLY a slow, smooth, gentle 6-8 degree wrist tilt so natural window light glides across the ultra-thin quilted cotton surface; "
        "100% rigid exact pad shape, 5 normal fingers, ZERO morphing, ZERO text overlays."
    ),
)

# Upgraded P02-PRO Video (NV3 holding the REAL inner Ticcis pad & emotionally praising its structure + real benefits!)
p02_room = "in her ivory-cream blazer over a deep navy top inside the sunlit Nordic slatted-oak wellness atelier"
p02_props = "All three sealed pastel-blue Ticcis Hoa Tuyết Liên retail boxes standing upright on the walnut-oak desk"
p02_cmt = "Mày có bỏ lá gì không em mà chị dùng mát dịu nhẹ tênh suốt cả buổi?"
s1_txt = "Mày có bỏ lá gì không em mà chị dùng mát dịu nhẹ tênh suốt cả buổi? Ôi trời ơi đọc bình luận của chị mà em mê quá trời luôn! Không bỏ chất lạ gì đâu, để em mở luôn miếng thật bên trong cho chị xem cấu tạo nhé!"
s2_txt = "Mấy chị nhìn cận miếng lót thảo dược Hoa Tuyết Liên thật trên tay em nè! Bề mặt vải bông ép rãnh thoáng khí sờ vào mềm mịn như nhung, ở giữa là lõi tinh chất thảo mộc tự nhiên mỏng nhẹ mà êm vô cùng luôn!"
s3_txt = "Nhờ cấu tạo nhiều lớp siêu thoáng này mà dùng suốt tám tiếng đi làm hay đi chơi vẫn khô ráo dễ chịu, hoàn toàn không hầm bí khó chịu, lại thoảng hương thảo mộc thanh mát tự tin cực kỳ chị em ơi!"
s4_txt = "Mỗi miếng đều đóng gói riêng kín đáo sạch sẽ, bỏ túi xách mang đi đâu cũng tiện. Thật sự dùng qua một lần là ghiền cảm giác êm thoáng này luôn, các chị bấm giỏ hàng góc trái trải nghiệm ngay nhé!"

job_p02_pro = {
    "product_id": "1737732797848717039",
    "character_id": "nv3",
    "template_id": "01_comment_gian_tiep",
    "job_name": "B56 P02-PRO Inner-Pad Structure Showcase NV3 — 1737732797848717039",
    "aspect_ratio": "9:16",
    "continuity_mode": "anchor_locked",
    "anchor": {"reuse_shared_anchor": False, "image_path": os.path.join(P02_PROJ, "anchor_p02_v2_s1.jpg")},
    "scenes": [
        {
            "scene_number": 1,
            "anchor_path": os.path.join(P02_PROJ, "anchor_p02_v2_s1.jpg"),
            "use_product_ref": False,
            "voice_text": s1_txt,
            "subtitle_phrases": [
                ["\"Có bỏ lá gì không mà dùng mát dịu nhẹ tênh cả buổi?\"", 13],
                ["Đọc bình luận của chị mà em mê quá trời luôn!", 11],
                ["Để em mở luôn miếng thật bên trong xem cấu tạo nhé!", 12],
            ],
            "video_prompt": (
                f"Animate this exact young Vietnamese self-care specialist {p02_room} from the attached anchor image. {EYE_LOCK} "
                f"STATIC LOCKED TRIPOD CAMERA. TABLETOP STILL-LIFE LOCK: {p02_props} sit 100% motionless on the walnut desk — ZERO morphing or vanishing. "
                f"EMPTY HANDS LOCK: She glances down briefly for 3 seconds reading the viewer comment then looks straight into camera with genuine heartfelt excitement; "
                f"left hand rests calmly on the walnut desk edge while ONLY the empty open right hand gestures warmly. "
                f"Warm heartfelt expressive Southern Vietnamese female lip-sync. Vietnamese dialogue: \"{s1_txt}\""
            ),
        },
        {
            "scene_number": 2,
            "anchor_path": os.path.join(P02_PROJ, "anchor_p02_inner_s2.jpg"),
            "use_product_ref": False,
            "voice_text": s2_txt,
            "subtitle_phrases": [
                ["Nhìn cận miếng lót Hoa Tuyết Liên thật trên tay em nè!", 12],
                ["Bề mặt vải bông ép rãnh thoáng khí mềm mịn như nhung", 12],
                ["lõi tinh chất thảo mộc tự nhiên mỏng nhẹ êm vô cùng!", 12],
            ],
            "video_prompt": (
                f"Animate this exact young Vietnamese self-care specialist {p02_room} from the attached anchor image. {EYE_LOCK} "
                f"STATIC LOCKED TRIPOD CAMERA. PRE-HELD SINGLE-ITEM LOCK. STEADY HAND-HOLD LOCK: She is ALREADY holding ONE single clean curved snow-white "
                f"quilted cotton herbal liner pad steadily by its outer edge at chest height in her anatomically perfect 5-fingered right hand. "
                f"Maintain 100% exact curved white quilted pad shape, exact embossed surface texture, exact 5 normal fingers, and natural arm proportions from frame 1 to the final frame — "
                f"ONLY a calm, subtle 5-8 degree wrist tilt so natural light reveals the ultra-soft cotton surface; ZERO bending wildly, ZERO morphing, ZERO vanishing, ZERO hand-switching; "
                f"the two Ticcis boxes and white sealed pouch on the desk stay 100% motionless. Her empty left hand gestures warmly with genuine heartfelt admiration praising the texture. "
                f"Warm authentic emotional Southern Vietnamese female lip-sync. Vietnamese dialogue: \"{s2_txt}\""
            ),
        },
        {
            "scene_number": 3,
            "anchor_path": os.path.join(P02_PROJ, "anchor_p02_v2_s3.jpg"),
            "use_product_ref": False,
            "voice_text": s3_txt,
            "subtitle_phrases": [
                ["Cấu tạo nhiều lớp siêu thoáng, dùng 8 tiếng vẫn khô ráo", 12],
                ["hoàn toàn không hầm bí khó chịu chút nào luôn", 10],
                ["thoảng hương thảo mộc thanh mát tự tin cực kỳ!", 10],
            ],
            "video_prompt": (
                f"Animate this exact young Vietnamese self-care specialist {p02_room} from the attached anchor image. {EYE_LOCK} "
                f"STATIC LOCKED TRIPOD CAMERA. TABLETOP STILL-LIFE LOCK: {p02_props} sit 100% motionless on the walnut desk — ZERO morphing or vanishing. "
                f"EMPTY HANDS LOCK: Left hand rests calmly near the walnut desk edge; ONLY the empty open right hand gestures expressively and sincerely praising the all-day breathable comfort. "
                f"Warm heartfelt Southern Vietnamese female lip-sync. Vietnamese dialogue: \"{s3_txt}\""
            ),
        },
        {
            "scene_number": 4,
            "anchor_path": os.path.join(P02_PROJ, "anchor_p02_v2_s4.jpg"),
            "use_product_ref": False,
            "voice_text": s4_txt,
            "subtitle_phrases": [
                ["Đóng gói riêng kín đáo sạch sẽ, bỏ túi cực tiện", 11],
                ["dùng qua một lần là ghiền cảm giác êm thoáng này luôn", 12],
                ["bấm giỏ hàng góc trái trải nghiệm ngay chị em nhé!", 11],
            ],
            "video_prompt": (
                f"Animate this exact young Vietnamese self-care specialist {p02_room} from the attached anchor image. {EYE_LOCK} "
                f"STATIC LOCKED TRIPOD CAMERA. PRE-HELD SINGLE-ITEM LOCK. STEADY HAND-HOLD LOCK: She is ALREADY holding ONE single sealed pastel-blue "
                f"Ticcis Hoa Tuyết Liên retail box steadily at chest height in her 5-fingered left hand (viewer's right) — 100% rigid box shape, calm 5-8 degree wrist tilt ONLY, ZERO morphing; "
                f"her completely empty right hand gestures warmly toward the lower-left cart area in the final 3 seconds. "
                f"Warm authentic emotional Southern Vietnamese female lip-sync. Vietnamese dialogue: \"{s4_txt}\""
            ),
        },
    ],
    "post_production": {
        "target_resolution": "1080x1920", "fps": 30, "encoder": "auto", "audio_loudnorm": True,
        "subtitle": {"enabled": True, "template_id": "SUB-001"},
        "product_slide_overlay": {"enabled": False, "images": []},
        "broll_overlay": {"enabled": False, "overlays": []},
        "comment_card": {"enabled": True, "style": "white_pill", "author": "minh_thu_vp93", "text": p02_cmt, "start_sec": 0.0, "end_sec": 5.5, "pos_y": 1310},
        "health_disclaimer": {"enabled": True, "text": "Hiệu quả cảm nhận tùy thuộc vào cơ địa từng người."},
        "product_dimensions": {"enabled": False, "text": "", "alignment": 3, "font_size": 34},
        "bgm": {"enabled": False, "file": "", "volume": 0.18},
        "playback_speed": 1.03, "trim_scene_silence": True, "max_internal_pause_sec": 0.44,
        "comment_overlay": {"enabled": False}, "product_badge": {"enabled": False},
        "smooth_transitions": False,
        "voice_clone": {"enabled": True, "engine": "seed_vc", "cfg_rate": 0.55, "steps": 24},
    },
}

submitted = {}
for k, p in [("p03_sheet", job_p03_sheet), ("p02_pad_macro", job_p02_pad_macro), ("p02_pro", job_p02_pro)]:
    req = urllib.request.Request("http://127.0.0.1:18630/api/v1/jobs", data=json.dumps(p).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    jid = res.get("job_id") or res.get("id") or (res.get("job") or {}).get("id")
    submitted[k] = jid
    print(f"SUBMITTED {k}: {jid}", flush=True)

with open(os.path.join(OUT, "submitted_jobs.json"), "w", encoding="utf-8") as f:
    json.dump(submitted, f, ensure_ascii=False, indent=2)
