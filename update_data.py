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
import json, os, random, re, select, socket, time
from datetime import datetime, timezone, timedelta
import requests

CID = os.environ["TWITCH_CLIENT_ID"]
SECRET = os.environ["TWITCH_CLIENT_SECRET"]
MIN_VIEWERS = int(os.environ.get("MIN_VIEWERS", 200))
IRC_CONNS = int(os.environ.get("IRC_CONNS", 12))    # параллельных подключений к чатам (у каждого свой лимит входов)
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


# сеть на GitHub иногда моргает (DNS, обрыв) — повторяем запрос, а не роняем весь сбор
HTTP = requests.Session()
HTTP.mount("https://", requests.adapters.HTTPAdapter(max_retries=requests.adapters.Retry(
    total=6, connect=6, read=3, backoff_factor=2, status_forcelist=(500, 502, 503, 504), allowed_methods=None, raise_on_status=False)))


def token():
    r = HTTP.post("https://id.twitch.tv/oauth2/token", params={
        "client_id": CID, "client_secret": SECRET, "grant_type": "client_credentials"}, timeout=20)
    r.raise_for_status()
    return r.json()["access_token"]


def ru_streams(h):
    """
    Все RU-стримы от MIN_VIEWERS зрителей. Twitch отдаёт список не строго по убыванию зрителей,
    поэтому идём дальше, пока подряд не встретятся две страницы целиком ниже порога (максимум 40 страниц).
    """
    out, seen, cursor, low_pages = [], set(), None, 0
    for _ in range(40):
        p = {"language": "ru", "first": 100}
        if cursor:
            p["after"] = cursor
        r = HTTP.get(f"{API}/streams", headers=h, params=p, timeout=20)
        r.raise_for_status()
        j = r.json()
        batch = j["data"]
        for s in batch:
            if s["viewer_count"] >= MIN_VIEWERS and s["user_id"] not in seen:
                seen.add(s["user_id"]); out.append(s)
        low_pages = low_pages + 1 if batch and max(x["viewer_count"] for x in batch) < MIN_VIEWERS else 0
        cursor = j.get("pagination", {}).get("cursor")
        if not cursor or not batch or low_pages >= 2:
            break
    out.sort(key=lambda s: -s["viewer_count"])
    return out


