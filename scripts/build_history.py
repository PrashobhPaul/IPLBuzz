#!/usr/bin/env python3
"""Build IPLBuzz all-time history (2008 onward) from Cricsheet ball-by-ball data.

Runs in GitHub Actions. Downloads https://cricsheet.org/downloads/ipl_json.zip
and writes compact JSON into data/history/. Everything shown in the History
tab is derived here, in one place, from the ball-by-ball record.

Rules carried over from the project:
- Official records are the source of truth. The VERIFY tables below are the
  official champions / cap winners; any disagreement with the computed value
  is written to meta.json and printed, never silently "fixed".
- No inferred data: matches with no ball bowled are not in Cricsheet, so team
  records count matches with play only. meta.json says so.
"""
import io, json, os, sys, zipfile, urllib.request, datetime, collections, re

SRC = "https://cricsheet.org/downloads/ipl_json.zip"
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "history")

# Franchise lineage: every name a side has played under -> one code.
TEAM = {
    "Chennai Super Kings": "CSK", "Mumbai Indians": "MI",
    "Royal Challengers Bangalore": "RCB", "Royal Challengers Bengaluru": "RCB",
    "Kolkata Knight Riders": "KKR", "Rajasthan Royals": "RR",
    "Delhi Daredevils": "DC", "Delhi Capitals": "DC",
    "Kings XI Punjab": "PBKS", "Punjab Kings": "PBKS",
    "Sunrisers Hyderabad": "SRH", "Gujarat Titans": "GT",
    "Lucknow Super Giants": "LSG",
    "Deccan Chargers": "DCG", "Kochi Tuskers Kerala": "KTK",
    "Pune Warriors": "PWI", "Rising Pune Supergiant": "RPS",
    "Rising Pune Supergiants": "RPS", "Gujarat Lions": "GL",
}
DEFUNCT = {"DCG": "Deccan Chargers", "KTK": "Kochi Tuskers Kerala",
           "PWI": "Pune Warriors", "RPS": "Rising Pune Supergiant",
           "GL": "Gujarat Lions"}
CURRENT = ["CSK", "MI", "RCB", "KKR", "SRH", "DC", "PBKS", "RR", "GT", "LSG"]

# Official records, used only to verify the computed values.
VERIFY_CHAMPION = {2008: "RR", 2009: "DCG", 2010: "CSK", 2011: "CSK", 2012: "KKR",
    2013: "MI", 2014: "KKR", 2015: "MI", 2016: "SRH", 2017: "MI", 2018: "CSK",
    2019: "MI", 2020: "MI", 2021: "CSK", 2022: "GT", 2023: "CSK", 2024: "KKR",
    2025: "RCB", 2026: "RCB"}
VERIFY_ORANGE = {2008: "SE Marsh", 2009: "ML Hayden", 2010: "SR Tendulkar",
    2011: "CH Gayle", 2012: "CH Gayle", 2013: "MEK Hussey", 2014: "RV Uthappa",
    2015: "DA Warner", 2016: "V Kohli", 2017: "DA Warner", 2018: "KS Williamson",
    2019: "DA Warner", 2020: "KL Rahul", 2021: "RD Gaikwad", 2022: "JC Buttler",
    2023: "Shubman Gill", 2024: "V Kohli", 2025: "B Sai Sudharsan", 2026: "V Suryavanshi"}
VERIFY_PURPLE = {2008: "Sohail Tanvir", 2009: "RP Singh", 2010: "PP Ojha",
    2011: "SL Malinga", 2012: "M Morkel", 2013: "DJ Bravo", 2014: "MM Sharma",
    2015: "DJ Bravo", 2016: "B Kumar", 2017: "B Kumar", 2018: "AJ Tye",
    2019: "Imran Tahir", 2020: "K Rabada", 2021: "HV Patel", 2022: "YS Chahal",
    2023: "Mohammed Shami", 2024: "HV Patel", 2025: "M Prasidh Krishna", 2026: "K Rabada"}

BOWLER_WKT = {"bowled", "caught", "lbw", "stumped", "caught and bowled", "hit wicket"}
NOT_OUT_KINDS = {"retired hurt", "retired not out"}


