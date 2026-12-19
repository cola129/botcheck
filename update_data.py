"""
Один прогон сбора данных для RU Twitch BotCheck. Запускается GitHub Actions каждые 30 минут.

За прогон (~19 минут):
  1. Берёт из Twitch API все русскоязычные стримы от MIN_VIEWERS зрителей.
  2. Анонимно заходит в их чаты и LISTEN_MIN минут считает уникальных пишущих людей.
     - чат-боты (Nightbot, StreamElements, Moobot и т.п.) НЕ считаются;
     - если в чате включён режим «только сабы» или «только эмоуты», замер помечается,
       и сайт не делает по нему выводов о ботах.
  3. Раз в сутки обновляет число фолловеров.
  4. Дописывает точку [время, зрители, люди_в_чате, чат_ограничен] в data.json,
     удаляет стримы старше 35 дней.

Локальный запуск для проверки:
  pip install requests
  set TWITCH_CLIENT_ID=...  &  set TWITCH_CLIENT_SECRET=...
  python update_data.py
"""
import json, os, random, re, socket, time
from datetime import datetime, timezone, timedelta
import requests

CID = os.environ["TWITCH_CLIENT_ID"]
SECRET = os.environ["TWITCH_CLIENT_SECRET"]
MIN_VIEWERS = int(os.environ.get("MIN_VIEWERS", 500))
LISTEN_MIN = float(os.environ.get("LISTEN_MIN", 16))
KEEP_DAYS = 35
OUT = "data.json"
API = "https://api.twitch.tv/helix"

# Известные чат-боты. Плюс всё, что оканчивается на "bot" / "_bot".
KNOWN_BOTS = {
    "nightbot", "streamelements", "moobot", "fossabot", "streamlabs", "wizebot",
    "soundalerts", "commanderroot", "sery_bot", "botrixoficial", "kofistreambot",
    "pokemoncommunitygame", "streamstickers", "blerp", "tangiabot", "own3d",
    "creatisbot", "frostytoolsdotcom", "lumiastream", "mixitupbot", "deepbot",
    "phantombot", "coebot", "vivbot", "anotherttvviewer", "drapsnatt",
    "twirapp", "twir_bot", "dahbot", "funtoon", "supibot", "stay_hydrated_bot",
}
BOT_RE = re.compile(r"(^|_)bot$|bot$")


def is_bot(login):
    return login in KNOWN_BOTS or bool(BOT_RE.search(login))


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
    """Общее число фолловеров; если ключ не позволяет, вернёт None."""
    try:
        r = requests.get(f"{API}/channels/followers", headers=h,
                         params={"broadcaster_id": uid, "first": 1}, timeout=20)
        if r.ok:
            return r.json().get("total")
    except Exception:
        pass
    return None


