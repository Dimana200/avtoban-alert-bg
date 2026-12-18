"""АПИ (Национална точка за достъп, DATEX II v3) for the site's map: site/api.json.

The files come from OUR server (VPS 38.60.250.77, the IP АПИ approved on 16.12.2026): it downloads every stream
from АПИ each 15 minutes and serves it as <stream>.xml. GitHub's runners cannot read traffic.api.bg themselves.

This is a port of the app's reading (ApiDanger.java, 1.123: parse, valid, combine, json), so the site shows the same
events with the same names, lines and detours as the app. The browser gets one small file (api.json) instead of
the ~20-30 MB ClosedRoads.xml. ClosedRoads changes on the server only once an hour: it is downloaded again only when
the server's copy is newer than the one in the live api_closed.json (its parsed, thinned situations).

The site's map only SHOWS these events (no voice, no navigation): karta.js apiEvents2 draws them.

18.12: the app (from the next version) takes ClosedRoads from api_closed.json too (its situations, read and thinned here)
instead of the ~30 MB file from the server; api_meta.json ({"closed_lm", "closed_pub"}) tells it which copy that is.
"""
import datetime as dt
import gzip
import io
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from common import UA, km

SERVER = "https://38-60-250-77.sslip.io/"
LIVE = "https://dimana200.github.io/avtoban-alert-bg/"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
SOFIA = ZoneInfo("Europe/Sofia")
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"

# name (as in the app), set, Bulgarian title  (ApiDanger.FEEDS)
FEEDS = [
    ("Accidents", "danger", "Произшествия"),
    ("Obstructions", "danger", "Препятствия"),
    ("WeatherConditions", "danger", "Метео"),
    ("SurfaceConditions", "other", "Настилка"),
    ("MaintenanceWorks", "roadworks&c=r03", "Ремонти"),
    ("ReversibleLanes", "other", "Реверсивни ленти"),
    ("PublicEvents", "other", "Събития"),
    ("ClosedRoads", "roadworks", "Затворени пътища"),
    ("Visibility", "danger", "Намалена видимост"),
]
STREAM = {"Accidents": "Accident", "Obstructions": "Obstruction", "WeatherConditions": "Weather",
          "SurfaceConditions": "SurfaceCondition", "MaintenanceWorks": "Maintenance", "PublicEvents": "PublicEvent"}
# the server's copy is used only while it is this fresh (its download from АПИ may have stopped); as in the app
MAX_AGE_MIN = {"ClosedRoads": 150}
MAX_AGE_DEFAULT = 45


def stream(feed):
    return STREAM.get(feed, feed)


# ------------------------------------------------------------------ download

