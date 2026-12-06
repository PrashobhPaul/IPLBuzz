#!/usr/bin/env python3
"""Auction report cards: how each auction buy paid off in the season that followed.

Inputs (all generated or hand-checked elsewhere; nothing here is hand-edited):
  data/auction/<season>.json        prices, retentions, trades, injury replacements
  data/seasons/<season>/impact.json the season's Runs Added figures per player
  data/names.json                   official spelling -> display name maps
Output:
  data/auction/report-<season>.json

GRADING
  A bought player's status comes first, from the data:
    replaced, 0 matches       -> "Did not play - replaced" (not graded)
    replaced, 1-7 matches     -> "Partial season - replaced" (not graded)
    not replaced, 0 matches   -> "Did not play" (not graded)
    not replaced, 1-4 matches -> "Too few games" (not graded)
    5 or more matches         -> graded (a replaced player who still played 8+
                                 matches is graded, with the replacement noted)
  For each auction we fit  impact.total = a + b * ln(price)  by least squares over
  the graded buys. A buy's residual, divided by the residual standard deviation,
  is its z score:  > 1 Steal, 0.35..1 Good, -0.35..0.35 Fair, -1..-0.35 Overpaid,
  < -1 Bust.  Fewer than 7 matches is flagged as a small sample.
  Team grade: spend-weighted mean z over that team's graded buys ->
  A (>= 0.5), B (0.15..0.5), C (-0.15..0.15), D (-0.5..-0.15), E (< -0.5).
  A team grade resting on fewer than 3 graded buys, or on under half the spend, is
  marked thin.  Retentions and trades are listed with the same value figures but no grade:
  their prices are retention slabs or carried-over contracts, not bids.
"""
import json, math, os, sys

sys.path.insert(0, os.path.dirname(__file__))
from build_seasons import norm  # same name normalisation as the season builder

ROOT = os.path.join(os.path.dirname(__file__), "..")
SEASONS = (2025, 2026)
MIN_GRADED = 5
SMALL = 7
PARTIAL_MAX = 7
BANDS = ((1.0, "Steal"), (0.35, "Good"), (-0.35, "Fair"), (-1.0, "Overpaid"))
TEAM_BANDS = ((0.5, "A"), (0.15, "B"), (-0.15, "C"), (-0.5, "D"))


def grade(z):
    for lim, g in BANDS:
        if z > lim:
            return g
    return "Bust"


def team_grade(z):
    for lim, g in TEAM_BANDS:
        if z >= lim:
            return g
    return "E"


def load_aliases():
    n = json.load(open(os.path.join(ROOT, "data", "names.json")))
    out = {}
    for k in ("cricsheet", "curatedFixes", "auction"):
        out.update({a.replace("\xa0", " "): b for a, b in n.get(k, {}).items()})
    return out


def figures(p):
    """Season line for one player from impact.json (or zeros when he did not play)."""
    if not p:
        return {"m": 0, "bat": None, "bowl": None, "impact": {"bat": 0.0, "bowl": 0.0, "total": 0.0, "perMatch": 0.0}}
    bat = p.get("bat") or {}
    bowl = p.get("bowl") or {}
    return {
        "m": p["m"],
        "bat": {"runs": bat["runs"], "balls": bat["balls"], "sr": bat["sr"], "inns": bat["inns"]} if bat.get("inns") else None,
        "bowl": {"wkts": bowl["wkts"], "balls": bowl["balls"], "econ": bowl["econ"], "inns": bowl["inns"]} if bowl.get("balls") else None,
        "impact": {k: p["impact"][k] for k in ("bat", "bowl", "total", "perMatch")},
    }


def per10(price, total):
    return round(price / (total / 10), 2) if total > 0 else None