def code(name):
    if name not in TEAM:
        raise SystemExit(f"Unknown team name in Cricsheet: {name!r} - add it to TEAM")
    return TEAM[name]


def load_matches():
    cache = os.environ.get("CRICSHEET_ZIP")
    if cache and os.path.exists(cache):
        raw = open(cache, "rb").read()
    else:
        req = urllib.request.Request(SRC, headers={"User-Agent": "IPLBuzz-data-builder"})
        raw = urllib.request.urlopen(req, timeout=180).read()
    z = zipfile.ZipFile(io.BytesIO(raw))
    out = []
    for n in z.namelist():
        if n.endswith(".json"):
            m = json.loads(z.read(n))
            m["_id"] = n[:-5]
            out.append(m)
    return out


def season_of(info):
    return int(info["dates"][0][:4])


def new_bat():
    return {"runs": 0, "balls": 0, "inns": 0, "outs": 0, "hs": 0, "hsNO": False,
            "f4": 0, "f6": 0, "c50": 0, "c100": 0}


def new_bowl():
    return {"balls": 0, "runs": 0, "wkts": 0, "inns": 0, "bb": [0, 0], "w5": 0, "w4": 0, "dots": 0}


def better_bb(a, b):  # (wkts, runs): more wkts, then fewer runs
    return (b[0] > a[0]) or (b[0] == a[0] and b[1] < a[1])


