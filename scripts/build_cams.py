#!/usr/bin/env python3
"""European Air Quality Index for every municipality, from Copernicus itself (CAMS European air quality forecast,
ensemble of 11 models, 0.1 degree, CC BY: https://ads.atmosphere.copernicus.eu/datasets/cams-europe-air-quality-forecasts).

Needs a free account there: its personal token is the repository secret ADS_KEY (and the licence of the dataset is
accepted once, on its page). Without the secret there is no air quality: nothing is shown, never an old or made-up index.
A new run comes once a day (00 UTC, ready about 08-10 UTC). The values at our points are kept in .last/cams.json."""
import json, os, signal, tempfile, zipfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", ".last", "cams.json")
MUNIS = os.path.join(HERE, "..", "site", "munis.json")
SET = "cams-europe-air-quality-forecasts"
READY = timedelta(hours=10, minutes=30)          # after 00 UTC
WAIT = 240                                       # s for both downloads: cdsapi alone would retry for hours and stop the map
# European Air Quality Index: upper limits (µg/m³) of the bands 20, 40, 60, 80, 100. PM: mean of the last 24 hours.
BANDS = {"pm2p5": (10, 20, 25, 50, 75), "pm10": (20, 40, 50, 100, 150), "no2": (40, 90, 120, 230, 340),
         "o3": (50, 100, 130, 240, 380), "so2": (100, 200, 350, 500, 750)}
NAMES = {"pm2p5": "particulate_matter_2.5um", "pm10": "particulate_matter_10um", "no2": "nitrogen_dioxide", "o3": "ozone",
         "so2": "sulphur_dioxide"}


def sub_index(gas, v):
    lo = 0
    for i, hi in enumerate(BANDS[gas]):
        if v <= hi:
            return 20 * (i + (v - lo) / (hi - lo))
        lo = hi
    return 100 + 20 * (v - lo) / (BANDS[gas][4] - BANDS[gas][3])


def aqi(hours, now):
    """hours: {datetime: {gas: value}} of one place, every 3 hours; the index at `now`, None when a part is missing."""
    day = [h for t, h in hours.items() if now - timedelta(hours=24) < t <= now]
    if len(day) < 8:
        return None
    last = hours[max(t for t in hours if t <= now)]
    return max(sub_index(g, sum(h[g] for h in day) / len(day) if g.startswith("pm") else last[g]) for g in BANDS)


def read(path, cells):
    """netCDF of one run -> {datetime: {gas: [value at each point]}}."""
    import netCDF4
    out = {}
    with netCDF4.Dataset(path) as nc:
        lat, lon = nc.variables["latitude"][:], nc.variables["longitude"][:]
        ys = [int(abs(lat - a).argmin()) for a, _ in cells]
        xs = [int(abs((lon - o + 180) % 360 - 180).argmin()) for _, o in cells]
        if max(abs(float(lat[y]) - a) for y, (a, _) in zip(ys, cells)) > 0.11:
            raise RuntimeError("CAMS: the grid does not cover Bulgaria")
        run = datetime.strptime("".join(c for c in str(getattr(nc, "FORECAST", "")) if c.isdigit())[:8], "%Y%m%d").replace(tzinfo=timezone.utc)
        hours = [float(h) for h in nc.variables["time"][:]]
        for g in BANDS:
            name = next(v for v in nc.variables if v.lower().startswith(g))
            v = nc.variables[name][:]
            v = v.reshape(len(hours), len(lat), len(lon))
            for k, h in enumerate(hours):
                out.setdefault(run + timedelta(hours=h), {})[g] = [round(max(0.0, float(v[k, y, x])), 1) for y, x in zip(ys, xs)]
    return out


def download(day, lead):
    import cdsapi
    c = cdsapi.Client(url="https://ads.atmosphere.copernicus.eu/api", key=os.environ["ADS_KEY"], quiet=True, progress=False,
                      timeout=30, retry_max=3, sleep_max=10)
    f = os.path.join(tempfile.mkdtemp(), "cams")
    c.retrieve(SET, {"variable": list(NAMES.values()), "model": ["ensemble"], "level": ["0"], "type": ["forecast"], "date": [f"{day:%Y-%m-%d}/{day:%Y-%m-%d}"],
                     "time": ["00:00"], "leadtime_hour": [str(h) for h in range(0, lead + 1, 3)], "data_format": "netcdf_zip"}, f)
    if zipfile.is_zipfile(f):
        with zipfile.ZipFile(f) as z:
            f = z.extract(next(n for n in z.namelist() if n.endswith(".nc")), os.path.dirname(f))
    return f


def too_slow(*_):
    raise RuntimeError(f"no answer in {WAIT} s")


def index(now=None):
    """-> ({municipality: {"aqi", "pm10", "pm25", "max24"}}, the run "YYYY-MM-DD")."""
    now = now or datetime.now(timezone.utc)
    munis = json.load(open(MUNIS, encoding="utf-8"))
    day = (now - READY).replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        cache = json.load(open(CACHE, encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if cache.get("run") != f"{day:%Y-%m-%d}" or cache.get("n") != len(munis):
        if not os.environ.get("ADS_KEY"):
            print("air quality: no ADS_KEY, not shown", flush=True)
        else:
            signal.signal(signal.SIGALRM, too_slow)
            signal.alarm(WAIT)
            try:
                cells, hours = [m["c"] for m in munis], {}
                for d, lead in ((day - timedelta(days=1), 24), (day, 69)):       # yesterday's hours for the 24-hour means
                    hours.update(read(download(d, lead), cells))
                cache = {"run": f"{day:%Y-%m-%d}", "n": len(munis), "h": {t.strftime("%Y-%m-%dT%H"): v for t, v in hours.items()}}
                os.makedirs(os.path.dirname(CACHE), exist_ok=True)
                json.dump(cache, open(CACHE, "w", encoding="utf-8"), separators=(",", ":"))
            except Exception as e:  # noqa: BLE001 - yesterday's run still covers today
                print(f"CAMS: {e}; the kept run {cache.get('run')} is used", flush=True)
            finally:
                signal.alarm(0)
    hours = {datetime.strptime(t, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc): v for t, v in cache.get("h", {}).items()}
    if not hours or max(hours) < now + timedelta(hours=21) or cache.get("n") != len(munis):
        return {}, None                                                          # too old for "the next 24 hours"
    out = {}
    for k, m in enumerate(munis):
        mine = {t: {g: v[k] for g, v in h.items()} for t, h in hours.items()}
        a = aqi(mine, now)
        nxt = [aqi(mine, t) for t in mine if now < t <= now + timedelta(hours=24)]
        if a is None or not nxt or None in nxt:
            continue
        last = mine[max(t for t in mine if t <= now)]
        out[m["r"] + "|" + m["n"]] = {"aqi": round(a), "pm10": last["pm10"], "pm25": last["pm2p5"], "max24": round(max(nxt + [a]))}
    return out, cache["run"]
