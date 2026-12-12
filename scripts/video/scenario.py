"""The auction table: how one team should walk into the IPL 2027 auction, worked out from data only.

Everything here is a fact from our files or a rule applied to them; nothing is a guess:

  leadership   the 2027 captain as announced (data/auction/2027.json "captains", with sources) and the
               other players in the squad who have captained in the IPL (data/history/captains.json)
  departures   every player who played for the team in 2026 and is not in its 2027 squad, with the share
               of the team's 2026 runs and overs (by phase) that left with them (data/auction/scout-2027.json)
  big name     the best-known departure (captain, franchise icon, or biggest share) and whether the
               squad already covers him: no games in 2026, a retained player doing the same job, a captain named
  holes        the six phases (batting and bowling in the powerplay, middle and death overs), each scored
               by the team's 2026 rank among ten and by the share of that phase that walked out;
               plus leadership (no captain), an Indian keeper (only overseas keepers) and spin (fewer than two)
  wish list    for each of the top holes, Plan A, B and C from the official auction list, ranked by the
               phase numbers that matter for that hole (2025-26 IPL; else the player's last IPL season,
               marked); players named by experts for this team (data/experts.json) get a small lift and a tag
  rivals       other teams with the same hole, an overseas place if needed, and the purse to fight for him
  money        purse, places, the squad minimum (18) and the most the team can bid on its first pick
               while still buying the rest of its Plan A at their base prices

Players are named, never drawn. Pace or spin and batting hand come from data/history/styles.json.
"""
import csv, json, math, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AUCTION, SEASON = "2027", "2026"
PH = ("pp", "mid", "death")
PHASE = {"pp": "powerplay", "mid": "middle overs", "death": "death overs"}
SQUAD_MIN = 18
BASE_FLOOR = 0.3
EXPERT_LIFT = 0.6          # standard deviations: a pick named by an expert for this team, if the numbers also back him
STALE = 0.35               # per season since his last IPL season before 2025
MIN_BALLS = {"bowl_pp": 60, "bowl_mid": 90, "bowl_death": 48, "bat_pp": 90, "bat_mid": 90, "bat_death": 36}
NEED_TEXT = {"bowl_pp": "New-ball pace", "bowl_mid": "Middle-overs spin", "bowl_death": "Death bowling",
             "bat_pp": "Powerplay runs", "bat_mid": "Middle-overs runs", "bat_death": "A finisher",
             "lead": "A captain", "wk": "An Indian keeper", "spin": "A spinner"}


def J(rel):
    return json.load(open(os.path.join(ROOT, rel), encoding="utf-8"))


def rows_csv(rel):
    return list(csv.DictReader(open(os.path.join(ROOT, rel), encoding="utf-8-sig")))


