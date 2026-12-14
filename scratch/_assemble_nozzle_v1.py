import sys, os, pathlib, subprocess
sys.path.insert(0, r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
from core.config import find_ffmpeg
from core.post_processor import render_final_video, probe_video, _extract_speech_segments

ff = find_ffmpeg()
work = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\new_1737922")
s1 = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\media\scenes\9263b9668e6e49619e6f5aff6c6dae7d.mp4"
s2 = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\media\scenes\63f58ae39e65414a87c9d2c022873c27.mp4"
s3_talk = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\media\scenes\63a908fc487249a0b2304680729d768f.mp4"
s3_mac = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\media\scenes\e0e0570ba6ce495280dd7514ad5a41c9.mp4"
s4 = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\media\scenes\3b7cc198446e467bb1ddf7e7fb14bb60.mp4"

pr_talk = probe_video(s3_talk)
pr_mac = probe_video(s3_mac)
segs = _extract_speech_segments(ff, s3_talk, pr_talk["duration"], max_internal_pause=0.95)
t_start = max(0.0, segs[0][0] - 0.15)
t_end = min(pr_talk["duration"], segs[-1][1] + 0.25)
voice_dur = max(2.0, t_end - t_start)
ratio = max(1.0, voice_dur / max(1.0, pr_mac["duration"]))

s3_mux = work / "v1_s3_muxed.mp4"
subprocess.run([
    ff, "-y", "-i", s3_mac, "-ss", f"{t_start:.3f}", "-t", f"{voice_dur:.3f}", "-i", s3_talk,
    "-filter_complex", f"[0:v]setpts={ratio:.4f}*PTS,trim=0:{voice_dur:.3f},setpts=PTS-STARTPTS[v];[1:a]asetpts=PTS-STARTPTS[a]",
    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k", str(s3_mux)
], check=True)
print("MUXED S3:", probe_video(s3_mux))

# Estimate start times dynamically after trim/concat!
# Wait: probe actual speech segments on s1, s2, s3_mux, s4 so Center 2s Slideshow starts right after fb_comment disappears!
segs_all = []
for sc in (s1, s2, str(s3_mux), s4):
    pr = probe_video(sc)
    sg = _extract_speech_segments(ff, sc, pr["duration"], max_internal_pause=0.95, is_final_scene=(sc == s4))
    dur = sum(max(0.25, b - a) for a, b in sg)
    segs_all.append(dur)
print("TRIMMED SCENE DURS:", segs_all)
s1_d, s2_d, s3_d, s4_d = segs_all
tot = sum(segs_all)

prod_dir = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\1737922754316830483\product_images")
slides = [str(prod_dir / f"prod_{i}.jpg") for i in range(1, 7)]
# Comment card shows from 0.0 -> 5.3s (during S1), then slideshow cards cleanly around S2 & S3/S4 transitions avoiding comment_card!
t_slides = [
    round(max(5.5, s1_d * 0.65), 2),
    round(s1_d + 0.35, 2),
    round(s1_d + 2.70, 2),
    round(s1_d + 5.05, 2),
    round(s1_d + s2_d + 0.40, 2),
    round(s1_d + s2_d + s3_d * 0.55, 2),
]
# Filter out any slide colliding with end CTA last 2s
overlays = [{"src": img_p, "media_type": "image", "out_start": st, "out_dur": 2.0} for img_p, st in zip(slides, t_slides) if st + 2.2 < tot - 1.5]
print("SLIDESHOW TIMESTAMPS:", [o["out_start"] for o in overlays])

scenes_meta = [
    {"scene_number": 1, "voice_text": "Bồn rửa bát hay vòi nước nhà hay bắn tung tóe nước thế em! Dạ chị lắp ngay đầu vòi tăng áp một nghìn lỗ này nhé!", "anchor_path": str(work / "v1" / "s1.jpg")},
    {"scene_number": 2, "voice_text": "Thiết kế nhỏ gọn với nhựa cứng cáp, mặt phun inox một nghìn lỗ siêu mịn giúp dòng nước êm mà vẫn gom tia rất đều.", "anchor_path": str(work / "v1" / "s2.jpg")},
    {"scene_number": 3, "voice_text": "Vặn nhẹ vào ren hai bảy vài giây là dùng liền, tia nước mịn đều giúp tiết kiệm nước mà không bắn ướt áo.", "anchor_path": str(work / "v1" / "s3_macro.jpg")},
    {"scene_number": 4, "voice_text": "Giá chỉ mười mấy nghìn một chiếc cực kỳ hời, mọi người bấm giỏ vàng bên dưới sắm vài cái dùng quanh nhà nha!", "anchor_path": str(work / "v1" / "s4.jpg")},
]

post_cfg = {
    "target_resolution": "1080x1920", "fps": 30, "encoder": "auto", "audio_loudnorm": True,
    "trim_scene_silence": True, "smooth_transitions": True, "max_internal_pause_sec": 0.95,
    "subtitle": {"enabled": True, "template_id": "SUB-001"},
    "product_slide_overlay": {"enabled": False},
    "broll_overlay": {
        "enabled": True, "avoid_speaker_face": True,
        "card_w": 620, "card_h": 540, "radius": 30, "shadow_pad": 26,
        "fade_sec": 0.22, "min_chin_clearance": 48, "min_sub_clearance": 56,
        "overlays": overlays
    },
    "comment_card": {
        "enabled": True, "style": "fb_comment", "author": "Thảo Vy",
        "text": "Vòi rửa ở nhà cứ <r>bắn nước tung tóe</r> ướt hết áo có cách nào không shop?",
        "start_sec": 0.0, "end_sec": min(5.3, round(s1_d - 0.5, 2)), "likes": "284"
    },
    "health_disclaimer": {"enabled": False},
    "aigc_disclosure": {"enabled": False},
}

out_mp4 = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\final_videos\nv3\1737922754316830483_nv3_v1_fb_center_final.mp4")
res = render_final_video([s1, s2, str(s3_mux), s4], scenes_meta, post_cfg, out_mp4)
print("FINAL RES:", res)
pr_out = probe_video(out_mp4)
print("PROBE OUT:", pr_out)

# Extract QA 12-frame grid + final audio track!
subprocess.run([ff, "-y", "-i", str(out_mp4), "-vf", "fps=1/2.8,scale=360:-1,tile=4x3", str(work / "v1_final_grid.jpg")], capture_output=True)
subprocess.run([ff, "-y", "-i", str(out_mp4), "-vn", "-c:a", "libmp3lame", "-q:a", "4", str(work / "v1_final_audio.mp3")], capture_output=True)
print("QA EXTRACTED")