def build(season, aliases):
    A = json.load(open(os.path.join(ROOT, "data", "auction", f"{season}.json")))
    I = json.load(open(os.path.join(ROOT, "data", "seasons", str(season), "impact.json")))["players"]

    def resolve(name, team, extra=()):
        """Display name for an auction entry: exact, alias, then normalised spelling, within the team."""
        pool = {n for n, p in I.items() if p["team"] == team} | set(extra)
        for cand in (name, aliases.get(name)):
            if cand and cand in pool:
                return cand
        hits = [n for n in pool if norm(n) == norm(name)]
        return hits[0] if len(hits) == 1 else None

    teams, claimed = {}, set()
    for code, t in A["teams"].items():
        outs = {r["out"]: r for r in t.get("replacements", [])}
        repl_in = {r["in"] for r in t.get("replacements", [])}

        def entry(x, kind):
            disp = resolve(x["name"], code, outs)
            p = I.get(disp) if disp else None
            if p and p["team"] != code:
                p = None
            if p:
                claimed.add((code, disp))
            r = outs.get(disp) if disp else None
            f = figures(p)
            e = {"name": x["name"], "price": x["price"], "kind": kind, **f}
            if disp and disp != x["name"]:
                e["display"] = disp
            if r:
                e["replaced"] = {"reason": r["reason"], "by": r["in"] if r.get("inPrice") is not None else None}
            m = f["m"]
            if r and m == 0:
                e["status"] = "replaced"
            elif r and m <= PARTIAL_MAX:
                e["status"] = "partial"
            elif m == 0:
                e["status"] = "unused"
            elif m < MIN_GRADED:
                e["status"] = "limited"
            else:
                e["status"] = "graded"
                if m < SMALL:
                    e["small"] = True
            # value only means something once a player has had a proper run in the side
            e["per10"] = per10(x["price"], f["impact"]["total"]) if e["status"] == "graded" else None
            return e

        buys = [entry(x, "bought") for x in t.get("bought", [])]
        traded = {x["name"] for x in t.get("tradedIn", [])}  # a mini-auction squad list already includes trades
        keeps = [entry(x, "retained") for x in t.get("retained", []) if x["name"] not in traded] + \
                [entry(x, "traded") for x in t.get("tradedIn", [])]
        for n in repl_in:
            d = resolve(n, code)
            if d:
                claimed.add((code, d))
        teams[code] = {"buys": buys, "retained": keeps}

    # Every player who played for a team must be accounted for in its auction file;
    # anything left over is a spelling we failed to match, so stop rather than publish it.
    orphans = sorted(f"{p['team']} {n} ({p['m']} m)" for n, p in I.items() if (p["team"], n) not in claimed)
    if orphans:
        raise SystemExit(f"{season}: impact players not matched to the auction file: {orphans}")

    graded = [b for t in teams.values() for b in t["buys"] if b["status"] == "graded"]
    xs = [math.log(b["price"]) for b in graded]
    ys = [b["impact"]["total"] for b in graded]
    n = len(graded)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    icpt = my - slope * mx
    res = [y - (icpt + slope * x) for x, y in zip(xs, ys)]
    sd = math.sqrt(sum(r * r for r in res) / (n - 2))
    for b, r in zip(graded, res):
        b["expected"] = round(icpt + slope * math.log(b["price"]), 1)
        b["z"] = round(r / sd, 2)
        b["grade"] = grade(r / sd)
    # retentions: show what the auction curve would have expected at that price, no grade
    for t in teams.values():
        for e in t["retained"]:
            if e["status"] == "graded":
                e["expected"] = round(icpt + slope * math.log(e["price"]), 1)

    out_teams = {}
    for code, t in teams.items():
        g = [b for b in t["buys"] if b["status"] == "graded"]
        spend = round(sum(b["price"] for b in t["buys"]), 2)
        idle = [b for b in t["buys"] if b["status"] != "graded"]
        card = {
            "spend": spend,
            "gradedSpend": round(sum(b["price"] for b in g), 2),
            "graded": len(g),
            "idleSpend": round(sum(b["price"] for b in idle), 2),
            "impact": round(sum(b["impact"]["total"] for b in t["buys"]), 1),
            "purseLeft": A["teams"][code].get("purseLeft"),
            "buys": sorted(t["buys"], key=lambda b: (b["status"] != "graded", -(b.get("z") or 0), -b["price"])),
            "retained": sorted(t["retained"], key=lambda e: -e["price"]),
        }
        if g:
            w = sum(b["price"] for b in g)
            zt = sum(b["z"] * b["price"] for b in g) / w
            card["z"] = round(zt, 2)
            card["grade"] = team_grade(zt)
            # few graded buys, or most of the money on players who barely played: say so
            card["thin"] = len(g) < 3 or card["gradedSpend"] < 0.5 * spend
            best = max(g, key=lambda b: b["z"])
            worst = min(g, key=lambda b: b["z"])
            card["best"] = {"name": best["name"], "grade": best["grade"], "price": best["price"]}
            card["worst"] = {"name": worst["name"], "grade": worst["grade"], "price": worst["price"]}
        else:
            card["grade"] = None
        out_teams[code] = card

    order = sorted(out_teams, key=lambda c: -(out_teams[c].get("z") if out_teams[c].get("z") is not None else -9))
    league = sorted(graded, key=lambda b: -b["z"])
    pick = lambda b: {k: b[k] for k in ("name", "price", "m", "impact", "z", "grade", "per10", "expected") if k in b}
    code_of = {id(b): c for c, t in teams.items() for b in t["buys"]}
    steals = [dict(pick(b), team=code_of[id(b)]) for b in league[:6] if b["z"] > 0]
    busts = [dict(pick(b), team=code_of[id(b)]) for b in reversed(league[-6:]) if b["z"] < 0]
    counts = {}
    for t in teams.values():
        for b in t["buys"]:
            counts[b.get("grade") or b["status"]] = counts.get(b.get("grade") or b["status"], 0) + 1
    return {
        "season": season,
        "auction": A["type"],
        "auctionDate": A.get("date"),
        "model": {
            "fit": "impact.total = a + b * ln(price in crore), least squares over graded buys",
            "a": round(icpt, 2), "b": round(slope, 2), "residualSd": round(sd, 1), "gradedBuys": n,
            "minMatches": MIN_GRADED, "smallSample": SMALL,
            "bands": {"Steal": "z > 1", "Good": "0.35 to 1", "Fair": "-0.35 to 0.35", "Overpaid": "-1 to -0.35", "Bust": "z < -1"},
            "teamBands": {"A": ">= 0.5", "B": "0.15 to 0.5", "C": "-0.15 to 0.15", "D": "-0.5 to -0.15", "E": "< -0.5"},
            "impactModel": "Runs Added (see data/seasons/<season>/impact.json meta)",
        },
        "counts": counts,
        "order": order,
        "steals": steals,
        "busts": busts,
        "teams": out_teams,
        "sources": A.get("sources", []),
    }


def main():
    aliases = load_aliases()
    for y in SEASONS:
        if not os.path.exists(os.path.join(ROOT, "data", "seasons", str(y), "impact.json")):
            continue
        R = build(y, aliases)
        json.dump(R, open(os.path.join(ROOT, "data", "auction", f"report-{y}.json"), "w"), ensure_ascii=False, separators=(",", ":"))
        m = R["model"]
        print(y, R["auction"], f"graded {m['gradedBuys']}", f"fit a={m['a']} b={m['b']} sd={m['residualSd']}", R["counts"])
        print("  teams:", " ".join(f"{c}:{R['teams'][c]['grade']}({R['teams'][c].get('z')})" for c in R["order"]))
        print("  steals:", ", ".join(f"{s['name']} ({s['team']}, {s['price']} cr, {s['z']})" for s in R["steals"][:3]))
        print("  busts:", ", ".join(f"{s['name']} ({s['team']}, {s['price']} cr, {s['z']})" for s in R["busts"][:3]))


if __name__ == "__main__":
    main()