class World:
    """Every file the plans read, loaded once."""

    def __init__(self):
        self.a = J(f"data/auction/{AUCTION}.json")
        self.scout = J(f"data/auction/scout-{AUCTION}.json")
        self.styles = J("data/history/styles.json")["players"] if os.path.exists(os.path.join(ROOT, "data/history/styles.json")) else {}
        self.caps = {c["name"]: c for c in J("data/history/captains.json")["captains"]}
        self.experts = J("data/experts.json").get("teams", {})
        self.teams26 = {t["abbr"]: t for t in rows_csv(f"data/seasons/{SEASON}/Teams.csv")}
        self.final = {p["name"]: p for p in self.a["finalList"]["players"]}
        names = J("data/names.json")
        self.to_cs = {v: k for k, v in names["cricsheet"].items()}
        self.to_cs.update(self.a.get("cricsheetNames", {}))
        self.to_show = {v: k for k, v in self.to_cs.items()}
        self.role = self._roles()
        self.prices = self._prices()
        self.keys = set(self.scout["players"]) | set(self.scout["last"])
        self._key = {}
        self.claimed = set(self.to_show)                           # short names that belong to a known full name
        self.manual = J("data/experts-manual.json").get("picks", [])

    def _roles(self):
        role = {}
        for s in ("2025", "2026"):
            for r in rows_csv(f"data/seasons/{s}/Squads.csv"):
                v = r["role"].lower()
                if v:
                    role[r["player"]] = "wk" if "wicket" in v else "ar" if "allrounder" in v else "bowl" if v == "bowler" else "bat"
        sp = {"BATTER": "bat", "BOWLER": "bowl", "ALL-ROUNDER": "ar", "WICKETKEEPER": "wk"}
        for p in self.a["finalList"]["players"]:
            role[p["name"]] = sp.get(p["specialism"], role.get(p["name"], "bat"))
        return role

    def _prices(self):
        """Each player's last IPL auction price or retention fee: (price in crore, year, team, how)."""
        out = {}
        for y in ("2025", "2026"):
            for code, t in J(f"data/auction/{y}.json")["teams"].items():
                for r in t.get("retained", []):
                    out[r["name"]] = (r["price"], int(y), code, "retained")
                for r in t.get("bought", []):
                    out[r["name"]] = (r["price"], int(y), code, "bought")
        return out

    def key(self, name, team=None):
        """The Cricsheet name for a player shown by his full name ("Hardik Pandya" -> "HH Pandya"). A short name
        already claimed by someone else ("SA Yadav" is Suryakumar Yadav) is never used, and for a player on the
        auction list his 2026 IPL team (or none) must match the official list."""
        if name in self._key:
            return self._key[name]
        k = next((k for k in (self.to_cs.get(name), name) if k and k in self.keys), None)
        if not k:
            w = name.split()
            hits = [x for x in self.keys if x.split()[-1] == w[-1] and x.split()[0][0] == w[0][0]
                    and self.to_show.get(x, name) == name and x not in self.claimed]
            fl = self.final.get(name)
            if fl is not None:
                want = fl.get("ipl2026")
                hits = [x for x in hits if (self.scout["players"].get(x, {}).get("2026", {}).get("team") == want) or
                        (want is None and "2026" not in self.scout["players"].get(x, {}))]
            if len(hits) > 1 and team:
                hits = [x for x in hits if any(e.get("team") == team for e in self.scout["players"].get(x, {}).values() if isinstance(e, dict))] or hits
            k = hits[0] if len(hits) == 1 else None
        self._key[name] = k
        return k

    def lines(self, name, team=None):
        """2025-26 batting and bowling by phase, summed; else his last IPL season (marked by 'last')."""
        k = self.key(name, team)
        P = self.scout["players"].get(k) if k else None
        out = {"bat": {p: [0, 0, 0] for p in PH}, "bowl": {p: [0, 0, 0] for p in PH}, "m": 0, "last": None, "key": k, "teams": []}
        src = [P[s] for s in ("2025", "2026") if P and s in P] if P else ([self.scout["last"][k]] if k in self.scout["last"] else [])
        if not P and src:
            out["last"] = src[0]["season"]
        for e in src:
            out["m"] += e["m"]
            out["teams"].append(e["team"])
            for side in ("bat", "bowl"):
                for p in PH:
                    for i in range(3):
                        out[side][p][i] += e[side][p][i]
        return out

    def kind(self, name):
        k = self.styles.get(name, {}).get("bowl")
        if k:
            return k
        code = self.final.get(name, {}).get("setCode", "")      # the official list's set: FA/UF fast, SP/US spin
        return "pace" if code[:2] in ("FA", "UF") else "spin" if code[:2] in ("SP", "US") else None

    def hand(self, name):
        return self.styles.get(name, {}).get("bat")


def departures(W, code):
    """Everyone who played for the team in 2026 and is not in its 2027 squad (released, traded, retired)."""
    kept = {W.key(r["name"], code) or r["name"] for r in W.a["teams"][code]["retained"]}
    full = {}                                                  # Cricsheet name -> the full name the official lists use
    for c, t in W.a["teams"].items():
        for r in t["retained"] + t["released"]:
            k = W.key(r["name"], c)
            if k:
                full.setdefault(k, r["name"])
    out, seen = [], set()
    for k, e in W.scout["players"].items():
        if e.get(SEASON, {}).get("team") == code and k not in kept and e[SEASON]["m"] > 0:
            out.append(full.get(k) or W.to_show.get(k, k)); seen.add(k)
    for r in W.a["teams"][code]["released"]:                   # released players who did not play in 2026 (Dhoni)
        k = W.key(r["name"], code)
        if (k or r["name"]) not in seen:
            out.append(r["name"]); seen.add(k or r["name"])
    return out


