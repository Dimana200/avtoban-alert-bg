#!/usr/bin/env python3
"""Copy the driver reports that are still valid from Firestore into site/reports.json.

The map reads this small file instead of asking Firestore itself. Firestore then costs the same
however many people look at the map: one query every few minutes from here.

18.12 (Anima, step 1): the app's Шофирам reads this file too (instead of listening to Firestore live), so it also carries
  h: the heading of the driver who sent it (a jam, roadworks or a stranded car is spoken only on that side of the road);
  u: who sent it, as the first 12 hex digits of SHA-256 of the sender's uid (the phone knows its own report; the uid itself
     is not published). Older readers (karta.js, old app versions) ignore both.
The query reads at most PAGE reports at a time and goes on until all valid ones are read (before: at most 1 000).
"""
import hashlib, json, os, urllib.request
from datetime import datetime, timedelta, timezone
import common  # noqa: F401 - IPv4-only patch

URL = "https://firestore.googleapis.com/v1/projects/avtoban-alert-bg/databases/(default)/documents:runQuery"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "reports.json")
TYPES = {"accident", "stranded", "jam", "closed", "roadworks", "fog", "wind", "rocks", "camera", "fixedcam", "ice", "bgtoll", "closedst"}   # closedst: "Затворена улица/подлез" (app 1.113, 11.12); ice: "Заледен участък" (app 1.64+); bgtoll: "Екип на БГ ТОЛ" (8.12)


def num(x):
    return float(x.get("doubleValue", x.get("integerValue", 0))) if x else 0.0


PAGE = 1000
MAX_PAGES = 10


def uid_hash(uid):
    """The same as Reports.uidHash() in the app."""
    return hashlib.sha256(uid.encode("utf-8")).hexdigest()[:12] if uid else None


def query(now):
    """All reports still valid, PAGE at a time (ordered by exp, then by document name)."""
    rows, after = [], None
    for _ in range(MAX_PAGES):
        q = {"structuredQuery": {"from": [{"collectionId": "reports"}],
             "where": {"fieldFilter": {"field": {"fieldPath": "exp"}, "op": "GREATER_THAN", "value": {"timestampValue": now}}},
             "orderBy": [{"field": {"fieldPath": "exp"}, "direction": "ASCENDING"},
                         {"field": {"fieldPath": "__name__"}, "direction": "ASCENDING"}],
             "limit": PAGE}}
        if after:
            q["structuredQuery"]["startAt"] = {"values": after, "before": False}
        req = urllib.request.Request(URL, data=json.dumps(q).encode(), headers={"Content-Type": "application/json", "User-Agent": common.UA})
        page = [r for r in json.load(urllib.request.urlopen(req, timeout=60)) if r.get("document")]
        rows += page
        if len(page) < PAGE:
            break
        last = page[-1]["document"]
        after = [last["fields"]["exp"], {"referenceValue": last["name"]}]
    return rows


SERVER = "https://38-60-250-77.sslip.io/reports.json"   # 18.12: our server (vps/avtoban-reports.py) reads Firestore every 30 s


def from_server(now_s):
    """The server's copy when it is fresh (written in the last 25 min): then this run reads nothing from Firestore."""
    try:
        with urllib.request.urlopen(urllib.request.Request(SERVER, headers={"User-Agent": common.UA}), timeout=20) as r:
            d = json.load(r)
        upd = datetime.fromisoformat(d["updated"].replace("Z", "+00:00")).timestamp()
        if isinstance(d.get("reports"), list) and now_s - upd < 25 * 60:
            return d["reports"]
    except Exception as e:  # noqa: BLE001 - server down: read Firestore as before
        print(f"server copy not used: {e}")
    return None


def main():
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    srv = from_server(datetime.now(timezone.utc).timestamp())
    if srv is not None:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        json.dump({"updated": now, "reports": srv}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"reports valid now: {len(srv)} (from our server)")
        return
    rows = query(now)
    out = []
    for row in rows:
        d = row.get("document")
        if not d:
            continue
        f = d["fields"]
        t = f.get("t", {}).get("stringValue")
        up, down = int(num(f.get("up"))), int(num(f.get("down")))
        if t not in TYPES or (down >= 2 and down > up):
            continue
        o = {"id": d["name"].rsplit("/", 1)[1], "t": t, "lat": round(num(f.get("lat")), 5), "lon": round(num(f.get("lon")), 5),
             "exp": f["exp"]["timestampValue"], "up": up, "down": down,
             "at": f.get("at", {}).get("timestampValue")}
        if "h" in f:
            o["h"] = int(num(f["h"]))
        u = uid_hash(f.get("uid", {}).get("stringValue"))
        if u:
            o["u"] = u
        out.append(o)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"updated": now, "reports": out}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"reports valid now: {len(out)}")


if __name__ == "__main__":
    main()