def followers(h, uid):
    """Общее число фолловеров; если ключ не позволяет, вернёт None."""
    try:
        r = HTTP.get(f"{API}/channels/followers", headers=h,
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
        r = HTTP.get(f"{API}/videos", headers=h, params={"user_id": uid, "type": "archive", "first": 100}, timeout=20)
        if not r.ok:
            return None
        vids = r.json().get("data", [])
    except Exception:
        return None
    cut = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent = [v for v in vids if v["created_at"] >= cut]
    return {"streams": len(recent), "hours": round(sum(dur_hours(v["duration"]) for v in recent), 1),
            "last": vids[0]["created_at"] if vids else None,
            "list": [{"id": v.get("id", ""), "start": v["created_at"], "h": round(dur_hours(v["duration"]), 2),
                      "title": (v.get("title") or "")[:90], "views": v.get("view_count", 0)} for v in recent[:40] if v.get("id")],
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
    stale = [l for l in order if not vods.get(l) or "list" not in vods[l] or now - datetime.fromisoformat(vods[l]["at"]) > timedelta(hours=20)][:limit]
    if not stale:
        return
    ids = {l: data["channels"][l]["id"] for l in stale if data["channels"].get(l, {}).get("id")}
    need = [l for l in stale if l not in ids]
    for i in range(0, len(need), 100):
        try:
            r = HTTP.get(f"{API}/users", headers=h, params=[("login", l) for l in need[i:i + 100]], timeout=20)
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


LOG_LINE = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] #\S+ ([A-Za-z0-9_]+): ")


def history_chat(data, budget_s=240, per_run=16):
    """
    Для каналов, чей чат архивирует logs.ivr.fi: по каждому прошлому стриму (из VOD за 14 дней)
    считает уникальных пишущих за стрим и медиану уникальных пишущих в окнах по LISTEN_MIN минут
    (то же окно, что у живых замеров). Результат: data["hist"][канал][id_VOD].
    """
    t_end = time.time() + budget_s
    S = requests.Session()
    S.headers["User-Agent"] = "botcheck (github.com/cola129/botcheck)"
    hist = data.setdefault("hist", {})
    logs_ok = data.setdefault("logs_ok", {})
    now = datetime.now(timezone.utc)
    cut14 = (now - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    done = 0
    try:
        top = [n.lower() for n in re.findall(r'\{ rank: \d+, name: "([^"]+)"', open("index.html", encoding="utf-8").read())]
    except Exception:
        top = []
    rank = {n: i for i, n in enumerate(top)}
    def prio(kv):
        login = kv[0]
        known = logs_ok.get(login, {}).get("ok")
        return (0 if known else 1, rank.get(login, 10_000), -len(kv[1].get("list", [])))
    for login, v in sorted(data.get("vods", {}).items(), key=prio):
        if time.time() > t_end or done >= per_run:
            break
        st = logs_ok.get(login)
        if not st or now - datetime.fromisoformat(st["at"]) > timedelta(days=7):
            try:
                r = S.get("https://logs.ivr.fi/list", params={"channel": login}, timeout=15)
                logs_ok[login] = {"ok": r.status_code == 200, "at": now.isoformat()}
            except Exception:
                logs_ok[login] = {"ok": False, "at": now.isoformat()}
            time.sleep(0.2)
        if not logs_ok[login]["ok"]:
            continue
        hl = hist.setdefault(login, {})
        for vod in v.get("list", []):
            if time.time() > t_end or done >= per_run:
                break
            if (vod["start"] < cut14 and vod["id"] not in hl) or "tl" in hl.get(vod["id"], {}) or vod["h"] < 0.3:
                continue
            t0 = datetime.strptime(vod["start"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            t1 = t0 + timedelta(hours=vod["h"])
            if t1 > now - timedelta(minutes=30):
                continue                      # стрим ещё идёт — посчитаем потом
            users, win, wmsg = set(), {}, {}
            day = t0.date()
            ok = True
            while day <= t1.date():
                try:
                    r = S.get(f"https://logs.ivr.fi/channel/{login}/{day.year}/{day.month}/{day.day}", timeout=60)
                    if r.status_code != 200:
                        ok = False
                        break
                    for ln in r.text.splitlines():
                        m = LOG_LINE.match(ln)
                        if not m:
                            continue
                        ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                        if not (t0 <= ts < t1):
                            continue
                        u = m.group(2).lower()
                        if is_bot(u):
                            continue
                        users.add(u)
                        k = int((ts - t0).total_seconds() // (LISTEN_MIN * 60))
                        win.setdefault(k, set()).add(u)
                        wmsg[k] = wmsg.get(k, 0) + 1
                except Exception:
                    ok = False
                    break
                day += timedelta(days=1)
                time.sleep(0.3)
            if not ok:
                continue
            nwin = max(1, int(vod["h"] * 60 // LISTEN_MIN))
            counts = sorted(len(win.get(k, ())) for k in range(nwin))
            hl[vod["id"]] = {"start": vod["start"], "h": vod["h"], "uniq": len(users),
                             "win": counts[len(counts) // 2] if counts else 0,
                             # таймлайн для графика прошлого стрима: [людей, сообщений] по окнам
                             "tl": [[len(win.get(k, ())), wmsg.get(k, 0)] for k in range(nwin)]}
            done += 1
    if done:
        print("архив чата: посчитано прошлых стримов:", done)


def parse_tags(raw):
    out = {}
    for part in raw.split(";"):
        k, _, v = part.partition("=")
        out[k] = v
    return out


# --- хранение: data.json (его грузит сайт) + vods/NN.json (списки прошлых стримов, сайт берёт только при открытии канала)
#     + state.json (служебное, сайту не нужно). Упаковка без потерь: unpack(pack(x)) == x.
STATE, VOD_DIR, VOD_SHARDS = "state.json", "vods", 64
ISO = "%Y-%m-%dT%H:%M:%SZ"


def shard_of(login):
    n = 0
    for ch in login: n = (n * 31 + ord(ch)) % 1000003
    return n % VOD_SHARDS


def pack(channels):
    """channels -> (channels, runs, strs): время замера — номер запуска, игра и название — номер строки в общей таблице."""
    runs = sorted({p[0] for c in channels.values() for s in c.get("streams", {}).values() for p in s.get("pts", [])})
    ri = {t: i for i, t in enumerate(runs)}
    strs, si, out = [], {}, {}

    def sid(x):
        if x is None: return -1
        if x not in si: si[x] = len(strs); strs.append(x)
        return si[x]
    for l, c in channels.items():
        o = {k: v for k, v in c.items() if k != "streams"}
        o["s"] = {}
        for k, s in c.get("streams", {}).items():
            start = int(datetime.strptime(s["start"], ISO).replace(tzinfo=timezone.utc).timestamp())
            row = [start, sid(s.get("game")), sid(s.get("title")), [[ri[p[0]]] + p[1:] for p in s.get("pts", [])]]
            ex = {a: b for a, b in s.items() if a not in ("start", "game", "title", "pts")}
            if ex: row.append(ex)
            o["s"][k] = row
        out[l] = o
    return out, runs, strs


def unpack(channels, runs, strs):
    out = {}
    for l, c in channels.items():
        if "s" not in c: out[l] = c; continue
        o = {k: v for k, v in c.items() if k != "s"}
        o["streams"] = {}
        for k, r in c["s"].items():
            st = {"start": datetime.fromtimestamp(r[0], timezone.utc).strftime(ISO), "pts": [[runs[p[0]]] + p[1:] for p in r[3]]}
            if r[1] >= 0: st["game"] = strs[r[1]]
            if r[2] >= 0: st["title"] = strs[r[2]]
            if len(r) > 4: st.update(r[4])
            o["streams"][k] = st
        out[l] = o
    return out


def write_json(path, obj):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(path + ".tmp", path)


def load_data():
    data = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    if "runs" in data:
        data["channels"] = unpack(data["channels"], data.pop("runs"), data.pop("strs"))
    if os.path.exists(STATE):
        for k, v in json.load(open(STATE, encoding="utf-8")).items(): data.setdefault(k, v)
    vods = data.get("vods", {})
    for i in range(VOD_SHARDS):
        path = f"{VOD_DIR}/{i}.json"
        if not os.path.exists(path): continue
        for l, lst in json.load(open(path, encoding="utf-8")).items():
            if l in vods: vods[l].setdefault("list", lst)
    return data


def save_data(data):
    os.makedirs(VOD_DIR, exist_ok=True)
    shards = [{} for _ in range(VOD_SHARDS)]
    for l, e in data.get("vods", {}).items():
        if "list" in e: shards[shard_of(l)][l] = e["list"]
    for i, sh in enumerate(shards): write_json(f"{VOD_DIR}/{i}.json", sh)
    write_json(STATE, {"logs_ok": data.get("logs_ok", {})})
    out = {k: v for k, v in data.items() if k != "logs_ok"}
    out["vods"] = {l: {k: v for k, v in e.items() if k != "list"} for l, e in data.get("vods", {}).items()}
    try:
        c, runs, strs = pack(data["channels"])
        if unpack(c, runs, strs) != data["channels"]: raise ValueError("распаковка не совпала с исходным")
        out.update(channels=c, runs=runs, strs=strs)
    except Exception as e:
        print("упаковка не удалась, пишем без неё:", e)
    write_json(OUT, out)


PING_EVERY, PING_DEAD = 20, 60      # секунд: проверяем, живо ли подключение к чату


def count_chatters(logins, minutes, sampler=None, every=120):
    """
    Анонимно слушает чаты `minutes` минут.
    Возвращает ({канал: уникальных_людей}, {канал: чат_ограничен}, {канал: чат_ботов_отброшено},
                {канал: {логин: {"id", "ts": [время сообщений], "badge": есть саб/вип/модер}}}).
    """
    users = {l: {} for l in logins}
    raids = {l: [] for l in logins}            # [(время, зрителей_в_рейде)]
    msgs = {l: 0 for l in logins}              # сколько сообщений написали люди (без чат-ботов) за окно
    nmin = max(1, int(round(minutes)))
    per_min = {l: [0] * nmin for l in logins}  # сообщений по минутам окна
    t0_ref = [0.0]
    samples = {l: [] for l in logins}          # [(время, онлайн)] каждые `every` секунд
    restricted = {l: False for l in logins}
    bots_seen = {l: set() for l in logins}

    def connect():
        c = socket.create_connection(("irc.chat.twitch.tv", 6667), timeout=30)
        c.sendall(b"CAP REQ :twitch.tv/tags twitch.tv/commands\r\n")
        c.sendall(f"PASS SCHMOOPIIE\r\nNICK justinfan{random.randint(10000, 99999)}\r\n".encode())
        return c
    nconn = max(1, min(IRC_CONNS, (len(logins) + 29) // 30))   # ~30 чатов на подключение: если Twitch оборвёт одно, теряем меньше каналов
    socks = [connect() for _ in range(nconn)]
    bufs = {c: "" for c in socks}
    cur = [None]          # сокет, с которого читаем строку (для PONG)

    def handle(ln):
        if ln.startswith("PING"):
            cur[0].sendall(b"PONG :tmi.twitch.tv\r\n")
            return
        tags = {}
        if ln.startswith("@"):
            raw, _, ln = ln.partition(" ")
            tags = parse_tags(raw[1:])
        parts = ln.split(" ", 3)
        if len(parts) < 3:
            return
        cmd, chan = parts[1], parts[2].lstrip("#")
        if chan not in users:
            return
        if cmd == "ROOMSTATE":
            if chan not in joined:
                joined.add(chan)
                if counting[0]:
                    since.setdefault(chan, time.time())
            if tags.get("subs-only") == "1" or tags.get("emote-only") == "1":
                restricted[chan] = True
        elif cmd == "USERNOTICE" and tags.get("msg-id") == "raid":
            try: raids[chan].append((time.time(), int(tags.get("msg-param-viewerCount", "0")), (tags.get("msg-param-login") or "").lower()))
            except ValueError: pass
        elif cmd == "PRIVMSG" and ln.startswith(":") and "!" in ln:
            login = ln[1:ln.index("!")].lower()
            if is_bot(login):
                bots_seen[chan].add(login)
                return
            msgs[chan] += 1
            if counting[0]:
                mi = int((time.time() - t0_ref[0]) // 60)
                if 0 <= mi < nmin: per_min[chan][mi] += 1
            u = users[chan].get(login)
            if u is None:
                b = tags.get("badges", "")
                u = users[chan][login] = {"id": tags.get("user-id", ""), "ts": [], "msgs": [], "reply": 0,
                    "badge": any(x in b for x in ("subscriber", "founder", "vip", "moderator", "broadcaster"))}
            if len(u["ts"]) < 60:
                u["ts"].append(time.time())
            if len(u["msgs"]) < 30:
                u["msgs"].append(parts[3][1:300] if len(parts) > 3 else "")
            if tags.get("reply-parent-msg-id"):
                u["reply"] += 1

    # если Twitch оборвал подключение — переподключаемся и заходим в те же чаты заново,
    # а время, пока чат не слушался, учитываем: замер с большой «дырой» потом не используется
    slices = [logins[i::nconn] for i in range(nconn)]
    sl_of = dict(zip(socks, slices))
    since, listened = {}, {l: 0.0 for l in logins}
    pending = []                     # [сокет, каналы для JOIN, время следующего JOIN]
    reconn = [0]
    counting = [False]
    last_rx = {}                     # когда подключение последний раз что-то прислало
    next_ping = [time.time() + PING_EVERY]
    joined = set()                   # чаты, куда Twitch действительно пустил (пришёл ROOMSTATE)
    next_join = [0.0]                # общий темп входа на все подключения: Twitch ограничивает входы с одного адреса

    def mark_start(sl, t):
        for l in sl:
            if l in joined: since[l] = t
    def mark_stop(sl, t):
        for l in sl:
            if l in since: listened[l] += max(0.0, t - since.pop(l))

    def revive(dead, t_stop=None):
        sl = sl_of.pop(dead, [])
        last_rx.pop(dead, None)
        if dead in socks: socks.remove(dead)
        bufs.pop(dead, None)
        try: dead.close()
        except OSError: pass
        mark_stop(sl, t_stop or time.time())
        for l in sl: joined.discard(l)
        pending[:] = [p for p in pending if p[0] is not dead]
        if reconn[0] >= 12 or not sl:
            return
        reconn[0] += 1
        try:
            c = connect(); socks.append(c); bufs[c] = ""; sl_of[c] = sl
            pending.append([c, list(sl), time.time() + 1])
        except OSError as e:
            print("переподключение не удалось:", e)

    def do_joins():
        now = time.time()
        for p in list(pending):
            c, rest, nxt = p
            if now < nxt or now < next_join[0]: continue
            try:
                c.sendall(f"JOIN #{rest.pop(0)}\r\n".encode())
            except OSError:
                revive(c); continue
            p[2] = now + 0.55
            next_join[0] = now + 0.52
            if not rest:
                pending.remove(p)
                if counting[0]: mark_start(sl_of.get(c, []), time.time())

    def pump(timeout):
        if not socks:
            time.sleep(timeout); return True
        r, _, _ = select.select(socks, [], [], timeout)
        for c in r:
            try:
                data = c.recv(65536)
            except OSError:
                data = b""
            if not data:
                revive(c)
                continue
            last_rx[c] = time.time()
            bufs[c] += data.decode("utf-8", "ignore")
            *lines, bufs[c] = bufs[c].split("\r\n")
            cur[0] = c
            for ln in lines:
                handle(ln)
        # подключение может «умереть молча»: не закрыто, но ничего не шлёт — раньше такие чаты записывались как пустые
        now = time.time()
        if now >= next_ping[0]:
            next_ping[0] = now + PING_EVERY
            for c in list(socks):
                seen = last_rx.setdefault(c, now)
                if now - seen > PING_DEAD:
                    print("подключение молчит, переподключаемся")
                    revive(c, seen); continue
                try: c.sendall(b"PING :hb\r\n")
                except OSError: revive(c)
        return True

    # входим в чаты: каждое подключение — свой кусок каналов, ~20 входов за 10 секунд на подключение
    for c, sl in zip(socks, slices):
        pending.append([c, list(sl), time.time()])
    t_join_end = time.time() + 0.6 * len(logins) + 30
    while pending and time.time() < t_join_end:
        do_joins(); pump(0.05)
    # кого Twitch не пустил с первого раза — пробуем ещё раз
    t_w = time.time() + 4
    while time.time() < t_w: pump(0.2)
    miss = [l for l in logins if l not in joined]
    if miss:
        for c, sl in sl_of.items():
            m = [l for l in sl if l not in joined]
            if m: pending.append([c, m, time.time()])
        t_join_end = time.time() + 0.6 * len(miss) + 15
        while pending and time.time() < t_join_end:
            do_joins(); pump(0.05)
        t_w = time.time() + 4
        while time.time() < t_w: pump(0.2)
    print(f"зашли в чаты: {len(joined)} из {len(logins)}" + (f" (со второй попытки: {len(miss) - len([l for l in miss if l not in joined])})" if miss else ""))
    for l in users:                       # считаем только после того, как зашли во все чаты
        users[l].clear()
        bots_seen[l].clear()
        raids[l].clear()
        msgs[l] = 0
    counting[0] = True
    t_start = time.time()
    t0_ref[0] = t_start
    for c in socks:
        if not any(p[0] is c for p in pending):
            mark_start(sl_of.get(c, []), t_start)
    print(f"чаты: {len(logins)} каналов через {nconn} подключений")

    def take_sample():
        if not sampler: return
        try:
            now_v = sampler()
            tnow = time.time()
            for l, v in now_v.items():
                if l in samples: samples[l].append((tnow, v))
        except Exception as e:
            print("замер онлайна: ошибка", e)

    end = time.time() + minutes * 60
    take_sample(); next_s = time.time() + every
    while time.time() < end:
        do_joins()
        pump(0.2 if pending else min(5, max(0.05, end - time.time())))
        if time.time() >= next_s:
            take_sample(); next_s = time.time() + every
    t_end = time.time()
    take_sample()
    mark_stop(list(since), t_end)
    for c in socks:
        try: c.close()
        except OSError: pass
    planned = max(1.0, t_end - t_start)
    bad = {l for l in logins if listened[l] < 0.75 * planned}
    print(f"переподключений: {reconn[0]} | каналов с неполным замером (не используем): {len(bad)}")
    return ({l: len(u) for l, u in users.items()}, restricted,
            {l: sorted(b) for l, b in bots_seen.items() if b}, users, samples, raids, bad, msgs, per_min)


def viewer_jumps(samples, raids):
    """
    Резкие скачки онлайна, которые не объясняются рейдом: рост больше чем на 25% (и минимум на 300)
    за пару минут. Так обычно выглядит подключение ботов-зрителей. Возвращает {канал: [[t, было, стало]]}.
    """
    out = {}
    for l, sm in samples.items():
        for (t1, v1), (t2, v2) in zip(sm, sm[1:]):
            grow = v2 - v1
            if v1 <= 0 or grow < max(300, 0.25 * v1):
                continue
            raided = sum(r[1] for r in raids.get(l, []) if t1 - 180 <= r[0] <= t2)
            if raided >= grow * 0.5:
                continue
            out.setdefault(l, []).append([int(t2), v1, v2])
    return out


YOUNG_DAYS = int(os.environ.get("YOUNG_DAYS", 14))    # «новый» аккаунт — моложе стольких дней
SUS_SCORE = int(os.environ.get("SUS_SCORE", 3))       # с какого числа баллов аккаунт считаем ботом


def account_ages(h, ids):
    """Дата создания аккаунтов через Helix /users (по 100 за запрос). Возвращает {id: дней}."""
    out = {}
    ids = [i for i in ids if i]
    now = datetime.now(timezone.utc)
    for i in range(0, len(ids), 100):
        chunk = ids[i:i + 100]
        try:
            r = HTTP.get(API + "/users", headers=h, params=[("id", x) for x in chunk], timeout=30)
            if r.status_code == 429:
                time.sleep(5); r = HTTP.get(API + "/users", headers=h, params=[("id", x) for x in chunk], timeout=30)
            for u in r.json().get("data", []):
                out[u["id"]] = {"age": (now - datetime.fromisoformat(u["created_at"].replace("Z", "+00:00"))).days,
                                "bare": ("user-default-pictures" in (u.get("profile_image_url") or "")) and not (u.get("description") or "").strip()}
        except Exception as e:
            print("возраст аккаунтов: ошибка", e)
    return out


YEAR_TAIL = re.compile(r"(?<!\d)(19[5-9]\d|20[0-2]\d)$")
AUTO_NAME = re.compile(r"^(?:[a-z]+_?\d{4,}|[a-z0-9]{12,}\d{3,}|user\d+)$")


def norm_msg(t):
    t = re.sub(r"https?://\S+", "", t.lower())
    t = re.sub(r"[^\w\s]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def suspicious_chatters(h, per_chan):
    """
    Ищет ботов, которые пишут в чат как люди. Ни один признак сам по себе не делает аккаунт ботом —
    баллы складываются, ботом считаем от SUS_SCORE баллов.
      multi    — пишет в нескольких чатах за те же минуты: 3–4 чата +1, 5–7 +2, 8+ +3
                 (человек в Chatterino тоже может, поэтому это не приговор);
      young    — аккаунт моложе YOUNG_DAYS дней +1, моложе 3 дней +2 (новички бывают живыми);
      rhythm   — 5+ сообщений через почти одинаковые промежутки, как по таймеру +2;
      template — тот же текст (от 8 символов) пишут 3+ разных аккаунта в 2+ разных чатах +2
                 (копипаста внутри одного чата — нормальное поведение людей, её не трогаем);
      cluster  — 5+ аккаунтов ходят ровно по одному и тому же набору из 3+ чатов +2
                 (так работают фермы, в том числе из ворованных старых аккаунтов).
    Признаки живого человека снимают баллы: отвечает на чужие сообщения (−1), пишет разное —
    5+ непохожих сообщений длиннее 15 символов (−1). Сабы, VIP и модеры не помечаются никогда.
    """
    chans_of = {}
    for chan, us in per_chan.items():
        for login in us:
            chans_of.setdefault(login, set()).add(chan)
    # шаблонные сообщения, разошедшиеся по нескольким чатам
    spread = {}
    for chan, us in per_chan.items():
        for login, u in us.items():
            for m in set(norm_msg(x) for x in u.get("msgs", [])):
                if len(m) >= 8:
                    e = spread.setdefault(m, [set(), set()]); e[0].add(login); e[1].add(chan)
    templ = {m for m, (ls, cs) in spread.items() if len(ls) >= 3 and len(cs) >= 2}
    # одинаковые наборы чатов у многих аккаунтов
    sig = {}
    for login, cs in chans_of.items():
        if len(cs) >= 3:
            sig.setdefault(frozenset(cs), []).append(login)
    in_cluster = {l for ls in sig.values() if len(ls) >= 5 for l in ls}

    ids = {u["id"] for us in per_chan.values() for u in us.values() if not u["badge"]}
    t = time.time()
    ages = account_ages(h, sorted(ids))
    print(f"проверено аккаунтов: {len(ages)} за {time.time() - t:.0f} c | шаблонов по чатам: {len(templ)} | аккаунтов в кластерах: {len(in_cluster)}")
    out = {}
    for chan, us in per_chan.items():
        r = {"n": 0, "multi": 0, "young": 0, "rhythm": 0, "template": 0, "cluster": 0, "bare": 0, "autoname": 0}
        for login, u in us.items():
            if u["badge"]:
                continue
            score, flags = 0, []
            nc = len(chans_of.get(login, ()))
            if nc >= 3:
                score += 1 if nc <= 4 else 2 if nc <= 7 else 3; flags.append("multi")
            # признаки профиля (возраст, пустой профиль, ник-автогенерат) вместе дают не больше 2 баллов:
            # одним профилем живого новичка ботом не назовём — нужно ещё и подозрительное поведение
            prof = ages.get(u["id"]) or {}
            age = prof.get("age"); pscore = 0
            if age is not None and age < YOUNG_DAYS:
                pscore += 2 if age < 3 else 1; flags.append("young")
            if prof.get("bare"):                      # стандартная аватарка и пустое описание
                pscore += 1; flags.append("bare")
            if AUTO_NAME.match(login) and not YEAR_TAIL.search(login):   # ник как у автогенератора (год рождения не считаем)
                pscore += 1; flags.append("autoname")
            score += min(pscore, 2)
            ts = u["ts"]
            if len(ts) >= 5:
                gaps = [b - a for a, b in zip(ts, ts[1:])]
                mean = sum(gaps) / len(gaps)
                if mean > 3:
                    sd = (sum((g - mean) ** 2 for g in gaps) / len(gaps)) ** .5
                    if sd / mean < 0.12:
                        score += 2; flags.append("rhythm")
            msgs = [norm_msg(x) for x in u.get("msgs", [])]
            if any(m in templ for m in msgs):
                score += 2; flags.append("template")
            if login in in_cluster:
                score += 2; flags.append("cluster")
            if u.get("reply"):
                score -= 1
            if len({m for m in msgs if len(m) > 15}) >= 5:
                score -= 1
            if score >= SUS_SCORE:
                r["n"] += 1
                for f in flags:
                    r[f] += 1
        out[chan] = r
    return out


JUMPS_FOR_TG = {}
TG_TOKEN = os.environ.get("TG_TOKEN", "").strip()
TG_CHAT = os.environ.get("TG_CHAT", "").strip()
SITE = "https://cola129.github.io/botcheck/"


def tg_send(text):
    if not (TG_TOKEN and TG_CHAT):
        return False
    try:
        r = HTTP.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                          json={"chat_id": TG_CHAT, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}, timeout=20)
        return r.ok
    except Exception as e:
        print("telegram: ошибка", e)
        return False


def tg_alerts(data, jumps):
    """Шлёт в Telegram новые скачки онлайна без рейда и резкий рост фолловеров (каждое событие один раз)."""
    if not (TG_TOKEN and TG_CHAT):
        return
    sent = data.setdefault("tg_sent", {})
    now = int(time.time())
    for k in [k for k, t in sent.items() if now - t > 14 * 86400]:
        del sent[k]
    msgs = []
    for login, js in jumps.items():
        for t, a, b in js:
            key = f"j:{login}:{t}"
            if key not in sent:
                sent[key] = now
                msgs.append(f"📈 <b>{login}</b>: онлайн {a:,} → {b:,} за пару минут без рейда\n{SITE}#{login}".replace(",", " "))
    for login, ch in data.get("channels", {}).items():
        h = ch.get("fol_hist") or []
        if len(h) < 2:
            continue
        (t1, f1), (t2, f2) = h[-2], h[-1]
        days = max(0.5, (t2 - t1) / 86400)
        gain = (f2 - f1) / days
        key = f"f:{login}:{t2}"
        if gain >= max(5000, 0.05 * f1) and key not in sent and now - t2 < 3 * 3600:
            sent[key] = now
            msgs.append(f"👥 <b>{login}</b>: +{int(gain):,} фолловеров за сутки — похоже на фолловботов\n{SITE}#{login}".replace(",", " "))
    for m in msgs[:15]:
        tg_send(m)
        time.sleep(1)
    if msgs:
        print("telegram: отправлено", min(len(msgs), 15))


def compact(data):
    """
    Ужимаем файл, ничего видимого не теряя:
    — архив VOD: только стримы за 31 день и названия до 100 символов, без каналов, которых нет в базе;
    — у стримов: названия до 100 символов, из разбора ботов-чаттеров только то, что показывает сайт (сколько писало и сколько похожи на ботов);
    — время без микросекунд.
    """
    cut = (datetime.now(timezone.utc) - timedelta(days=31)).strftime("%Y-%m-%dT%H:%M:%SZ")
    chans = data.get("channels", {})
    short = lambda t: t[:19] + t[26:] if isinstance(t, str) and len(t) > 26 and t[19] == "." else t
    vods = data.get("vods", {})
    for login in list(vods):
        e = vods[login]
        if login not in chans and (e.get("last") or "") < cut:
            del vods[login]; continue
        if "list" in e:
            e["list"] = [dict(x, title=(x.get("title") or "")[:100]) for x in e["list"] if (x.get("start") or "") >= cut]
        if "at" in e: e["at"] = short(e["at"])
    for e in data.get("logs_ok", {}).values():
        if "at" in e: e["at"] = short(e["at"])
    for c in chans.values():
        if "fol_at" in c: c["fol_at"] = short(c["fol_at"])
        for st in c.get("streams", {}).values():
            if st.get("title"): st["title"] = st["title"][:100]
            if isinstance(st.get("sus"), dict):
                st["sus"] = {"chat": st["sus"].get("chat", 0), "n": st["sus"].get("n", 0)}


def drop_deaf_points(data):
    """
    Замеры, где чат почти или совсем «пустой», хотя на этом канале обычно пишут многие, а онлайн обычный:
    это обрыв связи, а не тишина. Помечаем флагом 2 — в оценке не участвуют.
    """
    med = lambda xs: sorted(xs)[len(xs) // 2]
    n = 0
    for c in data.get("channels", {}).values():          # один и тот же замер, записанный дважды
        for st in c.get("streams", {}).values():
            if len({p[0] for p in st.get("pts", [])}) != len(st.get("pts", [])):
                st["pts"] = list({p[0]: p for p in st["pts"]}.values())
    for c in data.get("channels", {}).values():
        ps = [p for st in c.get("streams", {}).values() for p in st.get("pts", []) if p[1] > 0 and not (len(p) > 3 and p[3])]
        if len(ps) < 6:
            continue
        mc, mv, mr = med([p[2] for p in ps]), med([p[1] for p in ps]), med([p[2] / p[1] for p in ps])
        for p in ps:
            zero = p[2] == 0 and mc >= 15
            weak = mc >= 40 and p[2] < 0.12 * mc and p[2] / p[1] < 0.15 * mr and p[1] < 3 * mv
            if zero or weak:
                while len(p) < 4: p.append(0)
                p[3] = 2; n += 1
    if n:
        print("замеров с оглохшим чатом помечено:", n)
    return n


def drop_broken_runs(data):
    """
    Если весь запуск сорвался (Twitch оборвал чаты и почти все каналы получили почти пустой чат),
    помечаем такие замеры флагом 2 — в оценке они не участвуют. Запуск узнаём по общему времени замера.
    """
    by_t = {}
    for c in data.get("channels", {}).values():
        for st in c.get("streams", {}).values():
            for p in st.get("pts", []):
                if p[1] > 0:
                    by_t.setdefault(p[0], []).append(p)
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else 0
    runs = {t: med([p[2] / p[1] for p in ps]) for t, ps in by_t.items() if len(ps) >= 30}
    if len(runs) < 5:
        return 0
    typical = med(list(runs.values()))
    n = 0
    for t, r in runs.items():
        if r < 0.35 * typical:
            for p in by_t[t]:
                while len(p) < 4: p.append(0)
                if p[3] == 0:
                    p[3] = 2; n += 1
    if n:
        print("сорванных замеров помечено:", n)
    return n


def merge_watch(data):
    """Пики от наблюдателя (watch.py, ветка peaks): взлёты между замерами чата. st["hi"] = [[время, онлайн], ...]"""
    import subprocess
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "peaks"], check=True, capture_output=True, timeout=60)
        w = json.loads(subprocess.run(["git", "show", "FETCH_HEAD:watch.json"], check=True, capture_output=True, text=True, timeout=60).stdout)
    except Exception as e:
        print("наблюдатель: данных нет", type(e).__name__); return 0
    n = 0
    for login, sts in w.get("s", {}).items():
        ch = data["channels"].get(login)
        if not ch: continue
        for sid, b in sts.items():
            top = max(v[0] for v in b.values())
            ch["peak"] = max(ch.get("peak", 0), top)
            st = ch["streams"].get(sid)
            if not st: continue
            base = max([p[1] for p in st.get("pts", [])] or [0])
            hot = {v[1]: v[0] for v in b.values() if v[0] >= 10000 and v[0] >= 1.5 * base}
            hot.update({t: v for t, v in st.get("hi", [])})
            if hot:
                st["hi"] = sorted(([t, v] for t, v in hot.items()), key=lambda x: -x[1])[:6]; n += 1
    print("наблюдатель: взлётов между замерами —", n)
    return n


def main():
    data = load_data()
    drop_broken_runs(data)
    drop_deaf_points(data)
    data.setdefault("channels", {})
    h = {"Client-Id": CID, "Authorization": f"Bearer {token()}"}

    streams = ru_streams(h)
    print("RU стримов от", MIN_VIEWERS, "зрителей:", len(streams))
    if not streams:
        return
    t0 = int(time.time())
    sampler = lambda: {x["user_login"]: x["viewer_count"] for x in ru_streams(h)}
    chat, restricted, bots, per_chan, samples, raids, bad_listen, msg_count, msg_min = count_chatters([s["user_login"] for s in streams], LISTEN_MIN, sampler)
    jumps = viewer_jumps(samples, raids)
    print("скачков онлайна без рейда:", sum(len(v) for v in jumps.values()), "| рейдов замечено:", sum(len(v) for v in raids.values()))
    JUMPS_FOR_TG.update(jumps)
    # журнал рейдов за 7 дней: [время, кто рейдил, кого, зрителей]
    rl = [r for r in data.get("raid_log", []) if r[0] > time.time() - 7 * 86400]
    for to, lst in raids.items():
        for t, n, frm in lst:
            if frm and n >= 20:
                rl.append([int(t), frm, to, n])
    data["raid_log"] = rl[-400:]
    try:
        sus = suspicious_chatters(h, per_chan)
    except Exception as e:
        print("подозрительные чаттеры: ошибка", e); sus = {}
    del per_chan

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
        sr = sus.get(login, {})
        # p[3]: 1 — чат «только сабы/эмоуты», 2 — замер сорвался (обрыв подключения), такие не участвуют в оценке
        flag = 2 if login in bad_listen else (1 if restricted.get(login) else 0)
        # [время, онлайн, людей в чате, флаг, похожих на ботов, сообщений за окно]
        # [..., сообщений по минутам окна] — подробности держим только за последние сутки (см. ниже), чтобы файл не разрастался
        st["pts"].append([t0, viewers, chat.get(login, 0), flag, sr.get("n", 0), msg_count.get(login, 0), msg_min.get(login, [])])
        if sr and chat.get(login):
            agg = st.setdefault("sus", {"chat": 0, "n": 0})
            agg["chat"] += chat.get(login, 0)
            agg["n"] = agg.get("n", 0) + sr.get("n", 0)
        if jumps.get(login):
            st["jumps"] = (st.get("jumps", []) + jumps[login])[-20:]
        if raids.get(login):
            st["raids"] = st.get("raids", 0) + len(raids[login])
        last = ch.get("fol_at")
        if not last or now - datetime.fromisoformat(last) > timedelta(hours=20):
            f = followers(h, s["user_id"])
            if f is not None:
                ch["followers"] = f
                ch["fol_at"] = now.isoformat()
                # история фолловеров раз в ~сутки: резкий рост без причины — признак фолловботов
                hist = ch.setdefault("fol_hist", [])
                hist.append([int(now.timestamp()), f])
                ch["fol_hist"] = hist[-40:]

    refresh_vods(h, data, [s["user_login"] for s in streams])
    try:
        history_chat(data)
    except Exception as e:
        print("архив чата: ошибка", e)

    merge_watch(data)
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
    data["v"] = 3
    data.setdefault("v3_since", now.isoformat())
    data.setdefault("v2_since", now.isoformat())
    drop_broken_runs(data)
    drop_deaf_points(data)
    cut = time.time() - 86400
    for c in data.get("channels", {}).values():
        for st in c.get("streams", {}).values():
            for p in st.get("pts", []):
                if len(p) > 6 and p[0] < cut:
                    del p[6:]
    try:
        tg_alerts(data, JUMPS_FOR_TG)
    except Exception as e:
        print("telegram: ошибка", e)
    try:
        compact(data)
    except Exception as e:
        print("сжатие данных: ошибка", e)
    save_data(data)
    print("готово, каналов в базе:", len(data["channels"]),
          "| чат ограничен:", sum(restricted.values()),
          "| чат-ботов отброшено:", len({b for l in bots.values() for b in l}))


if __name__ == "__main__":
    main()
