#!/usr/bin/env python3
"""ECMWF open data (the IFS weather model, 0.1 degree, 3-hour steps) at our points.

22.12 (Anima): the weather comes straight from ECMWF. The app has a paid subscription, and these data may be used
commercially: CC BY 4.0, https://www.ecmwf.int/en/forecasts/datasets/open-data ; the credit is on the site.
Read from Google Cloud's public copy, with Amazon's as the reserve. A new run comes 4 times a day, so the values at our
points are kept in .last/ecmwf.json (the Actions cache) and only a NEW run is downloaded.

windows(points) -> [Window], one per 3 hours, oldest first, from the start of today (Sofia) to the end of the 4th day.
Every window is from the newest run that covers it; the hours that already passed keep the run they came from."""
import hashlib, json, os, time, urllib.error, urllib.request
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import common  # noqa: F401 - IPv4 only (GitHub runners)

SOFIA = ZoneInfo("Europe/Sofia")
HOSTS = ("https://storage.googleapis.com/ecmwf-open-data", "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com")
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".last", "ecmwf.json")
HEIGHTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "point_elev.json")   # made once by build_heights.py
DAYS = 4
MAX_AGE_H = 30                                   # an older run is not a forecast any more: fail, never "no danger"
PARAMS = ("2t", "mn2t3", "mx2t3", "10fg", "tp", "sf", "tprate", "ptype", "tcc")
ALIAS = {"10fg3": "10fg"}                        # the same field has another name in the later steps
FREEZING = (3, 12)                               # WMO precipitation type: freezing rain, freezing drizzle

# start, end: UTC. Lists have one value per point: t (at the end, deg C), tmin, tmax (deg C), gust (km/h),
# rain (all precipitation, mm), snow (cm), rate (mm/h, the larger of the average and the one at the end),
# freezing (True/False), cloud (0..100)
Window = namedtuple("Window", "start end run t tmin tmax gust rain snow rate freezing cloud")


def _get(path, rng=None, tries=4):
    err = None
    for i in range(tries):
        for host in HOSTS:
            req = urllib.request.Request(f"{host}/{path}", headers={"User-Agent": common.UA, **({"Range": f"bytes={rng[0]}-{rng[1]}"} if rng else {})})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    b = r.read()
                if rng and len(b) != rng[1] - rng[0] + 1:
                    raise OSError(f"{len(b)} bytes instead of {rng[1] - rng[0] + 1}")
                return b
            except urllib.error.HTTPError as e:
                if e.code == 404 and host == HOSTS[0] and not rng:
                    return None                  # not published (yet)
                err = e
            except OSError as e:
                err = e
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"ECMWF {path}: {err}")


def _name(run, step):
    return f"{run:%Y%m%d}/{run:%H}z/ifs/0p1/oper/{run:%Y%m%d%H}0000-{step}h-oper-fc-sfc"


def _index(run, step):
    b = _get(_name(run, step) + ".index")
    if b is None:
        return None
    out = {}
    for line in b.splitlines():
        r = json.loads(line)
        if r.get("levtype") == "sfc":
            out[ALIAS.get(r["param"], r["param"])] = (r["_offset"], r["_offset"] + r["_length"] - 1)
    return out


def _field(run, step, rng):
    """One global field -> (2-D array, north to south; first latitude, first longitude, step in degrees)."""
    import eccodes
    h = eccodes.codes_new_from_message(_get(_name(run, step) + ".grib2", rng))
    try:
        g = lambda k: eccodes.codes_get(h, k)    # noqa: E731
        if g("gridType") != "regular_ll" or g("jScansPositively") or g("iScansNegatively"):
            raise RuntimeError("ECMWF: the grid changed")
        a = eccodes.codes_get_values(h).reshape(g("Nj"), g("Ni"))
        return a, g("latitudeOfFirstGridPointInDegrees"), g("longitudeOfFirstGridPointInDegrees"), g("iDirectionIncrementInDegrees")
    finally:
        eccodes.codes_release(h)


