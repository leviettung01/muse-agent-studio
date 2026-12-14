import json, pathlib, urllib.request, base64, time
from PIL import Image

API_BASE = "http://127.0.0.1:18630"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
chars = json.loads(urllib.request.urlopen(urllib.request.Request(f"{API_BASE}/api/v1/characters", headers={"X-API-Key": KEY})).read())["characters"]
nv2_ref = next(c["ref_images"][0] for c in chars if c["id"] == "nv2")

def compose(prompt, refs, out_path):
    out_p = pathlib.Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    for att in range(3):
        try:
            req = urllib.request.Request(
                f"{API_BASE}/api/v1/media/compose-anchor",
                data=json.dumps({"prompt": prompt, "ref_images": refs, "aspect_ratio": "9:16"}).encode("utf-8"),
                headers={"Content-Type": "application/json", "X-API-Key": KEY},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=360) as r:
                res = json.loads(r.read().decode("utf-8"))
            if res.get("path") and pathlib.Path(res["path"]).is_file():
                Image.open(res["path"]).convert("RGB").save(out_p, "JPEG", quality=95)
            elif res.get("base64"):
                tmp = out_p.with_suffix(".tmp")
                tmp.write_bytes(base64.b64decode(res["base64"]))
                Image.open(tmp).convert("RGB").save(out_p, "JPEG", quality=95)
                tmp.unlink(missing_ok=True)
            print("SAVED ->", out_p.parent.parent.name, out_p.name, out_p.stat().st_size, flush=True)
            return True
        except Exception as e:
            print(f"WARN {out_p.name} att {att+1}: {e}", flush=True)
            time.sleep(5)
    return False

# 1) Fix ONLY SKU #15 v2_s2.jpg (no sock on arm sleeve!)
w15 = pathlib.Path(r"scratch\batch20\1737281365191656657\anchors")
p15 = pathlib.Path(r"data\projects\1737281365191656657\product_images")
compose(
    "9:16 vertical modest winter lifestyle photograph matching exact woman, plum-burgundy cardigan sleeves cleanly unbuttoned/normal (NO socks on her arm or sleeve!), dark blue jeans, and oak bedroom bench in reference 1. She touches her covered knee slightly gesturing toward winter comfort while neatly folded ribbed charcoal-grey thermal knee-warmer socks rest flat on the oak bench beside her (matching references 2 and 3). NO bare legs, NO sock on sleeve, photorealistic 8K.",
    [str(w15 / "v2_s1.jpg"), str(p15 / "prod_2.jpg"), str(p15 / "prod_8.jpg")],
    w15 / "v2_s2.jpg",
)

# 2) Compose all 12 anchors for SKU #16 (1737036993201145806 - Nature's Key Magie Glycinate 250mg Mua 1 Tang 1 -> HEALTH PRODUCT 2x 01 + 1x 02!)
PID16 = "1737036993201145806"
w16 = pathlib.Path(rf"scratch\batch20\{PID16}\anchors")
p16 = pathlib.Path(rf"data\projects\{PID16}\product_images")
# Use clean bottle images prod_8.jpg (front green-white bottle), prod_7.jpg, prod_2.jpg (back barcoded clean bottle)

# V1 (01-A): Mint linen cardigan in bright modern study room
if compose(
    "9:16 vertical lifestyle portrait of the exact young Vietnamese woman from reference 1 wearing a soft mint-green knit cardigan over white tee at a bright sunlit maple work desk with bookshelves and indoor plants. She holds TWO crisp authentic green-and-white plastic bottles of Nature's Key Magnesium Capsules (250mg, green leaf logo matching references 2 and 3 strictly) neatly in BOTH hands with a warm amazed smile. Photorealistic 8K.",
    [nv2_ref, str(p16 / "prod_8.jpg"), str(p16 / "prod_2.jpg")],
    w16 / "v1_s1.jpg",
):
    s1 = str(w16 / "v1_s1.jpg")
    compose(
        "9:16 vertical lifestyle portrait matching exact woman, mint cardigan, and maple study desk in reference 1. She speaks reassuringly holding ONE green-and-white Nature's Key Magnesium Capsules bottle cleanly in one palm while pointing gently to the second bottle resting flat on the desk beside a clear glass of water. Photorealistic 8K.",
        [s1, str(p16 / "prod_8.jpg"), str(p16 / "prod_7.jpg")],
        w16 / "v1_s2.jpg",
    )
    compose(
        "9:16 vertical extreme close-up HANDS-ONLY macro photograph (NO face) on sunlit maple tabletop. Clean hands hold the authentic green-and-white Nature's Key Magnesium Capsules bottle (250mg label matching references 1 and 2 crisp) twisted open beside a small ceramic dish with clean white capsule supplements and glass of water. Crisp sharp bottle typography, photorealistic 8K.",
        [str(p16 / "prod_8.jpg"), str(p16 / "prod_7.jpg"), s1],
        w16 / "v1_s3_macro.jpg",
    )
    compose(
        "9:16 vertical lifestyle portrait matching exact woman, mint cardigan, and maple desk in reference 1. Warm genuine smile gesturing cleanly toward lower-left corner while TWO green-and-white Nature's Key Magnesium Capsules bottles stand solidly on the desk beside a glass of water. Photorealistic 8K.",
        [s1, str(p16 / "prod_8.jpg"), str(p16 / "prod_2.jpg")],
        w16 / "v1_s4.jpg",
    )

