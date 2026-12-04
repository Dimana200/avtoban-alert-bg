#!/usr/bin/env python3
"""Fuel prices (TEST 4.12.2026) -> site/fuel.json.

1. "official": data/fuel_official.json, entered by hand (the НАП daily averages; the same format as the example
   fuel-prices.json: date, source, averages {a95, diesel, lpg, methane}, providers [{name, logoKey, a95, ...}]).
   Missing or broken: null, and the app shows its own SAMPLE prices, marked as such.
2. "s": the drivers' prices per station, from Firestore:
   fuelp/<place>_<device> {p, u, a, d, l, at}: А95, diesel, LPG in euro cents (0 = not given), one per device and station;
   fuelv/<place>_<device> {p, u, v: up|down, at}: "Вярно" / "Не е вярно", one per device and station.
   A station shows its newest price of the last 7 days; only the votes given after that price count, and not the
   author's own. site/fuel.json "s": {place: [a95, diesel, lpg, "time", up, down]}.
   The app hides a price when down >= 2 and down > up.
Device ids are kept only as a short hash in state/fuel.json.
"""
import hashlib, json, os, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
import common  # noqa: F401 - IPv4-only patch

URL = "https://firestore.googleapis.com/v1/projects/avtoban-alert-bg/databases/(default)/documents:runQuery"
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "..", "state", "fuel.json")
OUT = os.path.join(HERE, "..", "site", "fuel.json")
OFFICIAL = os.path.join(HERE, "..", "data", "fuel_official.json")
KEYS = ["a95", "diesel", "lpg", "methane"]
DAYS = 7


def query(coll, since):
    q = {"structuredQuery": {"from": [{"collectionId": coll}],
         "where": {"fieldFilter": {"field": {"fieldPath": "at"}, "op": "GREATER_THAN", "value": {"timestampValue": since}}},
         "orderBy": [{"field": {"fieldPath": "at"}, "direction": "ASCENDING"}], "limit": 1000}}
    req = urllib.request.Request(URL, data=json.dumps(q).encode(), headers={"Content-Type": "application/json", "User-Agent": common.UA})
    return [r["document"] for r in json.load(urllib.request.urlopen(req, timeout=60)) if r.get("document")]


def read_all(coll, since):
    """All documents changed after `since`, oldest first; [] when the rules do not allow reading yet."""
    out = []
    while True:
        try:
            docs = query(coll, since)
        except urllib.error.HTTPError as e:
            if e.code != 403:
                raise
            print(f"{coll} not readable yet (Firestore rules without '{coll}')")
            return out
        out += docs
        for d in docs:
            at = d["fields"].get("at", {}).get("timestampValue")
            if at:
                since = at
        if len(docs) < 1000:
            return out


def h(s):
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def cents(f, k):
    v = f.get(k, {}).get("integerValue")
    try:
        v = int(v)
    except (TypeError, ValueError):
        return 0
    return v if 30 <= v <= 400 else 0


def official():
    """data/fuel_official.json when it is believable, else None."""
    try:
        o = json.load(open(OFFICIAL, encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception as e:  # noqa: BLE001
        print("fuel_official.json is broken:", e)
        return None
    if not isinstance(o, dict) or not o.get("source") or not isinstance(o.get("averages"), dict):
        print("fuel_official.json: no source or averages, not published")
        return None
    def ok(v):
        return v is None or (isinstance(v, (int, float)) and 0.1 < v < 10)
    for k in KEYS:
        if not ok(o["averages"].get(k)):
            print("fuel_official.json: bad average", k, o["averages"].get(k))
            return None
    for p in o.get("providers") or []:
        if not isinstance(p, dict) or not p.get("name") or not all(ok(p.get(k)) for k in KEYS):
            print("fuel_official.json: bad provider", p)
            return None
    keep = ("date", "source", "origin", "averages", "ranges", "providers")
    return {k: o[k] for k in keep if k in o}


def main():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {"until_p": "2026-01-01T00:00:00Z", "until_v": "2026-01-01T00:00:00Z", "p": {}, "v": {}}
    np_ = nv = 0
    for d in read_all("fuelp", st["until_p"]):
        f = d["fields"]
        p = f.get("p", {}).get("stringValue", "")
        u = f.get("u", {}).get("stringValue", "")
        at = f.get("at", {}).get("timestampValue")
        if at:
            st["until_p"] = at
        a, di, l = cents(f, "a"), cents(f, "d"), cents(f, "l")
        if p and u and at and (a or di or l):
            st["p"][h(p + "_" + u)] = [p, h(u), a, di, l, at[:19] + "Z"]
            np_ += 1
    for d in read_all("fuelv", st["until_v"]):
        f = d["fields"]
        p = f.get("p", {}).get("stringValue", "")
        u = f.get("u", {}).get("stringValue", "")
        v = f.get("v", {}).get("stringValue", "")
        at = f.get("at", {}).get("timestampValue")
        if at:
            st["until_v"] = at
        if p and u and at and v in ("up", "down"):
            st["v"][h(p + "_" + u)] = [p, h(u), v, at[:19] + "Z"]
            nv += 1

    # forget what is older than the shown window
    old = (datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    st["p"] = {k: x for k, x in st["p"].items() if x[5] >= old}
    st["v"] = {k: x for k, x in st["v"].items() if x[3] >= old}

    newest = {}
    for p, who, a, di, l, at in st["p"].values():
        if p not in newest or at > newest[p][4]:
            newest[p] = [a, di, l, who, at]
    s = {}
    for p, (a, di, l, who, at) in newest.items():
        up = down = 0
        for vp, vwho, v, vat in st["v"].values():
            if vp == p and vat > at and vwho != who:
                if v == "up":
                    up += 1
                else:
                    down += 1
        s[p] = [a, di, l, at, up, down]

    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(st, open(STATE, "w", encoding="utf-8"), separators=(",", ":"), sort_keys=True)
    out = {"official": official(), "s": s}
    try:                                         # unchanged prices keep the old time, so git sees no change
        prev = json.load(open(OUT, encoding="utf-8"))
        same = prev.get("official") == out["official"] and prev.get("s") == out["s"]
    except Exception:  # noqa: BLE001
        prev, same = {}, False
    out["updated"] = prev.get("updated") if same and prev.get("updated") else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print(f"new prices: {np_}, new votes: {nv}, stations with a driver's price: {len(s)}")


if __name__ == "__main__":
    main()
