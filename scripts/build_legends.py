#!/usr/bin/env python3
"""All-time batting and bowling records for every IPL player, by season, phase and stage, with nationality.

Writes data/history/legends.json, which the "greatest player" Shorts (scripts/video/make_shorts.py, spec_legend)
are built from. Everything comes from Cricsheet (ODbL):

- IPL ball-by-ball (ipl_json.zip), counted with the same rules as build_history.py, and written only if every
  player's career runs, balls, wickets, runs conceded and balls bowled equal players.json exactly.
- Nationality from Cricsheet's international matches (T20I, ODI and Test archives, men's and women's), matched on
  Cricsheet's own player identifiers, never on names: a player who has played for India is Indian ("IND"); one who
  has played only for other countries is overseas ("OVS"). Composite sides (ICC World XI and the like) do not count.
  Cricsheet holds no Afghanistan matches (Dec 2026), so a player with no international match there takes the country
  the official IPL auction lists give him (data/auction/*.json, matched through data/names.json), else NATIONALITY
  below (add an entry only with a source), else none (null). The videos leave null players out and check that none
  of them would have led any measure.

Phases follow the usual T20 split: powerplay overs 1-6, middle overs 7-15, death overs 16-20.
Playoffs are the matches Cricsheet gives a stage (Final, Qualifiers, Eliminator, Semi Final, 3rd place).

    python scripts/build_legends.py                                 # downloads the archives
    python scripts/build_legends.py --ipl ZIP --intl DIR            # saved copies (DIR holds t20s/odis/tests_json.zip)
"""
import argparse, collections, datetime, hashlib, io, json, os, sys, urllib.request, zipfile

sys.path.insert(0, os.path.dirname(__file__))
import build_history as H  # noqa: E402  (same team codes and counting rules)

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "data", "history", "legends.json")
BASE = "https://cricsheet.org/downloads/"
INTL = ["t20s_json.zip", "odis_json.zip", "tests_json.zip"]
UA = "Overlytix-data-builder (+https://prashobhpaul.github.io/OverlytiX/)"
COMPOSITE = {"ICC World XI", "World XI", "Asia XI", "Africa XI", "Rest of the World XI"}
# Players with no international match whose nationality matters: name -> (code, country, source). Add with a source.
NATIONALITY = {
    "KK Cooper": ("OVS", "West Indies", "Wikipedia, Kevon Cooper: a cricketer from Trinidad and Tobago who played no international match"),
}
PHASE = lambda over: "pp" if over < 6 else ("mid" if over < 15 else "death")


def fetch(name, local=None):
    if local:
        return open(local, "rb").read()
    req = urllib.request.Request(BASE + name, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=300).read()


