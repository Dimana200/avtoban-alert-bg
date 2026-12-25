#!/usr/bin/env python3
"""Measured temperatures on the roads -> site/roadtemp.json (every run, the source is new every 15 minutes).
Source: БГ ТОЛ (Национално тол управление), "Метеорологични данни от пътната мрежа" (bgtoll.bg/otvoreni-danni, open data,
CC BY 4.0): about 100 stations on the toll cameras with the temperature of the air and of the road surface, humidity and wind.
- "surface" is exactly 0 at the stations without a sensor in the road (25.12: 37 of 103, also with the air at 7 °C): that is
  "not measured", never "0 °C" - a false ice warning otherwise. The map then shows the air and says so.
- wind is in km/h (so says the source's own map, bgtoll.bg/mto); "time" is UTC.
- a station silent for more than MAX_AGE hours is left out: an old temperature is not "now"."""
import json, os, sys
from datetime import datetime, timezone
from common import http

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "roadtemp.json")
URL = "https://bgtoll.bg/index.php/mto/data"
MAX_AGE = 2


def num(v, lo, hi):
    """the number when it is one and possible, else None"""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi else None


def convert(rows, now):
    out = []
    for r in rows:
        lat, lon, air = num(r.get("lat"), 41, 44.5), num(r.get("lon"), 22, 29), num(r.get("air"), -45, 55)
        try:
            at = datetime.strptime(r.get("time") or "", "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        if lat is None or lon is None or not -900 <= (now - at).total_seconds() <= MAX_AGE * 3600:
            continue
        sur = num(r.get("surface"), -45, 80)
        if sur == 0:
            sur = None
        if air is None and sur is None:
            continue
        p = {"id": r.get("station_id"), "n": " ".join(str(r.get("name") or "").split()), "lat": round(lat, 5), "lon": round(lon, 5), "at": int(at.timestamp())}
        for k, v in (("s", sur), ("a", air)):
            if v is not None:
                p[k] = round(v, 1) + 0.0            # + 0.0: no "-0.0"
        h, w = num(r.get("humidity"), 1, 101), num(r.get("wind"), 0, 250)
        if h is not None:
            p["h"] = min(100, round(h))
        if w is not None:
            p["w"] = round(w)
        out.append(p)
    return sorted(out, key=lambda p: str(p["id"]))


def main():
    rows = json.loads(http(URL, timeout=60, tries=2, raw=True).decode("utf-8-sig"))      # the file starts with a BOM
    now = datetime.now(timezone.utc)
    pts = convert(rows, now)
    if not pts:
        sys.exit("no station with a fresh temperature")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "source": "БГ ТОЛ (bgtoll.bg), CC BY 4.0", "points": pts}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(rows)} stations, {len(pts)} fresh, {sum('s' in p for p in pts)} with the road surface, "
          f"{sum(p.get('s', 99) <= 0 for p in pts)} surfaces at or below 0")


if __name__ == "__main__":
    main()
