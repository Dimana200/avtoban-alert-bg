#!/usr/bin/env python3
"""Official NIMH forecast by towns (weather.bg "Прогноза по градове" + the sea resorts): lowest/highest temperature
and the weather for 4 days -> site/nimh_forecast.json, for „Моят район“ (5.12.2026, Anima: today/tomorrow in the list,
"Прогноза за 4 дни" behind a button). Source: НИМХ, https://weather.bg (content © НИМХ, cited in the app).
The mountain table is left out: its points are peaks and resorts at altitude, not the towns below.
The columns are found by their content (dates, "min / max", words), not by position."""
import html, json, os, re, sys
from datetime import datetime
from zoneinfo import ZoneInfo
from common import http

URL = "https://weather.bg/index.php?koiFail=tablitsi&lng=0"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "nimh_forecast.json")
# town on the page -> (lat, lon); "София област" and the mountain points are not towns, so not here
TOWNS = {
    "София": (42.70, 23.32), "Видин": (43.99, 22.88), "Враца": (43.21, 23.55), "Монтана": (43.41, 23.23),
    "Плевен": (43.42, 24.61), "В. Търново": (43.08, 25.63), "Русе": (43.85, 25.96), "Шумен": (43.27, 26.92),
    "Силистра": (44.12, 27.26), "Варна": (43.21, 27.91), "Бургас": (42.50, 27.47), "Сливен": (42.68, 26.32),
    "Ст. Загора": (42.43, 25.64), "Пловдив": (42.14, 24.75), "Кърджали": (41.65, 25.37), "Благоевград": (42.02, 23.09),
    "Сандански": (41.57, 23.28), "Хасково": (41.93, 25.56), "Ловеч": (43.14, 24.72), "Габрово": (42.87, 25.32),
    "Търговище": (43.25, 26.57), "Разград": (43.53, 26.52), "Добрич": (43.57, 27.83), "Ямбол": (42.48, 26.50),
    "Пазарджик": (42.19, 24.33), "Смолян": (41.58, 24.70), "Кюстендил": (42.28, 22.69), "Перник": (42.60, 23.03),
    "н. Шабла": (43.54, 28.53), "н. Калиакра": (43.36, 28.47), "н. Емине": (42.70, 27.90), "Ахтопол": (42.10, 27.94),
}


def text(cell):
    alts = " ".join(re.findall(r'(?:alt|title)=["\']([^"\']*)["\']', cell))
    t = re.sub(r"<[^>]+>", " ", cell)
    return re.sub(r"\s+", " ", html.unescape(t + (" " + alts if not re.search(r"[а-яА-Я]{3}", html.unescape(t)) else ""))).replace("−", "-").strip()


def parse(page):
    """-> {town: [[YYYY-MM-DD, min, max, weather], ...]}"""
    out = {}
    for tab in re.split(r"<table", page, flags=re.I)[1:]:
        rows = [[text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S | re.I)]
                for r in re.findall(r"<tr[^>]*>(.*?)</tr>", tab, re.S | re.I)]
        dates = [c for r in rows[:3] for c in r if re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", c)]
        if not dates:
            continue
        for r in rows:
            if not r or r[0] not in TOWNS or r[0] in out:
                continue
            days = []
            for c in r[1:]:
                m = re.fullmatch(r"(-?\d{1,2})\s*/\s*(-?\d{1,2})", c)
                if m:
                    days.append([None, int(m.group(1)), int(m.group(2)), ""])
                elif days and not days[-1][3] and re.search(r"[а-яА-Я]{3}", c):
                    days[-1][3] = c[0].lower() + c[1:] if c else c
            for d, day in zip(dates, days):
                day[0] = datetime.strptime(d, "%d.%m.%Y").strftime("%Y-%m-%d")
            days = [d for d in days if d[0]]
            if days:
                out[r[0]] = days
    return out


def main():
    page = http(URL, timeout=60, raw=True, tries=2).decode("utf-8", "replace")
    towns = parse(page)
    print(f"NIMH forecast: {len(towns)} towns; " + "; ".join(f"{k}: {v[0][1]}/{v[0][2]} {v[0][3]}" for k, v in list(towns.items())[:6]), flush=True)
    if len(towns) < 8:
        raise RuntimeError(f"NIMH forecast for only {len(towns)} towns: the page changed?")
    json.dump({"source": "НИМХ (weather.bg, Прогноза по градове)",
               "updated": datetime.now(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "towns": [{"n": n, "lat": TOWNS[n][0], "lon": TOWNS[n][1], "days": d} for n, d in towns.items()]},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
