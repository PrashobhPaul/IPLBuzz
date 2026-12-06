#!/usr/bin/env python3
"""Build per-season data (2025 onward) from Cricsheet ball-by-ball records.

For each season it writes data/seasons/<season>/ in the same CSV layout the app
already reads (Schedule, Points, Batting, Bowling, FOW, Partnerships, Overs,
Squads, Teams), plus impact.json: every player's season figures, phase splits
and Runs Added (the impact model below).

A season listed in data/seasons/curated.json keeps its hand-checked CSVs; for
it the builder only writes impact.json and a check report comparing the
generated scorecards with the curated ones.

IMPACT MODEL (Runs Added)
  Expected runs E(b, w): average runs a side goes on to score from ball b
  (0-119 legal balls bowled) with w wickets down, fitted on first innings of
  the "impact player" era (2023 onward) and smoothed per over.
  Every delivery changes the expected total by
      value = runs on the ball + E(after) - E(before)
  The striker is credited with batter runs + the change from using up a ball;
  a dismissed batter carries the cost of losing the wicket; the bowler is
  charged the negative of both (byes and leg byes excepted, run outs carry
  no wicket for the bowler). Values are then centred on that season's average
  per ball, so 0 = an average IPL batter or bowler that season.
  Fielding, keeping and captaincy are not counted.
"""
import collections, csv, datetime, io, json, math, os, re, sys, urllib.request, zipfile

ROOT = os.path.join(os.path.dirname(__file__), "..")
SEASONS_DIR = os.path.join(ROOT, "data", "seasons")
FIRST_SEASON = 2025
MODEL_SEASONS_FROM = 2023
SRC = "https://cricsheet.org/downloads/ipl_json.zip"
NAMES_SRC = "https://cricsheet.org/register/names.csv"

TEAM = {"Chennai Super Kings": "CSK", "Mumbai Indians": "MI", "Royal Challengers Bangalore": "RCB",
        "Royal Challengers Bengaluru": "RCB", "Kolkata Knight Riders": "KKR", "Rajasthan Royals": "RR",
        "Delhi Capitals": "DC", "Punjab Kings": "PBKS", "Sunrisers Hyderabad": "SRH",
        "Gujarat Titans": "GT", "Lucknow Super Giants": "LSG"}
BOWLER_WKT = {"bowled", "caught", "lbw", "stumped", "caught and bowled", "hit wicket"}
NOT_OUT = {"retired hurt", "retired not out"}
PHASES = (("pp", 0, 6), ("mid", 6, 15), ("death", 15, 20))


def get(url, env):
    p = os.environ.get(env)
    if p and os.path.exists(p):
        return open(p, "rb").read()
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "IPLBuzz-data-builder"}), timeout=180).read()


def code(t):
    if t not in TEAM:
        raise SystemExit(f"Unknown team {t!r}")
    return TEAM[t]


def phase_of(over):
    for p, a, b in PHASES:
        if a <= over < b:
            return p
    return "death"


# ───────────────────────── names ─────────────────────────
def norm(s):
    return re.sub(r"[^a-z ]", "", s.lower().replace("-", " ")).strip()


class Names:
    """Cricsheet name -> official display name, resolved within a team's squad for that season."""

    def __init__(self, names_csv, registry):
        nf = os.path.join(ROOT, "data", "names.json")
        self.override = json.load(open(nf))["cricsheet"] if os.path.exists(nf) else {}
        self.alts = collections.defaultdict(list)
        for r in csv.DictReader(io.StringIO(names_csv)):
            self.alts[r["identifier"]].append(r["name"])
        self.registry = registry  # cricsheet name -> identifier
        self.unresolved = set()

    def resolve(self, cs_name, team_pool, all_pool):
        if cs_name in self.override:
            return self.override[cs_name]
        for pool in (team_pool, all_pool):
            hit = self._match(cs_name, pool)
            if hit:
                return hit
        pid = self.registry.get(cs_name)
        alts = self.alts.get(pid, []) if pid else []
        full = [a for a in alts if len(a.split()) >= 2 and not re.fullmatch(r"[A-Z]{1,4}", a.split()[0])]
        if full:
            return max(full, key=len)
        self.unresolved.add(cs_name)
        return cs_name

    def _match(self, cs_name, pool):
        if cs_name in pool:
            return cs_name
        pid = self.registry.get(cs_name)
        alts = self.alts.get(pid, []) if pid else []
        npool = {norm(p): p for p in pool}
        for a in alts:
            if norm(a) in npool:
                return npool[norm(a)]
        toks = cs_name.split()
        if len(toks) >= 2:
            sur, first = norm(toks[-1]), toks[0]
            cands = []
            for p in pool:
                pt = p.split()
                if len(pt) < 2 or norm(pt[-1]) != sur:
                    continue
                if norm(pt[0]) == norm(first) or (re.fullmatch(r"[A-Z]{1,4}", first) and pt[0][0].upper() == first[0]):
                    cands.append(p)
            if len(cands) == 1:
                return cands[0]
        return None


