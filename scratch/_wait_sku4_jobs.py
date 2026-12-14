import urllib.request, json, time, pathlib

KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
jids = json.loads(pathlib.Path(r"scratch\batch20\1738514107927660528\_jobs.json").read_text(encoding="utf-8"))
while True:
    done = 0
    rows = []
    for k, jid in jids.items():
        req = urllib.request.Request(f"http://127.0.0.1:18630/api/v1/jobs/{jid}", headers={"X-API-Key": KEY})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
        st = d.get("status")
        if st in ("completed", "failed", "cancelled"):
            done += 1
        rows.append(f"{k}:{st}({d.get('progress')})")
    print(time.strftime("%H:%M:%S"), " | ".join(rows))
    if done == len(jids):
        print("ALL 6 SKU4 JOBS FINISHED!")
        break
    time.sleep(20)