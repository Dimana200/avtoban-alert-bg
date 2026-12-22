#!/usr/bin/env python3
"""Average-speed sections of BG TOLL (data/avgspeed_sections.tsv, copied from bgtoll.bg) placed on the map.

Each end of a section is given only as "place (km N+NNN)" on a numbered road. 22.12.2026: the exact points of
all cameras are in data/avgspeed_points_bgtoll.tsv (from the BG TOLL map) and are used first: found by the place's name, 16 cameras
were 0.2-4.8 km off and the length of 24 of the 86 sections did not fit the road by more than 10 %. Only an end missing there is located like this (needs the network):
  1. km posts (OSM highway=milestone) lying on that road: interpolate between the two posts around km N+NNN;
  2. otherwise the point of the road nearest to the named place;
  3. then snapped to the nearest toll gantry (OSM highway=toll_gantry) on the road, where the cameras are.
Ends where this fails are placed by hand in data/avgspeed_manual.tsv (with how each was found).
Writes site/avgspeed.json: [{id, road, ref, from, to, km_from, km_to, len_km, a, b, cert, limit, how}].
5.12.2026 (Anima): the limits are the official ones of BG TOLL (data/avgspeed_limits_bgtoll.tsv, from their map), per
category in "cat": car (А,А2,В), b1 (0 = forbidden), bus (BE,C1,C1E,D,D1,D1E,DE: also a car with a trailer and a truck up
to 7.5 t), truck (C,CE: over 7.5 t). "limit" is the car one and "limits" is {car: length}, so the older apps (which take
the limit on most of the km from "limits") use it too. Where BG TOLL gives no usable value, OpenStreetMap as before.
`python3 build_avgspeed.py --limits-only` puts the official limits into the existing site/avgspeed.json (no network).
"""
import json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "data", "avgspeed_sections.tsv")
ROADS = os.path.join(HERE, "..", "site", "roads.json")
OUT = os.path.join(HERE, "..", "site", "avgspeed.json")
POINTS = os.path.join(HERE, "..", "data", "avgspeed_points_bgtoll.tsv")
MANUAL = os.path.join(HERE, "..", "data", "avgspeed_manual.tsv")
OFFICIAL = os.path.join(HERE, "..", "data", "avgspeed_limits_bgtoll.tsv")
MOTORWAYS = {"Тракия": "A1", "Хемус": "A2", "Струма": "A3", "Марица": "A4", "Черно море": "A5", "Европа": "A6"}
# Length in km measured by BG TOLL (length column of avgspeed_limits_bgtoll.tsv, the line drawn on their map agrees within 0.5 %),
# where the difference of the two km numbers is wrong: the average is this length / the time.
LENGTHS = {("I-1", "Жеглица", "Срацимирово"): 7.475, ("A2", "Девня", "Игнатиево"): 17.875}
ON_ROAD_M = 60          # a km post or gantry this close to the road belongs to it
PLACE_ALIAS = {"яз. Дяково": "Дяково", 'Тунел "Мало Бучино"': "Мало Бучино", "м/у 18 и п.в.Илиянци": "Илиянци"}


def ref_of(road):
    m = re.search(r'"([^"]+)"', road)
    if road.startswith("АМ") and m:
        return MOTORWAYS[m.group(1)]
    return road.strip()


def xy(p, lat0):
    return (p[1] * 111320 * math.cos(math.radians(lat0)), p[0] * 111320)