def where_now(W, name):
    """'traded to <code>', 'in the auction', 'released', or 'retired'/'not in the auction'."""
    for code, t in W.a["teams"].items():
        for r in t["retained"]:
            if r["name"] == name or W.key(r["name"]) and W.key(r["name"]) == W.key(name):
                return ("traded", code)
    if name in W.final or any(W.key(p) and W.key(p) == W.key(name) for p in W.final if p.split()[-1] == name.split()[-1]):
        return ("auction", None)
    return ("gone", None)


def team_2026(W, code):
    """Per phase: the team's 2026 batting runs and bowling balls, and each player's part of them."""
    tot = {"bat": {p: 0 for p in PH}, "bowl": {p: 0 for p in PH}}
    per = {}
    for k, e in W.scout["players"].items():
        x = e.get(SEASON)
        if x and x["team"] == code:
            per[k] = x
            for p in PH:
                tot["bat"][p] += x["bat"][p][0]
                tot["bowl"][p] += x["bowl"][p][0]
    return tot, per


def leadership(W, code):
    cap = W.a.get("captains", {}).get(code, {"status": "unknown"})
    rec = W.caps.get(cap.get("name") or "")
    backups = []
    for r in W.a["teams"][code]["retained"]:
        c = W.caps.get(r["name"])
        if c and r["name"] != cap.get("name") and c["m"] >= 10:
            backups.append({"name": r["name"], "m": c["m"], "w": c["w"], "teams": c["teams"], "titles": c["titles"]})
    backups.sort(key=lambda b: -b["m"])
    return {"captain": cap, "record": rec, "backups": backups}


def analyse(W, code):
    """The full picture for one team; plain data, no wording."""
    t = W.a["teams"][code]
    tot, per = team_2026(W, code)
    deps = departures(W, code)
    dep_keys = {W.key(n, code) for n in deps}
    share = {"bat": {}, "bowl": {}}
    for side in ("bat", "bowl"):
        for p in PH:
            gone = sum(per[k][side][p][0] for k in per if k in dep_keys)
            share[side][p] = gone / tot[side][p] if tot[side][p] else 0
    ranks = W.scout["teams"][code]
    lead = leadership(W, code)
    # each departure's 2026 part
    dep_rows = []
    for n in deps:
        k = W.key(n, code)
        x = per.get(k)
        runs = sum(x["bat"][p][0] for p in PH) if x else 0
        balls = sum(x["bowl"][p][0] for p in PH) if x else 0
        wk = sum(x["bowl"][p][2] for p in PH) if x else 0
        status, to = where_now(W, n)
        dep_rows.append({"name": n, "key": k, "m": x["m"] if x else 0, "runs": runs, "balls": balls, "wkts": wk,
                         "runShare": runs / max(1, sum(tot["bat"].values())), "ballShare": balls / max(1, sum(tot["bowl"].values())),
                         "captain2026": W.teams26[code]["captain"] == n, "status": status, "to": to,
                         "franchiseGames": None, "role": W.role.get(n)})
    L = J("data/history/legends.json")["players"]
    for d in dep_rows:
        d["franchiseGames"] = L.get(d["key"] or "", {}).get("teams", {}).get(code, 0)
    # the big name: captain, else icon (100+ games), else biggest share
    def fame(d):
        return (d["captain2026"], d["franchiseGames"] >= 100, d["runShare"] + d["ballShare"])
    big = max(dep_rows, key=fame) if dep_rows else None
    if big and not (big["captain2026"] or big["franchiseGames"] >= 100 or big["runShare"] + big["ballShare"] >= 0.08):
        big = None
    cover = cover_for(W, code, big, lead, per) if big else None
    # holes
    holes = []
    for side, word in (("bat", "rr"), ("bowl", "econ")):
        for p in PH:
            r = ranks[f"{side}_{p}"]
            score = (r["rank"] - 5.5) / 4.5 + 2.0 * share[side][p]
            holes.append({"key": f"{side}_{p}", "side": side, "phase": p, "rank": r["rank"], "rate": r[word], "share": share[side][p], "score": round(score, 3)})
    retained = [r["name"] for r in t["retained"]]
    if lead["captain"].get("status") == "vacant":
        holes.append({"key": "lead", "score": 3.0})
    wks = [n for n in retained if W.role.get(n) == "wk"]
    if wks and all(any(r["name"] == n and r.get("overseas") for r in t["retained"]) for n in wks):
        holes.append({"key": "wk", "score": 0.9, "keepers": wks})
    spinners = [n for n in retained if W.kind(n) == "spin"]
    if len(spinners) < 2:
        holes.append({"key": "spin", "score": 0.8, "spinners": spinners})
    holes.sort(key=lambda h: -h["score"])
    return {"code": code, "team": t, "tot": tot, "per": per, "deps": dep_rows, "share": share, "ranks": ranks, "lead": lead,
            "big": big, "cover": cover, "holes": holes, "retained": retained, "spinners": spinners}