def _heights(points):
    """Real height (m) of each point, Copernicus DEM; None for a point that is not in the file (then nothing is corrected)."""
    try:
        h = json.load(open(HEIGHTS, encoding="utf-8"))
    except (OSError, ValueError):
        h = {}
    near = [(*map(float, k.split(",")), v) for k, v in h.items()]      # munis.json is rebuilt and a centre may move by ~100 m

    def nearest(lat, lon):
        d, v = min(((abs(a - lat) + abs(o - lon), v) for a, o, v in near), default=(1, None))
        return v if d < 0.01 else None
    out = [h[k] if (k := f"{lat},{lon}") in h else nearest(lat, lon) for lat, lon in points]
    if None in out:
        print(f"ECMWF: {out.count(None)} of {len(out)} points without a height", flush=True)
    return out


def _cells(points, run):
    """[row, column, correction of the temperature] of each point. The nearest LAND cell of the model (at the coast the
    nearest may be sea, warmer in winter and windier than the road); in the mountains, when its height is more than
    150 m off, the cell around it with the closest height (22.12: Sandanski lies at 266 m, its nearest cell at 578 m).
    What is left of the difference: 0.65 degrees per 100 m."""
    idx = _index(run, 0)
    land, la0, lo0, d = _field(run, 0, idx["lsm"])
    high = _field(run, 0, idx["z"])[0] / 9.80665
    ny, nx = land.shape
    out = []
    for (lat, lon), h in zip(points, _heights(points)):
        y, x = (la0 - lat) / d, ((lon - lo0) % 360) / d
        near = sorted((((y - j) ** 2 + ((x - i) * 0.73) ** 2, j, i % nx) for j in range(round(y) - 1, round(y) + 2) for i in range(round(x) - 1, round(x) + 2)
                       if 0 <= j < ny))
        near = [n for n in near if land[n[1], n[2]] >= 0.5] or near[:1]
        best = near[0]
        if h is not None and abs(high[best[1], best[2]] - h) > 150:
            best = min(near, key=lambda n: abs(high[n[1], n[2]] - h))
        out.append([best[1], best[2], 0 if h is None else round((float(high[best[1], best[2]]) - h) * 0.0065, 2)])
    return out


def _sample(run, step, cells):
    """{param: [value at each point]} of one step."""
    idx = _index(run, step)
    if idx is None or any(p not in idx for p in PARAMS):
        raise RuntimeError(f"ECMWF run {run:%d.%m %H}z, hour {step}: missing {[p for p in PARAMS if not idx or p not in idx]}")
    out = {}
    for p in PARAMS:
        a = _field(run, step, idx[p])[0]
        out[p] = [float(a[j, i]) + (dt if p in ("2t", "mn2t3", "mx2t3") else 0) for j, i, dt in cells]
    return out


