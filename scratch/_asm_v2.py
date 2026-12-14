import sys, urllib.request, json, pathlib, subprocess, re
sys.path.insert(0, r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
from core.post_processor import probe_video, render_final_video

KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
work = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\1736027581751067699")
pdir = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\1736027581751067699\product_images")
out_dir = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\final_videos\nv3")
out_dir.mkdir(parents=True, exist_ok=True)

def get_job(jid):
    req = urllib.request.Request(f"http://127.0.0.1:18630/api/v1/jobs/{jid}", headers={"X-API-Key": KEY})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))

def mux_macro(mac_p, talk_p, out_p):
    md = float(probe_video(mac_p).get("duration") or 8.0)
    td = float(probe_video(talk_p).get("duration") or 10.0)
    # Slow/stretch macro video evenly to cover full talk duration cleanly (or trim), keeping talk_p crisp audio intact
    pts_mult = max(0.8, min(1.8, td / max(md, 0.5)))
    subprocess.run([
        "ffmpeg", "-y", "-i", str(mac_p), "-i", str(talk_p),
        "-filter_complex", f"[0:v]setpts={pts_mult:.4f}*PTS,fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920[v]",
        "-map", "[v]", "-map", "1:a", "-t", f"{td:.3f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-c:a", "aac", "-b:a", "192k", str(out_p)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return str(out_p)

def parse_srt_ts(srt_path):
    txt = pathlib.Path(srt_path).read_text(encoding="utf-8")
    blocks = re.split(r"\r?\n\r?\n", txt.strip())
    times = []
    def to_s(ts):
        h, m, s_ms = ts.replace(",", ".").split(":")
        return int(h)*3600 + int(m)*60 + float(s_ms)
    for b in blocks:
        m = re.search(r"(\d\d:\d\d:\d\d[,.]\d+)\s*-->\s*(\d\d:\d\d:\d\d[,.]\d+)", b)
        if m:
            times.append((to_s(m.group(1)), to_s(m.group(2))))
    return times

j_talk = get_job("job_2b7ad8307eef")
j_mac = get_job("job_ba2e5faf9d8a")
scenes = sorted(j_talk["scenes"], key=lambda s: int(s["scene_number"]))
mac_p = j_mac["scenes"][0]["video_path"]
s3_mux = mux_macro(mac_p, scenes[2]["video_path"], work / "v2_s3_muxed.mp4")

scene_paths = [scenes[0]["video_path"], scenes[1]["video_path"], s3_mux, scenes[3]["video_path"]]
scenes_meta = [{"scene_number": int(s["scene_number"]), "voice_text": s.get("voice_text") or ""} for s in scenes]

# Pass 1: measure exact trimmed scene start/end via SRT without broll
base_cfg = {
    "target_resolution": "1080x1920", "fps": 30, "encoder": "auto", "audio_loudnorm": True,
    "playback_speed": 1.18, "trim_scene_silence": True, "smooth_transitions": True, "max_internal_pause_sec": 0.28,
    "subtitle": {"enabled": True, "template_id": "SUB-001"},
    "product_slide_overlay": {"enabled": False}, "broll_overlay": {"enabled": False},
    "comment_card": {"enabled": False}, "health_disclaimer": {"enabled": False}, "aigc_disclosure": {"enabled": False},
}
probe_mp4 = work / "_v2_probe.mp4"
probe_srt = work / "_v2_probe.srt"
res1 = render_final_video(scene_paths, scenes_meta, base_cfg, probe_mp4, probe_srt)
tot_dur = float(res1.get("duration") or 30.0)
stimes = parse_srt_ts(probe_srt)
print("V2 total dur:", tot_dur, "scene windows:", stimes)

# Build Center 2s Shop Slideshow avoiding S3 macro [s3_start, s4_start] (and keeping >= 2.2s spacing)
s3_start, s3_end = stimes[2] if len(stimes) >= 4 else (tot_dur * 0.50, tot_dur * 0.75)
candidates = [
    (1.2, 2.0, str(pdir / "prod_3.jpg")),
    (3.6, 2.0, str(pdir / "prod_7.jpg")),
    ((stimes[1][0] + 0.6) if len(stimes) >= 2 else 8.5, 2.0, str(pdir / "prod_1.jpg")),
    ((stimes[1][0] + 3.2) if len(stimes) >= 2 else 11.2, 2.0, str(pdir / "prod_5.jpg")),
    ((s3_end + 0.5), 2.0, str(pdir / "prod_4.jpg")),
    ((s3_end + 3.0), 2.0, str(pdir / "prod_6.jpg")),
]
overlays = []
last_end = -9.0
for os_t, od_t, img in candidates:
    # Skip anything touching [s3_start - 0.15, s3_end + 0.15] or ending after tot_dur - 1.2
    if os_t + od_t > s3_start - 0.15 and os_t < s3_end + 0.15:
        continue
    if os_t + od_t > tot_dur - 1.0 or os_t < last_end + 0.25:
        continue
    overlays.append({"src": img, "media_type": "image", "out_start": round(os_t, 2), "out_dur": od_t})
    last_end = os_t + od_t
print("V2 broll overlays (avoiding S3):", overlays)

final_cfg = {
    **base_cfg,
    "broll_overlay": {
        "enabled": True, "avoid_speaker_face": True,
        "card_w": 620, "card_h": 540, "radius": 30, "shadow_pad": 26,
        "fade_sec": 0.20, "min_chin_clearance": 48, "min_sub_clearance": 56,
        "overlays": overlays,
    },
}
final_mp4 = out_dir / "1736027581751067699_nv3_v2_direct_fast_final.mp4"
final_srt = out_dir / "1736027581751067699_nv3_v2_direct_fast_final.srt"
res2 = render_final_video(scene_paths, scenes_meta, final_cfg, final_mp4, final_srt)
print("V2 FINAL:", final_mp4, "dur:", res2.get("duration"), "box:", res2.get("broll_box"))

subprocess.run(["ffmpeg", "-y", "-i", str(final_mp4), "-vf", "fps=12/32,scale=270:480,tile=4x3", "-frames:v", "1", str(work / "qa_v2_final.jpg")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
subprocess.run(["ffmpeg", "-y", "-i", str(final_mp4), "-vn", "-c:a", "libmp3lame", "-q:a", "2", str(work / "qa_v2_audio.mp3")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
probe_mp4.unlink(missing_ok=True)
probe_srt.unlink(missing_ok=True)