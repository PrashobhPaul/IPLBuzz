#!/usr/bin/env python3
"""Scouting data for the IPL 2027 auction plans -> data/auction/scout-2027.json

From Cricsheet's IPL ball-by-ball records (ODbL), for the 2025 and 2026 seasons:

  players  every player's batting and bowling by phase and season, with his team that season.
           Phases: powerplay (overs 1-6), middle (7-15), death (16-20).
           bat  [runs, balls, outs]      balls exclude wides; outs are his dismissals
           bowl [balls, runs, wickets]   legal balls; runs exclude byes and leg-byes;
                                          wickets exclude run-outs, retirements and obstructing
  teams    each team's 2026 batting run rate and bowling economy per phase, with its rank
           among the ten teams (1 = best: highest run rate, lowest economy)
  last     for players with no 2025-26 IPL match: their last two IPL seasons (from 2015), summed, so a
           player like Ben Stokes (last IPL 2023) is not invisible to the plans

Keys are Cricsheet names (the history files use the same). Runs in GitHub Actions with the
history data; CRICSHEET_ZIP may point to a local copy of ipl_json.zip.
"""
import io, json, os, sys, time, urllib.request, zipfile
from collections import defaultdict

ROOT = os.path.join(os.path.dirname(__file__), "..")
SRC = "https://cricsheet.org/downloads/ipl_json.zip"
OUT = os.path.join(ROOT, "data", "auction", "scout-2027.json")
SEASONS = ("2025", "2026")
PHASES = ("pp", "mid", "death")
NOT_BOWLER = {"run out", "retired hurt", "retired out", "obstructing the field", "retired not out"}


def phase(over):
    return "pp" if over < 6 else "mid" if over < 15 else "death"


def season_of(info):
    s = str(info["season"])
    return s.split("/")[0] if "/" in s else s


def team_code():
    teams = {}
    for line in open(os.path.join(ROOT, "data", "seasons", "2026", "Teams.csv"), encoding="utf-8").read().splitlines()[1:]:
        f = line.split(",")
        teams[f[1]] = f[0]
    teams.update({"Royal Challengers Bangalore": "RCB", "Kings XI Punjab": "PBKS", "Delhi Daredevils": "DC"})
    return teams


def main():
    raw = open(os.environ["CRICSHEET_ZIP"], "rb").read() if os.environ.get("CRICSHEET_ZIP") else \
        urllib.request.urlopen(urllib.request.Request(SRC, headers={"User-Agent": "OverlytixBot/1.0"}), timeout=120).read()
    z = zipfile.ZipFile(io.BytesIO(raw))
    code = team_code()
    zero = lambda: {"bat": {p: [0, 0, 0] for p in PHASES}, "bowl": {p: [0, 0, 0] for p in PHASES}, "m": 0, "team": None}
    by = defaultdict(lambda: defaultdict(zero))                 # season -> player -> lines
    team = defaultdict(lambda: {"bat": {p: [0, 0, 0] for p in PHASES}, "bowl": {p: [0, 0, 0] for p in PHASES}})
    for n in z.namelist():
        if not n.endswith(".json"):
            continue
        d = json.loads(z.read(n))
        info = d["info"]
        s = season_of(info)
        keep = s in SEASONS
        for t, xi in info.get("players", {}).items():
            for p in xi:
                e = by[s][p]
                e["m"] += 1
                e["team"] = code.get(t, t)
        if not keep and int(s) < 2015:                          # older seasons only feed "last"; 2015 on is plenty
            continue
        for inn in d.get("innings", []):
            if inn.get("super_over"):
                continue
            bat_t = code.get(inn["team"], inn["team"])
            bowl_t = next((code.get(t, t) for t in info["teams"] if t != inn["team"]), None)
            for ov in inn.get("overs", []):
                ph = phase(ov["over"])
                for b in ov["deliveries"]:
                    ex = b.get("extras", {})
                    wide, nb = "wides" in ex, "noballs" in ex
                    r_bat = b["runs"]["batter"]
                    r_bowl = r_bat + ex.get("wides", 0) + ex.get("noballs", 0)
                    bb = by[s][b["batter"]]["bat"][ph]
                    bb[0] += r_bat
                    bb[1] += 0 if wide else 1
                    bw = by[s][b["bowler"]]["bowl"][ph]
                    bw[0] += 0 if (wide or nb) else 1
                    bw[1] += r_bowl
                    for w in b.get("wickets", []):
                        by[s][w["player_out"]]["bat"][ph][2] += 1
                        if w["kind"] not in NOT_BOWLER:
                            bw[2] += 1
                    if s == "2026":
                        tb, tw = team[bat_t]["bat"][ph], team[bowl_t]["bowl"][ph]
                        tb[0] += b["runs"]["total"]; tb[1] += 0 if (wide or nb) else 1
                        tw[0] += 0 if (wide or nb) else 1; tw[1] += b["runs"]["total"]
                        if b.get("wickets"):
                            tb[2] += len(b["wickets"]); tw[2] += len(b["wickets"])
    players = {}
    for s in SEASONS:
        for p, e in by[s].items():
            players.setdefault(p, {})[s] = e
    last = {}                                                  # his last two IPL seasons before 2025, summed
    for s in sorted((s for s in by if s not in SEASONS), key=int, reverse=True):
        for p, e in by[s].items():
            if p in players:
                continue
            if p not in last:
                last[p] = dict(json.loads(json.dumps(e)), season=int(s), seasons=[int(s)])
            elif len(last[p]["seasons"]) < 2:
                x = last[p]
                x["m"] += e["m"]; x["seasons"].append(int(s))
                for side in ("bat", "bowl"):
                    for ph in PHASES:
                        x[side][ph] = [a + b for a, b in zip(x[side][ph], e[side][ph])]
    teams = {}
    for t, e in team.items():
        row = {}
        for ph in PHASES:
            runs, balls, w = e["bat"][ph]
            row["bat_" + ph] = {"rr": round(6 * runs / balls, 2) if balls else None, "wkts": w, "balls": balls}
            balls_b, runs_b, w_b = e["bowl"][ph][0], e["bowl"][ph][1], e["bowl"][ph][2]
            row["bowl_" + ph] = {"econ": round(6 * runs_b / balls_b, 2) if balls_b else None, "wkts": w_b, "balls": balls_b}
        teams[t] = row
    for ph in PHASES:
        for side, key, rev in (("bat_", "rr", True), ("bowl_", "econ", False)):
            order = sorted(teams, key=lambda t: teams[t][side + ph][key], reverse=rev)
            for i, t in enumerate(order):
                teams[t][side + ph]["rank"] = i + 1
    doc = {"source": "Cricsheet IPL ball-by-ball (cricsheet.org), ODbL", "sourceUrl": SRC,
           "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "phases": {"pp": "overs 1-6", "mid": "overs 7-15", "death": "overs 16-20"},
           "fields": {"bat": "[runs, balls, outs]", "bowl": "[balls, runs, wickets]"},
           "teams": teams, "players": players, "last": last}
    json.dump(doc, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
    print(f"{len(players)} players with 2025-26 data, {len(last)} with older data, {len(teams)} teams")


if __name__ == "__main__":
    main()
