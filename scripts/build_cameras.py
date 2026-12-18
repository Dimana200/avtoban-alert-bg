#!/usr/bin/env python3
"""Stationary speed cameras for the app and the map -> site/cameras.json.

Sources (both free to reuse):
  - OpenStreetMap (ODbL): the cameras as they were on 16.12.2026, frozen in data/cameras_osm.tsv.
    OSM is no longer read: a camera added there by anyone must not reach the map and the voice (Anima 16.12);
  - Столична община, map „Безопасност СО - 2025“: places where speed cameras are being designed (data/cameras_sofia_2025.tsv);
  - MapAtlas European Camera Index, CC BY 4.0, "MapAtlas / MapMetrics driver reports", https://mapatlas.eu/camera-index
    (data/mapatlas-camera-index-BG.csv): class spot = speed camera, signal = traffic-light camera;
  - our own finds (data/cameras_nashi.tsv), src "nashi", shown without a source.
A speed camera within 40 m of a traffic light (OpenStreetMap highway=traffic_signals, frozen on 14.12.2026 in
data/svetofari_osm.tsv) is a traffic-light camera, t "red" (Anima 18.12: the 78 such cameras go under „Камери на светофар“).
Each camera: {lat, lon, limit, t: "speed" | "red", src}.
Average-speed cameras of BG TOLL are in avgspeed.json, not here.
"""
import json, os, re
from common import km

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "site", "cameras.json")
SOFIA = os.path.join(HERE, "..", "data", "cameras_sofia_2025.tsv")
NASHI = os.path.join(HERE, "..", "data", "cameras_nashi.tsv")
OSM = os.path.join(HERE, "..", "data", "cameras_osm.tsv")
MAPATLAS = os.path.join(HERE, "..", "data", "mapatlas-camera-index-BG.csv")
# cameras added by hand (lon, lat, t, limit, src, name): kept as they are, not merged with the other sources
RACHNO = os.path.join(HERE, "..", "data", "cameras_rachno.tsv")
# cameras taken off the map by hand (lon, lat), whatever source they come from
MAHNATI = os.path.join(HERE, "..", "data", "cameras_mahnati.tsv")
# traffic lights from OpenStreetMap (lon, lat), frozen like the cameras: OSM is not read on every run
SVETOFARI = os.path.join(HERE, "..", "data", "svetofari_osm.tsv")
RED_KM = 0.04


def lights():
    """Traffic lights in cells of 0.01 degree, for a quick look-up of the ones near a point."""
    cells = {}
    if not os.path.exists(SVETOFARI):
        return cells
    for line in open(SVETOFARI, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        lon, lat = map(float, line.split("\t")[:2])
        cells.setdefault((int(lat * 100), int(lon * 100)), []).append((lat, lon))
    return cells


def at_light(c, cells):
    la, lo = int(c["lat"] * 100), int(c["lon"] * 100)
    return any(km((c["lat"], c["lon"]), p) <= RED_KM
               for i in (-1, 0, 1) for j in (-1, 0, 1) for p in cells.get((la + i, lo + j), ()))


def num(v):
    m = re.match(r"\d+", v or "")
    return int(m.group(0)) if m else 0


def main():
    cams = []
    # OpenStreetMap, frozen on 16.12.2026 (lon, lat, limit): new cameras come only from our own checks
    for line in open(OSM, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        lon, lat, limit = line.rstrip("\n").split("\t")
        cams.append({"lat": float(lat), "lon": float(lon), "limit": int(limit), "t": "speed", "src": "osm"})
    for line in open(SOFIA, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        lon, lat, name = line.rstrip("\n").split("\t")
        cams.append({"lat": float(lat), "lon": float(lon), "limit": 0, "t": "speed", "src": "sofia", "name": name})
    for line in open(NASHI, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        lon, lat, t, limit, name = line.rstrip("\n").split("\t")
        cams.append({"lat": float(lat), "lon": float(lon), "limit": int(limit), "t": t, "src": "nashi", "name": name})
    import csv
    for r in csv.DictReader(open(MAPATLAS, encoding="utf-8")):
        red = r["class"] == "signal"
        # the limit on traffic-light cameras in this file is not reliable (140 in city centres), so it is left out
        cams.append({"lat": float(r["latitude"]), "lon": float(r["longitude"]), "limit": 0 if red else int(r["limit_kph"] or 0),
                     "t": "red" if red else "speed", "src": "mapatlas"})
    # 18.12 (Anima): a speed camera at a traffic light is a traffic-light camera (menu „Камери на светофар“, voice
    # „Камера след N метра“ as for every camera); its limit is kept. Done before the merge, so that it is merged with
    # a traffic-light camera of another source at the same place and not kept twice.
    cells = lights()
    for c in cams:
        if c["t"] == "speed" and at_light(c, cells):
            c["t"] = "red"
    # the same camera from two sources: keep one (the one with a speed limit).
    # Within one source two points are two cameras (e.g. one per approach of a junction, often < 30 m apart),
    # so only exact repeats (< 5 m, e.g. an OSM node that is also a relation device) are merged there.
    out = []
    for c in sorted(cams, key=lambda c: -c["limit"]):
        if all(c["t"] != o["t"] or km((c["lat"], c["lon"]), (o["lat"], o["lon"])) > (0.03 if c["src"] != o["src"] else 0.005)
               for o in out):
            out.append(c)
    if os.path.exists(RACHNO):
        for line in open(RACHNO, encoding="utf-8"):
            if line.startswith("#") or not line.strip():
                continue
            lon, lat, t, limit, src, name = (line.rstrip("\n").split("\t") + [""])[:6]
            c = {"lat": float(lat), "lon": float(lon), "limit": int(limit or 0), "t": t, "src": src}
            if name:
                c["name"] = name
            if c["t"] == "speed" and at_light(c, cells):
                c["t"] = "red"
            if all(c["t"] != o["t"] or km((c["lat"], c["lon"]), (o["lat"], o["lon"])) > 0.005 for o in out):
                out.append(c)
    # cameras removed by hand (data/cameras_mahnati.tsv): anything closer than 10 m to one of them is left out
    if os.path.exists(MAHNATI):
        gone = [tuple(map(float, l.split("\t")[:2])) for l in open(MAHNATI, encoding="utf-8")
                if l.strip() and not l.startswith("#")]
        out = [c for c in out if all(km((c["lat"], c["lon"]), (la, lo)) > 0.01 for lo, la in gone)]
    json.dump({"cameras": out}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    print("cameras:", len(out), dict(Counter((c["src"], c["t"]) for c in out)))


if __name__ == "__main__":
    main()
