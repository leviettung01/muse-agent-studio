import urllib.request, json, time

KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
jids = [
    "job_69c539879dba", "job_9ed007bb44f6",
    "job_2b7ad8307eef", "job_ba2e5faf9d8a",
    "job_a113ce9a4dc7", "job_485994b1d433",
]
while True:
    done = 0
    rows = []
    for jid in jids:
        req = urllib.request.Request(f"http://127.0.0.1:18630/api/v1/jobs/{jid}", headers={"X-API-Key": KEY})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
        st = d.get("status")
        if st in ("completed", "failed", "cancelled"):
            done += 1
        rows.append(f"{jid}:{st}({d.get('progress')})")
    print(time.strftime("%H:%M:%S"), " | ".join(rows))
    if done == len(jids):
        print("ALL 6 SKU1 JOBS FINISHED!")
        break
    time.sleep(20)