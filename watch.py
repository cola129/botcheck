"""
Наблюдатель за пиками: каждую минуту смотрит онлайн RU-каналов от MIN зрителей и запоминает максимум по 10-минуткам.
Основной сборщик слушает чат 16 минут из ~50, поэтому короткие взлёты между замерами он пропускал.
Результат лежит в отдельной ветке peaks (одним перезаписываемым коммитом), update_data.py забирает его при каждом сборе.
"""
import json, os, subprocess, sys, time
import update_data as u

MIN, EVERY, PUSH_EVERY, KEEP = 3000, 60, 300, 3 * 86400
LIFE = float(os.environ.get("WATCH_HOURS", 5.6)) * 3600


def git(*a, data=None):
    return subprocess.run(["git", *a], input=data, capture_output=True, text=True, check=True).stdout.strip()


def load():
    try:
        git("fetch", "-q", "origin", "peaks")
        return json.loads(git("show", "FETCH_HEAD:watch.json"))
    except (subprocess.CalledProcessError, ValueError):
        return {"s": {}}


def publish(st):
    blob = git("hash-object", "-w", "--stdin", data=json.dumps(st, separators=(",", ":")))
    tree = git("mktree", data=f"100644 blob {blob}\twatch.json\n")
    sha = git("-c", "user.name=botcheck-bot", "-c", "user.email=actions@users.noreply.github.com", "commit-tree", tree, "-m", "peaks")
    git("push", "-q", "-f", "origin", f"{sha}:refs/heads/peaks")


def poll(h):
    out, cur, low = {}, None, 0
    for _ in range(12):
        p = {"language": "ru", "first": 100}
        if cur: p["after"] = cur
        r = u.HTTP.get(f"{u.API}/streams", headers=h, params=p, timeout=20)
        r.raise_for_status()
        j = r.json(); rows = j.get("data", [])
        big = [s for s in rows if s["viewer_count"] >= MIN]
        for s in big: out[s["id"]] = s
        low = 0 if big else low + 1          # Twitch сортирует не строго, поэтому ждём две «пустые» страницы подряд
        cur = j.get("pagination", {}).get("cursor")
        if not cur or not rows or low >= 2: break
    return list(out.values())


def add(st, rows, now):
    b = str(int(now // 600) * 600)
    for s in rows:
        d = st["s"].setdefault(s["user_login"].lower(), {}).setdefault(s["id"], {})
        if s["viewer_count"] > d.get(b, [0])[0]: d[b] = [s["viewer_count"], int(now)]


def prune(st, now):
    for l in list(st["s"]):
        for sid in list(st["s"][l]):
            d = {k: v for k, v in st["s"][l][sid].items() if int(k) >= now - KEEP}
            if d: st["s"][l][sid] = d
            else: del st["s"][l][sid]
        if not st["s"][l]: del st["s"][l]


def main():
    st, t0, pushed, n, bad = load(), time.time(), 0, 0, 0
    h = {"Client-Id": u.CID, "Authorization": f"Bearer {u.token()}"}
    while time.time() - t0 < LIFE:
        now = time.time()
        try:
            rows = poll(h); add(st, rows, now); n += 1
            if n % 30 == 1 and rows: print(time.strftime("%H:%M"), "каналов от", MIN, ":", len(rows), "| топ", max(s["viewer_count"] for s in rows), flush=True)
            if now - pushed >= PUSH_EVERY:
                prune(st, now); st["t"] = int(now); publish(st); pushed = now
            bad = 0
        except Exception as e:
            bad += 1; print("сбой:", type(e).__name__, str(e)[:160], flush=True)
            if bad >= 30: sys.exit(1)
        time.sleep(max(1, EVERY - (time.time() - now)))
    prune(st, time.time()); st["t"] = int(time.time()); publish(st)


if __name__ == "__main__":
    main()
