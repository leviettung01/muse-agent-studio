import sys, shutil, urllib.request, json, pathlib, subprocess, re
shutil.copy2(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a\v2_s4_1797251754761.jpg",
    r"scratch\batch20\1738571864484119787\anchors\v2_s4.jpg",
)
print("Copied SKU9 v2_s4.jpg", flush=True)

sys.path.insert(0, r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
from core.post_processor import probe_video, render_final_video
from core.broll_researcher import detect_speaker_face_bounds

API_BASE = "http://127.0.0.1:18630"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
OUT_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\final_videos\nv2")
OUT_DIR.mkdir(parents=True, exist_ok=True)

def get_job(jid):
    req = urllib.request.Request(f"{API_BASE}/api/v1/jobs/{jid}", headers={"X-API-Key": KEY})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))

def make_macro_kenburns(img_p, talk_p, out_p):
    td = float(probe_video(talk_p).get("duration") or 10.0)
    frames = max(60, int(round(td * 30)))
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(img_p), "-i", str(talk_p),
        "-filter_complex",
        f"[0:v]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,zoompan=z='1.04+0.13*(on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30[v]",
        "-map", "[v]", "-map", "1:a", "-t", f"{td:.3f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-c:a", "aac", "-b:a", "192k", str(out_p)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return str(out_p)

def parse_scene_windows(srt_path):
    txt = pathlib.Path(srt_path).read_text(encoding="utf-8")
    times = []
    def to_s(ts):
        h, m, s_ms = ts.replace(",", ".").split(":")
        return int(h)*3600 + int(m)*60 + float(s_ms)
    for b in re.split(r"\r?\n\r?\n", txt.strip()):
        m = re.search(r"(\d\d:\d\d:\d\d[,.]\d+)\s*-->\s*(\d\d:\d\d:\d\d[,.]\d+)", b)
        if m:
            times.append((to_s(m.group(1)), to_s(m.group(2))))
    if not times:
        return []
    sw = [[times[0][0], times[0][1]]]
    for s, e in times[1:]:
        if s - sw[-1][1] >= 0.12:
            sw.append([s, e])
        else:
            sw[-1][1] = e
    return [tuple(round(x, 3) for x in w) for w in sw]