def seg_dist(p, a, b):
    """metres from p to segment a-b, and the closest point."""
    lat0 = p[0]
    (px, py), (ax, ay), (bx, by) = xy(p, lat0), xy(a, lat0), xy(b, lat0)
    dx, dy = bx - ax, by - ay
    t = 0 if dx == dy == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy), (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


def near_road(p, lines):
    best = (1e12, None)
    for ln in lines:
        if abs(ln[0][0] - p[0]) > 0.5 or abs(ln[0][1] - p[1]) > 0.7:
            continue
        for a, b in zip(ln, ln[1:]):
            d = seg_dist(p, a, b)
            if d[0] < best[0]:
                best = d
    return best


def km(a, b):
    return 2 * 6371 * math.asin(math.sqrt(math.sin(math.radians(b[0] - a[0]) / 2) ** 2 +
           math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2))


SPEED = os.path.join(HERE, "..", "site", "speed")


def section_limits(a, b, ls):
    """Speed limits along the section from OpenStreetMap (site/speed tiles): {limit: km} for the speed ways
    that lie on this road (within 30 m) between the two cameras."""
    lat0 = (a[0] + b[0]) / 2
    (ax, ay), (bx, by) = xy(a, lat0), xy(b, lat0)
    L2 = (bx - ax) ** 2 + (by - ay) ** 2 or 1
    tiles = {f"{int(math.floor(la * 10))}_{int(math.floor(lo * 10))}"
             for la in [min(a[0], b[0]) + i * 0.05 for i in range(int(abs(a[0] - b[0]) / 0.05) + 3)]
             for lo in [min(a[1], b[1]) + j * 0.05 for j in range(int(abs(a[1] - b[1]) / 0.05) + 3)]}
    out = {}
    for t in tiles:
        f = os.path.join(SPEED, t + ".json")
        if not os.path.exists(f):
            continue
        for w in json.load(open(f)):
            lim, pts = w[0], list(zip(w[1::2], w[2::2]))
            for p, q in zip(pts, pts[1:]):
                m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                mx, my = xy(m, lat0)
                tt = ((mx - ax) * (bx - ax) + (my - ay) * (by - ay)) / L2
                if not 0 <= tt <= 1 or near_road(m, ls)[0] > 30:
                    continue
                out[lim] = out.get(lim, 0) + km(p, q)
    return out


def official_limits():
    """{(road, place, place) sorted: {car, b1, bus, truck}} from the BG TOLL map; rows with "-" are left out."""
    out = {}
    for l in open(OFFICIAL, encoding="utf-8"):
        if not l.strip() or l.startswith("#"):
            continue
        c = l.rstrip("\n").split("\t")
        if "-" in c[3:7]:
            continue
        out[(c[0],) + tuple(sorted(c[1:3]))] = dict(zip(("car", "b1", "bus", "truck"), map(int, c[3:7])))
    return out


def apply_official(sec, official):
    """The official limits on one section of site/avgspeed.json (in place); the OSM ones are kept in "osm"."""
    o = official.get((sec["road"],) + tuple(sorted((sec["from"], sec["to"]))))
    if not o:
        return
    if sec.get("limit_src") != "bgtoll":
        sec["osm"] = {"limit": sec.get("limit"), "limits": sec.get("limits", {})}
    sec["limit"], sec["limit_src"], sec["cat"] = o["car"], "bgtoll", o
    sec["limits"] = {str(o["car"]): sec["len_km"]}


def limits_only():
    data = json.load(open(OUT, encoding="utf-8"))
    official = official_limits()
    for sec in data["sections"]:
        apply_official(sec, official)
    json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    n = sum(1 for sec in data["sections"] if sec.get("limit_src") == "bgtoll")
    print(f"official limits on {n} of {len(data['sections'])} sections")


def main():
    official = official_limits()
    exact = {}
    for l in open(POINTS, encoding="utf-8"):
        if l.strip() and not l.startswith("#"):
            m = l.rstrip("\n").split("\t")
            exact[(m[0], m[1], float(m[2]))] = ((float(m[3]), float(m[4])), "BG TOLL map")
    rows = [l.rstrip("\n").split("\t") for l in open(SRC, encoding="utf-8") if l.strip() and not l.startswith("#")]
    roads = json.load(open(ROADS, encoding="utf-8"))
    lines = {}
    for s in roads["segments"]:
        lines.setdefault(s["r"], []).append([tuple(c) for c in s["c"]])

    places, posts, gantries = {}, [], []
    missing = [r[i] for r in rows for i in (1, 3) if (ref_of(r[0]), r[i], float(r[i + 1])) not in exact]
    if missing:                          # OpenStreetMap only for the ends the BG TOLL map does not have
        from build_roads import fetch, AREA
        names = sorted({PLACE_ALIAS.get(n, n) for n in missing})
        rx = "|".join(re.escape(n) for n in names)
        for e in fetch(AREA + f'node["place"]["name"~"^({rx})$"](area.a);out;'):
            places.setdefault(e["tags"]["name"], []).append((e["lat"], e["lon"]))
        posts = [((e["lat"], e["lon"]), float(re.sub(r"[^\d.]", "", e["tags"]["distance"].replace(",", ".")) or -1))
                 for e in fetch(AREA + 'node["highway"="milestone"]["distance"](area.a);out;')]
        gantries = [(e["lat"], e["lon"]) for e in fetch(AREA + 'node["highway"="toll_gantry"](area.a);out;')]
        print(f"places {len(places)}/{len(names)}, km posts {len(posts)}, gantries {len(gantries)}")

    cache = {}
    manual = {}
    for l in open(MANUAL, encoding="utf-8"):
        if l.strip() and not l.startswith("#"):
            m = l.rstrip("\n").split("\t")
            manual[(m[0], m[1], float(m[2]))] = ((float(m[3]), float(m[4])), "by hand: " + m[5])

    def locate(road, place, k):
        key = (road, place, k)
        if key in cache:
            return cache[key]
        ref, ls = ref_of(road), lines.get(ref_of(road), [])
        if (ref, place, k) in exact:
            cache[key] = exact[(ref, place, k)]
            return cache[key]
        if (ref, place, k) in manual:
            cache[key] = manual[(ref, place, k)]
            return cache[key]
        name = PLACE_ALIAS.get(place, place)
        # the place: of several with that name, the one nearest to the road
        cands = sorted(places.get(name, []), key=lambda p: near_road(p, ls)[0])
        pl = cands[0] if cands else None
        est, how = None, ""
        # 1. km posts on the road, near the place (other roads have their own numbering)
        mine = [(p, d) for p, d in posts if (pl is None or km(p, pl) < 25) and near_road(p, ls)[0] < ON_ROAD_M]
        lo = max((x for x in mine if x[1] <= k), key=lambda x: x[1], default=None)
        hi = min((x for x in mine if x[1] > k), key=lambda x: x[1], default=None)
        if lo and hi and hi[1] - lo[1] <= 3 and km(lo[0], hi[0]) <= 4:
            t = (k - lo[1]) / (hi[1] - lo[1])
            est = near_road((lo[0][0] + t * (hi[0][0] - lo[0][0]), lo[0][1] + t * (hi[0][1] - lo[0][1])), ls)[1]
            how = f"km posts {lo[1]:g}-{hi[1]:g}"
        elif lo or hi:
            p, d = min([x for x in (lo, hi) if x], key=lambda x: abs(x[1] - k))
            if abs(d - k) <= 1.5:
                est, how = p, f"km post {d:g}"
        # 2. the road point nearest to the place
        if est is None and pl is not None:
            d, est = near_road(pl, ls)
            how = f"place ({d / 1000:.1f} km from the road)"
        if est is None:
            cache[key] = (None, "not found")
            return cache[key]
        # 3. the camera gantry on the road closest to that point
        g = [x for x in gantries if km(x, est) < 2.0 and near_road(x, ls)[0] < ON_ROAD_M]
        if g:
            gg = min(g, key=lambda x: km(x, est))
            how += f", gantry {km(gg, est) * 1000:.0f} m away"
            est = gg
        cache[key] = ((round(est[0], 6), round(est[1], 6)), how)
        return cache[key]

    out = []
    for i, (road, f, kf, t, kt, cert) in enumerate(rows):
        kf, kt = float(kf), float(kt)
        a, ha = locate(road, f, kf)
        b, hb = locate(road, t, kt)
        ref = ref_of(road)
        length = LENGTHS.get((ref,) + tuple(sorted((f, t)))) or abs(kt - kf)
        ok = a and b and 0.5 * length <= km(a, b) <= 1.15 * length + 0.3     # straight line can't be longer than the road
        print(f"{'ok ' if ok else 'BAD'} {ref:6} {f} {kf} -> {t} {kt}: {length:.1f} km, straight {km(a, b) if a and b else -1:.1f} | {ha} | {hb}")
        if not ok:
            continue
        lims = section_limits(a, b, lines.get(ref, []))
        if ref.startswith("A"):          # on motorways, the slow pieces next to the road are junction ramps
            lims = {v: k for v, k in lims.items() if v > 60}
        covered = sum(lims.values())
        default = 140 if ref.startswith("A") else 90
        if lims and covered >= 0.3 * length:
            # the highest average you can keep while obeying every limit on the way: length / sum(piece / limit)
            limit = int(sum(lims.values()) / sum(k / v for v, k in lims.items()))
            src = "osm"
        else:
            limit, src = default, "default"
        print(f"     limits {dict(sorted(((v, round(k, 1)) for v, k in lims.items()), reverse=True))} -> {limit} ({src})")
        out.append({"id": i, "road": road, "ref": ref, "from": f, "to": t, "km_from": kf, "km_to": kt,
                    "len_km": round(length, 3), "a": a, "b": b, "cert": cert == "1",
                    "limit": limit, "limit_src": src,
                    "limits": {str(v): round(k, 2) for v, k in sorted(lims.items(), reverse=True)}})
        apply_official(out[-1], official)
    json.dump({"source": "bgtoll.bg", "sections": out}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"placed {len(out)} of {len(rows)} sections")


if __name__ == "__main__":
    limits_only() if "--limits-only" in sys.argv else main()
