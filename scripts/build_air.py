#!/usr/bin/env python3
"""Air quality for every municipality -> site/air.json (every 3 hours).
Source: Copernicus Atmosphere Monitoring Service (CAMS) European air quality forecast, via Open-Meteo (CC BY 4.0).
This is a model (forecast) for the municipality centre, not a measurement at a station.
European Air Quality Index (EEA): 0-20 good, 20-40 fair, 40-60 moderate, 60-80 poor, 80-100 very poor, >100 extremely poor.
Field "t": air temperature at 2 m (deg C, rounded) for the municipality centre, Open-Meteo weather model (CC BY 4.0),
also a model value, not a station. Added for 1.69; older apps (1.59) read only aqi/max24 and ignore it.
If the temperature request fails, the air quality is still written, just without "t"."""
import json, os
from datetime import datetime, timezone
from common import http

HERE = os.path.dirname(os.path.abspath(__file__))
MUNIS = os.path.join(HERE, "..", "site", "munis.json")
OUT = os.path.join(HERE, "..", "site", "air.json")


def temps(part):
    """Current model temperature for each municipality of the batch, or Nones if the weather service fails.
    5.12 (Anima): also the lowest/highest of today and tomorrow (daily min/max), returned as (t, [min0, min1], [max0, max1], [day0, day1])."""
    try:
        js = http("https://api.open-meteo.com/v1/forecast?latitude=" + ",".join(str(m["c"][0]) for m in part)
                  + "&longitude=" + ",".join(str(m["c"][1]) for m in part)
                  + "&current=temperature_2m&daily=temperature_2m_min,temperature_2m_max," + DAILY + "&hourly=weather_code"
                  + "&forecast_days=4&timezone=Europe%2FSofia", timeout=120)   # 4 days: also for „Четиридневна прогноза“
    except RuntimeError as e:
        print(f"temperature skipped: {e}", flush=True)
        return [(None, None, None, None, None)] * len(part)
    if isinstance(js, dict):
        js = [js]
    out = [((r.get("current") or {}).get("temperature_2m"), (r.get("daily") or {}).get("temperature_2m_min"),
            (r.get("daily") or {}).get("temperature_2m_max"), (r.get("daily") or {}).get("time"), extra(r)) for r in js]
    return (out + [(None, None, None, None, None)] * len(part))[:len(part)]


# 5.12 (Anima): "it matters whether it will rain or snow, hail, wind, fog": per day the most severe WMO weather code,
# precipitation (mm), snow (cm), strongest gust (km/h), and fog (1 when any hour of the day has code 45/48)
DAILY = "weather_code,precipitation_sum,snowfall_sum,wind_gusts_10m_max"


def extra(r):
    d, h = r.get("daily") or {}, r.get("hourly") or {}
    fog = {t[:10] for t, c in zip(h.get("time", []), h.get("weather_code", [])) if c in (45, 48)}
    out = []
    for i, day in enumerate(d.get("time", [])):
        def v(k, nd=0):
            a = d.get(k) or []
            x = a[i] if i < len(a) else None
            return None if x is None else round(x, nd) if nd else round(x)
        out.append([v("weather_code"), v("precipitation_sum", 1), v("snowfall_sum", 1), v("wind_gusts_10m_max"), 1 if day in fog else 0])
    return out


def main():
    munis = json.load(open(MUNIS, encoding="utf-8"))
    out = {}
    for i in range(0, len(munis), 50):
        part = munis[i:i + 50]
        url = ("https://air-quality-api.open-meteo.com/v1/air-quality?latitude=" + ",".join(str(m["c"][0]) for m in part)
               + "&longitude=" + ",".join(str(m["c"][1]) for m in part)
               + "&current=european_aqi,pm10,pm2_5&hourly=european_aqi&forecast_days=2&timezone=Europe%2FSofia")
        js = http(url, timeout=120)
        if isinstance(js, dict):
            js = [js]
        tt = temps(part)
        for m, r, t in zip(part, js, tt):
            cur, hr = r.get("current", {}), r.get("hourly", {})
            now = cur.get("time", "")
            nxt = [v for t, v in zip(hr.get("time", []), hr.get("european_aqi", [])) if v is not None and t >= now][:24]
            if cur.get("european_aqi") is None:
                continue
            out[m["r"] + "|" + m["n"]] = {"aqi": round(cur["european_aqi"]), "pm10": cur.get("pm10"), "pm25": cur.get("pm2_5"),
                                          "max24": round(max(nxt)) if nxt else None}
            t, tmin, tmax, days, ex = t
            if t is not None:
                out[m["r"] + "|" + m["n"]]["t"] = round(t)
            # 5.12: today/tomorrow forecast, as [[date, min, max], ...]; older apps ignore the field
            if tmin and tmax and days and all(v is not None for v in tmin + tmax):
                # [date, min, max, WMO code, precipitation mm, snow cm, gust km/h, fog 0/1]; older apps read only the first three
                out[m["r"] + "|" + m["n"]]["d"] = [[d, round(lo), round(hi)] + (ex[i] if ex and i < len(ex) else [])
                                                   for i, (d, lo, hi) in enumerate(zip(days, tmin, tmax))]
    if len(out) < 100:
        raise RuntimeError(f"air quality for only {len(out)} municipalities")
    json.dump({"source": "Copernicus CAMS / Open-Meteo", "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "m": out},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    worst = sorted(out.items(), key=lambda kv: -kv[1]["aqi"])[:5]
    print(f"air quality: {len(out)} municipalities; worst now {[(k, v['aqi']) for k, v in worst]}; "
          f"temperature for {sum(1 for v in out.values() if 't' in v)}")


if __name__ == "__main__":
    main()
