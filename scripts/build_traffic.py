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
the same while the places do, so the file does not change from run to run (browsers then get "not modified")."""
import json, math, os, sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from common import http

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "traffic.json")
STATS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "traffic_stats.json")   # the live one is downloaded first
LINES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "traffic_lines.json")
ROADS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "roads.json")
SOFIA = ZoneInfo("Europe/Sofia")
URL = "https://bgtoll.bg/traffic_passes/?feed=speed&_tsv=20260930-testv3-speed"
# 12.12: the second public file of the same page: per point and direction the vehicles by class (motorbikes, cars, cars with
# trailer, 5 lorry classes over 12 t, 2 bus classes) for the last 15 minutes and the last hour, with their average speeds.
# Its speeds are in m/s: on 12.12 all 439 shared points were exactly 0.278 (= 1/3.6) of the speed file, counts equal.
DATA_URL = "https://bgtoll.bg/index.php/traffic_passes/data"
MS = 3.6
LIGHT, HEAVY = ("class1_light",), ("class3_heavy_12t", "class4_heavy_2a", "class5_heavy_3a", "class6_heavy_4a", "class7_heavy_5a")
BUS = ("class8_bus_12t", "class9_bus_heavy")
STATUS = ("normal", "busy", "slowdown", "likely_congestion", "unknown")
SEV = {"unknown": -1, "normal": 0, "busy": 1, "slowdown": 2, "likely_congestion": 3}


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


def lines(places):
    """road pieces for every place: {place id: [[[lat, lon], ...], ...]}"""
    with open(ROADS, encoding="utf-8") as f:
        segs = [s for s in json.load(f)["segments"] if s.get("k", 3) <= 2 and len(s.get("c") or []) >= 2]
    grid = {}
    for i, s in enumerate(segs):                 # a 0.05° grid (about 5 km) for the nearest road
        for la, lo in s["c"]:
            grid.setdefault((int(la * 20), int(lo * 20)), set()).add(i)
    on = {}                                      # road ref -> [(place id, lat, lon)]
    for p in places:
        gx, gy = int(p["lat"] * 20), int(p["lon"] * 20)
        near = {i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for i in grid.get((gx + dx, gy + dy), ())}
        best = min(((to_piece_m((p["lat"], p["lon"]), segs[i]["c"]), i) for i in near), default=None)
        if best and best[0] <= 300:
            on.setdefault(segs[best[1]]["r"], []).append((p["id"], p["lat"], p["lon"]))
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


def main():
    if os.environ.get("TRAFFIC_FILE"):           # a feed saved before (tests): no request to bgtoll.bg
        with open(os.environ["TRAFFIC_FILE"], encoding="utf-8") as f:
            d = json.load(f)
    else:
        d = http(URL, timeout=60, tries=2)
    if d.get("schema") != "traffic_speed.v1":
        raise SystemExit(f"unknown schema {d.get('schema')!r}: the feed changed, the live file is kept")
    pts, out = d.get("points") or {}, []
    st = stats(d)
    cl = load_classes()
    for b, bp in (d.get("base_points") or {}).items():
        dirs = []
        for scp in bp.get("direction_scps") or []:
            p = pts.get(str(scp))
            if not p:
                continue
            sts = p.get("status") if p.get("status") in STATUS else "unknown"
            # the same numbers as the popup on bgtoll.bg: speed / expected, volume against the usual, speed trend 15 min,
            # confidence of the estimate, vehicles in 15 min and (from our own last runs) in 1 hour
            dirs.append({"d": p.get("direction"), "s": sts, "v": num(p.get("current_speed_kmh")),
                         "e": num(p.get("expected_speed_kmh")), "n": p.get("count15") if isinstance(p.get("count15"), int) else None,
                         "h": nint(cl[str(scp)].get("count1Hour")) if str(scp) in cl else hour(st["recent"].get(str(scp)), p.get("measured_slot_ts")),
                         "k": kinds(cl.get(str(scp))),
                         "r": num(p.get("speed_ratio"), 2), "vr": num(p.get("volume_ratio"), 2), "t": num(p.get("trend_15m_pct"), 3),
                         "c": num(p.get("confidence"), 2), "at": p.get("source_time_ts") if isinstance(p.get("source_time_ts"), int) else None,
                         "a": num(p.get("data_age_minutes"), 0)})
        if not dirs:
            continue
        p0 = next(pts[str(s)] for s in bp["direction_scps"] if str(s) in pts)
        lat, lon = p0.get("lat"), p0.get("lon")
        if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and 41 <= lat <= 44.4 and 22 <= lon <= 29):
            continue
        bs = bp.get("status") if bp.get("status") in STATUS else max((x["s"] for x in dirs), key=lambda s: SEV[s])
        out.append({"id": b, "lat": round(lat, 5), "lon": round(lon, 5), "name": str(p0.get("name") or "")[:80], "s": bs, "dirs": dirs})
    if len(out) < 50:
        raise SystemExit(f"only {len(out)} places: something is wrong with the feed, the live file is kept")
    res = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "slot": d.get("source_latest_slot_iso"), "source": "БГ ТОЛ (bgtoll.bg)", "points": out}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"))
    try:
        ln, refs = lines(out)
        with open(LINES, "w", encoding="utf-8") as f:
            json.dump(ln, f, separators=(",", ":"), sort_keys=True)
        print(f"lines: {len(ln)} of {len(out)} places on {len(refs)} roads, {sum(len(v) for v in ln.values())} pieces, "
              f"{os.path.getsize(LINES) // 1024} KB")
    except (OSError, ValueError, KeyError) as e:  # no roads.json: the dots still work
        print("no lines:", e)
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