def assemble_one(pid, vtag, suffix, kt_text, s1, s2, s3_talk, s4, s3_anchor_img, voice_texts, prod_imgs, work_dir, comment_cfg=None):
    print(f"\n=== ASSEMBLING {pid} {vtag} ===", flush=True)
    s3_kb = make_macro_kenburns(s3_anchor_img, s3_talk, work_dir / f"{vtag}_s3_kb.mp4")
    scene_paths = [s1, s2, s3_kb, s4]
    scenes_meta = [{"scene_number": i+1, "voice_text": vt} for i, vt in enumerate(voice_texts)]
    face = detect_speaker_face_bounds([s1, s2, s4], target_w=1080, target_h=1920)
    safe_chin = min(int(face.get("chin_y") or 880), 940)

    probe_cfg = {
        "target_resolution": "1080x1920", "fps": 30, "encoder": "auto", "audio_loudnorm": True,
        "voice_clone_unify": False,
        "playback_speed": 1.18, "trim_scene_silence": True, "smooth_transitions": True, "max_internal_pause_sec": 0.28,
        "subtitle": {"enabled": True, "template_id": "SUB-001"},
        "product_dimensions": {"enabled": True, "text": kt_text, "alignment": 2, "font_size": 175},
        "product_slide_overlay": {"enabled": False}, "broll_overlay": {"enabled": False},
        "comment_card": comment_cfg or {"enabled": False},
        "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False},
    }
    pm = work_dir / f"_{vtag}_probe.mp4"
    ps = work_dir / f"_{vtag}_probe.srt"
    r1 = render_final_video(scene_paths, scenes_meta, probe_cfg, pm, ps)
    tot_dur = float(r1.get("duration") or 28.0)
    sw = parse_scene_windows(ps)
    print(f"{pid} {vtag} probe dur={tot_dur:.2f} sw={sw} safe_chin={safe_chin}", flush=True)

    s1_s, s1_e = sw[0] if len(sw) >= 1 else (0.1, 6.5)
    s2_s, s2_e = sw[1] if len(sw) >= 2 else (6.7, 13.5)
    s3_s, s3_e = sw[2] if len(sw) >= 3 else (13.7, 20.5)
    s4_s, s4_e = sw[3] if len(sw) >= 4 else (20.7, tot_dur - 0.3)

    slots = [] if (comment_cfg and comment_cfg.get("enabled")) else [1.3]
    if s2_e - s2_s >= 4.8:
        slots.extend([s2_s + 0.3, s2_s + 2.7])
    elif s2_e - s2_s >= 2.3:
        slots.append(s2_s + 0.3)
    if (tot_dur - 1.1) - (s4_s + 0.3) >= 4.6:
        slots.extend([s4_s + 0.3, s4_s + 2.7])
    elif (tot_dur - 1.1) - (s4_s + 0.3) >= 2.1:
        slots.append(s4_s + 0.3)

    overlays = []
    for idx, t0 in enumerate(slots):
        od = 2.0
        if t0 + od > s3_s - 0.15 and t0 < s3_e + 0.15:
            continue
        if t0 + od > tot_dur - 0.85:
            continue
        if overlays and t0 < overlays[-1]["out_start"] + overlays[-1]["out_dur"] + 0.22:
            continue
        overlays.append({"src": prod_imgs[idx % len(prod_imgs)], "media_type": "image", "out_start": round(t0, 2), "out_dur": od})

    final_cfg = {
        **probe_cfg,
        "voice_clone_unify": True,
        "broll_overlay": {
            "enabled": True, "avoid_speaker_face": False, "chin_y": safe_chin,
            "card_w": 560, "card_h": 460, "radius": 30, "shadow_pad": 26,
            "fade_sec": 0.20, "min_chin_clearance": 48, "min_sub_clearance": 56,
            "overlays": overlays,
        },
    }
    fm = OUT_DIR / f"{pid}_nv2_{vtag}_{suffix}_fast_final.mp4"
    fs = OUT_DIR / f"{pid}_nv2_{vtag}_{suffix}_fast_final.srt"
    r2 = render_final_video(scene_paths, scenes_meta, final_cfg, fm, fs)
    fdur = float(r2.get("duration") or tot_dur)
    print(f"{pid} {vtag} FINAL -> {fm.name} dur={fdur:.2f} box={r2.get('broll_box')}", flush=True)
    subprocess.run(["ffmpeg", "-y", "-i", str(fm), "-vf", f"fps=12/{max(10.0, fdur):.1f},scale=270:480,tile=4x3", "-frames:v", "1", str(work_dir / f"qa_{vtag}_final.jpg")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["ffmpeg", "-y", "-i", str(fm), "-vn", "-c:a", "libmp3lame", "-q:a", "2", str(work_dir / f"qa_{vtag}_audio.mp3")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pm.unlink(missing_ok=True)
    ps.unlink(missing_ok=True)

# 1. SKU #6 V3
w6 = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\1738479442070636489")
p6 = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\1738479442070636489\product_images")
j6 = get_job("job_72591c6fb4a3")
sc6 = sorted(j6["scenes"], key=lambda s: int(s["scene_number"]))
assemble_one(
    "1738479442070636489", "v3", "giadung", "KT: 10 Đôi (FreeSize)",
    sc6[0]["video_path"], sc6[1]["video_path"],
    r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\media\scenes\8baa6711456742f1aa60a70f8dd998ba.mp4",
    sc6[3]["video_path"],
    w6 / "anchors" / "v3_s3_macro.jpg",
    [s["voice_text"] for s in sc6],
    [str(p6 / nm) for nm in ["prod_1.jpg", "prod_2.jpg", "prod_3.jpg", "prod_4.jpg", "prod_5.jpg"]],
    w6,
)

# 2. SKU #7 V1, V2, V3
w7 = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\1737117681905272732")
p7 = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\1737117681905272732\product_images")
broll7 = [str(p7 / nm) for nm in ["prod_4.jpg", "prod_5.jpg", "prod_6.jpg", "prod_7.jpg", "prod_8.jpg"]]
specs7 = [
    ("v1", "tt", "job_70f8958c696a", {"enabled": True, "style": "postfully_reply", "username": "minh_anh_92", "text": "60K một gói xịt khóa nền 100ml giữ nền mịn thật không ạ?", "pos_x": "48", "pos_y": 840, "start_sec": 0.0, "end_sec": 4.9}),
    ("v2", "direct", "job_55b5c0a5012a", None),
    ("v3", "giadung", "job_b146817283a3", None),
]
for vt, suf, jid, ccard in specs7:
    jj = get_job(jid)
    scs = sorted(jj["scenes"], key=lambda s: int(s["scene_number"]))
    assemble_one(
        "1737117681905272732", vt, suf, "KT: 100ml",
        scs[0]["video_path"], scs[1]["video_path"], scs[2]["video_path"], scs[3]["video_path"],
        w7 / "anchors" / f"{vt}_s3_macro.jpg",
        [s["voice_text"] for s in scs],
        broll7,
        w7,
        comment_cfg=ccard,
    )
print("\nALL S6 V3 + S7 V1..V3 ASSEMBLED!", flush=True)