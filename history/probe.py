"""
Разовая проверка: что можно достать по прошлому (до запуска сайта).
- Twitch API /videos (архивы трансляций): даты, длительность, просмотры VOD
- logs.ivr.fi: есть ли архив чата канала
Результат: history/probe.json
"""
import json, os, re, time
import requests

CID = os.environ["TWITCH_CLIENT_ID"]; SECRET = os.environ["TWITCH_CLIENT_SECRET"]
tok = requests.post("https://id.twitch.tv/oauth2/token", params={"client_id": CID, "client_secret": SECRET, "grant_type": "client_credentials"}, timeout=20).json()["access_token"]
H = {"Client-Id": CID, "Authorization": f"Bearer {tok}"}

html = open("index.html", encoding="utf-8").read()
names = re.findall(r'\{ rank: \d+, name: "([^"]+)"', html)
if not names:
    names = re.findall(r'name:\s*"([A-Z0-9_]+)"', html)
names = [n.lower() for n in dict.fromkeys(names)][:100]
print("каналов:", len(names))

out = {"checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "channels": {}}
users = {}
for i in range(0, len(names), 100):
    r = requests.get("https://api.twitch.tv/helix/users", headers=H, params=[("login", n) for n in names[i:i+100]], timeout=20)
    for u in r.json().get("data", []):
        users[u["login"]] = u["id"]

S = requests.Session(); S.headers["User-Agent"] = "botcheck-history-probe (github.com/cola129/botcheck)"
for n in names:
    rec = {"id": users.get(n)}
    if rec["id"]:
        r = requests.get("https://api.twitch.tv/helix/videos", headers=H, params={"user_id": rec["id"], "type": "archive", "first": 100}, timeout=20)
        vids = r.json().get("data", []) if r.ok else []
        rec["vods"] = [{"created_at": v["created_at"], "duration": v["duration"], "views": v["view_count"]} for v in vids]
    try:
        r = S.get("https://logs.ivr.fi/list", params={"channel": n}, timeout=20)
        rec["logs_status"] = r.status_code
        if r.ok:
            j = r.json()
            av = j.get("availableLogs", j if isinstance(j, list) else [])
            rec["logs_days"] = len(av)
            rec["logs_sample"] = av[:3]
    except Exception as e:
        rec["logs_status"] = str(e)[:80]
    out["channels"][n] = rec
    time.sleep(0.3)

os.makedirs("history", exist_ok=True)
json.dump(out, open("history/probe.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
ok = sum(1 for r in out["channels"].values() if r.get("logs_status") == 200)
print("с архивом чата:", ok, "из", len(out["channels"]))