def squad_pools(season):
    """Official full names per team for a season, from data/auction/<season>.json and curated squads."""
    pools = collections.defaultdict(set)
    p = os.path.join(ROOT, "data", "auction", f"{season}.json")
    if os.path.exists(p):
        A = json.load(open(p))
        for c, t in A["teams"].items():
            for k in ("retained", "bought", "tradedIn"):
                for x in t.get(k, []):
                    pools[c].add(x["name"])
            for x in t.get("replacements", []):
                pools[c].add(x["in"])
    sq = os.path.join(SEASONS_DIR, str(season), "Squads.csv")
    if os.path.exists(sq):
        for r in csv.DictReader(open(sq)):
            pools[r["team"]].add(r["player"])
    return pools


# ───────────────────────── expected-runs model ─────────────────────────
def fit_expected_runs(matches):
    tot = collections.defaultdict(float)
    cnt = collections.defaultdict(int)
    for m in matches:
        if int(m["info"]["dates"][0][:4]) < MODEL_SEASONS_FROM:
            continue
        inns = [i for i in m.get("innings", []) if not i.get("super_over")]
        if not inns:
            continue
        inn = inns[0]
        seq, b, w, total = [], 0, 0, 0
        for ov in inn.get("overs", []):
            for d in ov["deliveries"]:
                ex = d.get("extras", {})
                seq.append((b, w, total))
                total += d["runs"]["total"]
                if "wides" not in ex and "noballs" not in ex:
                    b += 1
                w += sum(1 for x in d.get("wickets", []) if x["kind"] not in NOT_OUT)
        for (bb, ww, t0) in seq:
            k = (min(bb // 6, 19), min(ww, 9))
            tot[k] += total - t0
            cnt[k] += 1
    # Fit the Duckworth-Lewis-style form E(u, w) = Z0 * F(w) * (1 - exp(-b * u / F(w))),
    # u = overs remaining, F(0) = 1 and F falling with each wicket. The smooth form fills
    # sparse states (e.g. 0 down after 15 overs) and keeps wicket costs consistent.
    cells = [((20 - o), w, tot[(o, w)] / cnt[(o, w)], cnt[(o, w)]) for (o, w) in cnt if cnt[(o, w)] >= 20]

    def model(params, u, w):
        z0, bb = params[0], params[1]
        f = 1.0 if w == 0 else params[1 + w]
        return z0 * f * (1 - math.exp(-bb * u / f))

    def loss(params):
        fs = [1.0] + params[2:]
        if any(fs[i + 1] > fs[i] or fs[i + 1] <= 0.02 for i in range(len(fs) - 1)):
            return 1e18
        return sum(n * (model(params, u, w) - y) ** 2 for u, w, y, n in cells)

    params = [250.0, 0.5] + [0.93, 0.85, 0.75, 0.64, 0.52, 0.40, 0.29, 0.19, 0.1]
    step = [20.0, 0.1] + [0.05] * 9
    best = loss(params)
    for _ in range(400):
        improved = False
        for i in range(len(params)):
            for sgn in (1, -1):
                trial = params[:]; trial[i] += sgn * step[i]
                l = loss(trial)
                if l < best:
                    params, best, improved = trial, l, True
        if not improved:
            step = [x / 2 for x in step]
            if max(step[2:]) < 1e-4 and step[0] < 1e-3:
                break
    E = [[model(params, 20 - o, w) for w in range(10)] + [0.0] for o in range(20)] + [[0.0] * 11]
    fit_info = {"Z0": round(params[0], 2), "b": round(params[1], 4), "F": [1.0] + [round(x, 4) for x in params[2:]]}
    return E, {"form": "E(u,w) = Z0*F(w)*(1-exp(-b*u/F(w))), u = overs remaining", **fit_info,
               "table": {f"{o}": [round(E[o][w], 2) for w in range(10)] for o in range(20)}}


def E_at(E, balls, wk):
    if balls >= 120 or wk >= 10:
        return 0.0
    o, r = divmod(balls, 6)
    a = E[o][wk]
    b = E[o + 1][wk] if o + 1 < 20 else 0.0
    return a + (b - a) * r / 6  # interpolate within the over


# ───────────────────────── season build ─────────────────────────
def fmt_overs(legal):
    return f"{legal // 6}.{legal % 6}" if legal % 6 else str(legal // 6)


def dismissal_text(w, bowler, nm):
    k = w["kind"]
    f = [nm(x.get("name", "")) for x in w.get("fielders", []) if x.get("name")]
    b = nm(bowler)
    if k == "caught": return f"c {f[0] if f else 'sub'} b {b}", b
    if k == "caught and bowled": return f"c & b {b}", b
    if k == "bowled": return f"b {b}", b
    if k == "lbw": return f"lbw b {b}", b
    if k == "stumped": return f"st {f[0] if f else ''} b {b}", b
    if k == "hit wicket": return f"hit wicket b {b}", b
    if k == "run out": return f"run out ({'/'.join(f)})" if f else "run out", ""
    return k, ""


def build_season(season, ms, E, names_csv, curated):
    ex_path = os.path.join(SEASONS_DIR, str(season), "excluded.json")
    excluded = {x["cricsheet"] for x in json.load(open(ex_path))} if os.path.exists(ex_path) else set()
    ms = [m for m in ms if m["_id"] not in excluded]
    ab_path = os.path.join(SEASONS_DIR, str(season), "abandoned.json")
    abandoned = json.load(open(ab_path)) if os.path.exists(ab_path) else []
    pools = squad_pools(season)
    registry = {}
    for m in ms:
        registry.update(m["info"].get("registry", {}).get("people", {}))
    N = Names(names_csv, registry)
    team_of_player = {}
    for m in ms:
        for t, pl in m["info"].get("players", {}).items():
            for p in pl:
                team_of_player[(m["_id"], p)] = code(t)

    all_names = set().union(*pools.values()) if pools else set()
    for y in (season - 1, season + 1):  # neighbouring seasons' squads help with continuity
        for v in squad_pools(y).values():
            all_names |= v

    def nm_for(mid):
        cache = {}
        def nm(p):
            if not p: return p
            if p not in cache:
                cache[p] = N.resolve(p, pools.get(team_of_player.get((mid, p)), set()), all_names)
            return cache[p]
        return nm

    # league / playoffs ordering
    def stage(m):
        return (m["info"].get("event") or {}).get("stage", "")
    league = sorted([m for m in ms if not stage(m)] + [{"_abandoned": a, "info": {"dates": [a["date"]]}} for a in abandoned],
                    key=lambda m: (m["info"]["dates"][0], (m["info"].get("event") or {}).get("match_number", 0)))
    po_order = {"Qualifier 1": 1, "Eliminator": 2, "Qualifier 2": 3, "Final": 4}
    playoffs = sorted([m for m in ms if stage(m)], key=lambda m: (m["info"]["dates"][0], po_order.get(stage(m), 9)))
    ordered = league + playoffs

    sched, bat_rows, bowl_rows, fow_rows, part_rows, over_rows = [], [], [], [], [], []
    pts = {c: {"m": 0, "w": 0, "l": 0, "nr": 0, "pts": 0, "rf": 0, "bf": 0, "ra": 0, "bb": 0} for c in set(code(t) for m in ms for t in m["info"]["teams"])}
    # impact accumulators
    P = collections.defaultdict(lambda: {"team": None, "m": set(), "bat": collections.Counter(), "bowl": collections.Counter(),
                                         "bph": {p: collections.Counter() for p, _, _ in PHASES},
                                         "wph": {p: collections.Counter() for p, _, _ in PHASES},
                                         "va": 0.0, "vw": 0.0})
    league_bat_balls = league_bowl_balls = 0
    league_bat_val = league_bowl_val = 0.0

    for no, m in enumerate(ordered, 1):
        if "_abandoned" in m:
            a = m["_abandoned"]; d = datetime.date.fromisoformat(a["date"])
            sched.append([no, d.strftime("%a, %b %-d"), d.strftime("%b %-d"), a["teams"][0], a["teams"][1], "", a.get("venue", ""), True,
                          "Match abandoned without a ball bowled", "", "", "", "", True, "", "", a["teams"][0], a["teams"][1], ""])
            for t in a["teams"]:
                pts[t]["m"] += 1; pts[t]["nr"] += 1; pts[t]["pts"] += 1
            continue
        info, mid = m["info"], m["_id"]
        nm = nm_for(mid)
        t1, t2 = (code(x) for x in info["teams"])
        oc = info.get("outcome", {})
        inns = [i for i in m.get("innings", []) if not i.get("super_over")]
        scores = {}
        for p in info.get("players", {}):
            for x in info["players"][p]:
                P[nm(x)]["m"].add(mid); P[nm(x)]["team"] = code(p)
        for ii, inn in enumerate(inns, 1):
            bt = code(inn["team"]); bw = t2 if bt == t1 else t1
            target_overs = (inn.get("target") or {}).get("overs")
            total = wk = legal = 0
            order, bat = [], collections.OrderedDict()
            bowl = collections.OrderedDict()
            part = {"a": None, "b": None, "r": 0, "bl": 0}
            over_runs = collections.Counter(); over_w = collections.Counter()
            for ov in inn.get("overs", []):
                for d in ov["deliveries"]:
                    ex = d.get("extras", {})
                    s, ns, b = d["batter"], d["non_striker"], d["bowler"]
                    for x in (s, ns):
                        if x not in bat:
                            bat[x] = {"r": 0, "b": 0, "4": 0, "6": 0, "dis": "not out", "bwl": ""}
                    if b not in bowl:
                        bowl[b] = {"balls": 0, "r": 0, "w": 0, "wd": 0, "nb": 0}
                    wide, nb = "wides" in ex, "noballs" in ex
                    rb, rt = d["runs"]["batter"], d["runs"]["total"]
                    is_legal = not wide and not nb
                    # impact
                    e0 = E_at(E, legal, wk)
                    e1 = E_at(E, legal + (1 if is_legal else 0), wk)
                    ball_part = e1 - e0
                    wk_after = wk
                    wkts = [w for w in d.get("wickets", []) if w["kind"] not in NOT_OUT]
                    if not wide:
                        bat[s]["b"] += 1
                    bat[s]["r"] += rb
                    if rb == 4 and not d["runs"].get("non_boundary"): bat[s]["4"] += 1
                    if rb == 6 and not d["runs"].get("non_boundary"): bat[s]["6"] += 1
                    conceded = rb + ex.get("wides", 0) + ex.get("noballs", 0)
                    bowl[b]["r"] += conceded
                    if wide: bowl[b]["wd"] += 1
                    if nb: bowl[b]["nb"] += 1
                    if is_legal: bowl[b]["balls"] += 1
                    ph = phase_of(legal // 6)
                    sv = nm(s); bv = nm(b)
                    bat_val = rb + (ball_part if not wide else 0.0)
                    bowl_val = -(conceded + (ball_part if is_legal else 0.0))
                    for w in wkts:
                        e_before = E_at(E, legal + (1 if is_legal else 0), wk_after)
                        e_after = E_at(E, legal + (1 if is_legal else 0), wk_after + 1)
                        loss = e_after - e_before
                        P[nm(w["player_out"])]["va"] += loss
                        league_bat_val += loss
                        if w["kind"] in BOWLER_WKT:
                            bowl_val -= loss
                            bowl[b]["w"] += 1
                            P[bv]["wph"][ph]["w"] += 1
                        wk_after += 1
                    if not wide:
                        P[sv]["va"] += bat_val; league_bat_val += bat_val
                        league_bat_balls += 1
                        P[sv]["bph"][ph]["r"] += rb; P[sv]["bph"][ph]["b"] += 1
                    else:
                        P[sv]["va"] += 0.0
                    P[bv]["vw"] += bowl_val; league_bowl_val += bowl_val
                    if is_legal:
                        league_bowl_balls += 1
                        P[bv]["wph"][ph]["b"] += 1
                    P[bv]["wph"][ph]["r"] += conceded
                    if rt == 0 and is_legal:
                        P[bv]["bowl"]["dots"] += 1
                    # scorecard
                    total += rt
                    over_runs[legal // 6 + 1] += rt
                    # partnership
                    pair = tuple(sorted((s, ns)))
                    if part["a"] is None:
                        part.update(a=pair[0], b=pair[1])
                    part["r"] += rt
                    if is_legal: part["bl"] += 1
                    for w in d.get("wickets", []):
                        if w["kind"] in NOT_OUT:
                            bat[w["player_out"]]["dis"] = w["kind"]
                            continue
                        wk += 1
                        over_w[legal // 6 + 1] += 1
                        txt, credited = dismissal_text(w, b, nm)
                        if w["player_out"] not in bat:
                            bat[w["player_out"]] = {"r": 0, "b": 0, "4": 0, "6": 0, "dis": "", "bwl": ""}
                        bat[w["player_out"]]["dis"] = txt; bat[w["player_out"]]["bwl"] = credited
                        ball_no = (legal % 6) + (1 if is_legal else 0)
                        fov = f"{legal // 6}.{ball_no}" if is_legal else f"{legal // 6}.{max(legal % 6, 0)}"
                        if is_legal and legal % 6 == 0 and ball_no == 1:
                            fov = f"{legal // 6}.1"
                        fow_rows.append([no, ii, wk, total, fov, nm(w["player_out"])])
                        part_rows.append([no, ii, wk, nm(part["a"]), nm(part["b"]), part["r"], part["bl"]])
                        part = {"a": None, "b": None, "r": 0, "bl": 0}
                    if is_legal:
                        legal += 1
            if part["a"] is not None and (part["r"] or part["bl"]):
                part_rows.append([no, ii, wk + 1, nm(part["a"]), nm(part["b"]), part["r"], part["bl"]])
            for p, x in bat.items():
                if x["b"] == 0 and x["r"] == 0 and x["dis"] == "not out":
                    continue  # non-striker who never faced
                sr = round(100 * x["r"] / x["b"], 1) if x["b"] else 0.0
                bat_rows.append([no, ii, bt, nm(p), x["r"], x["b"], x["4"], x["6"], sr, x["dis"], x["bwl"]])
                agg = P[nm(p)]["bat"]
                agg["inns"] += 1; agg["runs"] += x["r"]; agg["balls"] += x["b"]; agg["4s"] += x["4"]; agg["6s"] += x["6"]
                if x["dis"] not in ("not out",) and x["dis"] not in NOT_OUT: agg["outs"] += 1
                if x["r"] >= 50: agg["50s" if x["r"] < 100 else "100s"] += 1
                agg["hs"] = max(agg["hs"], x["r"])
            for p, x in bowl.items():
                bowl_rows.append([no, ii, bw, nm(p), fmt_overs(x["balls"]), x["r"], x["w"], x["wd"], x["nb"]])
                agg = P[nm(p)]["bowl"]
                agg["inns"] += 1; agg["balls"] += x["balls"]; agg["runs"] += x["r"]; agg["wkts"] += x["w"]
                if (x["w"], -x["r"]) > (agg.get("bbw", -1), -agg.get("bbr", 999)):
                    agg["bbw"], agg["bbr"] = x["w"], x["r"]
            for o in sorted(over_runs):
                over_rows.append([no, ii, o, over_runs[o], over_w[o]])
            scores[bt] = (total, wk, legal, target_overs)
        # schedule row
        d = datetime.date.fromisoformat(info["dates"][0])
        toss = info.get("toss", {})
        tw = code(toss["winner"]) if toss.get("winner") else ""
        toss_txt = f"{tw} won toss, elected to {'field' if toss.get('decision') == 'field' else 'bat'}" if tw else ""
        if "winner" in oc:
            wnr = code(oc["winner"]); by = oc.get("by", {})
            res = f"{wnr} won by {by['runs']} runs" if "runs" in by else (f"{wnr} won by {by['wickets']} wickets" if "wickets" in by else f"{wnr} won")
            if oc.get("method"): res += f" ({'DLS' if 'D/L' in oc['method'] or 'DLS' in oc['method'] else oc['method']})"
        elif oc.get("result") == "tie":
            wnr = code(oc["eliminator"]) if "eliminator" in oc else None
            res = f"Match tied ({wnr} won the Super Over)" if wnr else "Match tied"
        else:
            wnr = None; res = "No result"
        nr = oc.get("result") == "no result"
        def sc(t):
            if t not in scores: return "", ""
            r, w_, l, _ = scores[t]
            return f"{r}/{w_}" if w_ < 10 else f"{r}", fmt_overs(l)
        s1, o1 = sc(t1); s2, o2 = sc(t2)
        pom = nm_for(mid)((info.get("player_of_match") or [""])[0])
        inn1 = code(inns[0]["team"]) if inns else t1
        inn2 = (t2 if inn1 == t1 else t1)
        sched.append([no, d.strftime("%a, %b %-d"), d.strftime("%b %-d"), t1, t2, "", f"{info.get('venue', '')}", True, res, s1, o1, s2, o2, nr, pom, toss_txt, inn1, inn2, stage(m)])
        # points (league only)
        if not stage(m):
            for t in (t1, t2):
                pts[t]["m"] += 1
            if nr:
                for t in (t1, t2):
                    pts[t]["nr"] += 1; pts[t]["pts"] += 1
            elif wnr:
                los = t2 if wnr == t1 else t1
                pts[wnr]["w"] += 1; pts[wnr]["pts"] += 2; pts[los]["l"] += 1
            if not nr and len(scores) == 2:
                (a, sa), (b, sb) = list(scores.items())
                quota = {}
                tgt = sb[3] or sa[3]
                for t, s_ in ((a, sa), (b, sb)):
                    allotted = (tgt if tgt else info.get("overs", 20)) * 6
                    balls = allotted if s_[1] >= 10 else s_[2]
                    quota[t] = (s_[0], balls)
                # DLS: side batting first is deemed to have scored target-1 off the revised overs
                second = code(inns[1]["team"]) if len(inns) > 1 else None
                tgt_runs = (inns[1].get("target") or {}).get("runs") if len(inns) > 1 else None
                if second and tgt and tgt_runs and tgt < info.get("overs", 20):
                    first = inn1
                    quota[first] = (tgt_runs - 1, tgt * 6)
                ta, tb = list(quota)
                pts[ta]["rf"] += quota[ta][0]; pts[ta]["bf"] += quota[ta][1]; pts[ta]["ra"] += quota[tb][0]; pts[ta]["bb"] += quota[tb][1]
                pts[tb]["rf"] += quota[tb][0]; pts[tb]["bf"] += quota[tb][1]; pts[tb]["ra"] += quota[ta][0]; pts[tb]["bb"] += quota[ta][1]

    points = []
    for t, r in pts.items():
        nrr = (r["rf"] / (r["bf"] / 6) - r["ra"] / (r["bb"] / 6)) if r["bf"] and r["bb"] else 0.0
        points.append([t, r["m"], r["w"], r["l"], r["nr"], r["pts"], f"{nrr:+.3f}"])
    points.sort(key=lambda x: (-x[5], -x[2], -float(x[6])))  # points, then wins, then NRR

    # centre impact on the season's average per ball
    bat_avg = league_bat_val / league_bat_balls if league_bat_balls else 0
    bowl_avg = league_bowl_val / league_bowl_balls if league_bowl_balls else 0
    impact = {}
    for p, x in P.items():
        b, w = x["bat"], x["bowl"]
        bat_ra = x["va"] - bat_avg * b.get("balls", 0)
        bowl_ra = x["vw"] - bowl_avg * w.get("balls", 0)
        row = {"team": x["team"], "m": len(x["m"])}
        if b.get("inns"):
            row["bat"] = {k: b[k] for k in ("inns", "runs", "balls", "4s", "6s", "outs", "50s", "100s", "hs") if k in b}
            row["bat"]["sr"] = round(100 * b["runs"] / b["balls"], 1) if b["balls"] else 0
            row["bat"]["phase"] = {ph: [x["bph"][ph]["r"], x["bph"][ph]["b"]] for ph, _, _ in PHASES if x["bph"][ph]["b"]}
        if w.get("balls"):
            row["bowl"] = {"inns": w["inns"], "balls": w["balls"], "runs": w["runs"], "wkts": w["wkts"], "dots": w.get("dots", 0),
                           "econ": round(6 * w["runs"] / w["balls"], 2), "bb": f"{w.get('bbw', 0)}/{w.get('bbr', 0)}"}
            row["bowl"]["phase"] = {ph: [x["wph"][ph]["r"], x["wph"][ph]["b"], x["wph"][ph]["w"]] for ph, _, _ in PHASES if x["wph"][ph]["b"]}
        row["impact"] = {"bat": round(bat_ra, 1), "bowl": round(bowl_ra, 1), "total": round(bat_ra + bowl_ra, 1)}
        row["impact"]["perMatch"] = round(row["impact"]["total"] / row["m"], 2) if row["m"] else 0
        impact[p] = row

    out = os.path.join(SEASONS_DIR, str(season))
    os.makedirs(out, exist_ok=True)
    gen_dir = os.path.join(out, "_generated") if curated else out
    os.makedirs(gen_dir, exist_ok=True)
    def wcsv(name, header, rows):
        with open(os.path.join(gen_dir, name), "w", newline="") as f:
            w = csv.writer(f); w.writerow(header); w.writerows(rows)
    wcsv("Schedule.csv", ["no", "date", "d", "t1", "t2", "time", "venue", "completed", "result", "t1score", "t1ov", "t2score", "t2ov", "nr", "pom", "toss", "inn1_team", "inn2_team", "stage"], sched)
    wcsv("Points.csv", ["team", "m", "w", "l", "nr", "pts", "nrr"], points)
    wcsv("Batting.csv", ["match_no", "innings", "batting_team", "player", "runs", "balls", "fours", "sixes", "strike_rate", "dismissal", "bowler"], bat_rows)
    wcsv("Bowling.csv", ["match_no", "innings", "bowling_team", "player", "overs", "runs", "wickets", "wides", "noballs"], bowl_rows)
    wcsv("FOW.csv", ["match_no", "innings", "wkt", "runs", "over", "batsman"], fow_rows)
    wcsv("Partnerships.csv", ["match_no", "innings", "wkt", "p1", "p2", "runs", "balls"], part_rows)
    wcsv("Overs.csv", ["match_no", "innings", "over", "runs", "wickets"], over_rows)
    if not curated:
        write_squads_and_teams(season, gen_dir)
    meta = {"season": season, "matches": len(ordered), "abandonedAdded": len(abandoned), "source": "Cricsheet (cricsheet.org), ODbL",
            "generatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "namesUnresolved": sorted(N.unresolved), "curated": curated,
            "model": {"name": "Runs Added", "fittedOn": f"first innings, IPL {MODEL_SEASONS_FROM} onward",
                      "seasonAvgPerBall": {"bat": round(bat_avg, 4), "bowl": round(bowl_avg, 4)}}}
    json.dump({"meta": meta, "players": impact}, open(os.path.join(out, "impact.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    return meta, sched, points, bat_rows, bowl_rows


ROLE = {"All-rounder": "Allrounder", "Bowler": "Bowler", "Batter": "Batter", "Wicket-keeper": "Wicketkeeper Batter"}


def write_squads_and_teams(season, out):
    """Squads from that season's auction file (retained, bought, traded in, injury replacements);
    team names/colours from the curated Teams.csv; titles counted up to and including the season."""
    A = json.load(open(os.path.join(ROOT, "data", "auction", f"{season}.json")))
    rows = []
    for c, t in A["teams"].items():
        seen = set()
        for k in ("retained", "bought", "tradedIn"):
            for x in t.get(k, []):
                if x["name"] not in seen:
                    seen.add(x["name"]); rows.append([c, x["name"], ROLE.get(x.get("role"), "")])
        for x in t.get("replacements", []):
            if x["in"] not in seen:
                seen.add(x["in"]); rows.append([c, x["in"], ""])
    with open(os.path.join(out, "Squads.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["team", "player", "role"]); w.writerows(rows)
    latest = max(int(d) for d in os.listdir(SEASONS_DIR) if d.isdigit() and os.path.exists(os.path.join(SEASONS_DIR, d, "Teams.csv")))
    base = list(csv.DictReader(open(os.path.join(SEASONS_DIR, str(latest), "Teams.csv"))))
    hist = json.load(open(os.path.join(ROOT, "data", "history", "seasons.json")))
    with open(os.path.join(out, "Teams.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["abbr", "name", "city", "color", "captain", "coach", "titles", "runnerups", "titleYears"])
        for r in base:
            wins = [h["season"] for h in hist if h["champion"] == r["abbr"] and h["season"] <= season]
            runs = [h["season"] for h in hist if h["runnerUp"] == r["abbr"] and h["season"] <= season]
            w.writerow([r["abbr"], r["name"], r["city"], r["color"], "", "", len(wins), len(runs), ", ".join(map(str, wins))])


def check_points(season, points):
    """Compare the computed table with a reference table kept in points-check.json (with its source)."""
    p = os.path.join(SEASONS_DIR, str(season), "points-check.json")
    if not os.path.exists(p):
        return None
    ref = json.load(open(p))
    diffs = {}
    for r in points:
        want = ref["table"].get(r[0])
        got = [r[1], r[2], r[3], r[4], r[5], r[6]]
        if want and [str(x) for x in want] != [str(x) for x in got]:
            diffs[r[0]] = {"reference": want, "computed": got}
    return {"source": ref["source"], "diffs": diffs, "orderMatches": [r[0] for r in points] == ref["order"]}


def compare_curated(season, gen_bat, gen_bowl, gen_points):
    """Report differences between generated and curated scorecards (per player totals)."""
    d = os.path.join(SEASONS_DIR, str(season))
    rep = {}
    def tot(rows, i_name, i_val):
        c = collections.Counter()
        for r in rows: c[r[i_name]] += int(r[i_val])
        return c
    cb = list(csv.reader(open(os.path.join(d, "Batting.csv"))))[1:]
    cw = list(csv.reader(open(os.path.join(d, "Bowling.csv"))))[1:]
    g_runs, c_runs = tot(gen_bat, 3, 4), tot(cb, 3, 4)
    g_wk, c_wk = tot(gen_bowl, 3, 6), tot(cw, 3, 6)
    rep["runsDiff"] = {p: [c_runs.get(p, 0), g_runs.get(p, 0)] for p in set(g_runs) | set(c_runs) if c_runs.get(p, 0) != g_runs.get(p, 0)}
    rep["wktsDiff"] = {p: [c_wk.get(p, 0), g_wk.get(p, 0)] for p in set(g_wk) | set(c_wk) if c_wk.get(p, 0) != g_wk.get(p, 0)}
    cp = {r[0]: r[1:] for r in list(csv.reader(open(os.path.join(d, "Points.csv"))))[1:]}
    rep["pointsDiff"] = {r[0]: [cp.get(r[0]), [str(x) for x in r[1:]]] for r in gen_points if cp.get(r[0]) != [str(x) for x in r[1:]]}
    rep["totals"] = {"curatedRuns": sum(c_runs.values()), "generatedRuns": sum(g_runs.values()),
                     "curatedWkts": sum(c_wk.values()), "generatedWkts": sum(g_wk.values())}
    return rep


def main():
    z = zipfile.ZipFile(io.BytesIO(get(SRC, "CRICSHEET_ZIP")))
    matches = []
    for n in z.namelist():
        if n.endswith(".json"):
            m = json.loads(z.read(n)); m["_id"] = n[:-5]; matches.append(m)
    names_csv = get(NAMES_SRC, "CRICSHEET_NAMES").decode()
    E, E_json = fit_expected_runs(matches)
    os.makedirs(SEASONS_DIR, exist_ok=True)
    curated = json.load(open(os.path.join(SEASONS_DIR, "curated.json"))) if os.path.exists(os.path.join(SEASONS_DIR, "curated.json")) else []
    by_season = collections.defaultdict(list)
    for m in matches:
        y = int(m["info"]["dates"][0][:4])
        if y >= FIRST_SEASON:
            by_season[y].append(m)
    index = {"generatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "seasons": [], "model": {"expectedRuns": E_json, "fittedOn": f"first innings, IPL {MODEL_SEASONS_FROM} onward"}}
    report = {}
    for y in sorted(by_season):
        cur = y in curated
        meta, sched, points, br, bwr = build_season(y, by_season[y], E, names_csv, cur)
        report[y] = {"points": check_points(y, points)}
        if cur:
            report[y].update(compare_curated(y, br, bwr, points))
        index["seasons"].append({"season": y, "matches": meta["matches"], "curated": cur,
                                 "complete": any(r[18] == "Final" for r in sched)})
        print(y, "matches", meta["matches"], "unresolved names", len(meta["namesUnresolved"]))
    json.dump(index, open(os.path.join(SEASONS_DIR, "index.json"), "w"), indent=1)
    json.dump(report, open(os.path.join(SEASONS_DIR, "check-report.json"), "w"), indent=1, ensure_ascii=False)
    for y, r in report.items():
        if "totals" in r:
            print(y, "curated vs generated:", r["totals"], "runs diffs", len(r["runsDiff"]), "wkts diffs", len(r["wktsDiff"]), "points diffs", len(r["pointsDiff"]))
        if r.get("points"):
            print(y, "points vs reference:", "order ok" if r["points"]["orderMatches"] else "ORDER DIFFERS", r["points"]["diffs"])
    # A points table that disagrees with its official reference must not be
    # published: fail here, so the workflow skips the commit step.
    bad = {y: r["points"] for y, r in report.items()
           if r.get("points") and (r["points"]["diffs"] or not r["points"]["orderMatches"])}
    if bad:
        raise SystemExit(f"Points table does not reconcile with the official reference: {json.dumps(bad)}")


if __name__ == "__main__":
    main()