def cover_for(W, code, big, lead, per):
    """Whether the squad already covers the big name, and with whom: a list of reasons, each a fact."""
    reasons, covered = [], True
    if big["m"] == 0:
        reasons.append({"kind": "noplay", "text": f"Played no game in {SEASON}"})
    cap = lead["captain"]
    if big["captain2026"]:
        if cap.get("status") == "named":
            reasons.append({"kind": "captain", "name": cap["name"], "text": f"{cap['name']} named captain"})
        elif cap.get("status") == "vacant":
            covered = False
            reasons.append({"kind": "nocaptain", "text": "No captain named"})
    if big["role"] == "wk" or (W.role.get(big["name"]) == "wk"):
        kept = [r["name"] for r in W.a["teams"][code]["retained"] if W.role.get(r["name"]) == "wk"]
        best = max(kept, key=lambda n: per.get(W.key(n, code), {}).get("m", 0), default=None)
        if best:
            reasons.append({"kind": "keeper", "name": best, "text": f"{best} keeps wicket"})
    if big["m"] > 0 and not big["captain2026"]:
        covered = False                                        # he played: his runs and overs are a real loss
    return {"covered": covered, "reasons": reasons}


# ---------------------------------------------------------------- the wish list

def metric(W, name, need, relaxed=False):
    """(value, higher-is-better, balls, detail) for one candidate against one need; None if no data."""
    if need in ("lead",):
        c = W.caps.get(name)
        ln = W.lines(name)
        runs = sum(ln["bat"][p][0] for p in PH)
        return ((c["m"] if c else 0) + runs / 100, True, 999, {"capt": c}) if (c or runs) else None
    if need in ("wk",):
        ln = W.lines(name)
        r = sum(ln["bat"][p][0] for p in PH); b = sum(ln["bat"][p][1] for p in PH)
        return (r * (r / b if b else 0), True, b, {"runs": r, "sr": 100 * r / b if b else 0, "last": ln["last"], "m": ln["m"]}) if b >= 60 else None
    side, p = ("bowl", "mid") if need == "spin" else need.split("_")
    ln = W.lines(name)
    x = ln[side][p]
    if side == "bowl":
        balls, runs, w = x
        if balls < MIN_BALLS.get(need, 90) / (3 if relaxed else 1):
            return None
        econ = 6 * runs / balls
        return (-econ + 3 * w / (balls / 6), True, balls, {"econ": econ, "wkts": w, "balls": balls, "last": ln["last"], "m": ln["m"]})
    runs, balls, outs = x
    if balls < MIN_BALLS.get(need, 90) / (3 if relaxed else 1):
        return None
    sr = 100 * runs / balls
    avg = runs / outs if outs else runs
    return (sr + 0.4 * min(avg, 50), True, balls, {"sr": sr, "avg": avg, "runs": runs, "balls": balls, "last": ln["last"], "m": ln["m"]})


def fits(W, name, need):
    r, k = W.role.get(name), W.kind(name)
    if need == "bowl_mid" or need == "spin":
        return r in ("bowl", "ar") and k == "spin"
    if need in ("bowl_pp", "bowl_death"):
        return r in ("bowl", "ar") and k == "pace"
    if need.startswith("bat_"):
        return r in ("bat", "wk", "ar")
    if need == "wk":
        return r == "wk" and not W.final.get(name, {}).get("overseas")
    if need == "lead":
        return r in ("bat", "wk", "ar")
    return False


def named_by(W, code, name):
    """Expert channels that named this player for this team (titles, or the owner's notes from a video)."""
    out = set()
    for row in W.experts.get(code, []):
        if row["player"] == name:
            out |= {b["channel"] for b in row["by"] if b.get("kind", "expert") == "expert" or b.get("curated")}
    out |= {m["channel"] for m in W.manual if m.get("team") == code and m.get("player") == name}
    return sorted(out)


