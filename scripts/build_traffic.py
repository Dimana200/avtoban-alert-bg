#!/usr/bin/env python3
"""Live traffic on the toll roads -> site/traffic.json (every run, the source is new every 15 minutes).
Source: БГ ТОЛ (Национално тол управление), the public feed of bgtoll.bg (schema traffic_speed.v1): for every toll
camera point and direction the 15-minute average speed, the usual speed at that hour, vehicles in 15 minutes and a status
(normal / busy / slowdown / likely_congestion / unknown). The two directions of one place stand on the same spot, so the
map shows one dot per place (the status of the place from the feed) and the popup lists both directions.

It also writes site/traffic_stats.json, the numbers for the panel beside the map:
- passes today: the vehicles counted at all points since 00:00 Sofia time. The feed gives only the latest 15 minutes, so
  every run adds the new 15-minute counts of each point (each point and slot once) to the total of the live file and starts
  again at midnight. A run that does not happen loses its 15 minutes: the number is "at least", shown as approximate, with
  how many of the day's 15-minute slots were caught. A car is counted at every point it passes (as the source counts).
- now: vehicles per hour at all points (the last 15 minutes x 4) and the average speeds, weighted by the vehicles:
  all vehicles (current_speed_kmh) and light vehicles (analysis_speed_kmh where analysis_metric is class1_light).
  The feed has no numbers for lorries, so there is no lorry speed and no share of cars and lorries.
- for every point the counts of its last 15-minute slots: "1 час" in the popup is the sum of four slots in a row, so it
  appears only after an hour of runs and is missing when a run was missed.

And site/traffic_lines.json, the road pieces for the coloured lines ("Пътища" on bgtoll.bg): every place is put on the
nearest road of our roads.json (motorway, I or II class, at most 300 m away) and gets the pieces of that same road that are
nearer to it than to any other place on that road, up to 7 km away. Its line has the colour of the place. The pieces stay
the same while the places do, so the file does not change from run to run (browsers then get "not modified").
The same road gives the names of the two directions (ROAD_ENDS, the table of bgtoll.bg), e.g. "София → Бургас"."""
import json, math, os, sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from common import http

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "traffic.json")
STATS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "traffic_stats.json")   # the live one is downloaded first
LINES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "traffic_lines.json")
ROADS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "roads.json")
MUNIS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "munis.json")
SOFIA = ZoneInfo("Europe/Sofia")
URL = "https://bgtoll.bg/traffic_passes/?feed=speed&_tsv=20260930-testv3-speed"
# 12.12: the second public file of the same page: per point and direction the vehicles by class (motorbikes, cars, cars with
# trailer, 5 lorry classes over 12 t, 2 bus classes) for the last 15 minutes and the last hour, with their average speeds.
# Its speeds are in m/s: on 12.12 all 439 shared points were exactly 0.278 (= 1/3.6) of the speed file, counts equal.
DATA_URL = "https://bgtoll.bg/index.php/traffic_passes/data"
# 12.12 (Anima: the road must be coloured without gaps, as on bgtoll.bg): the road file the bgtoll.bg map itself draws first
# ("road_segments", ROAD_GEOJSON_DATASETS in its page): 352 pieces of 41 roads, each from one toll camera to the next in one
# direction, with the two cameras' direction numbers (from_scp / to_scp, the same as in the speed feed). light1011 is its
# middle level of detail (~22 000 points). It changes rarely (version of 27.04.2026): read at most once a day; the copy of
# the last good one is our own live traffic_lines.json (the workflow downloads it before this script runs).
SEG_URL = "https://bgtoll.bg/index.php/traffic_passes/light1011"
MS = 3.6
LIGHT, HEAVY = ("class1_light",), ("class3_heavy_12t", "class4_heavy_2a", "class5_heavy_3a", "class6_heavy_4a", "class7_heavy_5a")
BUS = ("class8_bus_12t", "class9_bus_heavy")
STATUS = ("normal", "busy", "slowdown", "likely_congestion", "unknown")
SEV = {"unknown": -1, "normal": 0, "busy": 1, "slowdown": 2, "likely_congestion": 3}
# 21.12 (Anima: "if the speed falls by about 50%, then it is heavy traffic"; 300% load with 47 cars an hour is not serious):
# the state is OUR OWN, by the speed only. bgtoll.bg's "busy" means only more vehicles than usual for the hour (reason
# volume_above_normal, the speed normal), so the number of vehicles alone never gives a state any more. The speed is that of
# bgtoll.bg's speed_ratio (cars' speed / the usual speed at this hour). The same keys, so the map colours and the app's voice
# (which speaks for slowdown and likely_congestion) follow without a build, with a new meaning:
#   75% and more: normal; 50-75%: busy = "Забавяне" (yellow, no voice); 30-50%: slowdown = "Натоварен трафик" (orange, voice);
#   under 30%: likely_congestion = "Силно натоварен" (red, voice).
# A warning needs at least 8 vehicles in 15 minutes, confidence 80%, data at most 30 minutes old, and the fall in two
# 15-minute slots in a row (under 30% at once). A heavy state (orange/red) is left only 10 points above its threshold (60% /
# 40%), so it does not blink. bgtoll.bg's own state stays in "bs".
OWN = ("normal", "busy", "slowdown", "likely_congestion")
LIM = (0.75, 0.50, 0.30)
BACK, MIN_N, MIN_C, MAX_AGE = 0.10, 8, 0.80, 30


def raw_level(r):
    """0-3 by the speed ratio alone"""
    return 0 if r >= LIM[0] else 1 if r >= LIM[1] else 2 if r >= LIM[2] else 3


def own_level(p, prev):
    """(shown level 0-3 or None for unknown, raw level, too little data) of one direction. prev: [raw, shown] of the
    previous 15-minute slot or None"""
    r, n, c, age = p.get("speed_ratio"), p.get("count15"), p.get("confidence"), p.get("data_age_minutes")
    if (p.get("status") == "unknown" or not isinstance(r, (int, float)) or isinstance(r, bool) or p.get("fresh") is False
            or (isinstance(age, (int, float)) and age > MAX_AGE)):
        return None, 0, False
    raw = raw_level(r)
    pr, ps = (prev or [0, 0])[:2]
    lv = raw
    if ps >= 2 and lv < ps and r < LIM[ps - 1] + BACK:   # orange/red stay until the speed is clearly back
        lv = ps
    if lv > ps and lv < 3:                               # a new fall: only when the previous slot was as slow too
        lv = max(ps, min(lv, pr))
    few = lv > 0 and not (isinstance(n, int) and n >= MIN_N and isinstance(c, (int, float)) and c >= MIN_C)
    return (0 if few else lv), raw, few


