#!/usr/bin/env python3
"""Stationary speed cameras for the app and the map -> site/cameras.json.

Sources (both free to reuse):
  - OpenStreetMap: highway=speed_camera nodes and the "device" members of enforcement=maxspeed relations (ODbL);
  - Столична община, map „Безопасност СО - 2025“: places where speed cameras are being designed (data/cameras_sofia_2025.tsv);
  - MapAtlas European Camera Index, CC BY 4.0, "MapAtlas / MapMetrics driver reports", https://mapatlas.eu/camera-index
    (data/mapatlas-camera-index-BG.csv): class spot = speed camera, signal = traffic-light camera;
  - our own finds (data/cameras_nashi.tsv), src "nashi", shown without a source.
Each camera: {lat, lon, limit, t: "speed" | "red", src}.
Average-speed cameras of BG TOLL are in avgspeed.json, not here.
"""
import json, os, re
from build_roads import fetch, AREA
from common import km

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "site", "cameras.json")
SOFIA = os.path.join(HERE, "..", "data", "cameras_sofia_2025.tsv")
NASHI = os.path.join(HERE, "..", "data", "cameras_nashi.tsv")
MAPATLAS = os.path.join(HERE, "..", "data", "mapatlas-camera-index-BG.csv")
# cameras added by hand (lon, lat, t, limit, src, name): kept as they are, not merged with the other sources
RACHNO = os.path.join(HERE, "..", "data", "cameras_rachno.tsv")
# cameras taken off the map by hand (lon, lat), whatever source they come from
MAHNATI = os.path.join(HERE, "..", "data", "cameras_mahnati.tsv")


def num(v):
    m = re.match(r"\d+", v or "")
    return int(m.group(0)) if m else 0


def main():
    cams = []
    nodes = {e["id"]: e for e in fetch(AREA + 'node["highway"="speed_camera"](area.a);out;')}
    for e in nodes.values():
        t = e.get("tags", {})
        cams.append({"lat": round(e["lat"], 6), "lon": round(e["lon"], 6), "limit": num(t.get("maxspeed")), "t": "speed", "src": "osm"})
    # enforcement relations: the device node is the camera, maxspeed is on the relation
    rels = fetch(AREA + 'rel["enforcement"="maxspeed"](area.a);out body;')
    dev_ids = {m["ref"]: num(r.get("tags", {}).get("maxspeed")) for r in rels for m in r.get("members", [])
               if m.get("type") == "node" and m.get("role") == "device"}
    if dev_ids:
        for e in fetch("node(id:" + ",".join(map(str, dev_ids)) + ");out;"):
            cams.append({"lat": round(e["lat"], 6), "lon": round(e["lon"], 6), "limit": dev_ids[e["id"]], "t": "speed", "src": "osm"})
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