def matches(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    for n in z.namelist():
        if n.endswith(".json"):
            m = json.loads(z.read(n)); m["_id"] = n[:-5]
            yield m


def nationality(raws):
    """Cricsheet person id -> set of countries played for."""
    played = collections.defaultdict(set)
    for raw in raws:
        for m in matches(raw):
            reg = (m["info"].get("registry") or {}).get("people", {})
            for team, names in m["info"].get("players", {}).items():
                if team in COMPOSITE:
                    continue
                for n in names:
                    if n in reg:
                        played[reg[n]].add(team)
    return played


def impact_appearances(m):
    """Impact Player substitutes in one match (Cricsheet marks them as replacements with reason "impact_player"), with
    what each did after coming in: [date, team, runs, balls, out, batted, balls bowled, runs conceded, wickets, PoM]."""
    subs = {}
    for inn in m.get("innings", []):
        for ov in inn.get("overs", []):
            for d in ov["deliveries"]:
                for r in (d.get("replacements") or {}).get("match", []):
                    if r.get("reason") == "impact_player":
                        subs[r["in"]] = H.code(r["team"])
    if not subs:
        return {}
    st = {n: [0, 0, 0, 0, 0, 0, 0] for n in subs}    # runs, balls, out, batted, balls bowled, runs conceded, wickets
    for inn in m.get("innings", []):
        if inn.get("super_over"):
            continue
        for ov in inn.get("overs", []):
            for d in ov["deliveries"]:
                ex = d.get("extras", {}); b, bw = d["batter"], d["bowler"]
                if b in st:
                    st[b][0] += d["runs"]["batter"]; st[b][1] += "wides" not in ex; st[b][3] = 1
                if d["non_striker"] in st:
                    st[d["non_striker"]][3] = 1
                if bw in st:
                    st[bw][5] += d["runs"]["batter"] + ex.get("wides", 0) + ex.get("noballs", 0)
                    st[bw][4] += "wides" not in ex and "noballs" not in ex
                for w in d.get("wickets", []):
                    if w["player_out"] in st and w["kind"] not in H.NOT_OUT_KINDS:
                        st[w["player_out"]][2] = 1
                    if bw in st and w["kind"] in H.BOWLER_WKT:
                        st[bw][6] += 1
    pom = set(m["info"].get("player_of_match") or [])
    return {n: [m["info"]["dates"][0], subs[n]] + st[n] + [int(n in pom)] for n in subs}


def auction_countries():
    """Display name -> countries, from the auction lists in data/auction (official IPL lists, see build_auctions.py)."""
    out = collections.defaultdict(set)
    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("name"), str) and isinstance(o.get("country"), str) and o["country"]:
                out[o["name"].strip()].add(o["country"].strip())
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for f in sorted(os.listdir(os.path.join(ROOT, "data", "auction"))):
        if f.endswith(".json"):
            walk(json.load(open(os.path.join(ROOT, "data", "auction", f))))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ipl", help="a saved copy of Cricsheet's ipl_json.zip")
    ap.add_argument("--intl", help="a folder holding saved copies of " + ", ".join(INTL))
    a = ap.parse_args()
    ipl_raw = fetch("ipl_json.zip", a.ipl)
    intl_raw = [fetch(n, os.path.join(a.intl, n) if a.intl else None) for n in INTL]
    played = nationality(intl_raw)

    new_bs = lambda: [0, 0, 0, 0, 0, 0, 0, 0]        # inns, runs, balls, outs, 50s, 100s, 4s, 6s
    new_ws = lambda: [0, 0, 0, 0, 0]                 # inns, balls, runs, wkts, dots
    P = collections.defaultdict(lambda: {"ids": set(), "seasons": set(), "teams": collections.Counter(), "impact": [], "bat": collections.defaultdict(new_bs),
                                         "bowl": collections.defaultdict(new_ws),
                                         "batPhase": {k: [0, 0, 0] for k in ("pp", "mid", "death")},    # runs, balls, outs
                                         "bowlPhase": {k: [0, 0, 0] for k in ("pp", "mid", "death")},   # balls, runs, wkts
                                         "batPlayoff": [0, 0, 0, 0], "bowlPlayoff": [0, 0, 0, 0]})     # inns, runs, balls, outs | inns, balls, runs, wkts
    league = collections.defaultdict(lambda: [0, 0, 0, 0])   # bat runs, balls faced, outs, | conceded per legal ball kept apart below
    lbowl = collections.defaultdict(lambda: [0, 0, 0])       # legal balls, runs conceded, bowler wickets
    n_matches = 0
    for m in sorted(matches(ipl_raw), key=lambda m: (m["info"]["dates"][0], m["_id"])):
        n_matches += 1
        for n, row in impact_appearances(m).items():
            P[n]["impact"].append(row)
        info, yr = m["info"], H.season_of(m["info"])
        reg = (info.get("registry") or {}).get("people", {})
        playoff = bool((info.get("event") or {}).get("stage"))
        for team, names in info.get("players", {}).items():
            tc = H.code(team)
            for n in names:
                P[n]["seasons"].add(yr); P[n]["teams"][tc] += 1
                if n in reg:
                    P[n]["ids"].add(reg[n])   # two people can share a name (players.json counts them as one)
        for inn in m.get("innings", []):
            if inn.get("super_over"):
                continue
            ib = collections.defaultdict(lambda: [0, 0, False, 0, 0])   # runs, balls, out, 4s, 6s
            iw = collections.defaultdict(lambda: [0, 0, 0, 0])          # balls, runs, wkts, dots
            for ov in inn.get("overs", []):
                ph = PHASE(ov["over"])
                for d in ov["deliveries"]:
                    ex = d.get("extras", {}); rb = d["runs"]["batter"]
                    wide, nb = "wides" in ex, "noballs" in ex
                    b, bw = d["batter"], d["bowler"]
                    ib[b][0] += rb
                    if not wide:
                        ib[b][1] += 1; P[b]["batPhase"][ph][1] += 1; league[yr][1] += 1
                    P[b]["batPhase"][ph][0] += rb; league[yr][0] += rb
                    if rb == 4 and not d["runs"].get("non_boundary"): ib[b][3] += 1
                    if rb == 6 and not d["runs"].get("non_boundary"): ib[b][4] += 1
                    ib.setdefault(d["non_striker"], ib[d["non_striker"]])
                    conceded = rb + ex.get("wides", 0) + ex.get("noballs", 0)
                    iw[bw][1] += conceded; P[bw]["bowlPhase"][ph][1] += conceded; lbowl[yr][1] += conceded
                    if not wide and not nb:
                        iw[bw][0] += 1; P[bw]["bowlPhase"][ph][0] += 1; lbowl[yr][0] += 1
                        if d["runs"]["total"] == 0:
                            iw[bw][3] += 1
                    for w in d.get("wickets", []):
                        if w["kind"] not in H.NOT_OUT_KINDS:
                            ib[w["player_out"]][2] = True
                            if w["player_out"] == b:
                                P[b]["batPhase"][ph][2] += 1
                            league[yr][2] += 1
                        if w["kind"] in H.BOWLER_WKT:
                            iw[bw][2] += 1; P[bw]["bowlPhase"][ph][2] += 1; lbowl[yr][2] += 1
            for n, (r, bl, out, f4, f6) in ib.items():
                s = P[n]["bat"][yr]
                s[0] += 1; s[1] += r; s[2] += bl; s[3] += out; s[4] += 50 <= r < 100; s[5] += r >= 100; s[6] += f4; s[7] += f6
                if playoff:
                    po = P[n]["batPlayoff"]; po[0] += 1; po[1] += r; po[2] += bl; po[3] += out
            for n, (bl, r, w, dots) in iw.items():
                s = P[n]["bowl"][yr]
                s[0] += 1; s[1] += bl; s[2] += r; s[3] += w; s[4] += dots
                if playoff:
                    po = P[n]["bowlPlayoff"]; po[0] += 1; po[1] += bl; po[2] += r; po[3] += w

    # Cross-check every career total against players.json (built by build_history.py from the same archive).
    hist = json.load(open(os.path.join(ROOT, "data", "history", "players.json")))
    bad = []
    for n, h in hist.items():
        p = P.get(n)
        if p is None:
            bad.append(f"{n}: missing"); continue
        tot = lambda d, i: sum(v[i] for v in d.values())
        if h.get("bat"):
            if (tot(p["bat"], 1), tot(p["bat"], 2), tot(p["bat"], 3)) != (h["bat"]["runs"], h["bat"]["balls"], h["bat"]["inns"] - h["bat"]["no"]):
                bad.append(f"{n}: batting {tot(p['bat'], 1)}/{tot(p['bat'], 2)} vs {h['bat']['runs']}/{h['bat']['balls']}")
        if h.get("bowl"):
            if (tot(p["bowl"], 1), tot(p["bowl"], 2), tot(p["bowl"], 3)) != (h["bowl"]["balls"], h["bowl"]["runs"], h["bowl"]["wkts"]):
                bad.append(f"{n}: bowling {tot(p['bowl'], 1)}/{tot(p['bowl'], 2)}/{tot(p['bowl'], 3)} vs {h['bowl']['balls']}/{h['bowl']['runs']}/{h['bowl']['wkts']}")
        if sorted(p["seasons"]) != h["seasons"]:
            bad.append(f"{n}: seasons differ")
    if bad:
        print("\n".join(bad[:40]))
        raise SystemExit(f"{len(bad)} players do not match players.json; legends.json not written")

    out_players, nat_count = {}, collections.Counter()
    auc = auction_countries()
    display = json.load(open(os.path.join(ROOT, "data", "names.json")))["cricsheet"]
    for n, p in sorted(P.items()):
        per = [played.get(i, set()) for i in p["ids"]]
        countries = sorted(set().union(*per)) if per else []
        if len(p["ids"]) > 1 and len({("India" in c) if c else None for c in per}) > 1:
            nat, src = None, None          # two people with one name and different nationalities: leave it open
        elif countries:
            nat, src = ("IND" if "India" in countries else "OVS"), "Cricsheet international matches"
        elif auc.get(display.get(n, n)) and len(auc[display.get(n, n)]) == 1:
            c = next(iter(auc[display.get(n, n)])); countries = [c]
            nat, src = ("IND" if c == "India" else "OVS"), "IPL auction lists (data/auction)"
        elif n in NATIONALITY:
            nat, c, src = NATIONALITY[n]; countries = [c]
        else:
            nat, src = None, None
        nat_count[nat] += 1
        bat = {str(y): v for y, v in sorted(p["bat"].items())}
        bowl = {str(y): v for y, v in sorted(p["bowl"].items()) if v[1]}
        row = {"nat": nat, "countries": countries, "seasons": sorted(p["seasons"]), "teams": dict(p["teams"].most_common()), "bat": bat, "bowl": bowl}
        if src and src != "Cricsheet international matches":
            row["natSource"] = src
        if any(v[1] for v in p["batPhase"].values()):
            row["batPhase"] = p["batPhase"]
        if p["batPlayoff"][0]:
            row["batPlayoff"] = p["batPlayoff"]
        if p["impact"]:
            row["impact"] = p["impact"]
        if bowl:
            row["bowlPhase"] = p["bowlPhase"]
            if p["bowlPlayoff"][0]:
                row["bowlPlayoff"] = p["bowlPlayoff"]
        out_players[n] = row

    doc = {
        "source": {"ipl": BASE + "ipl_json.zip", "nationality": [BASE + n for n in INTL], "licence": "ODbL",
                   "sha256": hashlib.sha256(ipl_raw).hexdigest(), "built": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")},
        "method": {"bat": "per season [inns, runs, balls, outs, 50s, 100s, 4s, 6s]; balls exclude wides",
                   "bowl": "per season [inns, balls, runs, wkts, dots]; legal balls; runs = off the bat + wides + no-balls; wickets exclude run outs",
                   "batPhase": "[runs, balls, outs] by phase", "bowlPhase": "[balls, runs, wkts] by phase",
                   "batPlayoff": "[inns, runs, balls, outs]", "bowlPlayoff": "[inns, balls, runs, wkts]",
                   "impact": "each match as an Impact Player substitute (from 2023): [date, team, runs, balls, out, batted, balls bowled, runs conceded, wickets, Player of the Match]",
                   "phases": "powerplay overs 1-6, middle 7-15, death 16-20", "teams": "matches played for each franchise, most first",
                   "nat": "IND: has played for India; OVS: has played only for other countries (Cricsheet international matches, else the IPL auction lists); null: not known"},
        "league": {str(y): {"runsPerBall": round(league[y][0] / league[y][1], 4), "econ": round(6 * lbowl[y][1] / lbowl[y][0], 3),
                            "runsPerWkt": round(lbowl[y][1] / max(1, lbowl[y][2]), 2)} for y in sorted(league)},
        "checks": {"matches": n_matches, "playersMatchPlayersJson": len(hist), "nationality": {str(k): v for k, v in nat_count.items()}},
        "players": out_players,
    }
    with open(OUT, "w") as f:
        json.dump(doc, f, separators=(",", ":"))
    print(f"legends.json: {len(out_players)} players, {n_matches} matches, nationality {dict(nat_count)}")


if __name__ == "__main__":
    main()
