import json, urllib.request, pathlib, shutil
from concurrent.futures import ThreadPoolExecutor, as_completed

API = "http://127.0.0.1:18630/api/v1/media/compose-anchor"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
nv3 = r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\assets\characters\nv3_female_master.jpg"
pdir = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\1736027581751067699\product_images")
p1, p2, p3, p4, p5, p6, p7 = [str(pdir / f"prod_{i}.jpg") for i in range(1, 8)]
out_dir = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\1736027581751067699\anchors")

# Notice: pass existing v1_s4 / v2_s1 as face/dress refs for same-video shots -> 10x consistency & faster compose!
v1_ref = str(out_dir / "v1_s4.jpg")
v2_ref = str(out_dir / "v2_s1.jpg")

missing = [
    ("v1_s2", [v1_ref, p5], "Crisp 9:16 close-medium creator photo. Keep the EXACT Vietnamese woman, DUSTY LAVENDER-LILAC covered-shoulder wrap dress, cozy wooden study, and pastel pink-peach brick Windmill Cottage ('K473') on her open left palm from ref 1, while adding its matching sealed pink 'WINDMILL Little house' retail box held neatly in her right hand beside it. Zero text overlays."),
    ("v1_s3_macro", [p2, p1], "Crisp 9:16 top-down PURE HANDS-ONLY close-up macro photography (STRICTLY NO human face, NO head, NO dress/torso). Two clean bare fingers delicately snapping crisp pastel peach-and-white mini building bricks onto a partially assembled Windmill Cottage on light oak desk beside sorted colorful brick piles and pink retail box. Cozy desk lamp light, zero text."),
    ("v2_s4", [v2_ref], "Crisp 9:16 CTA portrait. Keep the EXACT Vietnamese woman, modest covered-shoulder SOFT MINT-SAGE GREEN wrap midi dress, sunlit bookshelf, and mint-green Spring Breeze brick Windmill Cottage resting flat on her open left palm from ref 1. Point her right index finger smoothly downward-left toward bottom-left corner with warm radiant smile. Zero text overlays."),
    ("v3_s1", [nv3, p3, p7], "Crisp 9:16 portrait creator photography. Keep ONLY the Vietnamese woman's identical face, eyes, dark half-tied hair from ref 1. Dress her in a modest covered-shoulder short-sleeve WARM BUTTER-MUSTARD CREAM wrap midi dress. Bright sunlit modern decor room with wooden 3-tier display stand holding colorful mini brick cottages behind. Holding TWO compact ~11cm brick cottages flat on her open palms: Winter Blue-White cottage (K475) and Pink Summer cottage. Warm bright smile, zero text."),
    ("v3_s2", [nv3, p7], "Crisp 9:16 close-medium demo portrait. Keep identical Vietnamese face/hair from ref 1, dress in modest covered-shoulder WARM BUTTER-MUSTARD CREAM wrap dress beside bright wooden decor shelf. Holding the compact BLUE-AND-WHITE Winter Snow brick Windmill Cottage (K475) flat on her left palm while counting three clean fingers of her right hand toward camera. Crisp daylight, zero text."),
    ("v3_s3_macro", [p7, p3], "Crisp 9:16 PURE HANDS-ONLY close-up macro photography (STRICTLY NO face, NO head, NO torso). Clean bare fingers gently placing the finished blue-and-white Winter Snow brick Windmill Cottage (K475) neatly onto a wooden 3-tier display rack next to the Autumn yellow waterwheel windmill cottage and pink cottage, gently spinning the blue windmill blades. Bright sunlit wooden aesthetic, zero text."),
    ("v3_s4", [nv3, p3, p7], "Crisp 9:16 CTA creator portrait. Identical Vietnamese face/hair from ref 1, modest covered-shoulder WARM BUTTER-MUSTARD CREAM wrap dress beside sunlit wooden 3-tier rack displaying 6 colorful Windmill Cottages. Holding the blue K475 Windmill Cottage flat on her left palm and gesturing gently downward-left with right hand toward bottom-left corner, warm smile, zero text."),
]

def gen_one(tag, refs, prompt):
    for attempt in range(2):
        try:
            req = urllib.request.Request(
                API,
                data=json.dumps({"prompt": prompt, "ref_images": refs, "aspect_ratio": "9:16"}).encode("utf-8"),
                headers={"Content-Type": "application/json", "X-API-Key": KEY},
            )
            with urllib.request.urlopen(req, timeout=300) as r:
                res = json.loads(r.read().decode("utf-8"))
                img_p = res.get("image_path") or res.get("path") or ""
                if img_p and pathlib.Path(img_p).is_file():
                    dest = out_dir / f"{tag}.jpg"
                    shutil.copy2(img_p, dest)
                    return tag, True, str(dest)
        except Exception as e:
            last_e = str(e)
    return tag, False, last_e

with ThreadPoolExecutor(max_workers=2) as ex:
    futs = [ex.submit(gen_one, t, rf, pr) for t, rf, pr in missing]
    for fut in as_completed(futs):
        print("ANCHOR2:", fut.result())