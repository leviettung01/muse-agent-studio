import urllib.request, json, pathlib, subprocess, re, sys
sys.path.insert(0, r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
from core.post_processor import probe_video, render_final_video
from core.broll_researcher import detect_speaker_face_bounds

API_BASE = "http://127.0.0.1:18630"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
PID = "1738261420176147677"
OUT_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\final_videos\nv2")
w14 = pathlib.Path(rf"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\{PID}")
p14 = pathlib.Path(rf"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\{PID}\product_images")
broll14 = [str(p14 / nm) for nm in ["prod_7.jpg", "prod_6.jpg", "prod_3.jpg", "prod_2.jpg", "prod_8.jpg", "prod_1.jpg"]]

def parse_scene_windows(srt_path):
    txt = pathlib.Path(srt_path).read_text(encoding="utf-8")
    times = []
    def to_s(ts):
        h, m, s_ms = ts.replace(",", ".").split(":")
        return int(h)*3600 + int(m)*60 + float(s_ms)
    for b in re.split(r"\r?\n\r?\n", txt.strip()):
        m = re.search(r"(\d\d:\d\d:\d\d[,.]\d+)\s*-->\s*(\d\d:\d\d:\d\d[,.]\d+)", b)
        if m: times.append((to_s(m.group(1)), to_s(m.group(2))))
    if not times: return []
    sw = [[times[0][0], times[0][1]]]
    for s, e in times[1:]:
        if s - sw[-1][1] >= 0.12: sw.append([s, e])
        else: sw[-1][1] = e
    return [tuple(round(x, 3) for x in w) for w in sw]

def asm_one(tag, jid, out_name, s3_anc):
    jj = json.loads(urllib.request.urlopen(urllib.request.Request(f"{API_BASE}/api/v1/jobs/{jid}", headers={"X-API-Key": KEY}), timeout=10).read())
    scs = sorted(jj["scenes"], key=lambda s: int(s["scene_number"]))
    s1, s2, s3_talk, s4 = scs[0]["video_path"], scs[1]["video_path"], scs[2]["video_path"], scs[3]["video_path"]
    s3_dur = float(probe_video(s3_talk)["duration"] or 8.0)
    s3_kb = w14 / f"{tag}_s3_kb.mp4"
    frames = max(60, int(round(s3_dur * 30)))
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(w14 / "anchors" / s3_anc), "-i", str(s3_talk),
        "-filter_complex",
        f"[0:v]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,zoompan=z='1.04+0.13*(on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30[v]",
        "-map", "[v]", "-map", "1:a", "-t", f"{s3_dur:.2f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-c:a", "aac", "-b:a", "192k", str(s3_kb)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    scene_paths = [s1, s2, str(s3_kb), s4]
    scenes_meta = [{"scene_number": i+1, "voice_text": s["voice_text"]} for i, s in enumerate(scs)]
    face = detect_speaker_face_bounds([s1, s2, s4], target_w=1080, target_h=1920)
    safe_chin = min(int(face.get("chin_y") or 880), 940)

    probe_cfg = {
        "target_resolution": "1080x1920", "fps": 30, "encoder": "auto", "audio_loudnorm": True,
        "voice_clone_unify": False,
        "playback_speed": 1.18, "trim_scene_silence": True, "smooth_transitions": True, "max_internal_pause_sec": 0.28,
        "subtitle": {"enabled": True, "template_id": "SUB-002"},
        "product_dimensions": {"enabled": True, "text": "KT: 4 Lỗ + 2 USB | 2500W", "alignment": 2, "font_size": 165},
        "product_slide_overlay": {"enabled": False}, "broll_overlay": {"enabled": False},
        "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False},
    }
    pm, ps = w14 / f"_{tag}p.mp4", w14 / f"_{tag}p.srt"
    r1 = render_final_video(scene_paths, scenes_meta, probe_cfg, pm, ps)
    tot_dur = float(r1.get("duration") or 26.0)
    sw = parse_scene_windows(ps)
    s2_s, s2_e = sw[1] if len(sw) >= 2 else (6.5, 13.5)
    s3_s, s3_e = sw[2] if len(sw) >= 3 else (13.7, 19.5)
    s4_s, s4_e = sw[3] if len(sw) >= 4 else (19.7, tot_dur - 0.3)

    slots = [1.3]
    if s2_e - s2_s >= 4.8: slots.extend([s2_s + 0.3, s2_s + 2.7])
    elif s2_e - s2_s >= 2.3: slots.append(s2_s + 0.3)
    if (tot_dur - 1.1) - (s4_s + 0.3) >= 4.6: slots.extend([s4_s + 0.3, s4_s + 2.7])
    elif (tot_dur - 1.1) - (s4_s + 0.3) >= 2.1: slots.append(s4_s + 0.3)

    overlays = []
    for idx, t0 in enumerate(slots):
        od = 2.0
        if t0 + od > s3_s - 0.15 and t0 < s3_e + 0.15: continue
        if t0 + od > tot_dur - 0.85: continue
        if overlays and t0 < overlays[-1]["out_start"] + overlays[-1]["out_dur"] + 0.22: continue
        overlays.append({"src": broll14[idx % len(broll14)], "media_type": "image", "out_start": round(t0, 2), "out_dur": od})

    final_cfg = {
        **probe_cfg, "voice_clone_unify": True,
        "broll_overlay": {
            "enabled": True, "avoid_speaker_face": False, "chin_y": safe_chin,
            "card_w": 560, "card_h": 460, "radius": 30, "shadow_pad": 26,
            "fade_sec": 0.20, "min_chin_clearance": 48, "min_sub_clearance": 56,
            "overlays": overlays,
        },
    }
    fm = OUT_DIR / out_name
    fs = fm.with_suffix(".srt")
    r2 = render_final_video(scene_paths, scenes_meta, final_cfg, fm, fs)
    fdur = float(r2.get("duration") or tot_dur)
    print(f"SKU14 {tag} FINAL -> {fm.name} dur={fdur:.2f}", flush=True)
    subprocess.run(["ffmpeg", "-y", "-i", str(fm), "-vf", f"fps=12/{max(10.0, fdur):.1f},scale=270:480,tile=4x3", "-frames:v", "1", str(w14 / f"qa_{tag}_final.jpg")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["ffmpeg", "-y", "-i", str(fm), "-vn", "-c:a", "libmp3lame", "-q:a", "2", str(w14 / f"qa_{tag}_audio.mp3")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pm.unlink(missing_ok=True); ps.unlink(missing_ok=True)

asm_one("v2", "job_59cd8442c15a", f"{PID}_nv2_v2_direct_tinhhoa_fast_final.mp4", "v2_s3_macro.jpg")
asm_one("v3", "job_694f785b4e31", f"{PID}_nv2_v3_giadung_tinhhoa_fast_final.mp4", "v3_s3_macro.jpg")
print("SKU14 V2+V3 QA READY!", flush=True)