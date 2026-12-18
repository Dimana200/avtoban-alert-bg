#!/usr/bin/env python3
"""Avtoban Alert BG: driver reports for Шофирам within ~1 minute (18.12, Anima).

Run by cron every minute; makes two passes 30 s apart. Each pass asks Firestore only for reports
created since the last pass (field "at", set by the server rules to the time of creation): an empty
answer costs 1 read. Every 10 min it reads all valid reports again (the votes "още е там"/"няма го"
change up/down/exp but leave no time of change). The result is /var/lib/avtoban-data/reports.json,
the same format as the site's scripts/build_reports.py (+ h, u), served by Caddy.
The file is rewritten only when something changed, and after each full read (so "updated" shows
the server is alive and the phones' "304" works in between). Reading needs no key: the rules allow anyone to read reports.
"""
import hashlib, json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

URL = "https://firestore.googleapis.com/v1/projects/avtoban-alert-bg/databases/(default)/documents:runQuery"
OUT = "/var/lib/avtoban-data/reports.json"
STATE = "/var/lib/avtoban-reports/state.json"
LOG = "/var/log/avtoban-reports.log"
UA = "avtoban-alert-bg/1.0 (https://github.com/Dimana200/avtoban-alert-bg)"
TYPES = {"accident", "stranded", "jam", "closed", "roadworks", "fog", "wind", "rocks", "camera", "fixedcam", "ice", "bgtoll", "closedst"}
FULL_EVERY = 600          # s: read all valid reports again (votes)
OVERLAP = 60              # s: ask again a little before the last report seen
PAGE, MAX_PAGES = 1000, 10


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " " + msg + "\n")


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def secs(ts):
    """Firestore's "2026-12-18T10:00:00.123456Z" -> seconds; 0 when unreadable."""
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except Exception:  # noqa: BLE001
        return 0


def num(x):
    return float(x.get("doubleValue", x.get("integerValue", 0))) if x else 0.0


def run_query(field, after_ts):
    """All reports with field > after_ts, PAGE at a time."""
    rows, start = [], None
    for _ in range(MAX_PAGES):
        q = {"structuredQuery": {"from": [{"collectionId": "reports"}],
             "where": {"fieldFilter": {"field": {"fieldPath": field}, "op": "GREATER_THAN", "value": {"timestampValue": after_ts}}},
             "orderBy": [{"field": {"fieldPath": field}, "direction": "ASCENDING"},
                         {"field": {"fieldPath": "__name__"}, "direction": "ASCENDING"}],
             "limit": PAGE}}
        if start:
            q["structuredQuery"]["startAt"] = {"values": start, "before": False}
        req = urllib.request.Request(URL, data=json.dumps(q).encode(), headers={"Content-Type": "application/json", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            page = [x["document"] for x in json.load(r) if x.get("document")]
        rows += page
        if len(page) < PAGE:
            break
        start = [page[-1]["fields"][field], {"referenceValue": page[-1]["name"]}]
    return rows


def entry(d):
    """A Firestore document -> one entry of reports.json (None when not shown)."""
    f = d.get("fields", {})
    t = f.get("t", {}).get("stringValue")
    if t not in TYPES or "exp" not in f:
        return None
    o = {"id": d["name"].rsplit("/", 1)[1], "t": t, "lat": round(num(f.get("lat")), 5), "lon": round(num(f.get("lon")), 5),
         "exp": f["exp"]["timestampValue"], "up": int(num(f.get("up"))), "down": int(num(f.get("down"))),
         "at": f.get("at", {}).get("timestampValue")}
    if "h" in f:
        o["h"] = int(num(f["h"]))
    uid = f.get("uid", {}).get("stringValue")
    if uid:
        o["u"] = hashlib.sha256(uid.encode("utf-8")).hexdigest()[:12]
    return o


def write_atomic(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def one_pass(st):
    now = time.time()
    full = now - st.get("full_at", 0) >= FULL_EVERY or not st.get("last_at")
    if full:
        docs = run_query("exp", iso(now))
        st["docs"] = {}
        st["full_at"] = now
    else:
        docs = run_query("at", iso(max(0, secs(st["last_at"]) - OVERLAP)))
    for d in docs:
        o = entry(d)
        if o:
            st["docs"][o["id"]] = o
            if o["at"] and secs(o["at"]) > secs(st.get("last_at") or ""):
                st["last_at"] = o["at"]
    if not st.get("last_at"):
        st["last_at"] = iso(now)                 # nothing valid yet: new reports from now on
    keep = sorted((o for o in st["docs"].values() if secs(o["exp"]) > now), key=lambda o: o["id"])
    st["docs"] = {o["id"]: o for o in keep}
    shown = [o for o in keep if not (o["down"] >= 2 and o["down"] > o["up"])]
    body = json.dumps(shown, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if full or body != st.get("body") or not os.path.exists(OUT):
        out = {"updated": iso(now), "src": "vps", "reports": shown}
        write_atomic(OUT, json.dumps(out, ensure_ascii=False, separators=(",", ":")))
        if body != st.get("body"):
            log(f"{'full' if full else 'new'}: {len(docs)} read, {len(shown)} shown")
        st["body"] = body


def main():
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except Exception:  # noqa: BLE001 - first run or broken file: start with a full read
        st = {}
    st.setdefault("docs", {})
    passes = 1 if "--once" in sys.argv else 2
    for i in range(passes):
        if i:
            time.sleep(28)
        try:
            one_pass(st)
        except Exception as e:  # noqa: BLE001 - keep the last good file; try again next pass
            log(f"error: {e}")
        write_atomic(STATE, json.dumps(st, ensure_ascii=False))


if __name__ == "__main__":
    main()
