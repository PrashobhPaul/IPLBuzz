#!/usr/bin/env python3
"""Fair prices for the IPL 2027 auction pool -> data/auction/fair-2027.json

Inputs (all generated or hand-checked elsewhere):
  data/auction/2027.json             retained/released lists, purses, slots, and the
                                     official final list ("finalList") when published
  data/auction/2025.json, 2026.json  completed auctions (prices)
  data/auction/report-2025/2026.json graded buys: price and the season's Runs Added
  data/seasons/2025|2026/impact.json Runs Added per player
  data/seasons/2026/Squads.csv       roles (wicketkeepers)

METHOD
  1. Projected impact.  Per-match Runs Added, weighted 0.6 x 2026 + 0.4 x 2025 (weights
     renormalised when a player has one season; each season's weight is applied per match
     played, so a 3-match season cannot outweigh a 16-match one).  Runs Added is measured against the
     average player (0), but a team's real alternative is a fringe player: those who played
     1-4 matches in a season average about -5 per match (the replacement rate, computed
     here).  Rates from few matches are pulled toward that replacement rate by M / (M + 4),
     M = matches over both seasons.  Projected impact = rate x expected matches (the same
     weighted mean of matches played, capped at 14); value = projected impact over what a
     replacement player would add in those matches.  No 2025-26 IPL matches -> no fair price.
  2. Price curve.  Realised Runs Added explains under 1% of auction price (r about 0.07 over
     117 graded 2025-26 buys), so inverting a fitted price-vs-impact line would put nearly
     every player at the same price.  Instead the curve is matched by rank, the way a mini
     auction actually prices players: against the others on offer.  A player at the p-th
     percentile of value within this auction's pool (players with 2025-26 IPL data) is
     priced at the p-th percentile of prices paid in the 2026 mini auction (the 2027 auction
     is also a mini auction; mega-auction prices run higher and are not used).
  3. Range.  The projection's standard error comes from match-to-match noise, estimated
     from players with 5+ matches in both seasons; the range is the price curve at
     value -/+ 1 SE.  Fewer matches -> wider range.
  4. Fair price and range are never below the player's official reserve price.
"""
import bisect, csv, datetime, json, math, os, sys

sys.path.insert(0, os.path.dirname(__file__))
from build_seasons import norm

ROOT = os.path.join(os.path.dirname(__file__), "..")
W = {2026: 0.6, 2025: 0.4}
SHRINK_K = 4
MAX_M = 14
MIN_BOTH = 5
FLOOR = 0.3  # lowest reserve price; an unfilled slot costs at least this
TEMPLATE = {"wk": 2, "bat": 5, "ar": 6, "bowl": 8}  # minimum of each role in a 25-man squad
NEED_BONUS = 1.3
# Released-list spelling -> final-list spelling of the same player. Each was checked by team:
# the final list names the releasing team as the player's 2026 team (the builder re-checks).
SAME = {"AM Ghazanfar": "Allah Mohammad Ghazanfar", "Mahipal Lamror": "Mahipal Lomror",
        "Pravin Dubey": "Praveen Dubey", "Emanjot Chahal": "Emanjot Singh Chahal"}


def load(p):
    return json.load(open(os.path.join(ROOT, p)))


def aliases():
    n = load("data/names.json")
    out = {}
    for k in ("cricsheet", "curatedFixes", "auction"):
        out.update({a.replace("\xa0", " "): b for a, b in n.get(k, {}).items()})
    return out


def quantile(sorted_vals, q):
    """Linear-interpolated quantile, q in [0, 1]."""
    n = len(sorted_vals)
    x = q * (n - 1)
    i = int(math.floor(x))
    if i >= n - 1:
        return sorted_vals[-1]
    return sorted_vals[i] + (x - i) * (sorted_vals[i + 1] - sorted_vals[i])


def pct(sorted_vals, v):
    """Mid-rank percentile of v within sorted_vals, interpolated, in [0, 1]."""
    n = len(sorted_vals)
    if v <= sorted_vals[0]:
        return 0.0
    if v >= sorted_vals[-1]:
        return 1.0
    j = bisect.bisect_right(sorted_vals, v) - 1
    lo, hi = sorted_vals[j], sorted_vals[j + 1]
    frac = 0 if hi == lo else (v - lo) / (hi - lo)
    return (j + frac) / (n - 1)


