import json
import pathlib
import re
from typing import Any

from .config import TEMPLATES_DIR

VIDEO_TEMPLATE_FOLDERS = [
    ("001", "nha_xuong", "Nhà Xưởng"),
    ("002", "do_an_vat_pov_voice", "Đồ Ăn Vặt POV (Có Voice)"),
    ("003", "do_an_vat", "Đồ Ăn Vặt"),
    ("004", "motion_control_video_fashion", "Motion Control Video Fashion"),
    ("005", "cooking_pov_storyboard", "Nấu Ăn POV Storyboard"),
    ("006", "fashion_transformation", "Bien Hinh Thoi Trang"),
    ("007", "suc_khoe_tpcn", "Sức khoẻ_TPCN"),
    ("008", "my_pham_skincare", "Mỹ Phẩm & Skincare"),
]

DOC_FILENAMES = ("ROLE_SKILL.md", "SKILL.md", "KICH_BAN.md", "PROMPT_TEMPLATES.md", "RENDER.md", "WORKFLOW_GUIDE.md", "MASTER_PROMPT.md", "SOURCE_SOP.md")


def _load_json(path: pathlib.Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


class TemplateRegistry:
    def __init__(self, base_dir: pathlib.Path = TEMPLATES_DIR):
        self.base_dir = base_dir

    def list_video_templates(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        seen_folders: set[str] = set()
        for code, tid, folder in VIDEO_TEMPLATE_FOLDERS:
            fdir = self.base_dir / folder
            if not fdir.is_dir():
                continue
            seen_folders.add(folder)
            cfg = _load_json(fdir / "template_config.json", {})
            out.append(self._summarize_video_template(code, tid, folder, fdir, cfg))
        # Also include any custom user-added folders with template_config.json
        if self.base_dir.is_dir():
            for child in sorted(self.base_dir.iterdir()):
                if not child.is_dir() or child.name in seen_folders:
                    continue
                if child.name in ("Character_Sheet_Templates", "Subtitle_Templates", "Thumbnail_Templates", "Fashion_Catalog", "role_skills", "saved_workflows"):
                    continue
                if (child / "template_config.json").is_file():
                    cfg = _load_json(child / "template_config.json", {})
                    code = str(cfg.get("code") or "099")
                    tid = str(cfg.get("id") or re.sub(r"\W+", "_", child.name.lower()).strip("_"))
                    out.append(self._summarize_video_template(code, tid, child.name, child, cfg))
        return out

    def _summarize_video_template(self, code: str, tid: str, folder: str, fdir: pathlib.Path, cfg: dict[str, Any]) -> dict[str, Any]:
        # Muse AI adapted defaults
        scenes = int(cfg.get("scenes_per_video") or 3)
        dur = int(cfg.get("scene_duration_sec") or 10)
        needs_char = tid not in ("do_an_vat_pov_voice", "do_an_vat", "cooking_pov_storyboard")
        continuity = "anchor_locked" if tid in ("nha_xuong", "do_an_vat_pov_voice", "suc_khoe_tpcn", "my_pham_skincare") else "end_frame_chain"
        overlay_layout = cfg.get("overlay_layout") or (
            "top_left_compact" if tid == "suc_khoe_tpcn" else ("none" if tid in ("motion_control_video_fashion", "cooking_pov_storyboard", "fashion_transformation") else "top_left")
        )
        default_sub = "SUB-001" if tid in ("nha_xuong", "suc_khoe_tpcn") else ("SUB-002" if "do_an_vat" in tid else "SUB-010")
        has_sub = bool(cfg.get("has_subtitles", tid not in ("motion_control_video_fashion", "fashion_transformation")))
        docs = [fn for fn in DOC_FILENAMES if (fdir / fn).is_file()]
        return {
            "code": str(cfg.get("code") or code),
            "id": f"{code}_{tid}",
            "slug": tid,
            "folder": folder,
            "name": cfg.get("name") or folder,
            "category": cfg.get("category") or "Tổng hợp",
            "scenes_per_video": scenes,
            "scene_duration_sec": dur,
            "total_duration_sec": scenes * dur,
            "aspect_ratio": cfg.get("video_aspect") or "9:16",
            "needs_character": needs_char,
            "continuity_mode": continuity,
            "has_subtitles": has_sub,
            "default_subtitle_id": default_sub,
            "overlay_layout": overlay_layout,
            "enable_comment_card": tid == "suc_khoe_tpcn",
            "enable_health_disclaimer": tid == "suc_khoe_tpcn",
            "docs": docs,
        }

    def resolve_video_template(self, code_or_id: str) -> tuple[dict[str, Any], pathlib.Path] | tuple[None, None]:
        key = (code_or_id or "").strip().lower()
        for t in self.list_video_templates():
            if key in (t["code"].lower(), f"#{t['code'].lower()}", t["id"].lower(), t["slug"].lower(), t["folder"].lower()):
                return t, self.base_dir / t["folder"]
        return None, None

    def get_video_template_detail(self, code_or_id: str) -> dict[str, Any] | None:
        meta, fdir = self.resolve_video_template(code_or_id)
        if not meta or not fdir:
            return None
        cfg = _load_json(fdir / "template_config.json", {})
        docs_content = {}
        for fn in DOC_FILENAMES:
            p = fdir / fn
            if p.is_file():
                docs_content[fn] = p.read_text(encoding="utf-8", errors="replace")
        return {**meta, "config": cfg, "docs_content": docs_content}

    def save_video_template_doc(self, code_or_id: str, filename: str, content: str) -> dict[str, Any]:
        meta, fdir = self.resolve_video_template(code_or_id)
        if not meta or not fdir:
            raise ValueError(f"Không tìm thấy template: {code_or_id}")
        allowed = set(DOC_FILENAMES) | {"template_config.json"}
        if filename not in allowed:
            raise ValueError(f"Không cho phép chỉnh sửa tệp: {filename}")
        if filename == "template_config.json":
            json.loads(content)  # validate JSON
        (fdir / filename).write_text(content, encoding="utf-8")
        return {"ok": True, "template_id": meta["id"], "filename": filename, "bytes": len(content.encode("utf-8"))}

    def list_role_skills(self) -> list[dict[str, Any]]:
        rdir = self.base_dir / "role_skills"
        if not rdir.is_dir():
            return []
        res = []
        for f in sorted(rdir.glob("*")):
            if f.is_file() and f.suffix.lower() == ".md":
                res.append({"filename": f.name, "size": f.stat().st_size})
        return res

    def get_role_skill(self, filename: str) -> str | None:
        safe = pathlib.Path(filename).name
        p = self.base_dir / "role_skills" / safe
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None

    def list_character_sheets(self) -> list[dict[str, Any]]:
        raw = _load_json(self.base_dir / "Character_Sheet_Templates" / "templates.json", {})
        items = raw.get("templates") if isinstance(raw, dict) else raw
        return items if isinstance(items, list) else []

    def list_subtitles(self) -> dict[str, Any]:
        raw = _load_json(self.base_dir / "Subtitle_Templates" / "subtitle_templates.json", {})
        return raw if isinstance(raw, dict) else {"templates": []}

    def get_subtitle_preset(self, sub_id: str) -> dict[str, Any] | None:
        data = self.list_subtitles()
        key = (sub_id or "").strip().lower()
        for t in data.get("templates") or []:
            if key in (str(t.get("code", "")).lower(), str(t.get("id", "")).lower()):
                return t
        return None

    def list_thumbnails(self, category: str | None = None) -> dict[str, Any]:
        raw = _load_json(self.base_dir / "Thumbnail_Templates" / "templates.json", {})
        items = raw.get("templates") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        if category:
            items = [x for x in items if isinstance(x, dict) and x.get("category") == category]
        styles_raw = _load_json(self.base_dir / "Thumbnail_Templates" / "ai_styles.json", {})
        styles = styles_raw.get("styles") if isinstance(styles_raw, dict) else (styles_raw if isinstance(styles_raw, list) else [])
        return {"templates": items, "ai_styles": styles, "total": len(items)}

    def list_fashion_catalog(self, category: str = "", search: str = "", limit: int = 40, offset: int = 0) -> dict[str, Any]:
        raw = _load_json(self.base_dir / "Fashion_Catalog" / "fashion_catalog.json", {})
        items = raw.get("templates") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        if category:
            items = [x for x in items if str(x.get("category", "")).lower() == category.lower()]
        if search:
            q = search.lower()
            items = [x for x in items if q in json.dumps(x, ensure_ascii=False).lower()]
        total = len(items)
        return {"total": total, "items": items[offset : offset + limit]}

    def list_saved_workflows(self) -> list[dict[str, Any]]:
        wdir = self.base_dir / "saved_workflows"
        if not wdir.is_dir():
            return []
        out = []
        for f in sorted(wdir.glob("*.json")):
            d = _load_json(f, {})
            wf = d.get("workflow") if isinstance(d, dict) else {}
            nodes = (wf or {}).get("nodes") or []
            out.append({
                "id": f.stem,
                "filename": f.name,
                "name": (wf or {}).get("name") or d.get("title") or f.stem,
                "node_count": len(nodes),
            })
        return out

    def summary_counts(self) -> dict[str, int]:
        fc = _load_json(self.base_dir / "Fashion_Catalog" / "fashion_catalog.json", {})
        fc_items = fc.get("templates") if isinstance(fc, dict) else (fc if isinstance(fc, list) else [])
        return {
            "video_templates": len(self.list_video_templates()),
            "role_skills": len(self.list_role_skills()),
            "character_sheets": len(self.list_character_sheets()),
            "subtitles": len(self.list_subtitles().get("templates") or []),
            "thumbnails": self.list_thumbnails()["total"],
            "fashion_ootd": len(fc_items),
            "saved_workflows": len(self.list_saved_workflows()),
        }


def build_default_muse_plan(
    template_meta: dict[str, Any],
    product: dict[str, Any] | None,
    character: dict[str, Any] | None,
    custom_topic: str = "",
    num_scenes: int | None = None,
    scene_duration_sec: int | None = None,
) -> dict[str, Any]:
    """
    Build a ready-to-execute Muse AI 10s scene plan following the selected Skill-Video-Veo template.
    External AI Agents typically send their own custom scenes, while Quick-Create UI uses this generator.
    """
    tid = template_meta["slug"]
    n_scenes = int(num_scenes or template_meta["scenes_per_video"] or 3)
    dur = int(scene_duration_sec or template_meta["scene_duration_sec"] or 10)
    prod_title = (product or {}).get("title") or custom_topic or "Sản phẩm chất lượng cao"
    # Clean short spoken name (max ~9 words)
    short_name = " ".join(re.sub(r"[\[\(\{][^\]\)\}]+[\]\)\}]", "", prod_title).split()[:9]).strip() or prod_title[:45]
    prod_desc = ((product or {}).get("description") or "")[:240]
    char_app = (character or {}).get("appearance_en") or "young natural Vietnamese presenter in neat modern casual-smart attire"
    voice_desc = (character or {}).get("voice_prompt_en") or "Natural lively Northern Vietnamese voice, clear studio mic"

    anchor_prompt = ""
    scenes: list[dict[str, Any]] = []
    comment_cfg: dict[str, Any] = {"enabled": False}
    disclaimer_cfg: dict[str, Any] = {"enabled": False, "text": ""}

    if tid == "nha_xuong":
        anchor_prompt = (
            f"Close-medium 9:16 photorealistic portrait of {char_app}, standing inside a clean bright export packing warehouse "
            f"with neatly stacked shelves, naturally holding the exact product from reference image 2 at chest level toward the camera. "
            f"Preserve 100% original packaging colors, shape, and label prints. Sony A7R V 50mm f/2.0, natural daylight."
        )
        raw_scenes = [
            (
                "Hook trợ giá xưởng",
                f"Medium close-up 9:16 handheld shot. Same Vietnamese presenter from reference image holds the exact product, tilts it gently toward lens with enthusiastic trustworthy eye contact.",
                f'[0.0-3.5s] "Cái này là sàn đang trợ giá cho các bác này!" [3.5-7.0s] "Nguyên bộ {short_name} chuẩn hàng tại xưởng luôn." [7.0-10.0s] "Xem mức ưu đãi hôm nay đảm bảo ai cũng bất ngờ!"',
                [[f"SÀN ĐANG TRỢ GIÁ CÁC BÁC NÀY", 7], [f"{short_name.upper()[:28]}", 7], ["ƯU ĐÃI TẠI XƯỞNG CỰC HỜI", 6]],
            ),
            (
                "Neo giá 3 tầng & CTA giỏ trái",
                "Same presenter, warehouse, and exact product from reference image. Counts descending tiers on fingers, then gestures lightly toward bottom-left corner with warm smile.",
                '[0.0-3.6s] "Giá không phải mức gốc ngoài shop đâu, thấp hơn nữa cũng không luôn." [3.6-6.6s] "Mỗi tài khoản sẽ hiển thị một mức trợ giá khác nhau nha." [6.6-10.0s] "Bấm ngay giỏ hàng góc trái màn hình, thấy deal đẹp thì săn liền!"',
                [["KHÔNG PHẢI GIÁ GỐC NGOÀI SHOP", 7], ["MỖI TÀI KHOẢN MỘT MỨC GIÁ", 7], ["BẤM GIỎ HÀNG GÓC TRÁI SĂN LIỀN", 8]],
            ),
            (
                "USP chi tiết & Chốt đơn",
                "Same presenter and warehouse. Brings exact product slightly closer to camera showing tidy packaging and solid build quality, nods warmly to close.",
                f'[0.0-3.6s] "Thiết kế gọn gàng, chất liệu chắc chắn, dùng thực tế cực kỳ tiện lợi." [3.6-7.0s] "Phù hợp dùng hằng ngày cho cả gia đình, đóng gói cẩn thận sạch sẽ." [7.0-10.0s] "Ưu đãi chớp nhoáng hôm nay thôi, hết là về giá gốc các bác nhanh tay nha!"',
                [["THIẾT KẾ GỌN GÀNG TIỆN LỢI", 6], ["ĐÓNG GÓI CẨN THẬN SẠCH SẼ", 6], ["ƯU ĐÃI HÔM NAY HẾT VỀ GIÁ GỐC", 8]],
            ),
        ]
        for i, (stitle, vis, vo, phrases) in enumerate(raw_scenes[:n_scenes], 1):
            scenes.append({
                "scene_number": i,
                "title": stitle,
                "duration_sec": dur,
                "use_product_ref": True,
                "video_prompt": (
                    f"[PRODUCTION_CONTEXT] Vertical 9:16, {dur}s. {vis} "
                    f"CLEAN FRAME: Zero burned-in text, zero subtitles, zero watermarks, zero floating UI icons. "
                    f"AUDIO & LIP-SYNC ({voice_desc}, read each word exactly once cleanly before {dur-0.4:.1f}s, no looping): {vo}"
                ),
                "subtitle_phrases": phrases,
            })

    elif tid == "suc_khoe_tpcn":
        anchor_prompt = (
            f"Close-medium 9:16 photorealistic portrait of {char_app}, wearing a neat civilian light-blue collared shirt (strictly NO white coat, NO stethoscope, NO medical clinic), "
            f"seated warmly behind a wooden tea consultation table with natural herbal wooden shelves in background, holding the exact product box/bottle from reference image 2 cleanly at chest level. "
            f"Preserve 100% original label and packaging. Natural soft daylight, 50mm f/2.0."
        )
        comment_cfg = {
            "enabled": True,
            "style": "postfully_reply",
            "username": "minh_anh_92",
            "text": f"Bác ơi {short_name} dùng có dễ uống và êm bụng không ạ?",
            "pos_x": "48",
            "pos_y": 840,
            "start_sec": 0.0,
            "end_sec": 4.9,
        }
        disclaimer_cfg = {
            "enabled": True,
            "text": "Thực phẩm này không phải là thuốc\\Nvà không có tác dụng thay thế thuốc chữa bệnh",
        }
        raw_scenes = [
            (
                "Hook trả lời bình luận & Nỗi đau",
                "Same civilian speaker at wooden tea table holding exact product from reference image. Reads comment warmly, leans in slightly speaking with calm trustworthy tone.",
                f'[0.0-3.5s] "Chào bạn nha, nhiều cô chú anh chị cũng hỏi mình đúng câu này luôn." [3.5-7.0s] "Cơ thể mệt mỏi hay khó chịu kéo dài khiến sinh hoạt hằng ngày rất bất tiện." [7.0-10.0s] "Đừng chủ quan bỏ qua những tín hiệu nhỏ này mỗi ngày nhé!"',
                [["NHIỀU NGƯỜI CŨNG HỎI CÂU NÀY", 7], ["MỆT MỎI KÉO DÀI RẤT BẤT TIỆN", 7], ["ĐỪNG CHỦ QUAN BỎ QUA NHÉ", 6]],
            ),
            (
                "Giới thiệu sản phẩm hỗ trợ",
                "Same speaker at wooden tea table raises the exact product cleanly toward camera so packaging stays sharp and steady, calm friendly gestures.",
                f'[0.0-3.4s] "Mình hay gợi ý mọi người tham khảo ngay {short_name} này." [3.4-6.8s] "Dạng dùng hằng ngày rất nhẹ nhàng, êm dịu, dễ duy trì lâu dài." [6.8-10.0s] "Hỗ trợ chăm sóc sức khoẻ chủ động ngay tại nhà vô cùng tiện lợi."',
                [[f"THAM KHẢO NGAY {short_name.upper()[:16]}", 6], ["NHẸ NHÀNG ÊM DỊU DỄ DUY TRÌ", 7], ["CHĂM SÓC SỨC KHOẺ TẠI NHÀ", 6]],
            ),
            (
                "Thành phần & Cách dùng nhẹ nhàng",
                "Same speaker counts key points gently on fingers while exact product rests clearly in hand/on wooden tea table, steady framing.",
                '[0.0-3.5s] "Bảng thành phần lành tính rõ ràng ngay trên bao bì sản phẩm." [3.5-7.0s] "Kết hợp thói quen ăn ngủ điều độ, uống đủ nước mỗi ngày." [7.0-10.0s] "Kiên trì dùng đều đặn là cảm nhận sự thoải mái nhẹ nhàng rõ rệt."',
                [["THÀNH PHẦN LÀNH TÍNH RÕ RÀNG", 6], ["KẾT HỢP ĂN NGỦ ĐIỀU ĐỘ", 6], ["KIÊN TRÌ DÙNG ĐỀU MỖI NGÀY", 7]],
            ),
            (
                "Phản hồi tích cực & CTA giỏ trái",
                "Same speaker smiles warmly, holds exact product steady and gestures gently toward bottom-left corner to close.",
                '[0.0-3.4s] "Đóng gói quy cách tiết kiệm, khách hàng phản hồi tích cực khen rất nhiều." [3.4-6.8s] "Đang có chương trình ưu đãi rất tốt ngay trong giỏ hàng góc trái." [6.8-10.0s] "Anh chị cần tham khảo chi tiết cứ bấm vào giỏ hàng góc trái nha!"',
                [["KHÁCH HÀNG PHẢN HỒI TÍCH CỰC", 6], ["ƯU ĐÃI TỐT NGAY GIỎ HÀNG TRÁI", 7], ["BẤM GIỎ HÀNG THAM KHẢO NHA", 6]],
            ),
        ]
        for i, (stitle, vis, vo, phrases) in enumerate(raw_scenes[:n_scenes], 1):
            scenes.append({
                "scene_number": i,
                "title": stitle,
                "duration_sec": dur,
                "use_product_ref": True,
                "video_prompt": (
                    f"[PRODUCTION_CONTEXT] Vertical 9:16, {dur}s. {vis} "
                    f"CLEAN FRAME: Zero burned-in text, zero subtitles, zero watermarks. "
                    f"AUDIO & LIP-SYNC ({voice_desc}, read once cleanly before {dur-0.4:.1f}s): {vo}"
                ),
                "subtitle_phrases": phrases,
            })

    elif tid in ("do_an_vat_pov_voice", "do_an_vat"):
        is_pov_voice = tid == "do_an_vat_pov_voice"
        anchor_prompt = (
            "First-person 25-degree POV tabletop 9:16 photorealistic shot inside a warm sunlit Hanoi snack café, "
            "the exact packaged food product from reference image 1 displayed neatly beside an authentic ceramic serving plate and iced tea glass. "
            "NO human face shown. Crisp natural window daylight, 35mm macro food photography, preserve 100% original packaging."
        )
        raw_scenes = [
            (
                "POV Hook & Khám phá bao bì",
                "First-person 25-degree POV tabletop shot (strictly NO human face). Feminine hand with clean natural nails touches the exact product pack and gently tilts it toward sunlight, slow smooth push-in.",
                f'[0.0-3.5s] "Nhìn phần {short_name} này là thấy hấp dẫn liền luôn nè!" [3.5-7.0s] "Bao bì đóng gói sạch sẽ gọn gàng, bày ra bàn là thơm nức mũi." [7.0-10.0s] "Hôm nay săn được deal cực hời nên phải quay ngay cho mọi người xem!"',
                [[f"{short_name.upper()[:28]}", 6], ["BAO BÌ SẠCH SẼ THƠM NỨC MŨI", 7], ["DEAL CỰC HỜI QUAY NGAY CHO BẠN", 8]],
            ),
            (
                "Macro hương vị & kết cấu",
                "Same tabletop and exact product (strictly NO human face). Close-up macro push-in as hand lifts the food item slightly into warm window light showing rich glossy texture (do NOT break open closed-filling pastries).",
                '[0.0-3.5s] "Mở ra là mùi thơm đặc trưng quyện vị đậm đà cực kỳ bắt miệng." [3.5-7.0s] "Từng miếng vừa vặn, nhâm nhi không hề bị ngán chút nào luôn." [7.0-10.0s] "Cầm gọn tay mang đi học hay đi làm đều tiện lắm nha!"',
                [["MÙI THƠM ĐẬM ĐÀ BẮT MIỆNG", 6], ["NHÂM NHI KHÔNG HỀ BỊ NGÁN", 6], ["MANG ĐI HỌC ĐI LÀM CỰC TIỆN", 7]],
            ),
            (
                "Bày bàn Hero & CTA giỏ trái",
                "Same tabletop spread (strictly NO human face). Smooth pull-back revealing full hero tabletop with iced tea and exact product pack; hand taps pack lightly then gestures softly bottom-left.",
                '[0.0-3.5s] "Chiều chiều làm ly trà nóng ngồi nhâm nhi món này là hết ý." [3.5-7.0s] "Rất hợp để sẵn ở văn phòng hoặc tụ tập bạn bè xem phim cuối tuần." [7.0-10.0s] "Mình gắn sẵn ở giỏ hàng góc trái, mọi người bấm vào xem ưu đãi nha!"',
                [["TRÀ NÓNG NHÂM NHI LÀ HẾT Ý", 7], ["HỢP VĂN PHÒNG XEM PHIM CUỐI TUẦN", 8], ["BẤM GIỎ HÀNG GÓC TRÁI XEM NHA", 7]],
            ),
            (
                "Thưởng thức chốt cuối",
                "Same tabletop spread (strictly NO human face). Slow panoramic macro glide across plated food and exact packaging under golden afternoon light.",
                '[0.0-5.0s] "Vị ngon tròn vị, đóng gói kỹ càng cho cả nhà cùng thưởng thức." [5.0-10.0s] "Nhanh tay bấm giỏ hàng góc trái kẻo hết ưu đãi hôm nay nhé!"',
                [["VỊ NGON TRÒN VỊ CHO CẢ NHÀ", 7], ["BẤM GIỎ HÀNG KẺO HẾT ƯU ĐÃI", 7]],
            ),
        ]
        for i, (stitle, vis, vo, phrases) in enumerate(raw_scenes[:n_scenes], 1):
            audio_part = (
                f"AUDIO ({voice_desc}, read once cleanly before {dur-0.4:.1f}s): {vo}"
                if is_pov_voice
                else "AUDIO: Crisp natural ASMR food & packaging ambient sound only, gentle café ambience, NO speech, NO voiceover."
            )
            scenes.append({
                "scene_number": i,
                "title": stitle,
                "duration_sec": dur,
                "use_product_ref": True,
                "video_prompt": f"[PRODUCTION_CONTEXT] Vertical 9:16, {dur}s. {vis} CLEAN FRAME: Zero text, zero subtitles, zero watermarks. {audio_part}",
                "subtitle_phrases": phrases if is_pov_voice else [],
            })

    else:
        # Universal clean template (#004 Fashion, #005 Cooking, #006 Transformation, #008 Skincare, Custom)
        anchor_prompt = (
            f"Vertical 9:16 photorealistic editorial shot featuring {char_app if template_meta['needs_character'] else 'clean sunlit studio tabletop'} "
            f"showcasing the exact product/subject from reference image ({short_name}). High-craft cinematic lighting, 50mm f/2.0, zero text."
        )
        for i in range(1, n_scenes + 1):
            scenes.append({
                "scene_number": i,
                "title": f"Phân cảnh {i} — {short_name[:32]}",
                "duration_sec": dur,
                "use_product_ref": True,
                "video_prompt": (
                    f"[PRODUCTION_CONTEXT] Vertical 9:16, {dur}s, cinematic smooth camera movement for scene {i}/{n_scenes} showcasing "
                    f"the exact product/subject from reference image ({short_name}). {prod_desc[:120]}. "
                    f"CLEAN FRAME: Zero burned-in text, zero subtitles, zero watermarks. Natural ambient audio."
                ),
                "subtitle_phrases": [[f"{short_name.upper()[:28]}", 6]] if template_meta["has_subtitles"] else [],
            })

    return {
        "template_id": template_meta["id"],
        "continuity_mode": template_meta["continuity_mode"],
        "aspect_ratio": template_meta["aspect_ratio"],
        "scene_duration_sec": dur,
        "anchor": {
            "auto_generate": True,
            "prompt": anchor_prompt,
        },
        "scenes": scenes,
        "post_production": {
            "target_resolution": "1080x1920" if template_meta["aspect_ratio"] == "9:16" else "1920x1080",
            "fps": 30,
            "encoder": "auto",
            "audio_loudnorm": True,
            "subtitle": {
                "enabled": template_meta["has_subtitles"],
                "template_id": template_meta["default_subtitle_id"],
            },
            "product_slide_overlay": {
                "enabled": template_meta["overlay_layout"] != "none",
                "layout": template_meta["overlay_layout"],
                "box_size": 310 if template_meta["overlay_layout"] == "top_left_compact" else 390,
                "images": ((product or {}).get("images") or [])[:5],
            },
            "comment_card": comment_cfg,
            "health_disclaimer": disclaimer_cfg,
            "bgm": {"enabled": False, "file": "", "volume": 0.18},
        },
    }


REGISTRY = TemplateRegistry()
