#!/usr/bin/env python3
"""Compare the ECMWF forecast the map uses with real measurements in Bulgaria: the NIMH stations now (temperature, wind)
and the airports (METAR) since midnight (temperature, gusts). Prints a report; changes nothing."""
import re, statistics, urllib.parse
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import ecmwf, nimh
from common import http

AIRPORTS = {"LBSF": ("летище София", 42.695, 23.406), "LBPD": ("летище Пловдив", 42.068, 24.851), "LBBG": ("летище Бургас", 42.570, 27.515),
            "LBWN": ("летище Варна", 43.232, 27.825), "LBGO": ("летище Горна Оряховица", 43.152, 25.713)}


def at(wins, k, t):
    """The model temperature of point k at the time t."""
    for w in wins:
        if w.start <= t <= w.end:
            prev = next((p.t[k] for p in wins if p.end == w.start), None)
            f = (t - w.start) / (w.end - w.start)
            return w.t[k] if prev is None else prev * (1 - f) + w.t[k] * f
    return None


def report(name, diff):
    if diff:
        print(f"== {name}: {len(diff)} pairs; mean error {statistics.mean(diff):+.1f}; mean absolute {statistics.mean(map(abs, diff)):.1f}; "
              f"within 2: {round(100 * sum(abs(d) <= 2 for d in diff) / len(diff))}%; worst {max(diff, key=abs):+.1f}")


def main():
    ecmwf.CACHE += ".validate"                    # other points: do not touch the map's own copy
    st = list(nimh.STATIONS.items())
    pts = [list(v) for _, v in st] + [[a[1], a[2]] for a in AIRPORTS.values()]
    now = datetime.now(timezone.utc)
    wins = ecmwf.windows(pts, now)
    diff = []
    obs = nimh.fetch()
    for k, (name, _) in enumerate(st):
        o = obs.get(name)
        if not o or o.get("t") is None or not str(o["hour"]).isdigit():
            continue
        t = datetime.strptime(f"{o['date']} {int(o['hour']):02d}", "%d.%m.%Y %H").replace(tzinfo=ZoneInfo("Europe/Sofia"))
        m = at(wins, k, t)
        if m is None or now - t > timedelta(hours=4):
            continue
        diff.append(m - o["t"])
        print(f"{name}: {o['hour']} h, measured {o['t']} °C, ECMWF {m:.1f}; measured wind {o['wind_ms']} m/s, {o['phen']}")
    report("NIMH stations, temperature °C", diff)
    js = http("https://aviationweather.gov/api/data/metar?" + urllib.parse.urlencode({"ids": ",".join(AIRPORTS), "hours": 20, "format": "json"}), timeout=60)
    dt, strong = [], []
    for m in js:
        raw, k = m.get("rawOb", ""), len(st) + list(AIRPORTS).index(m["icaoId"])
        z, tt = re.search(r"\b(\d{2})(\d{2})(\d{2})Z\b", raw), re.search(r"\b(M?\d{2})/(M?\d{2})\b", raw)
        if not z or not tt:
            continue
        t = now.replace(hour=int(z[2]), minute=int(z[3]), second=0, microsecond=0)
        t -= timedelta(days=(t.day - int(z[1])) % 31)
        x = at(wins, k, t)
        if x is not None:
            dt.append(x - int(tt[1].replace("M", "-")))
        g = re.search(r"\b\d{5}G(\d{2})KT\b", raw)
        w = next((w for w in wins if w.start <= t <= w.end), None)
        if g and w:
            strong.append(w.gust[k] - int(g[1]) * 1.852)
    report("airports, temperature °C", dt)
    report("airports, gusts when reported, km/h", strong)


if __name__ == "__main__":
    main()
