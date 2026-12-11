#!/usr/bin/env python3
"""„Докладвай проблем“ on stationary cameras (app 1.113, 11.12.2026), from Firestore -> site/camfix.json.

Kinds: gone (Камерата я няма), limit (Друго ограничение), dir (Грешна посока), place (На друго място е).
One report per phone and camera (the app writes camfix/<camera>_<device>, never changed).
site/camfix.json: {"c": {camera: [gone, limit, dir, place]}}: the map shows „може да е неточно“ from 2 equal reports.
Nothing is deleted or hidden. Reports older than a year are not counted.
"""
import hashlib, json, os, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
import common  # noqa: F401 - IPv4-only patch

URL = "https://firestore.googleapis.com/v1/projects/avtoban-alert-bg/databases/(default)/documents:runQuery"
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "..", "state", "camfix.json")
OUT = os.path.join(HERE, "..", "site", "camfix.json")
KINDS = ["gone", "limit", "dir", "place"]


def query(since):
    q = {"structuredQuery": {"from": [{"collectionId": "camfix"}],
         "where": {"fieldFilter": {"field": {"fieldPath": "at"}, "op": "GREATER_THAN", "value": {"timestampValue": since}}},
         "orderBy": [{"field": {"fieldPath": "at"}, "direction": "ASCENDING"}], "limit": 1000}}
    req = urllib.request.Request(URL, data=json.dumps(q).encode(), headers={"Content-Type": "application/json", "User-Agent": common.UA})
    return [r["document"] for r in json.load(urllib.request.urlopen(req, timeout=60)) if r.get("document")]


def main():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {"until": "2026-01-01T00:00:00Z", "r": {}}
    new = 0
    while True:
        try:
            docs = query(st["until"])
        except urllib.error.HTTPError as e:
            if e.code != 403:
                raise
            print("camfix not readable yet (Firestore rules without 'camfix')")
            docs = []
        for d in docs:
            f = d["fields"]
            c = f.get("c", {}).get("stringValue", "")
            u = f.get("u", {}).get("stringValue", "")
            k = f.get("k", {}).get("stringValue", "")
            at = f.get("at", {}).get("timestampValue")
            if c and u and k in KINDS and at:
                key = hashlib.sha256((c + "_" + u).encode()).hexdigest()[:20]   # no device id is kept
                st["r"][key] = [c, k, at[:10]]
                new += 1
            if at:
                st["until"] = at
        if len(docs) < 1000:
            break
    year = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%d")
    agg = {}
    for c, k, day in st["r"].values():
        if day >= year:
            agg.setdefault(c, [0, 0, 0, 0])[KINDS.index(k)] += 1
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(st, open(STATE, "w", encoding="utf-8"), separators=(",", ":"), sort_keys=True)
    json.dump({"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "c": agg},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print(f"new camera reports: {new}, cameras reported: {len(agg)}")


if __name__ == "__main__":
    main()
