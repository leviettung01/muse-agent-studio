import urllib.request, json, pathlib, time
API_BASE = "http://127.0.0.1:18630"
KEY = __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")
jmap8 = json.loads(pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio\scratch\batch20\1737697275518420350\_jobs.json").read_text(encoding="utf-8"))
def get_job(jid):
    req = urllib.request.Request(f"{API_BASE}/api/v1/jobs/{jid}", headers={"X-API-Key": KEY})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))

while True:
    sts = []
    all_done = True
    for k, jid in sorted(jmap8.items()):
        j = get_job(jid)
        st = j.get("status")
        pct = j.get("progress") or 0
        sts.append(f"s8_{k}:{st}({pct})")
        if st not in ("completed", "failed", "stopped"):
            all_done = False
    print(time.strftime("%H:%M:%S"), " | ".join(sts), flush=True)
    if all_done:
        print("ALL 6 SKU #8 JOBS FINISHED!", flush=True)
        break
    time.sleep(25)