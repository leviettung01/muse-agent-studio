import json
import pathlib
import shutil

OUT_DIR = pathlib.Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\scratch\b51_top3_research"
)
PROD_DIR = pathlib.Path(
    r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\1734322708029212514\product_images"
)

# Clean up intermediate _cand* and _tmp_frames so b51_top3_research/ is clean
for p in OUT_DIR.glob("_cand*"):
    p.unlink(missing_ok=True)
for p in OUT_DIR.glob("_sheet_cand*"):
    p.unlink(missing_ok=True)
tmp_frames = OUT_DIR / "_tmp_frames"
if tmp_frames.exists():
    shutil.rmtree(tmp_frames, ignore_errors=True)

prod_info = json.loads((PROD_DIR / "info.json").read_text(encoding="utf-8"))
cla_raw = json.loads((OUT_DIR / "top3_cla_raw.json").read_text(encoding="utf-8"))

transcripts_verified = {
    "7716434826735127829": {
        "verbatim_transcript": (
            "Có nhìn nhầm giá không mấy chị? 49.000 mà mua 2 túi luôn! Một túi 2 ký, tặng thêm một túi 2 ký, "
            "nước giặt của nhà Fresh GIA săn liền mấy bà ơi! Nó sale đâu có 15–20 phút nha, nhưng mà nước giặt "
            "nhà này là siêu thơm mùi hương lavender luôn. Cái túi này là 2 ký nè, em tặng thêm túi này 2 ký luôn "
            "mà 49.000 giá không đổi. Mỗi tài khoản mình săn được có một lần nha, giá gốc là 139. Bà nào không săn "
            "qua 15–20 phút quay lại giá gốc nha mấy bà. Ơi, nó thơm lắm mấy chị ơi mà lưu hương hơn 48 giờ. "
            "Nước giặt xả thì không cần tốn tiền mua thêm dầu xả đồ nha. Đang được trợ giá, bà nào muốn mua "
            "nhấn ngay liền giỏ hàng em nha, có hàng tặng thì mấy chị nhanh tay nha mấy bà."
        ),
        "hook_and_visual_breakdown": {
            "hook_0_3s": "Talking-head medium close-up (indoor wall background), pointing finger up at overlaid TikTok Shop product card (49.999đ / -64%, originally 139.998đ) while asking 'Có nhìn nhầm giá không mấy chị? 49.000 mà mua 2 túi luôn!'",
            "body_3_22s": "Holds up TWO full-size purple Fresh GIA Lavender 2kg spouted pouches side-by-side ('một túi 2 ký, tặng thêm một túi 2 ký'), gesturing between both pouches to emphasize 1+1 bundle value and 15–20 min flash sale urgency.",
            "cta_22_31s": "Lowers one pouch, holds remaining pouch close to chest/camera while highlighting 48h scent longevity + 2-in-1 detergent+softener benefit, pointing toward cart CTA ('nhấn ngay liền giỏ hàng em nha').",
            "framing": "9:16 vertical, front-facing selfie talking head, product card screenshot pinned top-right for first 18s (note: mirrored text on physical pouch in selfie camera).",
        },
    },
    "7698391843460992277": {
        "verbatim_transcript": (
            "Ê, cái nước giặt này nó thơm mà sao người ta bán rẻ dữ vậy bây? Hay bữa nay có khuyến mãi gì vậy ta? "
            "Giặt đồ xong 3 ngày vẫn còn thơm cái mùi hoa hồng luôn á! Một túi tận 2 lít xài lâu dữ lắm, tại vì "
            "cái loại này nó vừa thơm vừa đậm đặc á nên xài rất là tiết kiệm luôn. Cái này là nước giặt xả 6 in 1 "
            "của nhà Fresh GIA, có tích hợp cả nước xả rồi nên là mình không cần xài thêm nước xả đâu nha. "
            "Giặt xong cái mùi thơm như ngoài mấy tiệm giặt sấy luôn nha! Nhà ai mà đông người, giặt hao giặt tốn "
            "nước giặt quá thì mua cái bịch này là đúng bài luôn á mấy vợ ơi."
        ),
        "hook_and_visual_breakdown": {
            "hook_0_4s": "POV unboxing: open cardboard shipping box filled with 3 Fresh GIA pouches (1 purple Lavender + 2 pink Rose) against dark slatted blind + green leaves + warm yellow pleated lamp backdrop.",
            "body_4_16s": "Pulls out pink Fresh GIA Rose ('Nước Giặt Hương Hoa Hồng') 2L pouch, holds upright facing camera, taps/points at '6 IN 1' and 'Lưu hương 24 giờ' badges while praising 3-day rose fragrance and concentrated 2L economy.",
            "back_label_and_variants_16_28s": "At 16.2s flips pouch to show back label ('Fresh GIA - HƯỚNG DẪN SỬ DỤNG', ingredients, machine/hand wash dosage); at 20.2s swaps in purple Lavender pouch; at 24.2s–28.2s displays both Pink Rose and Purple Lavender pouches side-by-side.",
            "framing": "9:16 vertical, hands-only / POV tabletop showcase, no face shown, bright studio tabletop lighting.",
        },
    },
    "7678367242085616897": {
        "verbatim_transcript": (
            "Trời má ơi, cái nước giặt có mấy chục k à mà nó thơm chấn động luôn á mấy bà ơi! Lại còn mua một tặng một "
            "nữa nè trời ơi! Túi 2 ký xài cực kỳ lâu luôn. Túi hồng hương hoa hồng tươi mát, túi tím thì hương oải hương "
            "dịu nhẹ nha mấy bà. Này giặt xong tụi bay khỏi cần ngâm nước xả, vì nó tích hợp giặt xả luôn rồi. "
            "Giặt xong ta nói quần áo nó thơm phức mà thơm dai nữa! Giặt đồ bữa nay là nó thơm mấy ngày trời vẫn thơm, "
            "với lại nó cũng dịu nhẹ không có hại da tay. Giá hạt dẻ quá trời, săn liền đi nha mấy em!"
        ),
        "hook_and_visual_breakdown": {
            "hook_0_4s": "POV unboxing: hands opening a brown shipping carton revealing pink & purple Fresh GIA pouches inside, over a grey/wood backdrop with purple decorative vase & artificial flowers.",
            "body_4_11s": "Pulls out pink Fresh GIA Rose 2L pouch, holds front-facing in close-up.",
            "viscosity_demo_11_18s": "HERO ACTION DEMO: Uncaps purple pouch spout and pours thick translucent purple detergent gel into a clear glass bowl (11.3s), then dips a white ceramic spoon to lift and drip the viscous gel stream slowly back into the bowl (14.9s) to prove concentration.",
            "variants_and_specs_18_26s": "Holds purple Lavender pouch front-facing (18.6s–22.3s), then flips to back label (26.0s) clearly showing 'Thể tích: 2L', '6 IN 1', usage guide, and distributor 'CÔNG TY TNHH TONG XIN NIAO'.",
            "framing": "9:16 vertical, hands-only POV tabletop demo with tactile liquid pour + spoon viscosity shot.",
        },
    },
}