# 28.12 (Anima): at night bgtoll.bg gives no state where under about 10 vehicles pass in 15 minutes, and the map was grey.
# There, and only there, the map takes the speed of the last hour, when at least HOUR_N vehicles made it. It goes in keys of
# its own (hs state, hv speed, hr ratio, hn vehicles); "s" and "st" stay "unknown", so the app's voice does not speak by it.
HOUR_N, HOUR_AGE = 10, 60


def hour_level(p, rec, now):
    """{"hs", "hv", "hr", "hn"} of one direction by bgtoll.bg's own numbers for the last hour, or {}. The speed is of the same
    vehicles as the expected one: the cars where analysis_metric is class1_light, all vehicles where it is total"""
    e, age, am = p.get("expected_speed_kmh"), p.get("data_age_minutes"), p.get("analysis_metric")
    if (not rec or am not in ("class1_light", "total") or not isinstance(e, (int, float)) or isinstance(e, bool) or e <= 0
            or p.get("fresh") is False or not isinstance(age, (int, float)) or age > MAX_AGE):
        return {}
    try:                                         # the hour itself must be a recent one
        at = datetime.strptime(str(rec.get("time") or "")[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return {}
    if not -300 <= now - at <= HOUR_AGE * 60:
        return {}
    speeds = rec.get("avg_speed_classes_1Hour") or {}
    keys = LIGHT if am == "class1_light" else tuple(k for k in rec["classes1Hour"] if isinstance(speeds.get(k), (int, float)))
    n, v = group(rec, keys, "1Hour")
    if n < HOUR_N or not v:
        return {}
    return {"hs": OWN[raw_level(v / e)], "hv": round(v, 1), "hr": round(v / e, 2), "hn": n}


def load_levels():
    """{scp: [slot, raw, shown, previous raw, previous shown]} of the last run (in the live traffic_stats.json)"""
    try:
        with open(STATS, encoding="utf-8") as f:
            v = json.load(f).get("lvl") or {}
        return {k: x for k, x in v.items() if isinstance(x, list) and len(x) == 5}
    except (OSError, ValueError, AttributeError):
        return {}


def late_feed(pts):
    """25.12 (Anima): True when bgtoll.bg's data is late as a whole. It then gives "unknown" for every place (seen at 34
    minutes), so the map would be all grey: half of the directions are older than MAX_AGE, or none has a state."""
    ages = sorted(a for a in (p.get("data_age_minutes") for p in pts.values()) if isinstance(a, (int, float)) and not isinstance(a, bool))
    return bool(ages and ages[len(ages) // 2] > MAX_AGE) or not any(p.get("status") in STATUS[:4] for p in pts.values())


def good_now(pts, own, now):
    """{"at": time of the data, "s": {scp: state 0-3}} of a run with data in time: the colours to keep while the feed is late"""
    s = {k: OWN.index(v[0]) for k, v in own.items() if v[0] in OWN}
    at = [t for t in (pts[k].get("source_time_ts") for k in pts if str(k) in s) if isinstance(t, int) and t <= now + 300]
    return {"at": max(at), "s": s} if at else None


def load_good():
    """"good" of the last run (in the live traffic_stats.json)"""
    try:
        with open(STATS, encoding="utf-8") as f:
            g = json.load(f).get("good")
        ok = isinstance(g, dict) and isinstance(g.get("at"), int) and isinstance(g.get("s"), dict)
        return {"at": g["at"], "s": {k: v for k, v in g["s"].items() if v in (0, 1, 2, 3)}} if ok else None
    except (OSError, ValueError, AttributeError):
        return None


def num(v, nd=1):
    return round(v, nd) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def wavg(pairs):
    pairs = [(v, n) for v, n in pairs if isinstance(v, (int, float)) and isinstance(n, int) and n > 0]
    w = sum(n for _, n in pairs)
    return round(sum(v * n for v, n in pairs) / w, 1) if w else None


def stats(d, now=None):
    now = now or datetime.now(timezone.utc)
    day0 = now.astimezone(SOFIA).replace(hour=0, minute=0, second=0, microsecond=0)
    day, t0 = day0.strftime("%Y-%m-%d"), int(day0.timestamp())
    old = {}
    try:
        with open(STATS, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        pass
    recent = {k: [x for x in v if isinstance(x, list) and len(x) == 2] for k, v in (old.get("recent") or {}).items()}
    if old.get("day") != day:                    # a new day (or no file): start again (the last hour is kept)
        old = {"day": day, "passes": 0, "last": {}, "slots": []}
    last, passes, slots = dict(old.get("last") or {}), int(old.get("passes") or 0), set(old.get("slots") or [])
    pts = d.get("points") or {}
    for scp, p in pts.items():
        ts, n = p.get("measured_slot_ts"), p.get("count15")
        if isinstance(ts, int) and isinstance(n, int) and n >= 0 and ts >= t0 and ts > int(last.get(scp, 0)):
            passes += n
            last[scp] = ts
        if isinstance(ts, int) and isinstance(n, int) and n >= 0 and not any(x[0] == ts for x in recent.get(scp, [])):
            recent[scp] = sorted(recent.get(scp, []) + [[ts, n]])[-4:]
    fresh = [p for p in pts.values() if p.get("fresh") and isinstance(p.get("count15"), int)]
    latest = d.get("source_latest_slot_ts")
    if isinstance(latest, int) and latest >= t0:
        slots.add(latest)                        # the 15-minute slots of today this file has caught
    want = (latest - t0) // 900 + 1 if isinstance(latest, int) and latest >= t0 else len(slots)
    return {"day": day, "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "slot": d.get("source_latest_slot_iso"),
            "passes": passes, "slots_seen": len(slots), "slots_day": max(want, len(slots)),
            "per_hour": sum(p["count15"] for p in fresh) * 4, "points": len(fresh), "points_all": len(pts),
            "speed_all": wavg((p.get("current_speed_kmh"), p.get("count15")) for p in fresh),
            "speed_light": wavg((p.get("analysis_speed_kmh"), p.get("count15")) for p in fresh if p.get("analysis_metric") == "class1_light"),
            "light_points": sum(1 for p in fresh if p.get("analysis_metric") == "class1_light"),
            "last": last, "slots": sorted(slots), "recent": recent}


def load_classes():
    """{scp: record} from the data file, or {} when it cannot be read (the map works without it)"""
    try:
        if os.environ.get("TRAFFIC_DATA_FILE"):
            with open(os.environ["TRAFFIC_DATA_FILE"], encoding="utf-8-sig") as f:
                rows = json.load(f)
        else:
            raw = http(DATA_URL, timeout=90, tries=2, raw=True)
            rows = json.loads(raw.decode("utf-8-sig"))
        out = {str(r["scp"]): r for r in rows if isinstance(r, dict) and "scp" in r and isinstance(r.get("classes1Hour"), dict)}
        print(f"classes: {len(out)} points, time {rows[0].get('time') if rows else None}")
        return out
    except Exception as e:  # noqa: BLE001 - optional
        print("no classes:", e)
        return {}


def half_up(x):
    return math.floor(x + 0.5)                   # as Math.round on bgtoll.bg's page (Python rounds 2.5 down)


def by_count(cl, segs):
    """28.12 (Anima: "натоварен трафик по брой коли, точно както БГ ТОЛ го изчислява"): bgtoll.bg's own view „Трафик“ as its
    page works it out when it opens ("1 час", "Общо"; read from the page's code on 28.12: buildDisplayRows, computeVisualMax,
    featureMetric, estimateNodeFromTopology): the vehicles of the last hour of a place are both directions together; the
    top of the scale is the 95th percentile of all places; a road piece is the mean of its two cameras (a road
    without kilometres in their file: the first of them); a camera without data
    is worked out from the nearest cameras with data on the same road. The colour is made in karta.js (countT, countColor).
    {"at": time of the data, "max": top of the scale, "n": {place: vehicles}, "seg": {piece: vehicles}} or None"""
    if not cl:
        return None
    n, times = {}, []
    for scp, r in cl.items():
        b = scp[:-1] if len(scp) >= 2 and scp[-1] in "12" else scp
        n[b] = n.get(b, 0) + nint(r.get("count1Hour"))
        times.append(str(r.get("time") or ""))
    v = sorted(n.values())
    try:                                         # "2026-12-12 13:01:54", UTC
        at = int(datetime.strptime(max(times)[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
    except ValueError:
        at = None
    segs = [dict(x, fk=x.get("fk") or 0, tk=x.get("tk") or 0) for x in segs or [] if x.get("r") and not x.get("ap")]
    roads = {}                                   # road and direction -> its cameras in order: [(place, km)]; no km = 0, as there
    for x in sorted(segs, key=lambda x: (x["fk"], x["tk"])):
        nodes = roads.setdefault((x["r"], x["d"]), [])
        for b, k in ((x["f"][:-1], x["fk"]), (x["t"][:-1], x["tk"])):
            if all(q[0] != b for q in nodes):
                nodes.append((b, k))

    def estimate(nodes, b):
        i = next(i for i, q in enumerate(nodes) if q[0] == b)
        a, c = (next((q for q in part if q[0] in n), None) for part in (nodes[:i][::-1], nodes[i + 1:]))
        if a and c:
            da, dc = abs(a[1] - nodes[i][1]), abs(c[1] - nodes[i][1])
            return half_up((n[a[0]] * dc + n[c[0]] * da) / (da + dc) if da + dc > 0 else (n[a[0]] + n[c[0]]) / 2)
        q = a or c
        return n[q[0]] if q else None
    seg = {}
    for x in segs:
        nodes, f, t, fk, tk = roads[(x["r"], x["d"])], x["f"][:-1], x["t"][:-1], x["fk"], x["tk"]
        if round(fk * 1000) == round(tk * 1000):  # one spot for their page: the first camera with data, else any there
            q = next((q for q in [f, t] + [q[0] for q in nodes if abs(q[1] - fk) <= 0.02] if q in n), None)
            if q:
                seg[x["id"]] = n[q]
            continue
        ends = [n[b] if b in n else estimate(nodes, b) for b in (f, t)]
        ends = [q for q in ends if q is not None]
        if ends:
            seg[x["id"]] = half_up(sum(ends) / len(ends))
    return {"at": at, "max": max(1, v[int(len(v) * 0.95)]), "n": n, "seg": seg}


def nint(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def group(r, keys, period):
    """vehicles and their average speed (km/h) of these classes in one record, period 15min or 1Hour"""
    c, v = r.get("classes" + period) or {}, r.get("avg_speed_classes_" + period) or {}
    n = sum(nint(c.get(k)) for k in keys)
    sp = sum(nint(c.get(k)) * (v.get(k) or 0) for k in keys if isinstance(v.get(k), (int, float))) / n * MS if n else None
    return n, sp


def class_stats(cl):
    """the whole country, last hour: vehicles, share and average speed of cars, lorries and buses (by the vehicles)"""
    tot = sum(nint(r.get("count1Hour")) for r in cl.values())
    res = {"per_hour_cls": tot, "cls_points": len(cl), "cls_time": next((r.get("time") for r in cl.values()), None)}
    for name, keys in (("light", LIGHT), ("heavy", HEAVY), ("bus", BUS)):
        n = sp = 0
        for r in cl.values():
            k, v = group(r, keys, "1Hour")
            if k and v is not None:
                n, sp = n + k, sp + k * v
        res[name + "_n"] = n
        res[name + "_share"] = round(100 * n / tot, 1) if tot else None
        res[name + "_speed"] = round(sp / n, 1) if n else None
    return res


def kinds(r):
    """one direction: cars / lorries / buses in the last hour and their speed in the last 15 minutes (km/h)"""
    if not r:
        return None
    out = {}
    for name, keys in (("l", LIGHT), ("t", HEAVY), ("b", BUS)):
        n, _ = group(r, keys, "1Hour")
        _, sp = group(r, keys, "15min")
        out[name] = [n, round(sp) if sp is not None else None]
    return out


def hour(recent, ts):
    """vehicles in the last hour: the four 15-minute slots up to ts, only when all four were caught"""
    have = {t: n for t, n in recent or []}
    if not isinstance(ts, int) or any(ts - 900 * i not in have for i in range(4)):
        return None
    return sum(have[ts - 900 * i] for i in range(4))


def dist_m(a, b):
    r = math.pi / 180
    x, y = (b[0] - a[0]) * r, (b[1] - a[1]) * r
    h = math.sin(x / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin(y / 2) ** 2
    return 12742000 * math.asin(math.sqrt(h))


def to_piece_m(p, c):
    """distance from point p to the polyline c (metres, flat approximation; the pieces are short)"""
    kx, ky = 111320 * math.cos(p[0] * math.pi / 180), 110540
    best = 1e18
    for a, b in zip(c, c[1:]):
        ax, ay, bx, by = (a[1] - p[1]) * kx, (a[0] - p[0]) * ky, (b[1] - p[1]) * kx, (b[0] - p[0]) * ky
        dx, dy = bx - ax, by - ay
        t = 0 if dx == dy == 0 else max(0, min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


# 12.12: the names of the two directions, as bgtoll.bg shows them: its map page has this table of roads (code: from, to);
# direction 1 of a point on that road is "from -> to", direction 2 the other way. Roads not in it keep "Посока 1/2".
ROAD_ENDS = {
    "A-1": ("София", "Бургас"), "A-2": ("София", "Варна"), "A-3": ("София", "Сандански"), "A-4": ("Пловдив", "Свиленград"),
    "A-6": ("София", "Калотина"), "1": ("Видин", "Кулата"), "2": ("Русе", "Варна"), "3": ("Бяла", "Ботевград"),
    "4": ("София", "Варна"), "5": ("Русе", "Маказа"), "6": ("Кюстендил", "Бургас"), "7": ("Силистра", "Лесово"),
    "8": ("Калотина", "Капитан Андреево"), "9": ("Дуранкулак", "Малко Търново"), "12": ("Видин", "Брегово"),
    "13": ("Монтана", "Плевен"), "14": ("Видин", "Връшка чука"), "16": ("Мездра", "София"), "19": ("Симитли", "Гоце Делчев"),
    "21": ("Русе", "Силистра"), "27": ("Шумен", "Балчик"), "29": ("Варна", "Генерал Тошево"), "35": ("Плевен", "Карлово"),
    "37": ("Ботевград", "Доспат"), "49": ("Търговище", "Тутракан"), "51": ("Бяла", "Шумен"), "53": ("Велико Търново", "Средец"),
    "55": ("Дебелец", "Свиленград"), "56": ("Шипка", "Асеновград"), "62": ("Кюстендил", "Самоков"), "63": ("Перник", "Трън"),
    "64": ("Карлово", "Пловдив"), "66": ("Сливен", "Поповица"), "71": ("Силистра", "Добрич"), "73": ("Шумен", "Карнобат"),
    "81": ("София", "Лом"), "84": ("Пазарджик", "Разлог"), "86": ("Пловдив", "Рудозем"), "99": ("Бургас", "Малко Търново"),
    "198": ("Гоце Делчев", "Петрич"), "303": ("Левски", "Павликени"), "554": ("Нова Загора", "Харманли"),
}

# 12.12 (Anima: the places outside that table need names too): the roads with BG TOLL points that bgtoll.bg does not name.
# bgtoll.bg's table follows the official order of each road (its first place -> its last place, the direction of the
# kilometres): 37 of the 38 roads checked agree with the list of the republic road network on the OSM wiki
# (wiki.openstreetmap.org/wiki/WikiProject_Bulgaria/Road_network and its page of third-class roads), only A-6 is the
# other way round. So for these roads direction 1 = the first -> the last place of that list. It is the same rule as
# bgtoll.bg's own names, not a check of each camera: no public file says which way a camera's direction 1 looks.
ROAD_ENDS_LIST = {
    "A-5": ("Варна", "Бургас"), "11": ("Видин", "Никопол"), "15": ("Враца", "Оряхово"),
    "17": ("път I-3", "АМ Хемус"), "23": ("Русе", "Дулово"), "34": ("Плевен", "Никопол"), "52": ("Мечка", "Никопол"),
    "57": ("Стара Загора", "Новоселец"), "58": ("Комунига", "Асеновград"), "59": ("Момчилград", "Гърция"),
    "74": ("Преслав", "Подгорица"), "79": ("Елхово", "Бургас"), "82": ("Костенец", "София"), "88": ("Любимец", "Гърция"),
    "101": ("Враца", "Гложене"), "112": ("Добри дол", "Монтана"), "102": ("Бела", "Монтана"), "106": ("Благоевград", "Северна Македония"),
    "107": ("Дупница", "Кирилова поляна"), "108": ("Кресна", "Петрич"), "118": ("Гулянци", "Долна Митрополия"),
    "197": ("Гоце Делчев", "Девин"), "204": ("Разград", "Добротица"), "205": ("Разград", "Тутракан"),
    "208": ("Шумен", "Айтос"), "301": ("Гара Бяла", "Ловеч"), "305": ("Плевен", "Гложене"), "306": ("Луковит", "Оряхово"),
    "503": ("Средец", "Симеоновград"), "507": ("Кърджали", "Манастир"), "536": ("Ямбол", "Маца"),
    "601": ("Кюстендил", "Сърбия"), "816": ("Монтана", "Мърчево"), "822": ("Самоков", "Ихтиман"),
    "842": ("Юндола", "Белово"), "866": ("Смолян", "Стамболийски"), "867": ("Средногорци", "Подкова"),
    "902": ("Оброчище", "Кичево"), "906": ("Старо Оряхово", "Каблешково"), "3002": ("Гара Бяла", "Божурлук"),
    "6009": ("Карнобат", "Ахелой"),
}


def road_code(ref):
    """our roads.json ref -> the code of the table: A1 -> A-1, I-8 -> 8, II-37 -> 37"""
    ref = str(ref or "").strip()
    if ref[:1] == "A" and ref[1:].isdigit():
        return "A-" + ref[1:]
    cls, _, n = ref.partition("-")
    return n if cls in ("I", "II", "III") and n.isdigit() else ref


def load_segs(all_classes=False):
    """the roads of roads.json: motorways, I and II class for the lines; with all_classes also III class (direction names)"""
    with open(ROADS, encoding="utf-8") as f:
        return [s for s in json.load(f)["segments"] if (all_classes or s.get("k", 3) <= 2) and len(s.get("c") or []) >= 2]


def place_roads(places, segs):
    """{place id: (ref, ambiguous)}: the nearest road of roads.json (at most 300 m). ambiguous = another road is
    nearly as near (within 60 m more), e.g. at a junction: then the direction names are not given"""
    grid = {}
    for i, s in enumerate(segs):                 # a 0.05° grid (about 5 km) for the nearest road
        for la, lo in s["c"]:
            grid.setdefault((int(la * 20), int(lo * 20)), set()).add(i)
    res = {}
    for p in places:
        gx, gy = int(p["lat"] * 20), int(p["lon"] * 20)
        near = {i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for i in grid.get((gx + dx, gy + dy), ())}
        c = sorted((to_piece_m((p["lat"], p["lon"]), segs[i]["c"]), segs[i]["r"]) for i in near)
        if c and c[0][0] <= 300:
            res[p["id"]] = (c[0][1], any(r != c[0][1] and m <= c[0][0] + 60 for m, r in c))
    return res


# two roads side by side whose direction 1 goes the same way, so a place between them can take either's names:
# A-3 (София -> Сандански) and I-1 (Видин -> Кулата) both go south from София past Дупница to Сандански.
SAME_WAY = {frozenset(("A-3", "1"))}


def road_ends(ref):
    c = road_code(ref)
    return ROAD_ENDS.get(c) or ROAD_ENDS_LIST.get(c)


def name_roads(places, segs):
    """{place id: ref} of the road whose direction names a place gets: the nearest road of roads.json (all classes, at
    most 300 m). At a junction (another road at most 30 m further) the place gets no names, unless that road's
    direction 1 goes to the same town (e.g. A-2 and I-2 at Девня both go to Варна): then they cannot be mixed up."""
    grid = {}
    for i, s in enumerate(segs):
        for la, lo in s["c"]:
            grid.setdefault((int(la * 20), int(lo * 20)), set()).add(i)
    res = {}
    for p in places:
        gx, gy = int(p["lat"] * 20), int(p["lon"] * 20)
        near = {i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for i in grid.get((gx + dx, gy + dy), ())}
        c = sorted((to_piece_m((p["lat"], p["lon"]), segs[i]["c"]), segs[i]["r"]) for i in near)
        if not c or c[0][0] > 300:
            continue
        ref, ends = c[0][1], road_ends(c[0][1])
        if not ends:
            continue
        rival = [r for m, r in c if r != ref and m <= c[0][0] + 30]
        if any(not road_ends(r) or (road_ends(r)[1] != ends[1] and frozenset((road_code(r), road_code(ref))) not in SAME_WAY)
               for r in rival):
            continue
        res[p["id"]] = ref
    return res


def name_directions(places, roads):
    """adds "ln" (e.g. "София → Бургас") to the directions of the places on a road with known ends; returns how many places"""
    n = 0
    for p in places:
        ends = road_ends(roads.get(p["id"]))
        if not ends:
            continue
        p["rd"] = str(roads[p["id"]])[:12]          # 14.12: the road (e.g. "I-8"), shown small under the local way
        for d in p["dirs"]:
            if d.get("d") in (1, "1"):
                d["ln"] = f"{ends[0]} → {ends[1]}"
            elif d.get("d") in (2, "2"):
                d["ln"] = f"{ends[1]} → {ends[0]}"
        n += 1
    return n


def bearing(a, b):
    """compass bearing from a to b (degrees 0..360)"""
    r = math.pi / 180
    y = math.sin((b[1] - a[1]) * r) * math.cos(b[0] * r)
    x = math.cos(a[0] * r) * math.sin(b[0] * r) - math.sin(a[0] * r) * math.cos(b[0] * r) * math.cos((b[1] - a[1]) * r)
    return (math.atan2(y, x) / r + 360) % 360


def adiff(a, b):
    d = abs(a - b) % 360
    return 360 - d if d > 180 else d


def road_axis(p, ref, segs):
    """the compass line of road ref at place p (0..180, either way): the chord between the two points of that road
    farthest apart within 1.5 km of the place (about 3 km of road, so a bend or a slip road does not decide it);
    None when the road is not within 300 m or its points there are closer than 1 km together"""
    here, near, close = (p["lat"], p["lon"]), [], False
    for s in segs:
        if s["r"] != ref:
            continue
        if not close and to_piece_m(here, s["c"]) <= 300:
            close = True
        near.extend(c for c in s["c"] if dist_m(here, c) <= 1500)
    if not close or len(near) < 2:
        return None
    far = max(((dist_m(a, b), a, b) for i, a in enumerate(near) for b in near[i + 1:]), key=lambda x: x[0])
    return bearing(far[1], far[2]) % 180 if far[0] >= 1000 else None


def add_bearings(places, named, segs):
    """12.12 (app voice "Натоварен трафик по дестинацията"): "b" for each named direction, the compass bearing in which
    its vehicles drive at the place, so a phone can tell its own direction. The line comes from the road at the place;
    which way along it is direction 1 comes from the town direction 1 drives to (its municipality's centre in
    munis.json), or away from the town it comes from. Not given when neither town is known, when the place is within
    3 km of that town, or when the road there runs across the way to the town (60..120 degrees). Returns how many places."""
    try:
        with open(MUNIS, encoding="utf-8") as f:
            towns = {m["n"]: m["c"] for m in json.load(f) if isinstance(m.get("c"), list) and len(m["c"]) == 2}
    except (OSError, ValueError, KeyError):
        return 0
    n = 0
    for p in places:
        ref = named.get(p["id"])
        ends = road_ends(ref)
        if not ends:
            continue
        axis = road_axis(p, ref, segs)
        if axis is None:
            continue
        here, fr, to = (p["lat"], p["lon"]), towns.get(ends[0].lower()), towns.get(ends[1].lower())
        if to and dist_m(here, to) >= 3000:
            way = bearing(here, to)
        elif fr and dist_m(here, fr) >= 3000:
            way = (bearing(here, fr) + 180) % 360
        else:
            continue
        if 60 <= adiff(axis, way) <= 120:
            continue
        b1 = axis if adiff(axis, way) < 90 else (axis + 180) % 360
        for d in p["dirs"]:
            if d.get("d") in (1, "1"):
                d["b"] = round(b1)
            elif d.get("d") in (2, "2"):
                d["b"] = round((b1 + 180) % 360)
        n += 1
    return n


def lines(places, segs, roads):
    """road pieces for every place: {place id: [[[lat, lon], ...], ...]}"""
    on = {}                                      # road ref -> [(place id, lat, lon)]
    for p in places:
        if p["id"] in roads:
            on.setdefault(roads[p["id"]][0], []).append((p["id"], p["lat"], p["lon"]))
    out = {}
    for s in segs:
        here = on.get(s["r"])
        if not here:
            continue
        m = s["c"][len(s["c"]) // 2]
        d, pid = min((dist_m(m, (la, lo)), pid) for pid, la, lo in here)
        if d <= 7000:
            out.setdefault(pid, []).append([[round(a, 4), round(b, 4)] for a, b in s["c"]])
    return out, {r: len(v) for r, v in on.items()}


# 18.12 (Anima: "Линия 2–3 км преди мястото", e.g. "след кръговото с АМ Люлин посока Перник"): bgtoll.bg's pieces follow
# only the road of the cameras, so a driver who comes to a camera by another road (there: АМ Люлин to the roundabout) is
# on no piece and the app's voice "Натоварен трафик" stays silent. For every direction of a place with a compass bearing
# ("b") this adds pieces of each MOTORWAY of roads.json that passes within APPROACH_NEAR_M of the place (I and II class
# roads were tried too: on 18.12 they made a nearer place be said instead of the right one at 21 of 30 998 test points,
# e.g. Монтана / Обход Монтана; motorways alone: 0): the last APPROACH_M of it before its point nearest the place, drawn towards the place, with t = that direction's
# camera (the app then treats it like one of bgtoll.bg's pieces: only driven in its own direction). Parts that already lie
# on a bgtoll.bg piece to or from the same place are left out (that piece says it). A piece of another place's road may
# lie under it (at Люлин the motorway is bgtoll.bg's piece to Перник (кв. Църква), 5 km on): kept only where the camera
# that piece leads to is farther than this place, so a nearer camera of that road is never talked over (the app says
# the nearest bad place ahead). A road belongs to a direction only when its last 300 m head
# clearly that way: within APPROACH_DEG of the direction's bearing and the other direction more than 100 degrees off.
# The pieces carry "ap": 1; the map does not draw them. Known limit: a driver who goes on along that road past the
# junction (e.g. on Струма to the south) also hears the place before it, because nothing tells where he will turn.
APPROACH_M, APPROACH_NEAR_M, APPROACH_DEG, COVER_M = 3000, 500, 80, 40


def _node(c):
    return (round(c[0], 4), round(c[1], 4))


def approach_segs(places, segs, pieces):
    """[{id, r, d, f: "ap", t: camera, ap: 1, c}] (see above); places with "b", roads of load_segs(), bgtoll.bg pieces"""
    import heapq
    graph, grid = {}, {}                         # per road: node -> neighbours; a 0.01 degree grid of the bgtoll.bg points
    for s in segs:
        g = graph.setdefault(s["r"], {})
        for a, b in zip(s["c"], s["c"][1:]):
            ka, kb = _node(a), _node(b)
            if ka != kb:
                g.setdefault(ka, set()).add(kb)
                g.setdefault(kb, set()).add(ka)
    at = {str(p["id"]): (p["lat"], p["lon"]) for p in places}
    for x in pieces:
        ends = (str(x.get("f", ""))[:-1], str(x.get("t", ""))[:-1])   # the places of its two cameras
        for a, b in zip(x["c"], x["c"][1:]):
            for q in (a, b):
                grid.setdefault((int(q[0] * 100), int(q[1] * 100)), []).append(((a, b), ends))

    def covered(q, pid):                         # see above: a bgtoll.bg piece already says pid, or a nearer camera
        cell, mine = (int(q[0] * 100), int(q[1] * 100)), dist_m(q, at[pid])
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for ab, ends in grid.get((cell[0] + dx, cell[1] + dy), ()):
                    if to_piece_m(q, ab) > COVER_M:
                        continue
                    if pid in ends or (ends[1] in at and dist_m(q, at[ends[1]]) <= mine):
                        return True
        return False

    out = []
    for p in places:
        dirs = [d for d in p.get("dirs") or [] if d.get("b") is not None and d.get("d") in (1, 2, "1", "2")]
        if not dirs:
            continue
        here = (p["lat"], p["lon"])
        for ref, g in graph.items():
            n0 = min(g, key=lambda k: dist_m(here, k))
            if dist_m(here, n0) > APPROACH_NEAR_M:
                continue
            dist, prev, q = {n0: 0.0}, {}, [(0.0, n0)]
            while q:                             # the road back from its nearest point, up to APPROACH_M
                du, u = heapq.heappop(q)
                if du > dist[u]:
                    continue
                for v in g[u]:
                    dv = du + dist_m(u, v)
                    if dv <= APPROACH_M and dv < dist.get(v, 1e18):
                        dist[v], prev[v] = dv, u
                        heapq.heappush(q, (dv, v))
            inner = set(prev.values())
            for start in sorted(v for v in prev if v not in inner):
                ch = [start]
                while ch[-1] != n0:
                    ch.append(prev[ch[-1]])
                k = len(ch) - 1                  # the way the road heads over its last 300 m
                while k > 0 and dist_m(ch[k], ch[-1]) < 300:
                    k -= 1
                if k == len(ch) - 1:
                    continue
                way = bearing(ch[k], ch[-1])
                fit = sorted((adiff(float(d["b"]), way), str(d.get("id") or "%s%s" % (p["id"], d["d"]))) for d in dirs)
                if fit[0][0] > APPROACH_DEG or (len(fit) > 1 and fit[1][0] <= 100):
                    continue
                cam = fit[0][1]                  # the app reads it as place id + direction number
                run = []
                for node in ch + [None]:         # the parts not on a bgtoll.bg piece, at least 200 m long
                    if node is not None and not covered(node, str(p["id"])):
                        run.append(node)
                        continue
                    if len(run) >= 2 and sum(dist_m(a, b) for a, b in zip(run, run[1:])) >= 200:
                        out.append({"id": "ap%s_%d" % (cam, len(out)), "r": ref, "d": "", "f": "ap", "t": cam, "ap": 1,
                                    "c": [[a, b] for a, b in run]})
                    run = []
    return out


def today_sofia():
    return datetime.now(timezone.utc).astimezone(SOFIA).strftime("%Y-%m-%d")


def bgtoll_segments():
    """the road pieces of bgtoll.bg: [{id, r, d, f, t, c: [[lat, lon], ...]}], from our live copy when it was read today,
    otherwise from bgtoll.bg (once); the old copy when bgtoll.bg cannot be read; None when there is none"""
    old = None
    try:
        with open(LINES, encoding="utf-8") as f:
            j = json.load(f)
        if isinstance(j, dict) and j.get("src") == "bgtoll" and isinstance(j.get("segs"), list) and j["segs"]:
            j["segs"] = [x for x in j["segs"] if not x.get("ap")]   # 18.12: the approach pieces are made anew each run
            old = j
    except (OSError, ValueError):
        pass
    if old and old.get("fetched") == today_sofia() and "fk" in old["segs"][0] and not os.environ.get("TRAFFIC_SEG_FILE"):
        return old
    try:
        if os.environ.get("TRAFFIC_SEG_FILE"):          # tests: a file saved before, no request
            with open(os.environ["TRAFFIC_SEG_FILE"], encoding="utf-8-sig") as f:
                g = json.load(f)
        else:
            g = json.loads(http(SEG_URL, timeout=120, tries=2, raw=True).decode("utf-8-sig"))
        if isinstance(g, list):                         # already in our short form
            segs = g
        else:
            segs = []
            for ft in g.get("features") or []:
                pr, geo = ft.get("properties") or {}, ft.get("geometry") or {}
                c = geo.get("coordinates") or []
                if geo.get("type") != "LineString" or len(c) < 2:
                    continue
                segs.append({"id": str(pr.get("id") or ""), "r": str(pr.get("road") or ""), "d": str(pr.get("direction") or ""),
                             "f": str(pr.get("from_scp") or ""), "t": str(pr.get("to_scp") or ""),
                             "fk": num(pr.get("from_km"), 3), "tk": num(pr.get("to_km"), 3),   # 28.12: by_count
                             "fn": str(pr.get("from_name") or "")[:60], "tn": str(pr.get("to_name") or "")[:60],
                             "c": [[round(y, 5), round(x, 5)] for x, y in c]})
        for x in segs:                                  # [lat, lon] like our other files (in Bulgaria lat 41-44 > lon 22-29)
            if x["c"] and x["c"][0][0] < x["c"][0][1]:
                x["c"] = [[b, a] for a, b in x["c"]]
        if len(segs) < 100:
            raise ValueError(f"only {len(segs)} road pieces")
        return {"v": 2, "src": "bgtoll", "fetched": today_sofia(), "segs": segs,
                "version": (g.get("metadata") or {}).get("version") if isinstance(g, dict) else None}
    except Exception as e:  # noqa: BLE001 - the old copy (or our own pieces) instead
        print("bgtoll road pieces not read:", e)
        return old


def main():
    if os.environ.get("TRAFFIC_FILE"):           # a feed saved before (tests): no request to bgtoll.bg
        with open(os.environ["TRAFFIC_FILE"], encoding="utf-8") as f:
            d = json.load(f)
    else:
        d = http(URL, timeout=60, tries=2)
    if d.get("schema") != "traffic_speed.v1":
        raise SystemExit(f"unknown schema {d.get('schema')!r}: the feed changed, the live file is kept")
    pts, out = d.get("points") or {}, []
    lv_old, lvl, own = load_levels(), {}, {}
    st = stats(d)
    for scp, p in pts.items():                  # 21.12: our own state of every direction (see OWN above)
        ts, o = p.get("measured_slot_ts"), lv_old.get(str(scp))
        prev = None if not o else o[3:5] if o[0] == ts else o[1:3]   # the same slot again (runs every 10 min): its previous one
        if o and isinstance(ts, int) and isinstance(o[0], int) and ts - o[0] > 3600:
            prev = None                          # more than an hour without this point: start again
        lv, raw, few = own_level(p, prev)
        own[str(scp)] = ("unknown" if lv is None else OWN[lv], few)
        if isinstance(ts, int):
            pv = prev or [0, 0]
            lvl[str(scp)] = [ts, raw, lv or 0, pv[0], pv[1]]
    st["lvl"] = lvl
    # 25.12 (Anima „Направи я и слей“): the last colours in time are kept for the map while bgtoll.bg is late. They go only
    # into "late" below, for karta.js; "s" and "st" stay "unknown", so the app's voice does not speak by old data.
    late = late_feed(pts)
    good = load_good() if late else good_now(pts, own, int(datetime.now(timezone.utc).timestamp()))
    if good:
        st["good"] = good
    cl, now_ts = load_classes(), datetime.now(timezone.utc).timestamp()
    for b, bp in (d.get("base_points") or {}).items():
        dirs = []
        for scp in bp.get("direction_scps") or []:
            p = pts.get(str(scp))
            if not p:
                continue
            sts, few = own.get(str(scp), ("unknown", False))
            p50 = p.get("expected_count15_p50")
            # the same numbers as the popup on bgtoll.bg: speed / expected, volume against the usual, speed trend 15 min,
            # confidence of the estimate, vehicles in 15 min and (from our own last runs) in 1 hour
            # 14.12: "r" (speed_ratio) is bgtoll.bg's analysis speed / expected, and that speed is the cars' one
            # ("class1_light", most places) or all vehicles ("total"), while "v" is always all vehicles: "la" and "am"
            # say which speed the percentage is of, "id" (the camera) finds the next camera in traffic_lines.json
            am = p.get("analysis_metric")
            dirs.append({"id": scp, "d": p.get("direction"), "s": sts, "v": num(p.get("current_speed_kmh")),
                         "la": num(p.get("analysis_speed_kmh")), "am": "l" if am == "class1_light" else "t" if am == "total" else None,
                         "e": num(p.get("expected_speed_kmh")), "n": p.get("count15") if isinstance(p.get("count15"), int) else None,
                         "h": nint(cl[str(scp)].get("count1Hour")) if str(scp) in cl else hour(st["recent"].get(str(scp)), p.get("measured_slot_ts")),
                         "k": kinds(cl.get(str(scp))),
                         "r": num(p.get("speed_ratio"), 2), "vr": num(p.get("volume_ratio"), 2), "t": num(p.get("trend_15m_pct"), 3),
                         "c": num(p.get("confidence"), 2), "at": p.get("source_time_ts") if isinstance(p.get("source_time_ts"), int) else None,
                         "a": num(p.get("data_age_minutes"), 0),
                         # 21.12: bgtoll.bg's own state, the usual vehicles per hour (instead of "load 300%"), too little data
                         "bs": p.get("status") if p.get("status") in STATUS else "unknown",
                         "eh": round(p50 * 4) if isinstance(p50, (int, float)) and not isinstance(p50, bool) else None,
                         "few": 1 if few else None})
            if sts == "unknown" and not late:
                dirs[-1].update(hour_level(p, cl.get(str(scp)), now_ts))
        if not dirs:
            continue
        p0 = next(pts[str(s)] for s in bp["direction_scps"] if str(s) in pts)
        lat, lon = p0.get("lat"), p0.get("lon")
        if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and 41 <= lat <= 44.4 and 22 <= lon <= 29):
            continue
        bs = max((x["s"] for x in dirs), key=lambda s: SEV[s])   # 21.12: the worse of our own states
        for x in dirs:
            if not x["few"]:
                del x["few"]
        out.append({"id": b, "lat": round(lat, 5), "lon": round(lon, 5), "name": str(p0.get("name") or "")[:80], "s": bs, "dirs": dirs})
    grey = [x for p in out for x in p["dirs"] if x["s"] == "unknown"]
    print(f"by the last hour: {sum(1 for x in grey if x.get('hs'))} of {len(grey)} directions without a state, "
          f"{dict((k, sum(1 for x in grey if x.get('hs') == k)) for k in OWN)}")
    if len(out) < 50:
        raise SystemExit(f"only {len(out)} places: something is wrong with the feed, the live file is kept")
    try:                                         # no roads.json: the dots still work, without lines and direction names
        segs = load_segs()
        roads = place_roads(out, segs)
        named = {i: r for i, (r, amb) in roads.items() if not amb and road_code(r) in ROAD_ENDS}   # as before (bgtoll.bg's roads)
        segs_all = load_segs(all_classes=True)
        for i, r in name_roads([p for p in out if p["id"] not in named], segs_all).items():
            named[i] = r                         # the rest: III class too, and the roads of ROAD_ENDS_LIST
        print(f"direction names: {name_directions(out, named)} of {len(out)} places")
        print(f"direction bearings: {add_bearings(out, named, segs_all)} of {len(out)} places")
    except (OSError, ValueError, KeyError) as e:
        segs, roads = None, {}
        print("no roads:", e)
    # 12.12: the status of every direction (its camera number, as in bgtoll.bg's road pieces) and its place, for the road
    # colours: {scp: [status, place id]}; our own pieces (no bgtoll.bg file) use "b:<place id>"
    st_of = {}
    for b, bp in (d.get("base_points") or {}).items():
        for scp in bp.get("direction_scps") or []:
            p = pts.get(str(scp))
            if p:
                st_of[str(scp)] = [own.get(str(scp), ("unknown", False))[0], b]
    for p in out:
        st_of["b:" + str(p["id"])] = [p["s"], p["id"]]
    res = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "slot": d.get("source_latest_slot_iso"), "source": "БГ ТОЛ (bgtoll.bg)", "points": out, "st": st_of}
    if late:                                     # the time and the states of the last data in time, for at most an hour (karta.js)
        res["late"] = good or {"at": None, "s": {}}
        print("the feed is late; last colours of", good and datetime.fromtimestamp(good["at"], SOFIA).strftime("%d.%m %H:%M"))
    bg = bgtoll_segments()
    try:
        vol = by_count(cl, bg["segs"] if bg else [])
    except Exception as e:  # noqa: BLE001 - optional: without it the map has the traffic by speed, as before
        vol = None
        print("no traffic by count:", e)
    if vol:
        res["vol"] = vol
        print(f"by count: {len(vol['n'])} places, {len(vol['seg'])} road pieces, top of the scale {vol['max']} vehicles an hour")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"))
    if bg:                                       # 12.12: the whole road, camera to camera, as bgtoll.bg draws it
        if segs:                                 # 18.12: + the roads by which one comes to a camera (app voice only)
            try:
                ap = approach_segs(out, [s for s in segs if s.get("k", 3) == 0], bg["segs"])
                print(f"approach pieces: {len(ap)} for {len({x['t'] for x in ap})} camera directions")
                bg = dict(bg, segs=bg["segs"] + ap)
            except Exception as e:  # noqa: BLE001 - without them, as before
                print("approach pieces not made:", e)
        with open(LINES, "w", encoding="utf-8") as f:
            json.dump(bg, f, ensure_ascii=False, separators=(",", ":"))
        own = [x for x in bg["segs"] if not x.get("ap")]
        known = sum(1 for x in own if x["f"] in st_of and x["t"] in st_of)
        on = {st_of[x][1] for sg in own for x in (sg["f"], sg["t"]) if x in st_of}
        print(f"lines: bgtoll.bg road pieces read {bg['fetched']}: {len(own)} pieces, {known} with both cameras in the feed, "
              f"{len(on)} of {len(out)} places on them, {os.path.getsize(LINES) // 1024} KB")
    elif segs:                                   # no bgtoll.bg file at all: our own pieces up to 7 km around each place
        ln, refs = lines(out, segs, roads)
        own = [{"id": "p%s_%d" % (pid, i), "r": "", "d": "", "f": "b:" + str(pid), "t": "b:" + str(pid), "c": c}
               for pid, cs in sorted(ln.items()) for i, c in enumerate(cs)]
        with open(LINES, "w", encoding="utf-8") as f:
            json.dump({"v": 2, "src": "own", "segs": own}, f, ensure_ascii=False, separators=(",", ":"))
        print(f"lines (own, no bgtoll.bg file): {len(ln)} of {len(out)} places on {len(refs)} roads, {len(own)} pieces, "
              f"{os.path.getsize(LINES) // 1024} KB")
    if cl:
        st.update(class_stats(cl))
    with open(STATS, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, separators=(",", ":"))
    print(f"today {st['day']}: {st['passes']} passes in {st['slots_seen']}/{st['slots_day']} slots, {st['per_hour']}/h now, "
          f"speed all {st['speed_all']}, light {st['speed_light']}")
    counts = {s: sum(1 for p in out if p["s"] == s) for s in STATUS}
    print(f"{len(out)} places, slot {res['slot']}: {counts}, {os.path.getsize(OUT) // 1024} KB")


if __name__ == "__main__":
    sys.exit(main())