def get(url, head=False, timeout=120):
    """(body or None, Last-Modified as epoch ms or 0). Asks for gzip (the server's Caddy compresses)."""
    req = urllib.request.Request(url, method="HEAD" if head else "GET",
                                 headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        lm = r.headers.get("Last-Modified")
        at = int(parsedate_to_datetime(lm).timestamp() * 1000) if lm else 0
        if head:
            return None, at
        b = r.read()
        if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
            b = gzip.decompress(b)
        return b, at


def decode(b):
    """АПИ files have been seen saying encoding="UTF-16" while being UTF-8: decide by the bytes (as the app)."""
    b0, b1 = (b[0], b[1]) if len(b) > 1 else (0, 0)
    enc = ("utf-16-le" if (b0 == 0xFF and b1 == 0xFE) or (b0 > 0 and b1 == 0)
           else "utf-16-be" if (b0 == 0xFE and b1 == 0xFF) or (b0 == 0 and b1 > 0) else "utf-8")
    t = b.decode(enc, errors="replace").lstrip("\ufeff")
    t = re.sub(r"^\s*<\?xml[^>]*\?>", "", t)              # the declaration may name the wrong encoding
    return t.encode("utf-8")


# ------------------------------------------------------------------ parsing (ApiDanger.parse)

ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?")


def time_ms(s):
    m = ISO.search((s or "").strip())
    if not m:
        return 0
    y, mo, d, h, mi = (int(m.group(i)) for i in range(1, 6))
    sec = int(m.group(6) or 0)
    z = m.group(7)
    if z is None:
        tz = SOFIA
    elif z == "Z":
        tz = dt.timezone.utc
    else:
        zz = z.replace(":", "")
        sign = -1 if zz[0] == "-" else 1
        tz = dt.timezone(sign * dt.timedelta(hours=int(zz[1:3]), minutes=int(zz[3:5])))
    return int(dt.datetime(y, mo, d, h, mi, sec, tzinfo=tz).timestamp() * 1000)


def num(s):
    try:
        return float((s or "").strip())
    except ValueError:
        return float("nan")


def isnan(v):
    return v != v


def thin(text):
    """"lat lon lat lon ..." -> a point every ~100 m (always the first and the last)."""
    v = (text or "").split()
    if len(v) < 4:
        return None
    o, la, lo = [], 0.0, 0.0
    for i in range(0, len(v) - 1, 2):
        a, b = num(v[i]), num(v[i + 1])
        if isnan(a) or isnan(b):
            continue
        last = i + 3 >= len(v)
        if not o or last or km((la, lo), (a, b)) >= 0.1:
            o += [a, b]
            la, lo = a, b
    return o if len(o) >= 4 else None


def new_sit(sid):
    return {"id": sid, "xtype": "", "sub": "", "status": "", "text": "", "start": 0, "end": 0, "pStart": 0, "pEnd": 0,
            "lat": float("nan"), "lon": float("nan"), "weight": 0.0, "line": None, "closure": 0, "fullClose": True,
            "speed": 0, "more": [], "detour": [], "detourText": ""}


def local(tag):
    return tag.rsplit("}", 1)[-1]


def parse(data):
    """(situations, publication time ms) of a DATEX II v3 SituationPublication, or (None, 0)."""
    out, pub = [], 0
    s = None
    payload = in_comment = in_period = detour = False
    best = ""
    places = []
    rec_lat = rec_lon = float("nan")
    rec_line = None
    stack = []                                    # (tag, lang of a <value>)
    for ev, el in ET.iterparse(io.BytesIO(data), events=("start", "end")):
        tag = local(el.tag)
        if ev == "start":
            if not payload:
                payload = True
                if tag != "payload":
                    return None, 0
                continue
            if tag == "situation":
                s = new_sit(el.get("id", "")); best = ""; places = []; detour = False
            elif tag == "situationRecord":
                rec_lat = rec_lon = float("nan"); rec_line = None
                xt = el.get(XSI_TYPE)
                detour = bool(xt) and xt.endswith("ReroutingManagement")   # the detour, not the closed road (5.12)
                if not detour and s is not None and not s["xtype"]:
                    s["xtype"] = "" if xt is None else xt[xt.find(":") + 1:]
            elif tag == "generalPublicComment":
                if not detour:
                    in_comment = True
            elif tag == "validPeriod":
                in_period = True
            continue
        # end
        txt = (el.text or "").strip()
        if tag == "publicationTime":
            if s is None:
                pub = time_ms(txt)
        elif tag == "value":
            lang = el.get("lang", "")
            if s is not None and lang == "bg":
                if detour:
                    t = re.sub(r"\s+", " ", el.text or "").strip()
                    if t.startswith("Обходен маршрут") and t not in s["detourText"]:
                        s["detourText"] = t if not s["detourText"] else s["detourText"] + "; " + t
                elif in_comment and not in_period:
                    if len(txt) > len(best):
                        best = txt
        elif tag == "generalPublicComment":
            in_comment = False
        elif tag == "validPeriod":
            in_period = False
        elif tag == "posList":
            if s is not None:
                ln = thin(el.text)
                if detour:
                    if ln:
                        s["detour"].append(ln)
                elif ln:
                    if s["line"] is None or len(ln) > len(s["line"]):
                        s["line"] = ln
                    if rec_line is None or len(ln) > len(rec_line):
                        rec_line = ln
        elif tag == "situationRecord":
            if s is not None and not detour:
                if rec_line is not None:
                    places.append(rec_line)
                elif not isnan(rec_lat) and not isnan(rec_lon):
                    places.append([rec_lat, rec_lon])
            detour = False
        elif tag == "situation":
            if s is not None:
                s["text"] = re.sub(r"\s+", " ", best).strip()
                if isnan(s["lat"]) and s["line"] is not None:
                    m = (len(s["line"]) // 4) * 2
                    s["lat"], s["lon"] = s["line"][m], s["line"][m + 1]
                if not isnan(s["lat"]):
                    for pl in places:                  # records elsewhere (> 1 km) are events of their own (3.12)
                        if near(pl, [s["lat"], s["lon"]]) or (s["line"] is not None and near(pl, s["line"])):
                            continue
                        if not any(near(pl, m) for m in s["more"]):
                            s["more"].append(pl)
                    out.append(s)
            s = None
            el.clear()
        elif s is not None and not detour:
            if tag == "validityStatus":
                if not s["status"] or txt == "active":
                    s["status"] = txt
            elif tag == "overallStartTime":
                t = time_ms(txt)
                if t > 0 and (s["start"] == 0 or t < s["start"]):
                    s["start"] = t
            elif tag == "overallEndTime":
                t = time_ms(txt)
                if t > s["end"]:
                    s["end"] = t
            elif tag == "startOfPeriod":
                t = time_ms(txt)
                if t > 0 and (s["pStart"] == 0 or t < s["pStart"]):
                    s["pStart"] = t
            elif tag == "endOfPeriod":
                t = time_ms(txt)
                if t > s["pEnd"]:
                    s["pEnd"] = t
            elif tag in ("latitude", "longitude"):
                v = num(txt)
                k = "lat" if tag == "latitude" else "lon"
                if isnan(s[k]):
                    s[k] = v
                if tag == "latitude" and isnan(rec_lat):
                    rec_lat = v
                if tag == "longitude" and isnan(rec_lon):
                    rec_lon = v
            elif tag == "temporarySpeedLimit":
                v = num(txt)
                if v > 0 and (s["speed"] == 0 or v < s["speed"]):
                    s["speed"] = int(v)
            elif tag == "grossVehicleWeight":
                w = num(txt)
                if w > 0 and (s["weight"] == 0 or w < s["weight"]):
                    s["weight"] = w
            elif tag == "roadOrCarriagewayOrLaneManagementType":
                v = txt
                if v in ("roadClosed", "carriagewayClosures"):
                    s["fullClose"] = (s["fullClose"] or v == "roadClosed") if s["closure"] == 1 else v == "roadClosed"
                    s["closure"] = 1
                elif s["closure"] != 1 and v in ("laneClosures", "singleAlternateLineTraffic"):
                    s["closure"] = 2
                elif s["closure"] == 0 and v in ("narrowLanes", "contraflow", "lanesDeviated"):
                    s["closure"] = 3
                if v == "tidalFlowLaneInOperation":
                    s["sub"] = v
            elif tag in ("poorEnvironmentType", "accidentType", "environmentalObstructionType", "publicEventType",
                         "nonWeatherRelatedRoadConditionType", "infrastructureDamageType", "roadMaintenanceType"):
                if not s["sub"]:
                    s["sub"] = txt
    return out, pub


# ------------------------------------------------------------------ now: what is valid, merged (ApiDanger.combine)

def near(a, b):
    """Two places (a point [lat, lon] or a line lat, lon, lat, lon, ...) come within 1 km of each other."""
    for i in range(0, len(a) - 1, 2):
        li = i + 3 >= len(a)
        if (i // 2) % 4 != 0 and not li:
            continue
        for k in range(0, len(b) - 1, 2):
            lk = k + 3 >= len(b)
            if (k // 2) % 4 != 0 and not lk:
                continue
            if km((a[i], a[i + 1]), (b[k], b[k + 1])) <= 1.0:
                return True
    return False


def valid(s, now):
    if s["status"] in ("inactive", "suspended"):
        return False
    start, end = s["start"], s["end"]
    if 0 < end <= start and s["pEnd"] > 0:            # reversible lanes: the real dates are in validPeriod
        start, end = (s["pStart"] or start), s["pEnd"]
    if start > now:
        return False
    if 0 < end <= now:
        return False
    return not (end == 0 and s["xtype"] == "Accident" and now - start > 12 * 3600000)


def upcoming(s, now):
    if s["status"] in ("inactive", "suspended"):
        return 0
    start, end = s["start"], s["end"]
    if 0 < end <= start and s["pEnd"] > 0:
        start, end = (s["pStart"] or start), s["pEnd"]
    return start if start > now and (end == 0 or end > start) else 0


WIND = {"strongWinds", "strongGusts", "gales", "stormForceWinds", "hurricaneForceWinds", "crosswinds"}
SNOW = {"heavySnowfall", "snowfall", "blizzard", "blowingSnow", "snowDrifts"}


def kind(feed, s):
    x = s["xtype"]
    if x == "PoorEnvironmentConditions":
        if s["sub"] in WIND:
            return "Wind"
        if s["sub"] in SNOW:
            return "Snow"
        return "Fog" if s["sub"] == "visibilityReduced" else "HeavyRain" if s["sub"] == "heavyRain" else x
    if x == "RoadOrCarriagewayOrLaneManagement":
        if s["sub"] == "tidalFlowLaneInOperation" or feed == "ReversibleLanes":
            return "ReversibleLane"
        if s["closure"] == 1 and s["weight"] == 0:
            return "RoadClosed"
        if s["closure"] == 2:
            return "LaneClosed"
        if s["speed"] > 0:
            return "SpeedLimit"
        return "RoadOrCarriagewayOrLaneManagement" if s["closure"] == 3 else "Roadworks"
    return x or "Roadworks"


T_SPEED = re.compile(r"до (\d{2,3}) ?км/ч")
T_WEIGHT = re.compile(r"(?:автомобили|МПС|превозни средства|камиони) над (\d{1,2}(?:[.,]\d)?) ?(?:т\.?|тона)(?![а-яА-Я])")
T_CLOSED = re.compile(r"затворен[оа]? за (?:снегопочистване|движение)")


def from_text(it):
    t = it["text"] or ""
    if not t:
        return
    m = T_SPEED.search(t)
    if it["speed"] == 0 and m:
        it["speed"] = int(m.group(1))
    m = T_WEIGHT.search(t)
    if it["heavyT"] == 0 and m:
        it["heavyT"] = float(m.group(1).replace(",", "."))
    it["chains"] = "вериги" in t
    m = T_CLOSED.search(t)
    if m and it["type"] not in ("RoadClosed", "Accident"):
        it["closedWhy"] = m.group(0)
        if it["heavyT"] == 0:
            it["type"] = "RoadClosed"


def in_bulgaria(lat, lon):
    return 41.2 < lat < 44.3 and 22.3 < lon < 28.7


def item(feed, sset, s, src):
    it = {"id": s["id"] or f"{feed}{s['lat']},{s['lon']}", "type": kind(feed, s), "text": s["text"], "set": sset, "src": src,
          "lat": s["lat"], "lon": s["lon"], "start": s["start"], "end": s["end"] if s["end"] > s["start"] else s["pEnd"],
          "line": s["line"], "detour": s["detour"] or None, "detourText": s["detourText"] if s["detour"] else "",
          "heavyT": s["weight"] if s["closure"] == 1 and s["weight"] > 0 else 0, "speed": s["speed"],
          "carriageOnly": s["closure"] == 1 and not s["fullClose"], "chains": False, "closedWhy": None, "from": 0}
    from_text(it)
    return it


def at_place(s, place):
    c = dict(s)
    c["more"], c["detour"], c["detourText"] = [], [], ""
    if len(place) >= 4:
        c["line"] = place
        m = (len(place) // 4) * 2
        c["lat"], c["lon"] = place[m], place[m + 1]
    else:
        c["line"] = None
        c["lat"], c["lon"] = place[0], place[1]
    return c


def near_item(it, place):
    return near([it["lat"], it["lon"]], place) or (it["line"] is not None and near(it["line"], place))


def near_sit(it, s):
    return near_item(it, [s["lat"], s["lon"]]) or (s["line"] is not None and near_item(it, s["line"]))


def find_near(by_text, text, s, soon):
    for it in (by_text.get(text) or []) if text else []:
        if (it["from"] > 0) == soon and near_sit(it, s):
            return it
    return None


def host_for(by_text, s, soon):
    h = find_near(by_text, s["text"], s, soon)
    if h:
        return h
    for pl in s["more"]:
        for it in (by_text.get(s["text"]) or []) if s["text"] else []:
            if (it["from"] > 0) == soon and near_item(it, pl):
                return it
    return None


def add(by_text, it):
    if it["text"]:
        by_text.setdefault(it["text"], []).append(it)


def merge(it, s):
    if it["line"] is None:
        it["line"] = s["line"]
    if it["detour"] is None and s["detour"]:
        it["detour"], it["detourText"] = s["detour"], s["detourText"]
    if it["speed"] == 0:
        it["speed"] = s["speed"]
    if s["closure"] == 1 and s["weight"] == 0 and it["type"] != "Accident":
        it["type"], it["carriageOnly"] = "RoadClosed", not s["fullClose"]
    if s["closure"] == 1 and s["weight"] > 0:
        it["heavyT"] = s["weight"]


def take(feed, sset, closed, now, sits, srcs, out, by_text):
    for s in sits.get(feed) or []:
        frm = 0 if valid(s, now) else upcoming(s, now)
        if frm == 0 and not valid(s, now):
            continue
        host = host_for(by_text, s, frm > 0)
        if host is not None:
            if closed:
                merge(host, s)
        elif in_bulgaria(s["lat"], s["lon"]):
            it = item(feed, sset, s, srcs[feed]); it["from"] = frm; out.append(it); add(by_text, it)
        for k, pl in enumerate(s["more"]):
            x = at_place(s, pl)
            if not in_bulgaria(x["lat"], x["lon"]):
                continue
            h = find_near(by_text, x["text"], x, frm > 0)
            if h is not None:
                if closed:
                    merge(h, x)
                continue
            it = item(feed, sset, x, srcs[feed]); it["id"] = f"{s['id']}#{k + 1}"; it["from"] = frm
            out.append(it); add(by_text, it)


def combine(sits, srcs, now):
    out, by_text = [], {}
    for feed, sset, _ in FEEDS:
        if feed != "ClosedRoads":
            take(feed, sset, False, now, sits, srcs, out, by_text)
    take("ClosedRoads", "roadworks", True, now, sits, srcs, out, by_text)
    return out


# ------------------------------------------------------------------ for the map page (ApiDanger.json, no Режим Камион)

NAMES = {"Accident": "катастрофа", "RoadClosed": "затворен път", "LaneClosed": "затворена лента",
         "VehicleObstruction": "закъсал автомобил", "AnimalPresenceObstruction": "животни на пътя",
         "GeneralObstruction": "препятствие на пътя", "EnvironmentalObstruction": "препятствие на пътя",
         "InfrastructureDamageObstruction": "повреден път", "Roadworks": "ремонт и ограничено движение",
         "MaintenanceWorks": "ремонт и ограничено движение", "ConstructionWorks": "ремонт и ограничено движение",
         "AbnormalTraffic": "задръстване", "RoadOrCarriagewayOrLaneManagement": "ограничено движение",
         "PoorEnvironmentConditions": "лоши условия на пътя", "NonWeatherRelatedRoadConditions": "опасна настилка",
         "WeatherRelatedRoadConditions": "опасна настилка", "Fog": "намалена видимост", "Wind": "силен вятър",
         "Snow": "снеговалеж", "SpeedLimit": "временно ограничение на скоростта", "HeavyRain": "силен дъжд",
         "ReversibleLane": "реверсивно движение", "PublicEvent": "събитие на пътя"}
LINED = {"RoadClosed", "LaneClosed", "Accident", "Fog", "HeavyRain", "ReversibleLane", "PublicEvent", "SpeedLimit"}
ROAD = re.compile(r"по път (.+?)(?= се | е | от км| поради|, |\. |$)")


def fmt(ms):
    return dt.datetime.fromtimestamp(ms / 1000, SOFIA).strftime("%d.%m.%Y %H:%M")


def extras(it):
    b = ""
    if it["speed"] > 0 and it["type"] != "SpeedLimit":
        b += f", до {it['speed']} км/ч"
    if it["closedWhy"] and it["type"] != "RoadClosed":
        b += ", " + it["closedWhy"]
    if it["chains"]:
        b += ", движение с вериги"
    return b


def map_line(ln):
    """A point every ~300 m is enough on the map."""
    c, la, lo = [], 0.0, 0.0
    for i in range(0, len(ln) - 1, 2):
        last = i + 3 >= len(ln)
        if c and not last and km((la, lo), (ln[i], ln[i + 1])) < 0.3:
            continue
        la, lo = ln[i], ln[i + 1]
        c.append([round(la, 5), round(lo, 5)])
    return c


def for_map(items):
    a = []
    for it in items:
        name = NAMES.get(it["type"], "инцидент на пътя")
        if it["type"] == "SpeedLimit" and it["speed"] > 0:
            name += f" до {it['speed']} км/ч"
        name += extras(it)
        if it["from"] > 0:
            f = fmt(it["from"])
            name += f" (от {f[:5]}{f[10:]})"
        o = {"lat": round(it["lat"], 5), "lon": round(it["lon"], 5), "type": it["type"], "name": name, "text": it["text"],
             "set": it["set"], "src": it["src"], "v": it["speed"], "t": 0}
        if 0 < it["end"] < 253402000000000:
            o["until"] = fmt(it["end"])
        if it["from"] > 0:
            o["from"] = fmt(it["from"])
        if it["line"] is not None and it["type"] in LINED:
            o["c"] = map_line(it["line"])
        if it["detour"]:
            o["d"] = [map_line(ln) for ln in it["detour"]]
            o["dt"] = it["detourText"]
            m = ROAD.search(it["text"] or "")
            o["dfor"] = m.group(1) if m else ""
        a.append(o)
    return a


# ------------------------------------------------------------------ main

def r5(v):
    return round(v, 5) if isinstance(v, float) and not isnan(v) else v


def pack(sits):
    """ClosedRoads' situations for the next run (api_closed.json).
    18.12: an unknown place or weight is written as null, not NaN: NaN is not JSON and the app's reader (Android) refuses it."""
    out = []
    for s in sits:
        c = dict(s)
        c["lat"], c["lon"] = r5(s["lat"]), r5(s["lon"])
        for k in ("lat", "lon", "weight"):
            if isinstance(c[k], float) and isnan(c[k]):
                c[k] = None
        for k in ("line",):
            c[k] = [round(v, 5) for v in s[k]] if s[k] else None
        c["more"] = [[round(v, 5) for v in p] for p in s["more"]]
        c["detour"] = [[round(v, 5) for v in p] for p in s["detour"]]
        out.append(c)
    return out


def unpack(sits):
    """pack() back: null (or NaN in a file written before 18.12) = unknown."""
    for s in sits:
        for k in ("lat", "lon"):
            if s.get(k) is None:
                s[k] = float("nan")
        if s.get("weight") is None:
            s["weight"] = 0.0
    return sits


def closed_roads(now):
    """ClosedRoads situations and the server's time of its copy: reused from the live api_closed.json when the server has nothing newer."""
    try:
        _, lm = get(SERVER + "ClosedRoads.xml", head=True, timeout=60)
    except Exception as e:  # noqa: BLE001
        print("ClosedRoads: HEAD failed:", e)
        lm = 0
    kept = raw = None
    try:
        with urllib.request.urlopen(urllib.request.Request(LIVE + "api_closed.json", headers={"User-Agent": UA}), timeout=60) as r:
            raw = r.read()
            kept = json.loads(raw)
    except Exception as e:  # noqa: BLE001 - none yet
        print("ClosedRoads: no live api_closed.json:", e)
    if kept and lm and kept.get("lm") == lm:
        # the deploy replaces the whole site: write the same file back, or the next run would not find it
        with open(os.path.join(OUT, "api_closed.json"), "wb") as f:
            f.write(raw)
        print("ClosedRoads: server copy unchanged, reused", len(kept["s"]), "situations")
        return unpack(kept["s"]), kept.get("pub", 0), lm
    b, lm = get(SERVER + "ClosedRoads.xml", timeout=300)
    sits, pub = parse(decode(b))
    if sits is None:
        raise RuntimeError("ClosedRoads.xml is not DATEX II")
    print(f"ClosedRoads: downloaded {len(b) // 1024} KB, {len(sits)} situations")
    with open(os.path.join(OUT, "api_closed.json"), "w", encoding="utf-8") as f:
        json.dump({"lm": lm, "pub": pub, "s": pack(sits)}, f, ensure_ascii=False, separators=(",", ":"))
    return sits, pub, lm


def main():
    now = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    sits, srcs, feeds, ok = {}, {}, {}, 0
    for feed, _, title in FEEDS:
        try:
            if feed == "ClosedRoads":
                l, pub, lm = closed_roads(now)
                # 18.12: the app reads ClosedRoads from api_closed.json; this tiny file says which copy it is
                # (the app downloads api_closed.json only when it is another copy than the one it has)
                with open(os.path.join(OUT, "api_meta.json"), "w", encoding="utf-8") as f:
                    json.dump({"closed_lm": lm, "closed_pub": pub}, f, separators=(",", ":"))
            else:
                b, lm = get(SERVER + stream(feed) + ".xml")
                l, pub = parse(decode(b))
                if l is None:
                    raise RuntimeError("not DATEX II")
            if lm and now - lm > MAX_AGE_MIN.get(feed, MAX_AGE_DEFAULT) * 60000:
                print(f"{feed}: the server's copy is from {fmt(lm)}, too old: left out")
                feeds[feed] = {"title": title, "ok": False, "why": "копието на сървъра е от " + fmt(lm)}
                continue
            sits[feed] = l
            at = pub or lm or now
            srcs[feed] = "данни от " + fmt(at)
            feeds[feed] = {"title": title, "ok": True, "at": fmt(at), "n": len(l)}
            ok += 1
            print(f"{feed}: {len(l)} situations, file of {fmt(at)}")
        except Exception as e:  # noqa: BLE001 - one feed down must not stop the others
            print(f"{feed}: {e}")
            feeds[feed] = {"title": title, "ok": False, "why": str(e)[:120]}
    if ok == 0:
        print("no feed could be read")
        return 1
    items = combine(sits, srcs, now)
    events = for_map(items)
    with open(os.path.join(OUT, "api.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "feeds": feeds, "events": events},
                  f, ensure_ascii=False, separators=(",", ":"))
    print(f"api.json: {len(events)} events from {ok} feeds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
