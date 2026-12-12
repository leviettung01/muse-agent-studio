import json
import sys
import pathlib

STUDIO_DIR = pathlib.Path(r"c:\Users\ADMIN\Desktop\Tool Muse\muse-agent-studio")
sys.path.insert(0, str(STUDIO_DIR))

from core.tiktok_api import CHOCODE, list_chocode_endpoints

eps = list_chocode_endpoints("product").get("endpoints") or []
for ep in eps:
    print(ep.get("method"), ep.get("path"), "-", ep.get("summary", ""))

print("\n=== Testing ChoCode endpoints for 1738182650542195847 ===")
PID = "1738182650542195847"
SELLER = "7494541144290134151"

# Also check Chrome CDP port 9222 if running
import requests
try:
    r = requests.get("http://127.0.0.1:9222/json/version", timeout=2)
    print("Chrome CDP 9222 active:", r.status_code, r.text[:200])
except Exception as e:
    print("Chrome CDP 9222 not active:", e)
