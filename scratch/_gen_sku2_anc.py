import json, urllib.request, pathlib, shutil, time

API = "http://127.0.0.1:18630/api/v1/media/compose-anchor"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
nv3 = r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\assets\characters\nv3_female_master.jpg"
pdir = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\data\projects\1737656296973305370\product_images")
p2, p3, p4 = str(pdir / "prod_2.jpg"), str(pdir / "prod_3.jpg"), str(pdir / "prod_4.jpg")
out_dir = pathlib.Path(r"C:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\1737656296973305370\anchors")
out_dir.mkdir(parents=True, exist_ok=True)

tasks = [
    # V1 (Sage-Emerald Dress, Counter Kitchen)
    ("v1_s1", [nv3, p2], "Crisp 9:16 portrait creator photography. Keep ONLY the Vietnamese woman's identical face, eyes, dark half-tied hair from ref 1. Dress her in a modest covered-shoulder short-sleeve SAGE-EMERALD GREEN wrap midi dress inside a bright sunlit modern white-tile Vietnamese kitchen. Holding ONE realistic ~22cm royal-blue-and-cream Kamyy Kitchen Wet Wipes 80-sheet pouch with white plastic flip lid (matching ref 2) flat on her open palms, warm surprised smile, zero overlay text."),
    ("v1_s2", [nv3, p2, p4], "Crisp 9:16 portrait creator photography. Identical Vietnamese woman face/hair from ref 1 wearing the same modest covered-shoulder short-sleeve SAGE-EMERALD GREEN wrap dress inside the bright modern kitchen, stacked blue-and-cream Kamyy wipes packs neatly on counter behind (matching ref 3). Holding one Kamyy 80-sheet pouch with white flip lid open flat on her left palm and gently touching a thick white wipe inside with right fingers, warm clear smile, zero text."),
    ("v1_s3_macro", [p2, p3], "Crisp 9:16 PURE HANDS-ONLY close-up macro photography (STRICTLY NO face, NO head, NO torso). Clean bare hand holding one thick embossed white non-woven wet wipe effortlessly wiping golden cooking oil grease streaks clean off a shiny black glass gas/induction stove top (matching ref 2), leaving a sparkling clean trail behind, with the royal-blue-and-cream Kamyy Kitchen Wipes 80-sheet flip-lid pouch (ref 1) sitting beside the stove. Bright kitchen daylight, zero text."),
    ("v1_s4", [nv3, p4, p2], "Crisp 9:16 CTA creator portrait. Identical Vietnamese woman face/hair from ref 1 in the modest covered-shoulder short-sleeve SAGE-EMERALD GREEN wrap dress in bright kitchen with stacked Kamyy packs on counter behind. Holding ONE royal-blue-and-cream Kamyy 80-sheet pouch flat on her open left palm while pointing cleanly downward-left with right index finger toward bottom-left corner, friendly warm smile, zero text."),
    # V2 (Apricot-Terracotta Dress, Stainless Range Hood Kitchen)
    ("v2_s1", [nv3, p2], "Crisp 9:16 portrait creator photography. Identical Vietnamese woman face/hair from ref 1 in a modest covered-shoulder short-sleeve WARM APRICOT-TERRACOTTA wrap midi dress inside a bright sunlit modern kitchen with stainless range hood behind. Holding ONE ~22cm royal-blue-and-cream Kamyy Kitchen Wet Wipes 80-sheet pouch with open white flip lid (ref 2) flat on her open left palm while pulling one crisp thick white wipe partway out with right fingers, energetic smiling expression, zero text."),
    ("v2_s2", [nv3, p4, p2], "Crisp 9:16 portrait creator photography. Identical Vietnamese woman face/hair from ref 1 in the modest covered-shoulder WARM APRICOT-TERRACOTTA wrap dress standing beside a marble kitchen island stacked with the 10-pack royal-blue-and-cream Kamyy wipes bundle (ref 2). Holding one Kamyy 80-sheet pouch flat on her open left palm and pointing gently to the sealed white moisture-lock flip lid, bright warm smile, zero text."),
    ("v2_s3_macro", [p2, p3], "Crisp 9:16 PURE HANDS-ONLY close-up macro photography (STRICTLY NO face, NO head, NO torso). Clean bare hand holding a thick white embossed Kamyy kitchen wipe smoothly wiping sticky oil splatters clean off a bright stainless-steel kitchen range hood and white tile backsplash, revealing gleaming spotless steel behind, with the blue-and-cream Kamyy 80-sheet pouch resting nearby on counter. Bright daylight, zero text."),
    # V3 (Slate-Navy Dress, Dining/Kitchen Bar)
    ("v3_s1", [nv3, p2, p4], "Crisp 9:16 portrait creator photography. Identical Vietnamese woman face/hair from ref 1 in a modest covered-shoulder short-sleeve DUSTY SLATE-NAVY wrap midi dress beside a cozy sunlit kitchen bar holding 10 stacked Kamyy wipes packs (ref 3). Holding ONE royal-blue-and-cream Kamyy 80-sheet pouch (ref 2) flat on her open left palm, warm confident smile, zero text."),
    ("v3_s2", [nv3, p2], "Crisp 9:16 portrait creator photography. Identical Vietnamese woman face/hair from ref 1 in the modest covered-shoulder DUSTY SLATE-NAVY wrap dress in bright cozy kitchen. Holding ONE royal-blue-and-cream Kamyy 80-sheet pouch (ref 2) flat on her open left palm while holding up THREE fingers gently with her right hand, warm smile, zero text."),
    ("v3_s3_macro", [p2, p3], "Crisp 9:16 PURE HANDS-ONLY close-up macro photography (STRICTLY NO face, NO head, NO torso). Clean bare hands wiping a greasy ceramic dinner plate/skillet clean in one swipe using a thick embossed white Kamyy wet wipe (ref 2) beside the open flip-lid blue-and-cream Kamyy 80-sheet pouch (ref 1) on kitchen counter, leaving sparkling spotless ceramic. Bright sunlit daylight, zero text."),
    ("v3_s4", [nv3, p4, p2], "Crisp 9:16 CTA creator portrait. Identical Vietnamese woman face/hair from ref 1 in modest covered-shoulder DUSTY SLATE-NAVY wrap dress beside sunlit kitchen counter with stacked 10-pack Kamyy wipes bundle behind. Holding ONE Kamyy 80-sheet pouch flat on her open left palm while gesturing gently downward-left with right hand toward bottom-left corner, warm smile, zero text."),
]

for tag, refs, prompt in tasks:
    dst = out_dir / f"{tag}.jpg"
    if dst.is_file() and dst.stat().st_size > 10000:
        print(tag, "already exists")
        continue
    for att in range(3):
        try:
            req = urllib.request.Request(API, data=json.dumps({"prompt": prompt, "ref_images": refs, "aspect_ratio": "9:16"}).encode("utf-8"), headers={"Content-Type": "application/json", "X-API-Key": KEY})
            with urllib.request.urlopen(req, timeout=240) as r:
                res = json.loads(r.read().decode("utf-8"))
            img_p = res.get("image_path") or res.get("path") or ""
            print(tag, "->", res.get("ok"), img_p)
            if img_p and pathlib.Path(img_p).is_file():
                shutil.copy2(img_p, dst)
                break
        except Exception as e:
            print(tag, f"att{att+1} err:", e)
            time.sleep(3)
print("SKU2 ANCHORS DONE!")