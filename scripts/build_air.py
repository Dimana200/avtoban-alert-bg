#!/usr/bin/env python3
"""Weather and air quality for every municipality -> site/air.json.

"w": weather for every municipality centre, from ECMWF open data (CC BY 4.0, see ifs.py):
     {"t": temperature now, "d": [[date, min, max, WMO code, precipitation mm, snow cm, gust km/h, fog], ...] for 4 days}.
     A model, not a station. The model has no fog and no thunderstorms: "fog" is null, and the code is never 45/48/95/96/99.
"m": air quality (see build_cams.py) together with the same "t" and "d": the apps up to 1.126 read only this one, and they
     read a missing index as 0 = "добро". So a municipality without a real air index is NOT in "m"."""
import json, os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import build_cams, ifs

# Until 22.12 munis.json had no region for the municipalities of these eight ("|чирпан", now "SZR|чирпан"). The apps keep
# munis.json for 30 days and the chosen places for good, so the old key must work too.
NO_REGION = ("HKV", "KNL", "MON", "PVN", "SZR", "VID", "VRC", "VTR")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "air.json")


def code(rain, snow, freezing, cloud):
    """WMO weather code of the day: the worst that the model says."""
    if freezing:
        return 66
    if snow >= 0.5:
        return 71 if snow < 3 else 73 if snow < 10 else 75
    if rain >= 0.5:
        return 61 if rain < 5 else 63 if rain < 20 else 65
    return 0 if cloud < 12 else 1 if cloud < 35 else 2 if cloud < 75 else 3


def weather(now=None):
    now = now or datetime.now(timezone.utc)
    pts, roads, munis = ifs.all_points()
    wins = ifs.windows(pts, now)
    days = defaultdict(list)                      # a window belongs to the day of its middle (Sofia time)
    for w in wins:
        days[(w.start + timedelta(minutes=90)).astimezone(ifs.SOFIA).date().isoformat()].append(w)
    first = now.astimezone(ifs.SOFIA).date()
    dates = [(first + timedelta(days=i)).isoformat() for i in range(ifs.DAYS)]
    out = {}
    for k, m in enumerate(munis, len(roads)):
        a = [w for w in wins if w.end <= now][-1:] + [w for w in wins if w.end > now][:1]
        if len(a) == 2:
            f = (now - a[0].end) / (a[1].end - a[0].end)
            t = a[0].t[k] * (1 - f) + a[1].t[k] * f
        else:
            t = a[0].t[k]
        d = []
        for date in dates:
            ws = days[date]
            light = [w for w in ws if 7 <= (w.start + timedelta(minutes=90)).astimezone(ifs.SOFIA).hour < 20]
            rain, snow = sum(w.rain[k] for w in ws), sum(w.snow[k] for w in ws)
            d.append([date, round(min(w.tmin[k] for w in ws)), round(max(w.tmax[k] for w in ws)),
                      code(rain, snow, any(w.freezing[k] for w in ws), sum(w.cloud[k] for w in light) / len(light)),
                      round(rain, 1), round(snow, 1), round(max(w.gust[k] for w in ws)), None])
        out[m["r"] + "|" + m["n"]] = {"t": round(t), "d": d}
    return out, max(w.run for w in wins)


def old_keys(d):
    """The same values under the old keys as well, for a name that only one municipality has."""
    names = [k.split("|")[1] for k in d]
    return {**d, **{"|" + k.split("|")[1]: v for k, v in d.items()
                    if k.split("|")[0] in NO_REGION and names.count(k.split("|")[1]) == 1}}


def main():
    w, run = weather()
    try:
        air, src = build_cams.index()
    except Exception as e:  # noqa: BLE001 - no air quality must not stop the weather
        print(f"air quality skipped: {e}", flush=True)
        air, src = {}, None
    out = {"source": "ECMWF" + (" / Copernicus CAMS" if air else ""), "run": run,
           "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "m": old_keys({k: {**a, **w[k]} for k, a in air.items() if k in w}), "w": old_keys(w)}
    if src:
        out["air"] = src                          # the CAMS run the index is from
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"weather for {len(w)} municipalities (ECMWF run {run}); air quality for {len(air)}")


if __name__ == "__main__":
    main()
