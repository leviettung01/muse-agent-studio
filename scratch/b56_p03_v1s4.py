import json, os, time, urllib.request
from PIL import Image, ImageDraw

BASE = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio"
PID = "1738451138920547636"
PROJ = os.path.join(BASE, "data", "projects", PID)
OUT = os.path.join(BASE, "scratch", "b56", "p03")
settings = json.load(open(os.path.join(BASE, "data", "settings.json"), "r", encoding="utf-8"))
headers = {"Content-Type": "application/json", "Authorization": f"Bearer {settings['api_key']}"}

prompt = (
    "Photorealistic 9:16 closer direct-front medium close-up matching the attached reference image 100%: "
    "exact same young Vietnamese woman (identical face, natural dark brown-black Vietnamese eyes, closed-lip warm smile, "
    "silky half-up black hair, deep navy off-shoulder dress) in the exact same sunlit home-living studio. "
    "Camera moved closer than reference (chest-up MCU). She is ALREADY holding the pastel lime-green 1000ml 'CHILL' frog tumbler cup "
    "steadily at chest height in her 5-fingered left hand (viewer's right side) with bold 'CHILL' frog logo crisp; "
    "her right hand (viewer's left side) stays completely empty and relaxed at desk level beside the GiaGia tissue packs. Zero text overlays or watermarks."
)
dst_p = os.path.join(PROJ, "anchor_p03_v1_s4.jpg")
for attempt in range(3):
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:18630/api/v1/media/compose-anchor",
            data=json.dumps({"prompt": prompt, "ref_images": [os.path.join(PROJ, "anchor_p03_v1_s1.jpg")], "aspect_ratio": "9:16"}).encode("utf-8"),
            headers=headers, method="POST",
        )
        with urllib.request.urlopen(req, timeout=320) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        src_p = res.get("path")
        if src_p and os.path.exists(src_p):
            Image.open(src_p).convert("RGB").save(dst_p, quality=94)
            print("OK anchor_p03_v1_s4.jpg <-", src_p, flush=True)
            break
    except Exception as e:
        print(f"Attempt {attempt+1} err: {e}", flush=True)
        time.sleep(3)

order = [
    "anchor_p03_v1_s4.jpg", "anchor_p03_v2_s3.jpg", "anchor_p03_v2_s4.jpg",
    "anchor_p03_v3_s2.jpg", "anchor_p03_v3_s3.jpg", "anchor_p03_v3_s4.jpg",
]
canvas = Image.new("RGB", (900, 1066), (20, 20, 20))
draw = ImageDraw.Draw(canvas)
for idx, name in enumerate(order):
    p = os.path.join(PROJ, name)
    if os.path.exists(p):
        im = Image.open(p).convert("RGB").resize((300, 533), Image.Resampling.LANCZOS)
        r, c = divmod(idx, 3)
        canvas.paste(im, (c * 300, r * 533))
        draw.rectangle([c * 300 + 4, r * 533 + 4, c * 300 + 200, r * 533 + 28], fill=(0, 0, 0))
        draw.text((c * 300 + 10, r * 533 + 9), name.replace("anchor_p03_", ""), fill=(255, 255, 0))
sheet = os.path.join(OUT, "p03_muse_6anchors.jpg")
canvas.save(sheet, quality=90)
print("REVIEW_SHEET:", sheet, flush=True)
