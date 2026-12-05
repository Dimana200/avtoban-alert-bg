import json, os, time, urllib.request, urllib.parse
OUT = "out"; os.makedirs(OUT, exist_ok=True)
log = []
def get(url, name=None):
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
                log.append(f"{r.status} {len(b)} {url}")
                if name: open(os.path.join(OUT, name), "wb").write(b)
                return b
        except Exception as e:
            log.append(f"ERR {e} {url}"); time.sleep(3)
    return None
BASE = "https://spp.api.bg/arcgis/rest/services"
get(BASE + "?f=json", "services.json")
get(BASE + "/Public?f=json", "public.json")
svc = ["RoadNetwork", "RoadsideObjects"]
try:
    pub = json.load(open(os.path.join(OUT, "public.json")))
    svc = sorted(set(svc + [s["name"].split("/")[-1] for s in pub.get("services", []) if s.get("type") == "MapServer"]))
except Exception: pass
for s in svc:
    m = get(f"{BASE}/Public/{s}/MapServer/layers?f=json", f"{s}_layers.json")
    if not m: continue
    try: layers = json.loads(m).get("layers", []) + json.loads(m).get("tables", [])
    except Exception: continue
    for L in layers:
        lid = L["id"]; q = f"{BASE}/Public/{s}/MapServer/{lid}/query?"
        get(q + urllib.parse.urlencode({"where": "1=1", "returnCountOnly": "true", "f": "json"}), f"{s}_{lid}_count.json")
        line = L.get("geometryType") == "esriGeometryPolyline" or L.get("geometryType") == "esriGeometryPolygon"
        off = 0
        while off < 80000:
            p = {"where": "1=1", "outFields": "*", "resultOffset": off, "resultRecordCount": 2000, "f": "json"}
            if line: p["returnGeometry"] = "false"
            else: p["outSR"] = 4326
            b = get(q + urllib.parse.urlencode(p), f"{s}_{lid}_{off}.json")
            if not b: break
            try: k = len(json.loads(b).get("features", []))
            except Exception: break
            off += 2000
            if k < 2000: break
get("https://datasheet.api.bg/", "datasheet.html")
open(os.path.join(OUT, "log.txt"), "w").write("\n".join(log) + "\n")
print("\n".join(log))