top3_report = []
for item in cla_raw:
    aid = str(item["aweme_id"])
    tinfo = transcripts_verified[aid]
    cla_vie = next((c for c in item["cla_captions"]["captions"] if "vie" in c["lang"].lower()), None)
    top3_report.append({
        "rank": item["rank"],
        "aweme_id": aid,
        "tiktok_url": f"https://www.tiktok.com/{item['creator_handle']}/video/{aid}" if item["creator_handle"] else "",
        "creator_handle": item["creator_handle"],
        "creator_nickname": item["creator_nickname"],
        "views_play_count": item["play_count"],
        "likes_digg_count": item["digg_count"],
        "comments": item["comment_count"],
        "shares": item["share_count"],
        "duration_s": item["duration_s"],
        "desc": item["desc"],
        "anchor_product_ids": item["anchor_product_ids"],
        "anchor_titles": item["anchor_titles"],
        "mp4_path": item["mp4_path"],
        "wav_path": item["wav_path"],
        "sheet_path": item["sheet_path"],
        "cla_webvtt_raw_text": cla_vie["full_text"] if cla_vie else "",
        "cla_webvtt_segments": cla_vie["segments"] if cla_vie else [],
        "verbatim_vietnamese_transcript": tinfo["verbatim_transcript"],
        "visual_action_hook_breakdown": tinfo["hook_and_visual_breakdown"],
    })

report = {
    "input_url": "https://vt.tiktok.com/ZS95KQKnscH7g-Yzrkz/",
    "resolved_product_url": "https://www.tiktok.com/view/product/1734322708029212514",
    "product": {
        "product_id": prod_info["product_id"],
        "brand": "Fresh GIA (CÔNG TY TNHH TONG XIN NIAO Việt Nam - verified from back label)",
        "title": prod_info["title"],
        "shop_name": prod_info["shop_name"],
        "price": prod_info["price"],
        "original_price": prod_info["original_price"],
        "sold_count": prod_info["sold_count"],
        "physical_specs": {
            "form_factor": "Stand-up spouted refill pouch with white screw cap (top-left) and die-cut carry handle (top-right)",
            "unit_volume_weight": "2L / 2kg per pouch (printed 'Thể tích: 2L' on back label; title states 'mỗi túi 2 kg')",
            "scent_variants_and_colors": [
                "Hương Hoa Hồng (Pink pouch with rose bouquet + perfume bottle graphic, '6 IN 1', 'Lưu hương 24 giờ')",
                "Hương Oải Hương / Lavender (Purple pouch with lavender bouquet + perfume bottle graphic, '6 IN 1')",
            ],
            "sku_options": [opt["name"] for grp in prod_info.get("variations", []) for opt in grp.get("options", [])],
            "usage_dosage_on_label": "Giặt máy: 35ml cho 6–7kg quần áo thông thường (65ml cho vết bẩn cứng đầu). Giặt tay: ngâm 30 phút trong 4–5 lít nước.",
        },
        "description": prod_info["description"],
        "info_json_path": prod_info["info_path"],
        "prod_sheet_path": str(OUT_DIR / "prod_sheet.jpg"),
        "product_images": prod_info["images"],
        "clean_recommended_product_images": [
            str(PROD_DIR / "prod_12.jpg"),
            str(PROD_DIR / "prod_13.jpg"),
            str(PROD_DIR / "prod_14.jpg"),
            str(PROD_DIR / "prod_15.jpg"),
            str(PROD_DIR / "prod_1.jpg"),
        ],
    },
    "top3_videos": top3_report,
}

report_path = OUT_DIR / "top3_report.json"
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE:", report_path)
print("DIR_CONTENTS:", sorted(p.name for p in OUT_DIR.iterdir()))