def candidates(W, code, need, overseas_ok=True):
    rows = []
    for name, p in W.final.items():
        if not overseas_ok and p.get("overseas"):
            continue
        if not fits(W, name, need):
            continue
        talk = named_by(W, code, name)
        m = metric(W, name, need, relaxed=bool(talk))
        if not m:
            continue
        rows.append({"name": name, "v": m[0], "balls": m[2], "d": m[3], "overseas": bool(p.get("overseas")), "base": p["base"],
                     "talk": talk})
    if not rows:
        return []
    mu = sum(r["v"] for r in rows) / len(rows)
    sd = math.sqrt(sum((r["v"] - mu) ** 2 for r in rows) / len(rows)) or 1
    for r in rows:
        z = (r["v"] - mu) / sd
        z += 0.15 * math.log(max(1, r["balls"]) / 120)         # more evidence, a little more trust
        last = r["d"].get("last")
        if last:
            z -= STALE * (2025 - last)
        if r["talk"]:
            z += EXPERT_LIFT
        r["z"], r["rankIn"], r["of"] = z, None, len(rows)
    rows.sort(key=lambda r: -r["z"])
    for i, r in enumerate(sorted(rows, key=lambda r: -r["v"])):
        r["rankIn"] = i + 1                                    # rank on the numbers alone
    return rows


def wish_list(W, A, n_needs=2):
    """Plan A, B and C for the team's top holes, keeping Plan As within the overseas places."""
    code, t = A["code"], A["team"]
    holes = [h for h in A["holes"] if h["key"] in ("lead", "wk", "spin") or h["score"] > 0.15][:n_needs + 1]
    out, used, os_left = [], set(), t["overseasSlots"]
    for h in holes:
        if len(out) >= n_needs:
            break
        rows = [r for r in candidates(W, code, h["key"]) if r["name"] not in used]
        if not rows:
            continue
        plan = []
        for r in rows:
            if r["overseas"] and os_left - sum(1 for x in plan[:1] if x["overseas"]) <= 0 and not plan:
                continue                                       # Plan A must fit an overseas place
            plan.append(r)
            if len(plan) == 3:
                break
        if not plan:
            continue
        if plan[0]["overseas"]:
            os_left -= 1
        used |= {r["name"] for r in plan}
        out.append({"hole": h, "plan": plan})
    return out


def rivals(W, code, player, need, all_needs):
    """Other teams that also need this, have the room (overseas place) and enough purse to fight."""
    p = W.final[player]
    out = []
    for c, t in W.a["teams"].items():
        if c == code or t["slots"] == 0 or (p.get("overseas") and t["overseasSlots"] == 0):
            continue
        if t["purseLeft"] < p["base"] + 3:
            continue
        if need in all_needs.get(c, []):
            out.append({"code": c, "purse": t["purseLeft"]})
    out.sort(key=lambda r: -r["purse"])
    return out


def top_needs(W, code, n=3):
    A = analyse(W, code)
    return [h["key"] for h in A["holes"] if h["key"] in ("lead", "wk", "spin") or h["score"] > 0.15][:n]


def money(W, A, wl):
    t = A["team"]
    kept = len(t["retained"])
    must = max(0, SQUAD_MIN - kept)
    plan_as = [w["plan"][0] for w in wl]
    others = sum(r["base"] for r in plan_as[1:])
    fill = max(0, must - len(plan_as)) * BASE_FLOOR
    cap = t["purseLeft"] - others - fill
    return {"purse": t["purseLeft"], "slots": t["slots"], "overseas": t["overseasSlots"], "kept": kept, "must": must,
            "avg": t["purseLeft"] / t["slots"] if t["slots"] else 0, "cap": cap}


def plan(code, W=None):
    W = W or World()
    A = analyse(W, code)
    wl = wish_list(W, A)
    all_needs = {c: top_needs(W, c) for c in W.a["teams"]}
    for w in wl:
        w["rivals"] = rivals(W, code, w["plan"][0]["name"], w["hole"]["key"], all_needs)
    return {"A": A, "wish": wl, "money": money(W, A, wl), "W": W}
