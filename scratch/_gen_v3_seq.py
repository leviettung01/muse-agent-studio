import json, urllib.request, pathlib, shutil, time

time.sleep(5)  # let jobs submit first
API = "http://127.0.0.1:18630/api/v1/media/compose-anchor"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
nv3 = r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\assets\characters\nv3_female_master.jpg"
pdir = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\1736027581751067699\product_images")
p3, p7 = str(pdir / "prod_3.jpg"), str(pdir / "prod_7.jpg")
out_dir = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\1736027581751067699\anchors")

v3_tasks = [
    ("v3_s1", [nv3, p7, p3], "Crisp 9:16 portrait creator photography. Keep ONLY the Vietnamese woman's identical face, eyes, dark half-tied hair from ref 1. Dress her in a modest covered-shoulder short-sleeve WARM BUTTER-MUSTARD CREAM wrap midi dress. Bright sunlit modern decor room with wooden 3-tier display stand holding colorful mini brick cottages behind. Holding BOTH compact ~11cm brick Windmill Cottages flat on her open palms: Winter Blue-White cottage (K475) and Pink Summer cottage. Warm bright smile, zero text."),
    ("v3_s3_macro", [p7, p3], "Crisp 9:16 PURE HANDS-ONLY close-up macro photography (STRICTLY NO face, NO head, NO torso). Clean bare fingers gently placing the finished blue-and-white Winter Snow brick Windmill Cottage (K475) neatly onto a wooden 3-tier display rack beside the Autumn gold waterwheel cottage and pink cottage, gently spinning the blue windmill blades. Bright sunlit wooden aesthetic, zero text."),
    ("v3_s4", [nv3, p3, p7], "Crisp 9:16 CTA creator portrait. Identical Vietnamese face/hair from ref 1, modest covered-shoulder WARM BUTTER-MUSTARD CREAM wrap dress beside sunlit wooden 3-tier rack displaying 6 colorful Windmill Cottages. Holding the blue K475 Windmill Cottage flat on her open left palm and gesturing gently downward-left with right hand toward bottom-left basket corner, warm smile, zero text."),
]

for tag, refs, prompt in v3_tasks:
    for att in range(2):
        try:
            req = urllib.request.Request(API, data=json.dumps({"prompt": prompt, "ref_images": refs, "aspect_ratio": "9:16"}).encode("utf-8"), headers={"Content-Type": "application/json", "X-API-Key": KEY})
            with urllib.request.urlopen(req, timeout=240) as r:
                res = json.loads(r.read().decode("utf-8"))
                img_p = res.get("image_path") or res.get("path") or ""
                print(tag, "->", res.get("ok"), img_p)
                if img_p and pathlib.Path(img_p).is_file():
                    shutil.copy2(img_p, out_dir / f"{tag}.jpg")
                    break
        except Exception as e:
            print(tag, f"att{att+1} err:", e)