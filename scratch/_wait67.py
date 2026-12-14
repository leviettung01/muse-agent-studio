import urllib.request, json, pathlib, time
API_BASE = "http://127.0.0.1:18630"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
jmap6 = json.loads(pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\1738479442070636489\_jobs.json").read_text(encoding="utf-8"))
jmap7 = json.loads(pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\1737117681905272732\_jobs.json").read_text(encoding="utf-8"))
watch_jobs = {"s6_v3": jmap6["v3_talk"], **{f"s7_{k}": v for k, v in sorted(jmap7.items())}}

def get_job(jid):
    req = urllib.request.Request(f"{API_BASE}/api/v1/jobs/{jid}", headers={"X-API-Key": KEY})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))

s6_reported = False
while True:
    sts = []
    all_done = True
    for lb, jid in watch_jobs.items():
        j = get_job(jid)
        st = j.get("status")
        pct = j.get("progress") or j.get("progress_pct") or 0
        sts.append(f"{lb}:{st}({pct})")
        if st not in ("completed", "failed"):
            all_done = False
        if lb == "s6_v3" and st == "completed" and not s6_reported:
            s6_reported = True
            print("NOTICE: SKU6 V3 COMPLETED!", flush=True)
    print(time.strftime("%H:%M:%S"), " | ".join(sts), flush=True)
    if s6_reported and all_done:
        print("ALL WATCHED JOBS (S6 V3 + S7 6/6) FINISHED!", flush=True)
        break
    if all_done:
        break
    time.sleep(20)