def _newest(now, last_end):
    """The newest run whose files are all there, up to last_end."""
    r = now.replace(hour=now.hour // 6 * 6, minute=0, second=0, microsecond=0)
    while now - r <= timedelta(hours=MAX_AGE_H):
        step = int((last_end - r).total_seconds() // 3600)
        if step <= 144 and _index(r, step) is not None:
            return r
        r -= timedelta(hours=6)
    raise RuntimeError(f"no ECMWF run of the last {MAX_AGE_H} hours")


def _download(run, ends, cells):
    """{end: values} of the 3-hour windows of one run; ends are all after the run, 3 hours apart."""
    steps = list(range(3, int((ends[-1] - run).total_seconds() // 3600) + 1, 3))
    first = int((ends[0] - run).total_seconds() // 3600)
    steps = [s for s in steps if s >= first - 3]
    with ThreadPoolExecutor(6) as ex:
        got = dict(zip(steps, ex.map(lambda s: _sample(run, s, cells), steps)))
    out = {}
    for s in steps:
        if s < first:
            continue
        v, before = got[s], got.get(s - 3)
        if before is None and s > 3:
            raise RuntimeError("ECMWF: a step is missing")
        # tp and sf are sums from the start of the run (metres of water)
        part = lambda p: [max(0.0, x - (before[p][k] if before else 0)) * 1000 for k, x in enumerate(v[p])]    # noqa: E731
        rain, snow = part("tp"), part("sf")
        cloud = [c * 100 if max(v["tcc"]) <= 1.01 else c for c in v["tcc"]]
        rate = [max(r / 3, q * 3600) for r, q in zip(rain, v["tprate"])]
        out[run + timedelta(hours=s)] = {
            "t": [round(x - 273.15, 1) for x in v["2t"]], "tmin": [round(x - 273.15, 1) for x in v["mn2t3"]], "tmax": [round(x - 273.15, 1) for x in v["mx2t3"]],
            "gust": [round(x * 3.6, 1) for x in v["10fg"]], "rain": [round(x, 2) for x in rain], "snow": [round(x * 0.7, 2) for x in snow],   # 1 mm of water ~ 0.7 cm of snow
            "rate": [round(x, 2) for x in rate], "freezing": [round(p) in FREEZING and q * 3600 >= 0.1 for p, q in zip(v["ptype"], v["tprate"])],
            "cloud": [round(c) for c in cloud]}
    return out


def windows(points, now=None):
    now = now or datetime.now(timezone.utc)
    day0 = datetime.combine(now.astimezone(SOFIA).date(), datetime.min.time(), SOFIA)
    first = day0.astimezone(timezone.utc)
    last = datetime.combine(day0.date() + timedelta(days=DAYS), datetime.min.time(), SOFIA).astimezone(timezone.utc)
    end = first.replace(hour=first.hour // 3 * 3) + timedelta(hours=3)
    ends = []
    while end - timedelta(hours=3) < last:
        ends.append(end)
        end += timedelta(hours=3)
    sig = hashlib.sha1(json.dumps([2, DAYS, points]).encode()).hexdigest()
    iso = lambda d: d.strftime("%Y-%m-%dT%H")                                # noqa: E731
    old = lambda s: datetime.strptime(s, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)   # noqa: E731
    cache = {}
    try:
        cache = json.load(open(CACHE, encoding="utf-8"))
        if cache.get("sig") != sig:
            cache = {}
    except (OSError, ValueError):
        pass
    win = {k: v for k, v in cache.get("win", {}).items() if old(k) in ends}
    try:
        newest = _newest(now, ends[-1])
        jobs = {}                                # run -> the windows to take from it
        for e in ends:
            r = newest
            while r >= e:
                r -= timedelta(hours=6)
            if iso(e) not in win or old(win[iso(e)]["run"]) < r:
                jobs.setdefault(r, []).append(e)
        if jobs:
            cells = cache.get("cells") or _cells(points, newest)
            for r, es in sorted(jobs.items()):
                for e, v in _download(r, es, cells).items():
                    win[iso(e)] = {"run": iso(r), **v}
                print(f"ECMWF run {r:%d.%m %H}z: {len(es)} three-hour windows", flush=True)
            cache = {"sig": sig, "cells": cells, "win": win}
            os.makedirs(os.path.dirname(CACHE), exist_ok=True)
            with open(CACHE + ".tmp", "w", encoding="utf-8") as f:
                json.dump(cache, f, separators=(",", ":"))
            os.replace(CACHE + ".tmp", CACHE)
    except (RuntimeError, OSError, KeyError) as e:
        # the service is down: the kept run is good while it is fresh and covers every window
        ahead = [old(win[iso(x)]["run"]) for x in ends if x > now and iso(x) in win]
        if any(iso(x) not in win for x in ends) or now - min(ahead) > timedelta(hours=MAX_AGE_H):
            raise RuntimeError(f"no fresh ECMWF forecast: {e}") from e
        print(f"ECMWF: {e}; the kept forecast is used", flush=True)
    return [Window(e - timedelta(hours=3), e, *(w[k] for k in Window._fields[2:])) for e in ends for w in [win[iso(e)]]]


def all_points():
    """Every point the site needs, in one list (one download for all): the road cells, then the municipality centres."""
    site = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
    roads = json.load(open(os.path.join(site, "roads.json"), encoding="utf-8"))["points"]
    munis = json.load(open(os.path.join(site, "munis.json"), encoding="utf-8"))
    return [[p["lat"], p["lon"]] for p in roads] + [m["c"] for m in munis], roads, munis