def main():
    A = load("data/auction/2027.json")
    I = {y: load(f"data/seasons/{y}/impact.json")["players"] for y in W}
    AL = aliases()
    CS = {k: v for k, v in (A.get("cricsheetNames") or {}).items()}

    # ── price curve inputs
    graded = [b for y in W for t in load(f"data/auction/report-{y}.json")["teams"].values()
              for b in t["buys"] if b["status"] == "graded"]
    mini = load("data/auction/2026.json")
    mini_prices = sorted(b["price"] for t in mini["teams"].values() for b in t["bought"])
    lp = [math.log(b["price"]) for b in graded]
    im = [b["impact"]["total"] for b in graded]
    mlp, mim = sum(lp) / len(lp), sum(im) / len(im)
    r = sum((a - mlp) * (b - mim) for a, b in zip(lp, im)) / math.sqrt(
        sum((a - mlp) ** 2 for a in lp) * sum((b - mim) ** 2 for b in im))

    def pos(v):
        """Plotting position (r + 0.5) / n of v within the pool's values."""
        n = len(imp_ref)
        return (pct(imp_ref, v) * (n - 1) + 0.5) / n

    def curve(v):
        return quantile([math.log(p) for p in mini_prices], pos(v))

    # ── match-to-match noise: players with MIN_BOTH+ matches in both seasons
    both = [(I[2025][n], I[2026][n]) for n in I[2025] if n in I[2026]
            and I[2025][n]["m"] >= MIN_BOTH and I[2026][n]["m"] >= MIN_BOTH]
    d = [b["impact"]["perMatch"] - a["impact"]["perMatch"] for a, b in both]
    md = sum(d) / len(d)
    var_d = sum((x - md) ** 2 for x in d) / (len(d) - 1)
    inv_m = sum(1 / a["m"] + 1 / b["m"] for a, b in both) / len(both)
    sigma = math.sqrt(var_d / inv_m)  # SD of one match's Runs Added (treats all change as noise)
    pm5 = [a["impact"]["perMatch"] for a, _ in both]
    pm6 = [b["impact"]["perMatch"] for _, b in both]
    m5, m6 = sum(pm5) / len(pm5), sum(pm6) / len(pm6)
    yoy = sum((a - m5) * (b - m6) for a, b in zip(pm5, pm6)) / math.sqrt(
        sum((a - m5) ** 2 for a in pm5) * sum((b - m6) ** 2 for b in pm6))

    # replacement level: what fringe players (1-4 matches in a season) average per match
    fringe = [p for y in W for p in I[y].values() if 1 <= p["m"] <= 4]
    repl = sum(p["impact"]["total"] for p in fringe) / sum(p["m"] for p in fringe)

    def project(seasons):
        """(projected Runs Added, value over replacement, its SE, expected matches, rate, matches)."""
        # season weights 0.6 / 0.4 applied per match, so a 3-match season cannot outweigh a 16-match one
        a = {y: W[y] * s["m"] for y, s in seasons.items()}
        sa = sum(a.values())
        rate = sum(a[y] * s["impact"]["perMatch"] for y, s in seasons.items()) / sa
        M = sum(s["m"] for s in seasons.values())
        k = M / (M + SHRINK_K)
        rate = repl + k * (rate - repl)  # few matches -> pulled toward a fringe player's rate
        ws = sum(W[y] for y in seasons)
        exp_m = min(MAX_M, sum(W[y] * s["m"] for y, s in seasons.items()) / ws)
        se = k * sigma * math.sqrt(sum(W[y] ** 2 * s["m"] for y, s in seasons.items())) / sa
        return rate * exp_m, (rate - repl) * exp_m, se * exp_m, exp_m, rate, M

    keepers = set()
    with open(os.path.join(ROOT, "data/seasons/2026/Squads.csv")) as f:
        for row in csv.DictReader(f):
            if "keeper" in (row.get("role") or "").lower():
                keepers.add(row["player"])

    # ── who is in the pool
    final = (A.get("finalList") or {}).get("players") or []
    released = {p["name"]: (c, p) for c, t in A["teams"].items() for p in t["released"]}
    pool = []
    seen = set()
    for p in final:
        pool.append({"name": p["name"], "overseas": p["overseas"], "base": p["base"], "role": p["role"],
                     "set": p.get("setCode"), "sr": p["sr"], "country": p.get("country"),
                     "team26": p.get("ipl2026"), "status": p.get("status"), "inFinal": True})
        seen.add(norm(p["name"]))
    for n, (c, p) in released.items():
        if norm(SAME.get(n, n)) in seen:
            for q in pool:
                if norm(q["name"]) == norm(SAME.get(n, n)):
                    if n in SAME and q.get("team26") != c:
                        raise SystemExit(f"{n} -> {q['name']}: final list gives 2026 team {q.get('team26')}, released by {c}")
                    q["releasedBy"] = c
                    if n != q["name"]:
                        q["alsoKnownAs"] = n
            continue
        pool.append({"name": n, "overseas": bool(p.get("overseas")), "base": None, "role": None,
                     "team26": c, "releasedBy": c, "inFinal": False if final else None})

    retained = {norm(p["name"]) for t in A["teams"].values() for p in t["retained"]}
    LINK = {q["name"]: q["alsoKnownAs"] for q in pool if q.get("alsoKnownAs")}

    def resolve(name, y, team=None):
        """Display name in impact[y]: exact, alias, normalised; a team narrows a clash."""
        P = I[y]
        cands = []
        for nm in (name, LINK.get(name)):
            if nm:
                cands += [nm, CS.get(nm), AL.get(nm), AL.get(CS.get(nm) or "")]
        for c in cands:
            if c and c in P and (team is None or y != 2026 or P[c]["team"] == team):
                return c
        hits = [n for n in P if norm(n) == norm(name)]
        if team and y == 2026:
            hits = [n for n in hits if P[n]["team"] == team] or hits
        return hits[0] if len(hits) == 1 else None

    claimed = {y: {} for y in W}
    out, by_name, warn = [], {}, []
    for q in pool:
        e = dict(q)
        seasons = {}
        dup = None
        for y in W:
            d_ = resolve(q["name"], y, q.get("team26") if y == 2026 else None)
            if d_ and d_ in claimed[y] and claimed[y][d_] != q["name"]:
                other = by_name[claimed[y][d_]]
                # a released player listed under another spelling in the final list: same
                # record, and the final list names the releasing team as his 2026 team
                if not q["inFinal"] and other["inFinal"] and other.get("team26") == q.get("team26"):
                    other["releasedBy"] = q["releasedBy"]
                    other.setdefault("alsoKnownAs", q["name"])
                    dup = other
                    break
                raise SystemExit(f"{q['name']}: {y} record {d_} already matched to {claimed[y][d_]}")
            if d_:
                claimed[y][d_] = q["name"]
                rec = I[y][d_]
                if rec["m"] > 0:
                    seasons[y] = rec
        if dup:
            continue
        by_name[q["name"]] = e
        if q.get("team26") and q["inFinal"] and 2026 not in seasons:
            warn.append(f"{q['name']} ({q['team26']})")
        if q.get("team26") and 2026 in seasons and seasons[2026]["team"] != q["team26"]:
            raise SystemExit(f"{q['name']}: listed with {q['team26']} in 2026 but matched a {seasons[2026]['team']} record")
        e["seasons"] = {str(y): {"team": s["team"], "m": s["m"], "impact": s["impact"]["total"],
                                 "perMatch": s["impact"]["perMatch"]} for y, s in sorted(seasons.items())}
        if not e["role"]:
            # role from the data: balls bowled vs faced per match (keepers from the 2026 squads)
            bb = sum((s.get("bowl") or {}).get("balls", 0) for s in seasons.values())
            bf = sum((s.get("bat") or {}).get("balls", 0) for s in seasons.values())
            mm = sum(s["m"] for s in seasons.values()) or 1
            if not seasons:
                e["role"] = None
            elif any(n in keepers for n in (q["name"], resolve(q["name"], 2026) or "")):
                e["role"] = "wk"
            elif bb / mm >= 12 and bf / mm >= 8:
                e["role"] = "ar"
            elif bb / mm >= 12:
                e["role"] = "bowl"
            else:
                e["role"] = "bat"
            e["roleFrom"] = "data"
        if not seasons:
            e["fair"] = None
            e["why"] = "no IPL data 2025–26"
            out.append(e)
            continue
        proj, var, se, exp_m, rate, M = project(seasons)
        e.update({"proj": round(proj, 1), "rate": round(rate, 2), "expM": round(exp_m, 1), "matches": M,
                  "var": round(var, 1), "small": M < 7, "_v": var, "_se": se})
        out.append(e)

    # ── price: rank within this auction's pool (players with 2025-26 data who are on the
    #    final list, or all released players before it exists) -> same rank among 2026 prices
    ref = [e for e in out if "_v" in e and (e["inFinal"] is not False)]
    imp_ref = sorted(e["_v"] for e in ref)
    for e in out:
        if "_v" not in e:
            continue
        base = e["base"] or 0
        v, se = e.pop("_v"), e.pop("_se")
        fair, lo, hi = (max(base, math.exp(curve(x))) for x in (v, v - se, v + se))
        e.update({"fair": round(fair, 2), "lo": round(lo, 2), "hi": round(hi, 2),
                  "pct": round(100 * pos(v)), "atBase": bool(base) and math.exp(curve(v)) <= base})

    if warn:
        print(f"note: {len(warn)} final-list players with a 2026 team have no 2026 matches on record "
              "(did not play, or a spelling to check):", ", ".join(warn))
    out.sort(key=lambda e: (e["fair"] is None, -(e["fair"] or 0), -(e.get("proj") or 0)))

    # ── best value targets per team: most value over replacement for the purse, within slots
    #    and overseas slots, priced at fair value; any slot left over costs at least FLOOR.
    avail = [e for e in out if e["fair"] is not None and e.get("var", 0) > 0 and e["inFinal"] is not False
             and norm(e["name"]) not in retained]

    # role needs: retained squad (2026 squad roles) against a simple 25-man template
    roles26 = {}
    with open(os.path.join(ROOT, "data/seasons/2026/Squads.csv")) as f:
        for row in csv.DictReader(f):
            r_ = row.get("role") or ""
            roles26[norm(row["player"])] = ("wk" if "keeper" in r_.lower() else "bowl" if r_ == "Bowler"
                                            else "ar" if "allrounder" in r_.lower() else "bat" if r_ else None)

    def needs(t):
        have = {k: 0 for k in TEMPLATE}
        for p in t["retained"]:
            r_ = roles26.get(norm(p["name"]))
            if r_:
                have[r_] += 1
        return {k: TEMPLATE[k] - have[k] for k in TEMPLATE if have[k] < TEMPLATE[k]}

    def plan(t):
        n, os_, purse = t["slots"], t["overseasSlots"], t["purseLeft"]
        need = needs(t)

        def pick(lam):
            ch, spend, nos, left = [], 0.0, 0, dict(need)
            pool_ = list(avail)
            while pool_ and len(ch) < n:
                # a player in a role the squad is short of counts NEED_BONUS times his value
                sc = lambda e: e["var"] * (NEED_BONUS if left.get(e["role"], 0) > 0 else 1) - lam * e["fair"]
                ok = [e for e in pool_ if not (e["overseas"] and nos >= os_)
                      and spend + e["fair"] + FLOOR * (n - len(ch) - 1) <= purse and sc(e) > 0]
                if not ok:
                    break
                e = max(ok, key=sc)
                pool_.remove(e)
                ch.append(e); spend += e["fair"]; nos += e["overseas"]
                if left.get(e["role"], 0) > 0:
                    left[e["role"]] -= 1
            return ch, spend
        best = None
        for lam in [x / 2 for x in range(0, 101)]:  # value given up per crore spent
            ch, spend = pick(lam)
            tot = sum(e["var"] * (NEED_BONUS if e["role"] in need else 1) for e in ch)
            if best is None or tot > best[0] + 1e-9:
                best = (tot, ch, spend, lam)
        tot, ch, spend, lam = best
        left, fills = dict(need), set()
        for e in sorted(ch, key=lambda e: -e["var"] * (NEED_BONUS if e["role"] in need else 1)):
            if left.get(e["role"], 0) > 0:
                left[e["role"]] -= 1
                fills.add(e["name"])
        return {"targets": [{"name": e["name"], "fair": e["fair"], "lo": e["lo"], "hi": e["hi"], "proj": e["proj"],
                             "var": e["var"], "role": e["role"], "overseas": e["overseas"], "base": e["base"],
                             "need": e["name"] in fills}
                            for e in sorted(ch, key=lambda e: -e["var"] * (NEED_BONUS if e["name"] in fills else 1))],
                "spend": round(spend, 2), "var": round(sum(e["var"] for e in ch), 1), "needs": need,
                "fill": n - len(ch), "left": round(t["purseLeft"] - spend, 2)}

    teams = {c: plan(t) for c, t in A["teams"].items()}

    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    F = A.get("finalList")
    R = {
        "season": 2027, "auction": A["type"], "generatedAt": now,
        "impactBuiltAt": max(load(f"data/seasons/{y}/impact.json")["meta"].get("generatedAt", "") for y in W),
        "pool": "official final list" if F else "released players (final list not yet published or not reachable)",
        "finalList": {k: F[k] for k in ("date", "url", "pdf", "count")} if F else None,
        "model": {
            "projection": "0.6 x 2026 + 0.4 x 2025 Runs Added per match (weights applied per match played; renormalised for one season), pulled toward the replacement rate by M/(M+4), x expected matches (weighted mean, max 14)",
            "replacementPerMatch": round(repl, 2), "replacement": "matches-weighted Runs Added per match of players with 1-4 matches in a season, 2025-26",
            "curve": "rank-matched: rank of value over replacement within this auction's pool (players with 2025-26 IPL data) -> same rank among 2026 mini-auction prices, plotting position (r+0.5)/n",
            "curvePlayers": len(imp_ref), "priceImpactBuys": len(graded), "miniPrices": len(mini_prices),
            "miniMedian": round(quantile(mini_prices, 0.5), 2), "miniMax": mini_prices[-1],
            "priceImpactR": round(r, 3), "yearToYearR": round(yoy, 3), "yearToYearPlayers": len(both),
            "matchSd": round(sigma, 1), "shrinkK": SHRINK_K, "maxMatches": MAX_M,
            "range": "price curve at projection -/+ 1 standard error", "floor": "never below the official reserve price",
            "targets": "most value over replacement for the purse, within slots and overseas slots, at fair price; a role the retained squad is short of (template: 2 keepers, 5 batters, 6 all-rounders, 8 bowlers) counts 1.3x; leftover slots costed at 0.30 cr",
        },
        "counts": {"pool": len(out), "priced": sum(e["fair"] is not None for e in out),
                   "noData": sum(e["fair"] is None for e in out), "atBase": sum(bool(e.get("atBase")) for e in out)},
        "players": out,
        "teams": teams,
    }
    json.dump(R, open(os.path.join(ROOT, "data/auction/fair-2027.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    m = R["model"]
    print(f"fair 2027: pool {len(out)} ({R['pool']}); priced {R['counts']['priced']}, no data {R['counts']['noData']}")
    print(f"  price~impact r={m['priceImpactR']}  year-to-year r={m['yearToYearR']} (n={m['yearToYearPlayers']})  match SD={m['matchSd']}")
    for e in out[:8]:
        print(f"  {e['name']:<24} fair {e['fair']:>6} ({e['lo']}-{e['hi']})  value {e['var']:>6}  proj {e['proj']:>6}  base {e['base']}")
    for c in A["teams"]:
        print(" ", c, [(t["name"], t["fair"]) for t in teams[c]["targets"]][:5])


if __name__ == "__main__":
    main()
