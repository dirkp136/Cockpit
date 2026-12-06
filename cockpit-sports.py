#!/usr/bin/env python3
"""HSV, Formel 1 and Dallas Cowboys for the cockpit. Writes /var/lib/cockpit/sports.json.

Sources (free, no key): OpenLigaDB, Jolpica-F1 (Ergast successor), ESPN's public site API.
Each section fails on its own; the widget then shows "keine Daten" for it.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

OUT = os.path.join(os.environ.get("COCKPIT_DIR", "/var/lib/cockpit"), "sports.json")
TZ = ZoneInfo("Europe/Berlin")
HSV_ID = 100
NFL_TEAM = "dal"
DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "cockpit.dirkpenne.de"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def when(dt):
    local = dt.astimezone(TZ)
    return f"{DAYS[local.weekday()]} {local:%d.%m. %H:%M}"


def parse_utc(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def hsv(now):
    season = now.year if now.month >= 7 else now.year - 1
    table = get(f"https://api.openligadb.de/getbltable/bl1/{season}")
    rank, row = next(((i + 1, t) for i, t in enumerate(table) if t["teamInfoId"] == HSV_ID), (None, None))
    matches = [m for m in get(f"https://api.openligadb.de/getmatchdata/bl1/{season}")
               if HSV_ID in (m["team1"]["teamId"], m["team2"]["teamId"])]
    matches.sort(key=lambda m: m["matchDateTimeUTC"])

    def side(m):
        home = m["team1"]["teamId"] == HSV_ID
        opp = m["team2"] if home else m["team1"]
        return home, opp["shortName"] or opp["teamName"]

    last = next((m for m in reversed(matches) if m["matchIsFinished"]), None)
    nxt = next((m for m in matches if not m["matchIsFinished"]), None)
    out = {"rank": rank, "points": row["points"] if row else None, "last": None, "next": None}
    if last and last["matchResults"]:
        res = max(last["matchResults"], key=lambda r: r["resultTypeID"])  # 2 = final result
        home, opp = side(last)
        own, other = (res["pointsTeam1"], res["pointsTeam2"]) if home else (res["pointsTeam2"], res["pointsTeam1"])
        out["last"] = {"opp": opp, "home": home, "score": f"{own}:{other}",
                       "result": "S" if own > other else "U" if own == other else "N"}
    if nxt:
        home, opp = side(nxt)
        out["next"] = {"opp": opp, "home": home, "when": when(parse_utc(nxt["matchDateTimeUTC"]))}
    return out


def f1(now):
    base = "https://api.jolpi.ca/ergast/f1"
    races = get(f"{base}/current.json")["MRData"]["RaceTable"]["Races"]
    upcoming = [r for r in races if parse_utc(f"{r['date']}T{r.get('time', '00:00:00Z')}") > now]
    if not upcoming:  # season over: try next year's calendar
        try:
            upcoming = get(f"{base}/{now.year + 1}.json")["MRData"]["RaceTable"]["Races"]
        except Exception:
            upcoming = []
    nxt = None
    if upcoming:
        r = upcoming[0]
        start = parse_utc(f"{r['date']}T{r.get('time', '00:00:00Z')}")
        nxt = {"name": r["raceName"].replace("Grand Prix", "GP"), "where": r["Circuit"]["Location"]["country"],
               "when": when(start), "days": (start.date() - now.astimezone(TZ).date()).days}
    lists = get(f"{base}/current/driverStandings.json")["MRData"]["StandingsTable"]["StandingsLists"]
    top = []
    if lists:
        for d in lists[0]["DriverStandings"][:3]:
            top.append({"pos": d["position"], "name": d["Driver"]["familyName"], "points": d["points"]})
    return {"next": nxt, "top": top, "round": lists[0]["round"] if lists else None}


def nfl(now):
    base = f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/teams/{NFL_TEAM}/schedule"
    data = get(base)
    events = list(data.get("events", []))
    try:
        events += get(base + "?seasontype=3").get("events", [])  # playoffs, if any
    except Exception:
        pass
    events.sort(key=lambda e: e["date"])

    def parts(e):
        comp = e["competitions"][0]
        us = next(c for c in comp["competitors"] if c["team"]["abbreviation"].lower() == NFL_TEAM)
        them = next(c for c in comp["competitors"] if c is not us)
        return comp, us, them

    def score(c):
        s = c.get("score")
        return s.get("displayValue") if isinstance(s, dict) else s

    last = nxt = None
    for e in events:
        comp, us, them = parts(e)
        if comp["status"]["type"]["completed"]:
            last = (e, us, them)
        elif nxt is None:
            nxt = (e, us, them)
    out = {"record": data.get("team", {}).get("recordSummary"),
           "standing": re.sub(r"^(\d+)\w* in ", r"\1. ", data.get("team", {}).get("standingSummary") or ""),
           "last": None, "next": None}
    if last:
        e, us, them = last
        out["last"] = {"opp": them["team"]["abbreviation"], "home": us["homeAway"] == "home",
                       "score": f"{score(us)}:{score(them)}", "result": "S" if us.get("winner") else
                       "U" if score(us) == score(them) else "N"}
    if nxt:
        e, us, them = nxt
        out["next"] = {"opp": them["team"]["abbreviation"], "home": us["homeAway"] == "home",
                       "when": when(parse_utc(e["date"]))}
    return out


def main():
    now = datetime.now(timezone.utc)
    data = {"updated": now.astimezone(TZ).strftime("%d.%m. %H:%M")}
    for key, fn in (("hsv", hsv), ("f1", f1), ("nfl", nfl)):
        try:
            data[key] = fn(now)
        except Exception as e:  # one broken source must not hide the others
            data[key] = None
            print(f"{key}: {e}", file=sys.stderr)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False)
    os.chmod(tmp, 0o644)
    os.replace(tmp, OUT)
    if "-v" in sys.argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
