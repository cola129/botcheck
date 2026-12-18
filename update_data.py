"""
Один прогон сбора данных для RU Twitch BotCheck. Запускается GitHub Actions каждые 30 минут.

Что делает за прогон (~12 минут):
  1. Берёт из Twitch API все русскоязычные стримы от MIN_VIEWERS зрителей.
  2. Анонимно заходит в их чаты и LISTEN_MIN минут считает уникальных пишущих людей.
  3. Раз в сутки обновляет число фолловеров.
  4. Дописывает точку [время, зрители, люди_в_чате] в data.json и удаляет стримы старше 35 дней.

Локальный запуск для проверки:
  pip install requests
  set TWITCH_CLIENT_ID=...  &  set TWITCH_CLIENT_SECRET=...
  python update_data.py
"""
import json, os, random, socket, time
from datetime import datetime, timezone, timedelta
import requests

CID = os.environ["TWITCH_CLIENT_ID"]
SECRET = os.environ["TWITCH_CLIENT_SECRET"]
MIN_VIEWERS = int(os.environ.get("MIN_VIEWERS", 500))
LISTEN_MIN = float(os.environ.get("LISTEN_MIN", 10))
KEEP_DAYS = 35
OUT = "data.json"
API = "https://api.twitch.tv/helix"


def token():
    r = requests.post("https://id.twitch.tv/oauth2/token", params={
        "client_id": CID, "client_secret": SECRET, "grant_type": "client_credentials"}, timeout=20)
    r.raise_for_status()
    return r.json()["access_token"]


def ru_streams(h):
    out, cursor = [], None
    while True:
        p = {"language": "ru", "first": 100}
        if cursor:
            p["after"] = cursor
        r = requests.get(f"{API}/streams", headers=h, params=p, timeout=20)
        r.raise_for_status()
        j = r.json()
        batch = j["data"]
        out += [s for s in batch if s["viewer_count"] >= MIN_VIEWERS]
        cursor = j.get("pagination", {}).get("cursor")
        if not cursor or not batch or batch[-1]["viewer_count"] < MIN_VIEWERS:
            return out


def followers(h, uid):
    """Twitch отдаёт общее число фолловеров; если ключ не позволяет, вернёт None."""
    try:
        r = requests.get(f"{API}/channels/followers", headers=h,
                         params={"broadcaster_id": uid, "first": 1}, timeout=20)
        if r.ok:
            return r.json().get("total")
    except Exception:
        pass
    return None


def count_chatters(logins, minutes):
    """Анонимно заходит в чаты и считает уникальных пишущих за `minutes` минут."""
    users = {l: set() for l in logins}
    s = socket.create_connection(("irc.chat.twitch.tv", 6667), timeout=30)
    s.sendall(f"PASS SCHMOOPIIE\r\nNICK justinfan{random.randint(10000, 99999)}\r\n".encode())
    for l in logins:                      # лимит Twitch: ~20 JOIN за 10 секунд
        s.sendall(f"JOIN #{l}\r\n".encode())
        time.sleep(0.55)
    for l in users:                       # считаем только после того, как зашли во все чаты
        users[l].clear()
    s.settimeout(5)
    end, buf = time.time() + minutes * 60, ""
    while time.time() < end:
        try:
            data = s.recv(16384)
        except socket.timeout:
            continue
        if not data:
            break
        buf += data.decode("utf-8", "ignore")
        *lines, buf = buf.split("\r\n")
        for ln in lines:
            if ln.startswith("PING"):
                s.sendall(b"PONG :tmi.twitch.tv\r\n")
            elif " PRIVMSG #" in ln and ln.startswith(":"):
                chan = ln.split(" ")[2][1:]
                if chan in users:
                    users[chan].add(ln[1:ln.index("!")])
    s.close()
    return {l: len(u) for l, u in users.items()}


def main():
    data = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    data.setdefault("channels", {})
    h = {"Client-Id": CID, "Authorization": f"Bearer {token()}"}

    streams = ru_streams(h)
    print("RU стримов от", MIN_VIEWERS, "зрителей:", len(streams))
    if not streams:
        return
    t0 = int(time.time())
    chat = count_chatters([s["user_login"] for s in streams], LISTEN_MIN)

    # повторный снимок онлайна в конце окна, чтобы сравнить с тем же отрезком
    after = {s["user_login"]: s["viewer_count"] for s in ru_streams(h)}
    now = datetime.now(timezone.utc)

    for s in streams:
        login = s["user_login"]
        viewers = round((s["viewer_count"] + after.get(login, s["viewer_count"])) / 2)
        ch = data["channels"].setdefault(login, {"name": s["user_name"], "streams": {}})
        ch["name"] = s["user_name"]
        ch["id"] = s["user_id"]
        ch["peak"] = max(ch.get("peak", 0), s["viewer_count"], after.get(login, 0))
        st = ch["streams"].setdefault(s["id"], {"start": s["started_at"], "pts": []})
        st["game"] = s["game_name"]
        st["title"] = s["title"][:120]
        st["pts"].append([t0, viewers, chat.get(login, 0)])
        last = ch.get("fol_at")
        if not last or now - datetime.fromisoformat(last) > timedelta(hours=20):
            f = followers(h, s["user_id"])
            if f is not None:
                ch["followers"] = f
                ch["fol_at"] = now.isoformat()

    cutoff = (now - timedelta(days=KEEP_DAYS)).isoformat()
    for login in list(data["channels"]):
        ch = data["channels"][login]
        ch["streams"] = {k: v for k, v in ch["streams"].items() if v["start"] >= cutoff[:19]}
        if not ch["streams"]:
            del data["channels"][login]

    data["updated"] = now.isoformat()
    data["listen_min"] = LISTEN_MIN
    data["first_run"] = data.get("first_run", now.isoformat())
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print("готово, каналов в базе:", len(data["channels"]))


if __name__ == "__main__":
    main()
