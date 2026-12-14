import concurrent.futures, json, os, time, urllib.request
from PIL import Image, ImageDraw

BASE = r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio"
settings = json.load(open(os.path.join(BASE, "data", "settings.json"), "r", encoding="utf-8"))
headers = {"Content-Type": "application/json", "Authorization": f"Bearer {settings['api_key']}"}
OUT = os.path.join(BASE, "scratch", "b56", "inner_upgrade")
os.makedirs(OUT, exist_ok=True)

NV3_REF = os.path.join(BASE, "data", "media", "characters", "nv12_1796450446.jpg")
P02_BOX = os.path.join(BASE, "data", "projects", "1737732797848717039", "product_images", "prod_1.jpg")
P02_PAD = os.path.join(BASE, "data", "projects", "1737732797848717039", "product_images", "prod_5.jpg")
P03_S1 = os.path.join(BASE, "data", "projects", "1738451138920547636", "anchor_p03_v1_s1.jpg")

tasks = [
    (
        "p03_macro_tissue_sheet.jpg",
        os.path.join(BASE, "data", "projects", "1738451138920547636", "anchor_p03_macro_sheet.jpg"),
        [P03_S1],
        "Photorealistic vertical 9:16 macro close-up product shot (NO face visible, hand & product ONLY) on a sunlit warm oak table. A fair Vietnamese woman's neat anatomically accurate 5-fingered hand gently holds ONE crisp, thick, snow-white embossed 2-ply paper tissue sheet (170x130mm, soft quilted dust-free texture) pulled neatly from a tall cream-yellow 'GiaGia KHĂN GIẤY ĐA NĂNG' capybara tissue pack standing directly behind on the oak table beside the pastel lime-green 1000ml 'CHILL' frog tumbler. Warm natural daylight highlights the soft thick tear-resistant tissue fiber. Zero text overlays or watermarks.",
    ),
    (
        "p02_inner_nv3_hold_pad.jpg",
        os.path.join(BASE, "data", "projects", "1737732797848717039", "anchor_p02_inner_s2.jpg"),
        [NV3_REF, P02_BOX, P02_PAD],
        "Photorealistic vertical 9:16 medium close-up editorial studio photograph of this exact young Vietnamese woman (identical face, natural very dark brown-black Vietnamese eyes, silky half-up black hair, warm closed-lip smile) wearing an ivory-cream collarless blazer over a deep navy top in a warm sunlit Nordic oak-slat wellness studio. PRE-HELD INNER PRODUCT SHOWCASE: In her anatomically accurate 5-fingered right hand at chest height, she cleanly holds ONE real snow-white curved ultra-thin quilted cotton herbal panty liner pad (matching the exact curved white embossed cotton pad with soft center herbal core shown in the product reference image) by its clean outer edge so the soft quilted breathable cotton surface faces the camera clearly. On the walnut-oak desk directly below sit two sealed pastel icy-blue 'Ticcis — Băng vệ sinh — Hoa Tuyết Liên — 2 miếng' retail boxes and one small neat sealed white individual pouch. Her left hand stays empty and relaxed at desk level. Strictly tasteful clean personal-care studio photography, zero text overlays, zero watermarks.",
    ),
    (
        "p02_inner_macro_pad.jpg",
        os.path.join(BASE, "data", "projects", "1737732797848717039", "anchor_p02_inner_macro.jpg"),
        [P02_BOX, P02_PAD],
        "Photorealistic vertical 9:16 macro close-up product photograph (NO face visible, hand & inner product ONLY) in bright sunlit Nordic wooden wellness studio light. In the center foreground, a fair Vietnamese woman's neat anatomically accurate 5-fingered hand cleanly holds ONE real snow-white curved ultra-thin quilted cotton herbal liner pad (matching the exact curved soft white embossed cotton pad from the product reference image) angled slightly toward the lens so the ultra-soft breathable quilted cotton weave, neat embossed Snow Lotus herbal center layer, and ultra-thin sealed contour edge are razor-sharp. Directly behind on the warm oak desk sit two crisp pastel icy-blue 'Ticcis — Băng vệ sinh — Hoa Tuyết Liên — 2 miếng' retail boxes and delicate fresh white lotus petals. Clean high-end editorial product macro photography, zero text overlays, zero watermarks.",
    ),
]

def run_one(item):
    label, dst, refs, prompt = item
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:18630/api/v1/media/compose-anchor",
                data=json.dumps({"prompt": prompt, "ref_images": refs, "aspect_ratio": "9:16"}).encode("utf-8"),
                headers=headers, method="POST",
            )
            with urllib.request.urlopen(req, timeout=320) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            src = res.get("path")
            if src and os.path.exists(src):
                Image.open(src).convert("RGB").save(dst, quality=94)
                print(f"OK {label} -> {dst}", flush=True)
                return label, dst
        except Exception as e:
            print(f"{label} attempt {attempt+1} err: {e}", flush=True)
            time.sleep(3)
    raise RuntimeError(f"Failed {label}")

out_map = {}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
    for lbl, p in [f.result() for f in [ex.submit(run_one, t) for t in tasks]]:
        out_map[lbl] = p

canvas = Image.new("RGB", (900, 533), (20, 20, 20))
draw = ImageDraw.Draw(canvas)
for i, (lbl, _, _, _) in enumerate(tasks):
    im = Image.open(out_map[lbl]).convert("RGB").resize((300, 533), Image.Resampling.LANCZOS)
    canvas.paste(im, (i * 300, 0))
    draw.rectangle([i * 300 + 4, 4, i * 300 + 240, 28], fill=(0, 0, 0))
    draw.text((i * 300 + 10, 9), lbl, fill=(0, 255, 160))
sheet = os.path.join(OUT, "inner_3anchors.jpg")
canvas.save(sheet, quality=92)
print("SHEET:", sheet, flush=True)