DUR_RE = re.compile(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?")


def dur_hours(d):
    m = DUR_RE.fullmatch(d or "")
    if not m:
        return 0.0
    h, mi, se = (int(x) if x else 0 for x in m.groups())
    return h + mi / 60 + se / 3600


def vod_stats(h, uid):
    """Прошлые трансляции из архива VOD: стримов и часов за 30 дней, дата последнего."""
    try:
        r = requests.get(f"{API}/videos", headers=h, params={"user_id": uid, "type": "archive", "first": 100}, timeout=20)
        if not r.ok:
            return None
        vids = r.json().get("data", [])
    except Exception:
        return None
    cut = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent = [v for v in vids if v["created_at"] >= cut]
    return {"streams": len(recent), "hours": round(sum(dur_hours(v["duration"]) for v in recent), 1),
            "last": vids[0]["created_at"] if vids else None,
            "at": datetime.now(timezone.utc).isoformat()}


def refresh_vods(h, data, live_logins, limit=150):
    """Раз в ~20 часов обновляет историю VOD: сначала каналы в эфире, потом топ из базы сайта."""
    vods = data.setdefault("vods", {})
    extra = []
    try:
        extra = [n.lower() for n in re.findall(r'\{ rank: \d+, name: "([^"]+)"', open("index.html", encoding="utf-8").read())]
    except Exception:
        pass
    order = list(dict.fromkeys(live_logins + extra + list(data["channels"])))
    now = datetime.now(timezone.utc)
    stale = [l for l in order if not vods.get(l) or now - datetime.fromisoformat(vods[l]["at"]) > timedelta(hours=20)][:limit]
    if not stale:
        return
    ids = {l: data["channels"][l]["id"] for l in stale if data["channels"].get(l, {}).get("id")}
    need = [l for l in stale if l not in ids]
    for i in range(0, len(need), 100):
        try:
            r = requests.get(f"{API}/users", headers=h, params=[("login", l) for l in need[i:i + 100]], timeout=20)
            for u in r.json().get("data", []):
                ids[u["login"]] = u["id"]
        except Exception:
            pass
    done = 0
    for l in stale:
        if l in ids:
            st = vod_stats(h, ids[l])
            if st is not None:
                vods[l] = st
                done += 1
    print("история VOD обновлена у", done, "каналов")


def parse_tags(raw):
    out = {}
    for part in raw.split(";"):
        k, _, v = part.partition("=")
        out[k] = v
    return out


def count_chatters(logins, minutes):
    """
    Анонимно слушает чаты `minutes` минут.
    Возвращает ({канал: уникальных_людей}, {канал: чат_ограничен}, {канал: чат_ботов_отброшено}).
    """
    users = {l: set() for l in logins}
    restricted = {l: False for l in logins}
    bots_seen = {l: set() for l in logins}

    s = socket.create_connection(("irc.chat.twitch.tv", 6667), timeout=30)
    s.sendall(b"CAP REQ :twitch.tv/tags twitch.tv/commands\r\n")
    s.sendall(f"PASS SCHMOOPIIE\r\nNICK justinfan{random.randint(10000, 99999)}\r\n".encode())

    def handle(ln):
        if ln.startswith("PING"):
            s.sendall(b"PONG :tmi.twitch.tv\r\n")
            return
        tags = {}
        if ln.startswith("@"):
            raw, _, ln = ln.partition(" ")
            tags = parse_tags(raw[1:])
        parts = ln.split(" ")
        if len(parts) < 3:
            return
        cmd, chan = parts[1], parts[2].lstrip("#")
        if chan not in users:
            return
        if cmd == "ROOMSTATE":
            if tags.get("subs-only") == "1" or tags.get("emote-only") == "1":
                restricted[chan] = True
        elif cmd == "PRIVMSG" and ln.startswith(":") and "!" in ln:
            login = ln[1:ln.index("!")].lower()
            if is_bot(login):
                bots_seen[chan].add(login)
            else:
                users[chan].add(login)

    buf = ""
    def pump(timeout):
        nonlocal buf
        s.settimeout(timeout)
        try:
            data = s.recv(16384)
        except socket.timeout:
            return True
        if not data:
            return False
        buf += data.decode("utf-8", "ignore")
        *lines, buf = buf.split("\r\n")
        for ln in lines:
            handle(ln)
        return True

    for l in logins:                      # лимит Twitch: ~20 JOIN за 10 секунд
        s.sendall(f"JOIN #{l}\r\n".encode())
        pump(0.55)
    for l in users:                       # считаем только после того, как зашли во все чаты
        users[l].clear()
        bots_seen[l].clear()

    end = time.time() + minutes * 60
    while time.time() < end:
        if not pump(5):
            break
    s.close()
    return ({l: len(u) for l, u in users.items()}, restricted,
            {l: sorted(b) for l, b in bots_seen.items() if b})


def main():
    data = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    data.setdefault("channels", {})
    h = {"Client-Id": CID, "Authorization": f"Bearer {token()}"}

    streams = ru_streams(h)
    print("RU стримов от", MIN_VIEWERS, "зрителей:", len(streams))
    if not streams:
        return
    t0 = int(time.time())
    chat, restricted, bots = count_chatters([s["user_login"] for s in streams], LISTEN_MIN)

    # повторный снимок онлайна в конце окна, чтобы взять среднее за тот же отрезок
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
        st["pts"].append([t0, viewers, chat.get(login, 0), 1 if restricted.get(login) else 0])
        last = ch.get("fol_at")
        if not last or now - datetime.fromisoformat(last) > timedelta(hours=20):
            f = followers(h, s["user_id"])
            if f is not None:
                ch["followers"] = f
                ch["fol_at"] = now.isoformat()

    refresh_vods(h, data, [s["user_login"] for s in streams])

    cutoff = (now - timedelta(days=KEEP_DAYS)).isoformat()
    for login in list(data["channels"]):
        ch = data["channels"][login]
        ch["streams"] = {k: v for k, v in ch["streams"].items() if v["start"] >= cutoff[:19]}
        if not ch["streams"]:
            del data["channels"][login]

    # какие чат-боты были отброшены (для раздела «Как считаем» на сайте)
    seen = set(data.get("bots_excluded", []))
    for lst in bots.values():
        seen.update(lst)
    data["bots_excluded"] = sorted(seen)[:300]

    data["updated"] = now.isoformat()
    data["listen_min"] = LISTEN_MIN
    data["first_run"] = data.get("first_run", now.isoformat())
    data["v"] = 2
    data.setdefault("v2_since", now.isoformat())
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print("готово, каналов в базе:", len(data["channels"]),
          "| чат ограничен:", sum(restricted.values()),
          "| чат-ботов отброшено:", len({b for l in bots.values() for b in l}))


if __name__ == "__main__":
    main()