def main():
    matches = load_matches()
    matches.sort(key=lambda m: (m["info"]["dates"][0], m["_id"]))
    seasons = collections.defaultdict(list)
    for m in matches:
        seasons[season_of(m["info"])].append(m)

    career_bat = collections.defaultdict(new_bat)
    career_bowl = collections.defaultdict(new_bowl)
    career_meta = collections.defaultdict(lambda: {"seasons": set(), "teams": [], "matches": 0, "pom": 0})
    team_rec = {t: {"p": 0, "w": 0, "l": 0, "t": 0, "nr": 0, "titles": [], "finals": []} for t in list(TEAM.values())}
    h2h = {a: {b: {"p": 0, "w": 0, "l": 0, "t": 0, "nr": 0} for b in CURRENT if b != a} for a in CURRENT}
    inns_scores, team_totals, figures = [], [], []
    season_rows, mismatches, counts = [], [], {}

    for yr in sorted(seasons):
        ms = seasons[yr]
        counts[yr] = len(ms)
        s_bat = collections.defaultdict(new_bat)
        s_bowl = collections.defaultdict(new_bowl)
        s_team_of = {}
        final = None
        for m in ms:
            info = m["info"]
            t1, t2 = (code(x) for x in info["teams"])
            stage = (info.get("event") or {}).get("stage", "")
            if stage == "Final":
                final = m
            oc = info.get("outcome", {})
            res = "nr" if oc.get("result") == "no result" else ("t" if oc.get("result") == "tie" and "eliminator" not in oc else "r")
            winner = code(oc["winner"]) if "winner" in oc else (code(oc["eliminator"]) if "eliminator" in oc else None)
            for a, b in ((t1, t2), (t2, t1)):
                r = team_rec[a]; r["p"] += 1
                if winner == a: r["w"] += 1
                elif winner == b: r["l"] += 1
                elif res == "t": r["t"] += 1
                else: r["nr"] += 1
                if a in h2h and b in h2h[a]:
                    h = h2h[a][b]; h["p"] += 1
                    if winner == a: h["w"] += 1
                    elif winner == b: h["l"] += 1
                    elif res == "t": h["t"] += 1
                    else: h["nr"] += 1
            for p in info.get("player_of_match", []):
                career_meta[p]["pom"] += 1
            for tname, plist in info.get("players", {}).items():
                tc = code(tname)
                for p in plist:
                    cm = career_meta[p]
                    cm["seasons"].add(yr); cm["matches"] += 1
                    if not cm["teams"] or cm["teams"][-1] != tc:
                        if tc not in cm["teams"][-1:]:
                            cm["teams"].append(tc)
                    s_team_of[p] = tc
            date = info["dates"][0]
            for inn in m.get("innings", []):
                if inn.get("super_over"):
                    continue
                bt = code(inn["team"]); opp = t2 if bt == t1 else t1
                tot = wk = legal = 0
                ib = collections.defaultdict(lambda: {"r": 0, "b": 0, "out": False, "4": 0, "6": 0})
                iw = collections.defaultdict(lambda: {"b": 0, "r": 0, "w": 0, "d": 0})
                for ov in inn.get("overs", []):
                    for d in ov["deliveries"]:
                        ex = d.get("extras", {})
                        rb = d["runs"]["batter"]; tot += d["runs"]["total"]
                        wide = "wides" in ex; nb = "noballs" in ex
                        if not wide:
                            ib[d["batter"]]["b"] += 1
                        if not wide and not nb:
                            legal += 1; iw[d["bowler"]]["b"] += 1
                        ib[d["batter"]]["r"] += rb
                        if rb == 4 and not d["runs"].get("non_boundary"): ib[d["batter"]]["4"] += 1
                        if rb == 6 and not d["runs"].get("non_boundary"): ib[d["batter"]]["6"] += 1
                        conceded = rb + ex.get("wides", 0) + ex.get("noballs", 0)
                        iw[d["bowler"]]["r"] += conceded
                        if conceded == 0 and not wide and not nb and not ex.get("byes") is None:
                            pass
                        if d["runs"]["total"] == 0 and not wide and not nb:
                            iw[d["bowler"]]["d"] += 1
                        ib.setdefault(d["non_striker"], ib[d["non_striker"]])
                        for w in d.get("wickets", []):
                            if w["kind"] not in NOT_OUT_KINDS:
                                wk += 1; ib[w["player_out"]]["out"] = True
                            if w["kind"] in BOWLER_WKT:
                                iw[d["bowler"]]["w"] += 1
                team_totals.append({"team": bt, "vs": opp, "runs": tot, "wkts": wk, "overs": f"{legal//6}.{legal%6}" if legal % 6 else str(legal//6), "season": yr, "date": date, "match": m["_id"]})
                for p, x in ib.items():
                    for agg in (career_bat[p], s_bat[p]):
                        agg["inns"] += 1; agg["runs"] += x["r"]; agg["balls"] += x["b"]
                        agg["f4"] += x["4"]; agg["f6"] += x["6"]
                        if x["out"]: agg["outs"] += 1
                        if x["r"] >= 100: agg["c100"] += 1
                        elif x["r"] >= 50: agg["c50"] += 1
                        if x["r"] > agg["hs"] or (x["r"] == agg["hs"] and not x["out"]):
                            agg["hs"] = x["r"]; agg["hsNO"] = not x["out"]
                    if x["r"] >= 50:
                        inns_scores.append({"player": p, "team": bt, "vs": opp, "runs": x["r"], "balls": x["b"], "notOut": not x["out"], "f4": x["4"], "f6": x["6"], "season": yr, "date": date})
                for p, x in iw.items():
                    for agg in (career_bowl[p], s_bowl[p]):
                        agg["inns"] += 1; agg["balls"] += x["b"]; agg["runs"] += x["r"]; agg["wkts"] += x["w"]; agg["dots"] += x["d"]
                        if x["w"] >= 5: agg["w5"] += 1
                        elif x["w"] >= 4: agg["w4"] += 1
                        if better_bb(agg["bb"], [x["w"], x["r"]]): agg["bb"] = [x["w"], x["r"]]
                    if x["w"] >= 4:
                        figures.append({"player": p, "team": opp, "vs": bt, "wkts": x["w"], "runs": x["r"], "overs": f"{x['b']//6}.{x['b']%6}" if x['b'] % 6 else str(x['b']//6), "season": yr, "date": date})

        if final is None:
            final = ms[-1]
        fi = final["info"]; foc = fi.get("outcome", {})
        champ = code(foc["winner"]) if "winner" in foc else (code(foc["eliminator"]) if "eliminator" in foc else None)
        ft = [code(x) for x in fi["teams"]]
        runner = [t for t in ft if t != champ][0] if champ else None
        if champ: team_rec[champ]["titles"].append(yr)
        for t in ft: team_rec[t]["finals"].append(yr)
        oc_list = sorted(s_bat.items(), key=lambda kv: (-kv[1]["runs"], -(kv[1]["runs"] / kv[1]["balls"] if kv[1]["balls"] else 0)))
        pc_list = sorted(s_bowl.items(), key=lambda kv: (-kv[1]["wkts"], (kv[1]["runs"] / kv[1]["balls"] if kv[1]["balls"] else 99)))
        six_list = sorted(s_bat.items(), key=lambda kv: -kv[1]["f6"])
        orange, purple = oc_list[0], pc_list[0]
        res_txt = ""
        if "winner" in foc:
            by = foc.get("by", {})
            if "runs" in by: res_txt = f"{champ} won by {by['runs']} runs"
            elif "wickets" in by: res_txt = f"{champ} won by {by['wickets']} wickets"
            if foc.get("method"): res_txt += f" ({foc['method']})"
        elif "eliminator" in foc:
            res_txt = f"{champ} won the Super Over"
        row = {
            "season": yr, "matches": len(ms), "champion": champ, "runnerUp": runner,
            "final": {"date": fi["dates"][0], "venue": fi.get("venue"), "result": res_txt,
                      "pom": (fi.get("player_of_match") or [None])[0]},
            "orangeCap": {"player": orange[0], "team": s_team_of.get(orange[0]), "runs": orange[1]["runs"],
                          "sr": round(100 * orange[1]["runs"] / orange[1]["balls"], 1) if orange[1]["balls"] else None},
            "purpleCap": {"player": purple[0], "team": s_team_of.get(purple[0]), "wkts": purple[1]["wkts"],
                          "econ": round(6 * purple[1]["runs"] / purple[1]["balls"], 2) if purple[1]["balls"] else None},
            "mostSixes": {"player": six_list[0][0], "team": s_team_of.get(six_list[0][0]), "sixes": six_list[0][1]["f6"]},
            "topBat": [{"player": p, "team": s_team_of.get(p), "runs": v["runs"], "balls": v["balls"], "inns": v["inns"]} for p, v in oc_list[:5]],
            "topBowl": [{"player": p, "team": s_team_of.get(p), "wkts": v["wkts"], "runs": v["runs"], "balls": v["balls"]} for p, v in pc_list[:5]],
        }
        season_rows.append(row)
        for kind, table, got in (("champion", VERIFY_CHAMPION, champ),
                                 ("orangeCap", VERIFY_ORANGE, orange[0]),
                                 ("purpleCap", VERIFY_PURPLE, purple[0])):
            if yr in table and table[yr] != got:
                mismatches.append({"season": yr, "field": kind, "official": table[yr], "computed": got})

    # ---- career table ----
    players = {}
    for p in set(career_bat) | set(career_bowl) | set(career_meta):
        b = career_bat.get(p); w = career_bowl.get(p); cm = career_meta[p]
        row = {"m": cm["matches"], "seasons": sorted(cm["seasons"]), "teams": cm["teams"], "pom": cm["pom"]}
        if b and b["inns"]:
            row["bat"] = {"inns": b["inns"], "runs": b["runs"], "balls": b["balls"], "no": b["inns"] - b["outs"],
                          "hs": f"{b['hs']}{'*' if b['hsNO'] else ''}",
                          "avg": round(b["runs"] / b["outs"], 2) if b["outs"] else None,
                          "sr": round(100 * b["runs"] / b["balls"], 2) if b["balls"] else None,
                          "50": b["c50"], "100": b["c100"], "4s": b["f4"], "6s": b["f6"]}
        if w and w["balls"]:
            row["bowl"] = {"inns": w["inns"], "balls": w["balls"], "runs": w["runs"], "wkts": w["wkts"],
                           "econ": round(6 * w["runs"] / w["balls"], 2),
                           "avg": round(w["runs"] / w["wkts"], 2) if w["wkts"] else None,
                           "bb": f"{w['bb'][0]}/{w['bb'][1]}", "4w": w["w4"], "5w": w["w5"], "dots": w["dots"]}
        players[p] = row

    def top(key, n, filt=lambda r: True):
        return [dict(player=p, **v) for p, v in sorted(((p, r) for p, r in players.items() if filt(r)), key=key)[:n]]

    def bat_row(p):
        r = players[p]; b = r["bat"]
        return {"player": p, "teams": r["teams"], "seasons": f"{r['seasons'][0]}-{r['seasons'][-1]}", **b}

    def bowl_row(p):
        r = players[p]; w = r["bowl"]
        return {"player": p, "teams": r["teams"], "seasons": f"{r['seasons'][0]}-{r['seasons'][-1]}", **w}

    batters = [p for p in players if "bat" in players[p]]
    bowlers = [p for p in players if "bowl" in players[p]]
    records = {
        "mostRuns": [bat_row(p) for p in sorted(batters, key=lambda p: -players[p]["bat"]["runs"])[:50]],
        "mostWickets": [bowl_row(p) for p in sorted(bowlers, key=lambda p: (-players[p]["bowl"]["wkts"], players[p]["bowl"]["econ"]))[:50]],
        "mostSixes": [bat_row(p) for p in sorted(batters, key=lambda p: -players[p]["bat"]["6s"])[:25]],
        "mostHundreds": [bat_row(p) for p in sorted([p for p in batters if players[p]["bat"]["100"]], key=lambda p: (-players[p]["bat"]["100"], -players[p]["bat"]["runs"]))[:20]],
        "bestStrikeRate": [bat_row(p) for p in sorted([p for p in batters if players[p]["bat"]["balls"] >= 500], key=lambda p: -players[p]["bat"]["sr"])[:25]],
        "bestEconomy": [bowl_row(p) for p in sorted([p for p in bowlers if players[p]["bowl"]["balls"] >= 1000], key=lambda p: players[p]["bowl"]["econ"])[:25]],
        "mostPOM": [{"player": p, "pom": players[p]["pom"], "teams": players[p]["teams"]} for p in sorted(players, key=lambda p: -players[p]["pom"])[:20]],
        "highestScores": sorted(inns_scores, key=lambda r: (-r["runs"], r["balls"]))[:25],
        "bestFigures": sorted(figures, key=lambda r: (-r["wkts"], r["runs"]))[:25],
        "highestTotals": sorted(team_totals, key=lambda r: -r["runs"])[:20],
        "lowestTotals": sorted([t for t in team_totals if t["wkts"] == 10 or t["overs"] == "20"], key=lambda r: r["runs"])[:15],
    }
    for lst in ("highestTotals", "lowestTotals"):
        for r in records[lst]: r.pop("match", None)

    teams = {}
    for t, r in team_rec.items():
        if r["p"] == 0 or t in teams: continue
        teams[t] = {**r, "titles": sorted(set(r["titles"])), "finals": sorted(set(r["finals"])),
                    "winPct": round(100 * r["w"] / (r["p"] - r["nr"]), 1) if r["p"] - r["nr"] else None,
                    "defunct": t in DEFUNCT, "name": DEFUNCT.get(t)}

    # Partial-data guard: Cricsheet only ever adds matches, so a smaller set
    # than the one already published means a truncated or broken download.
    # Fail before writing anything, so the published files stay as they are.
    try:
        with open(os.path.join(OUT, "meta.json")) as f:
            published = json.load(f).get("matches", 0)
    except (OSError, ValueError):
        published = 0
    if len(matches) < published or len(season_rows) < len(VERIFY_CHAMPION):
        raise SystemExit(f"Refusing to write: {len(matches)} matches / {len(season_rows)} seasons "
                         f"is less than the {published} matches / {len(VERIFY_CHAMPION)} seasons already published")

    os.makedirs(OUT, exist_ok=True)
    now =datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    def dump(name, obj):
        with open(os.path.join(OUT, name), "w") as f:
            json.dump(obj, f, separators=(",", ":"), ensure_ascii=False)
    dump("seasons.json", season_rows)
    dump("records.json", records)
    dump("teams.json", teams)
    dump("h2h.json", h2h)
    dump("players.json", players)
    meta = {"source": "Cricsheet (cricsheet.org), ODbL", "sourceUrl": SRC, "generatedAt": now,
            "matches": len(matches), "matchesBySeason": counts,
            "note": "Matches abandoned without a ball bowled are not in Cricsheet, so they are not counted. Player names are as Cricsheet prints them.",
            "verification": {"checked": ["champion", "orangeCap", "purpleCap"], "mismatches": mismatches}}
    dump("meta.json", meta)
    print(json.dumps({"matches": len(matches), "seasons": len(season_rows), "mismatches": mismatches}, indent=1))


if __name__ == "__main__":
    main()
