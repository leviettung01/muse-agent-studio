import json, os, sqlite3, subprocess, sys, time
from PIL import Image, ImageDraw

BASE = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio"
DB = os.path.join(BASE, "data", "studio.db")
TAG = sys.argv[1]  # e.g. p01, p02
PROD_DIR = os.path.join(BASE, "scratch", "b56", TAG)
QA_DIR = os.path.join(PROD_DIR, "qa")
os.makedirs(QA_DIR, exist_ok=True)

jobs = json.load(open(os.path.join(PROD_DIR, "submitted_jobs.json"), "r", encoding="utf-8"))

# 1. Wait until all jobs in this product reach terminal state
t0 = time.time()
while True:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    sts, done = {}, True
    for k, jid in jobs.items():
        r = conn.execute("SELECT status, progress, final_video_path, error FROM jobs WHERE id=?", (jid,)).fetchone()
        st, pr, fvp, err = (r["status"], r["progress"], r["final_video_path"], r["error"]) if r else ("missing", 0, "", "")
        sts[k] = (st, pr, fvp, err)
        if st not in ("completed", "failed", "cancelled", "error"):
            done = False
    conn.close()
    print(f"[{TAG} {int(time.time()-t0):4d}s] " + " | ".join(f"{k}:{v[0]}({v[1]:.0f}%)" for k, v in sts.items()), flush=True)
    if done or time.time() - t0 > 2400:
        break
    time.sleep(15)

def ffprobe_dur(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())

def extract_frame(mp4, t, dst):
    subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", mp4, "-frames:v", "1", "-q:v", "3", dst],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

def make_grid(img_paths, labels, cols, rows, tile_w, tile_h, out_path):
    canvas = Image.new("RGB", (cols * tile_w, rows * tile_h), (20, 20, 20))
    draw = ImageDraw.Draw(canvas)
    for idx, (p, lbl) in enumerate(zip(img_paths, labels)):
        im = Image.open(p).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        r, c = divmod(idx, cols)
        canvas.paste(im, (c * tile_w, r * tile_h))
        draw.rectangle([c * tile_w + 4, r * tile_h + 4, c * tile_w + 150, r * tile_h + 28], fill=(0, 0, 0))
        draw.text((c * tile_w + 10, r * tile_h + 9), lbl, fill=(255, 255, 0))
    canvas.save(out_path, quality=88)

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
for key, jid in jobs.items():
    r = conn.execute("SELECT status, final_video_path, scenes_json FROM jobs WHERE id=?", (jid,)).fetchone()
    if not r or r["status"] != "completed" or not r["final_video_path"]:
        print(f"SKIP {key} ({jid}): status={r['status'] if r else 'missing'}", flush=True)
        continue
    fvp = r["final_video_path"]
    dur = ffprobe_dur(fvp)
    print(f"EXTRACT {key} ({jid}): dur={dur:.2f}s | {fvp}", flush=True)
    if key.startswith("macro"):
        ts = [0.4 + i * (min(dur, 6.0) - 0.8) / 5.0 for i in range(6)]
        fps_list, lbls = [], []
        for i, t in enumerate(ts):
            fp = os.path.join(QA_DIR, f"{key}_f{i}.jpg")
            extract_frame(fvp, max(0.1, min(t, dur - 0.1)), fp)
            fps_list.append(fp)
            lbls.append(f"{key} {t:.1f}s")
        make_grid(fps_list, lbls, 3, 2, 300, 533, os.path.join(QA_DIR, f"{key}_grid6.jpg"))
    else:
        ts = [0.35 + i * (dur - 0.50) / 15.0 for i in range(16)]
        fps_list, lbls = [], []
        for i, t in enumerate(ts):
            fp = os.path.join(QA_DIR, f"{key}_f{i:02d}.jpg")
            extract_frame(fvp, max(0.1, min(t, dur - 0.12)), fp)
            fps_list.append(fp)
            lbls.append(f"{key} {t:.1f}s")
        make_grid(fps_list, lbls, 4, 4, 270, 480, os.path.join(QA_DIR, f"{key}_grid16.jpg"))

        scenes = json.loads(r["scenes_json"] or "[]")
        eye_crops, eye_lbls = [], []
        end_frames, end_lbls = [], []
        for sc in scenes:
            snum = sc.get("scene_number")
            svp = sc.get("video_path")
            if svp and os.path.exists(svp):
                sfp = os.path.join(QA_DIR, f"{key}_s{snum}_mid.jpg")
                extract_frame(svp, 4.5, sfp)
                im = Image.open(sfp).convert("RGB")
                w, h = im.size
                crop = im.crop((int(w * 0.22), int(h * 0.14), int(w * 0.78), int(h * 0.44)))
                ecp = os.path.join(QA_DIR, f"{key}_s{snum}_eyes.jpg")
                crop.save(ecp, quality=92)
                eye_crops.append(ecp)
                eye_lbls.append(f"{key} S{snum} eyes")
                # Also inspect EXACT last 0.25s frame of every scene to guarantee ZERO product vanish at scene end!
                sdur = ffprobe_dur(svp)
                efp = os.path.join(QA_DIR, f"{key}_s{snum}_end.jpg")
                extract_frame(svp, max(0.2, sdur - 0.25), efp)
                end_frames.append(efp)
                end_lbls.append(f"{key} S{snum} END ({sdur-0.25:.1f}s)")
        if eye_crops:
            make_grid(eye_crops, eye_lbls, len(eye_crops), 1, 320, 320, os.path.join(QA_DIR, f"{key}_eyes4.jpg"))
        if end_frames:
            make_grid(end_frames, end_lbls, len(end_frames), 1, 270, 480, os.path.join(QA_DIR, f"{key}_ends4.jpg"))

        mp3 = os.path.join(QA_DIR, f"{key}.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-i", fvp, "-vn", "-acodec", "libmp3lame", "-q:a", "4", mp3],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
conn.close()
print(f"QA_READY_{TAG.upper()}", flush=True)
