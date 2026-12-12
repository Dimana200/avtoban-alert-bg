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
  The feed has no numbers for lorries, so there is no lorry speed and no share of cars and lorries."""
import json, os, sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from common import http

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "traffic.json")
STATS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "traffic_stats.json")   # the live one is downloaded first
SOFIA = ZoneInfo("Europe/Sofia")
URL = "https://bgtoll.bg/traffic_passes/?feed=speed&_tsv=20260930-testv3-speed"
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
    if old.get("day") != day:                    # a new day (or no file): start again
        old = {"day": day, "passes": 0, "last": {}, "slots": []}
    last, passes, slots = dict(old.get("last") or {}), int(old.get("passes") or 0), set(old.get("slots") or [])
    pts = d.get("points") or {}
    for scp, p in pts.items():
        ts, n = p.get("measured_slot_ts"), p.get("count15")
        if isinstance(ts, int) and isinstance(n, int) and n >= 0 and ts >= t0 and ts > int(last.get(scp, 0)):
            passes += n
            last[scp] = ts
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
            "last": last, "slots": sorted(slots)}


def main():
    if os.environ.get("TRAFFIC_FILE"):           # a feed saved before (tests): no request to bgtoll.bg
        with open(os.environ["TRAFFIC_FILE"], encoding="utf-8") as f:
            d = json.load(f)
    else:
        d = http(URL, timeout=60, tries=2)
    if d.get("schema") != "traffic_speed.v1":
        raise SystemExit(f"unknown schema {d.get('schema')!r}: the feed changed, the live file is kept")
    pts, out = d.get("points") or {}, []
    for b, bp in (d.get("base_points") or {}).items():
        dirs = []
        for scp in bp.get("direction_scps") or []:
            p = pts.get(str(scp))
            if not p:
                continue
            st = p.get("status") if p.get("status") in STATUS else "unknown"
            dirs.append({"d": p.get("direction"), "s": st, "v": num(p.get("current_speed_kmh")),
                         "e": num(p.get("expected_speed_kmh")), "n": p.get("count15") if isinstance(p.get("count15"), int) else None,
                         "a": num(p.get("data_age_minutes"), 0)})
        if not dirs:
            continue
        p0 = next(pts[str(s)] for s in bp["direction_scps"] if str(s) in pts)
        lat, lon = p0.get("lat"), p0.get("lon")
        if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and 41 <= lat <= 44.4 and 22 <= lon <= 29):
            continue
        st = bp.get("status") if bp.get("status") in STATUS else max((x["s"] for x in dirs), key=lambda s: SEV[s])
        out.append({"id": b, "lat": round(lat, 5), "lon": round(lon, 5), "name": str(p0.get("name") or "")[:80], "s": st, "dirs": dirs})
    if len(out) < 50:
        raise SystemExit(f"only {len(out)} places: something is wrong with the feed, the live file is kept")
    res = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "slot": d.get("source_latest_slot_iso"), "source": "БГ ТОЛ (bgtoll.bg)", "points": out}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"))
    st = stats(d)
    with open(STATS, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, separators=(",", ":"))
    print(f"today {st['day']}: {st['passes']} passes in {st['slots_seen']}/{st['slots_day']} slots, {st['per_hour']}/h now, "
          f"speed all {st['speed_all']}, light {st['speed_light']}")
    counts = {s: sum(1 for p in out if p["s"] == s) for s in STATUS}
    print(f"{len(out)} places, slot {res['slot']}: {counts}, {os.path.getsize(OUT) // 1024} KB")


if __name__ == "__main__":
    sys.exit(main())
