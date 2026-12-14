import urllib.request, json, time
API = "http://127.0.0.1:18630"; H = {"X-API-Key": __import__("json").loads((__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "settings.json").read_text(encoding="utf-8")).get("api_key", "")}
while True:
    st = {}
    for k, jid in [("11_v3_01", "job_9cb0f5f447ba"), ("14_v1", "job_8449a11db3a1")]:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(f"{API}/api/v1/jobs/{jid}", headers=H), timeout=10).read())
        st[k] = (r.get("status"), [(s["scene_number"], s.get("status")) for s in r.get("scenes", [])])
    print(time.strftime("%H:%M:%S"), {k: v[0] for k, v in st.items()}, flush=True)
    if all(v[0] in ("completed", "failed") for v in st.values()):
        print("BOTH READY:", st, flush=True)
        break
    time.sleep(20)