# V2 (02-05): Warm champagne silk blouse in airy modern oak dining room
if compose(
    "9:16 vertical lifestyle portrait of the exact young Vietnamese woman from reference 1 wearing an elegant champagne-ivory short-sleeve wrap blouse in a bright sunlit oak dining room beside lush potted plants. She cradles TWO crisp white-and-green Nature's Key Magnesium Capsules bottles (matching references 2 and 3 strictly) securely in both hands at chest height with confident expert smile. Photorealistic 8K.",
    [nv2_ref, str(p16 / "prod_8.jpg"), str(p16 / "prod_7.jpg")],
    w16 / "v2_s1.jpg",
):
    s1 = str(w16 / "v2_s1.jpg")
    compose(
        "9:16 vertical lifestyle portrait matching exact woman, champagne-ivory blouse, and oak dining room in reference 1. Calm expressive wellness gesture holding one Nature's Key Magnesium bottle cleanly beside a clear pitcher and glass of water on the oak dining table with backup bottle standing flat. Photorealistic 8K.",
        [s1, str(p16 / "prod_8.jpg"), str(p16 / "prod_2.jpg")],
        w16 / "v2_s2.jpg",
    )
    compose(
        "9:16 vertical extreme close-up HANDS-ONLY macro shot (NO face) over warm oak dining table showing two sealed Nature's Key Magnesium Capsules bottles side-by-side (front green logo + back barcode/label matching references 1 and 2 strictly) and two clean white capsules in palm. Morning sunrays, photorealistic 8K.",
        [str(p16 / "prod_8.jpg"), str(p16 / "prod_2.jpg"), s1],
        w16 / "v2_s3_macro.jpg",
    )
    compose(
        "9:16 vertical lifestyle portrait matching exact woman, champagne-ivory blouse, and oak dining table in reference 1. Standing behind two crisp Nature's Key bottles resting firmly flat on the table, pointing neatly toward bottom-left screen with trustworthy smile. Photorealistic 8K.",
        [s1, str(p16 / "prod_8.jpg"), str(p16 / "prod_7.jpg")],
        w16 / "v2_s4.jpg",
    )

# V3 (01-D second angle for Health SKU!): Warm butter-yellow knit tee in cozy sunlit bedroom morning desk
if compose(
    "9:16 vertical lifestyle portrait of the exact young Vietnamese woman from reference 1 wearing a cozy soft butter-yellow ribbed knit top sitting in a sunlit cream-and-walnut bedroom vanity corner with soft curtains. Holding TWO authentic Nature's Key Magnesium Capsules bottles (matching references 2 and 3 strictly) cleanly in both hands with empathetic bright smile. Photorealistic 8K.",
    [nv2_ref, str(p16 / "prod_8.jpg"), str(p16 / "prod_2.jpg")],
    w16 / "v3_s1.jpg",
):
    s1 = str(w16 / "v3_s1.jpg")
    compose(
        "9:16 vertical lifestyle portrait matching exact woman, butter-yellow knit top, and sunlit walnut vanity corner in reference 1. Gesturing softly with open palm while one crisp Nature's Key Magnesium bottle and morning water carafe sit flat on the walnut tabletop. Photorealistic 8K.",
        [s1, str(p16 / "prod_8.jpg"), str(p16 / "prod_7.jpg")],
        w16 / "v3_s2.jpg",
    )
    compose(
        "9:16 vertical extreme close-up HANDS-ONLY macro shot (NO face) on sunlit walnut vanity holding crisp Nature's Key Magnesium Capsules bottle angled clearly toward camera with soft green-white cap and smooth capsules beside glass of water matching references 1 and 2. Photorealistic 8K.",
        [str(p16 / "prod_8.jpg"), str(p16 / "prod_7.jpg"), s1],
        w16 / "v3_s3_macro.jpg",
    )
    compose(
        "9:16 vertical lifestyle portrait matching exact woman, butter-yellow knit top, and walnut vanity in reference 1. Friendly warm smile pointing cleanly toward lower-left corner beside TWO Nature's Key Magnesium Capsules bottles standing firmly flat on the table. Photorealistic 8K.",
        [s1, str(p16 / "prod_8.jpg"), str(p16 / "prod_2.jpg")],
        w16 / "v3_s4.jpg",
    )
print("SKU15_FIX + SKU16 ALL 12 ANCHORS DONE!", flush=True)