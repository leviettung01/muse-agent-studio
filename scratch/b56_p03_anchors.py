import concurrent.futures, json, os, shutil, urllib.request
from PIL import Image, ImageDraw

BASE = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio"
BRAIN = r"C:\Users\ADMIN\.gemini\antigravity\brain\0c8e1d65-8ee5-4405-ab6d-8fc80b01508a"
PID = "1738451138920547636"
PROJ = os.path.join(BASE, "data", "projects", PID)
OUT = os.path.join(BASE, "scratch", "b56", "p03")
os.makedirs(PROJ, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

settings = json.load(open(os.path.join(BASE, "data", "settings.json"), "r", encoding="utf-8"))
headers = {"Content-Type": "application/json", "Authorization": f"Bearer {settings['api_key']}"}

# Copy the 7 already-approved P03 anchors
existing = {
    "anchor_p03_v1_s1.jpg": os.path.join(BRAIN, "p03_v1_scene1_gia_gia_chill_studio_1797157713543.jpg"),
    "anchor_p03_v1_s2.jpg": os.path.join(BRAIN, "p03_v1_scene2_gia_gia_chill_studio_1797157874404.jpg"),
    "anchor_p03_v1_s3.jpg": os.path.join(BRAIN, "p03_v1_scene3_opposite_right_25deg_placed_down_v2_1797157937167.jpg"),
    "anchor_p03_v2_s1.jpg": os.path.join(BRAIN, "p03_v2_s1_gia_gia_specialist_1797157715400.jpg"),
    "anchor_p03_v2_s2.jpg": os.path.join(BRAIN, "p03_v2_s2_gia_gia_showcase_1797157890616.jpg"),
    "anchor_p03_v3_s1.jpg": os.path.join(BRAIN, "p03_v3_s1_gia_gia_tissue_chill_tumbler_v3_1797157760419.jpg"),
    "anchor_p03_macro.jpg": os.path.join(BRAIN, "chill_tumbler_giagia_macro_9x16_1797157714545.jpg"),
}
for dst_name, src in existing.items():
    shutil.copy2(src, os.path.join(PROJ, dst_name))

tasks = [
    (
        "anchor_p03_v1_s4.jpg",
        [os.path.join(PROJ, "anchor_p03_v1_s1.jpg")],
        "Photorealistic 9:16 closer direct-front medium close-up matching the attached reference image 100%: exact same young Vietnamese woman (identical face, natural dark brown-black Vietnamese eyes, closed-lip warm smile, silky half-up black hair, deep navy off-shoulder dress) in the exact same sunlit home-living studio. Camera moved closer than reference (chest-up MCU). She is ALREADY holding the pastel lime-green 1000ml 'CHILL' frog tumbler cup steadily at chest height in her 5-fingered left hand (viewer's right side) with bold 'CHILL' frog logo crisp; her right hand (viewer's left side) stays completely empty and relaxed at desk level beside the GiaGia tissue packs. Zero text overlays or watermarks.",
    ),
    (
        "anchor_p03_v2_s3.jpg",
        [os.path.join(PROJ, "anchor_p03_v2_s1.jpg")],
        "Photorealistic 9:16 opposite 25-degree right-angled downward tabletop medium close-up matching the attached reference image 100%: exact same young Vietnamese woman (dark brown-black Vietnamese eyes, warm closed-lip smile, silky half-up black hair, ivory-cream blazer over deep navy top) in the exact same sunlit Nordic oak-slat studio. Both empty 5-fingered hands rest calmly near the angled walnut-oak desk edge behind all 4 tall cream-yellow 'GiaGia KHĂN GIẤY ĐA NĂNG' capybara tissue packs and the pastel sky-blue 1000ml 'CHILL' whale tumbler prominently framed in 3/4 perspective. Zero text overlays or watermarks.",
    ),
    (
        "anchor_p03_v2_s4.jpg",
        [os.path.join(PROJ, "anchor_p03_v2_s1.jpg")],
        "Photorealistic 9:16 closer direct-front medium close-up matching the attached reference image 100%: exact same young Vietnamese woman (dark brown-black Vietnamese eyes, warm closed-lip smile, silky half-up black hair, ivory-cream blazer over deep navy top) in the exact same sunlit Nordic oak-slat studio. Camera moved closer (chest-up MCU). She is ALREADY holding the pastel sky-blue 1000ml 'CHILL' whale tumbler cup steadily at chest height in her 5-fingered left hand (viewer's right side); her right hand (viewer's left side) stays completely empty and relaxed at desk level beside the GiaGia tissue packs. Zero text overlays or watermarks.",
    ),
    (
        "anchor_p03_v3_s2.jpg",
        [os.path.join(PROJ, "anchor_p03_v3_s1.jpg")],
        "Photorealistic 9:16 closer left-angled medium close-up matching the attached reference image 100%: exact same young Vietnamese woman (dark brown-black Vietnamese eyes, warm closed-lip smile, silky half-up black hair, champagne-beige silk collared blouse) in the exact same sunlit travertine living-room studio. She is ALREADY holding ONE single tall cream-yellow 'GiaGia KHĂN GIẤY ĐA NĂNG' capybara tissue pack steadily at chest height in her 5-fingered right hand; 3 remaining tissue packs and the pastel baby-pink 1000ml 'CHILL' cat tumbler sit on the travertine desk below, her left hand empty and relaxed at desk level. Zero text overlays or watermarks.",
    ),
    (
        "anchor_p03_v3_s3.jpg",
        [os.path.join(PROJ, "anchor_p03_v3_s1.jpg")],
        "Photorealistic 9:16 opposite 25-degree right-angled downward tabletop medium close-up matching the attached reference image 100%: exact same young Vietnamese woman (dark brown-black Vietnamese eyes, warm closed-lip smile, silky half-up black hair, champagne-beige silk collared blouse) in the exact same sunlit travertine living-room studio. Both empty 5-fingered hands rest calmly near the angled travertine table edge behind all 4 tall cream-yellow 'GiaGia KHĂN GIẤY ĐA NĂNG' capybara tissue packs and the pastel baby-pink 1000ml 'CHILL' cat tumbler prominently framed in 3/4 perspective. Zero text overlays or watermarks.",
    ),
    (
        "anchor_p03_v3_s4.jpg",
        [os.path.join(PROJ, "anchor_p03_v3_s1.jpg")],
        "Photorealistic 9:16 closer direct-front medium close-up matching the attached reference image 100%: exact same young Vietnamese woman (dark brown-black Vietnamese eyes, warm closed-lip smile, silky half-up black hair, champagne-beige silk collared blouse) in the exact same sunlit travertine living-room studio. Camera moved closer (chest-up MCU). She is ALREADY holding the pastel baby-pink 1000ml 'CHILL' cat tumbler cup steadily at chest height in her 5-fingered left hand (viewer's right side); her right hand (viewer's left side) stays completely empty and relaxed at table level beside the GiaGia tissue packs. Zero text overlays or watermarks.",
    ),
]

def run_one(item):
    dst_name, refs, prompt = item
    req = urllib.request.Request(
        "http://127.0.0.1:18630/api/v1/media/compose-anchor",
        data=json.dumps({"prompt": prompt, "ref_images": refs, "aspect_ratio": "9:16"}).encode("utf-8"),
        headers=headers, method="POST",
    )
    with urllib.request.urlopen(req, timeout=320) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    src_p = res.get("path")
    dst_p = os.path.join(PROJ, dst_name)
    if src_p and os.path.exists(src_p):
        Image.open(src_p).convert("RGB").save(dst_p, quality=94)
        print(f"OK {dst_name} <- {src_p}", flush=True)
        return dst_name, dst_p
    raise RuntimeError(f"Missing path for {dst_name}: {res}")

results = {}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
    futs = [ex.submit(run_one, t) for t in tasks]
    for f in concurrent.futures.as_completed(futs):
        name, path = f.result()
        results[name] = path

# Build 3x2 review sheet of the 6 newly generated anchors
canvas = Image.new("RGB", (900, 1066), (20, 20, 20))
draw = ImageDraw.Draw(canvas)
order = [t[0] for t in tasks]
for idx, name in enumerate(order):
    im = Image.open(results[name]).convert("RGB").resize((300, 533), Image.Resampling.LANCZOS)
    r, c = divmod(idx, 3)
    canvas.paste(im, (c * 300, r * 533))
    draw.rectangle([c * 300 + 4, r * 533 + 4, c * 300 + 200, r * 533 + 28], fill=(0, 0, 0))
    draw.text((c * 300 + 10, r * 533 + 9), name.replace("anchor_p03_", ""), fill=(255, 255, 0))
sheet = os.path.join(OUT, "p03_muse_6anchors.jpg")
canvas.save(sheet, quality=90)
print("REVIEW_SHEET:", sheet, flush=True)
