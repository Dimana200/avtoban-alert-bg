#!/usr/bin/env python3
"""Height of every point of the forecast -> data/point_elev.json, for the temperature correction in ecmwf.py.
Run by hand when roads.json or munis.json gets new points: pip install rasterio; python3 build_heights.py
Source: Copernicus DEM GLO-90 (AWS open data), © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018,
provided under COPERNICUS by the European Union and ESA; all rights reserved."""
import json, math
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import rasterio
import ecmwf, nimh, validate


def tile(key, pts):
    n = f"Copernicus_DSM_COG_30_N{key[0]:02d}_00_E{key[1]:03d}_00_DEM"
    with rasterio.Env(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), \
            rasterio.open(f"/vsicurl/https://copernicus-dem-90m.s3.amazonaws.com/{n}/{n}.tif") as d:
        a = d.read(1)
        return {f"{y},{x}": int(round(float(a[d.index(x, y)]))) for y, x in pts}


def main():
    groups, out = defaultdict(list), {}
    for lat, lon in ecmwf.all_points()[0] + [list(v) for v in nimh.STATIONS.values()] + [list(a[1:]) for a in validate.AIRPORTS.values()]:
        groups[(math.floor(lat), math.floor(lon))].append((lat, lon))
    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(tile, groups, groups.values()):
            out.update(r)
    json.dump(out, open(ecmwf.HEIGHTS, "w", encoding="utf-8"), separators=(",", ":"), sort_keys=True)
    print(len(out), "points")


if __name__ == "__main__":
    main()
