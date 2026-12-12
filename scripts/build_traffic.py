#!/usr/bin/env python3
"""Live traffic on the toll roads -> site/traffic.json (every run, the source is new every 15 minutes).
Source: БГ ТОЛ (Национално тол управление), the public feed of bgtoll.bg (schema traffic_speed.v1): for every toll
camera point and direction the 15-minute average speed, the usual speed at that hour, vehicles in 15 minutes and a status
(normal / busy / slowdown / likely_congestion / unknown). The two directions of one place stand on the same spot, so the
map shows one dot per place (the status of the place from the feed) and the popup lists both directions."""
import json, os, sys
from datetime import datetime, timezone
from common import http

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "traffic.json")
URL = "https://bgtoll.bg/traffic_passes/?feed=speed&_tsv=20260930-testv3-speed"
STATUS = ("normal", "busy", "slowdown", "likely_congestion", "unknown")
SEV = {"unknown": -1, "normal": 0, "busy": 1, "slowdown": 2, "likely_congestion": 3}


def num(v, nd=1):
    return round(v, nd) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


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
    counts = {s: sum(1 for p in out if p["s"] == s) for s in STATUS}
    print(f"{len(out)} places, slot {res['slot']}: {counts}, {os.path.getsize(OUT) // 1024} KB")


if __name__ == "__main__":
    sys.exit(main())
