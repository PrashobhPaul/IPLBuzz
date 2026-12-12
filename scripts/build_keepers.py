#!/usr/bin/env python3
"""IPL wicket-keeping records for the "greatest wicketkeeper" Short (scripts/video/make_shorts.py, spec_keepers).

Writes data/history/keepers.json. Two sources, kept apart:

- OFFICIAL below: career keeping records as ESPNcricinfo publishes them (innings as the designated keeper,
  dismissals, and catches and stumpings where they are published), with the page each figure was read from.
  These are what the video shows: Cricsheet does not say who kept wicket, and the official record is the source
  of truth (owner's rule).
- Cricsheet ball-by-ball (ODbL): every stumping (a stumping is always the keeper's, so these are exact), and an
  estimate of who kept in each innings, used only to check the official list and to tell who counts as a keeper.
  The estimate: whoever made a stumping in that innings kept; otherwise the team's keeper that season, the player
  in the XI who made a stumping somewhere (IPL or international cricket) with the most catches plus three times
  the stumpings for that team that season; MAIN names the keeper for a team-season where that rule is known wrong.

Written only if every check passes:
  1. the official sources agree wherever both give a figure;
  2. Cricsheet's stumpings equal every published official stumping count;
  3. each official keeper's estimated dismissals are within 12 of his official figure (the right person, roughly
     the right keeping career);
  4. no keeper outside OFFICIAL has as many estimated dismissals as the tenth official keeper, so the list's top
     ten really are the top ten;
  5. the estimate equals every official season figure in SEASON_CHECKS and checkpoint in CHECKPOINTS.

    python scripts/build_keepers.py                          # downloads the archives
    python scripts/build_keepers.py --ipl ZIP --intl DIR     # saved copies (DIR holds t20s/odis/tests_json.zip)
"""
import argparse, collections, datetime, hashlib, json, os, sys

sys.path.insert(0, os.path.dirname(__file__))
import build_history as H  # noqa: E402
from build_legends import INTL, fetch, matches  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "data", "history", "keepers.json")

WIKI = ("ESPNcricinfo career keeping record, as given in Wikipedia's 'List of Indian Premier League records and "
        "statistics' (tables dated 10 May 2026; these careers had ended by then)")
CT = ("ESPNcricinfo figures as listed in CricTracker's 'Most dismissals by a wicketkeeper in IPL from 2008 to 2026' "
      "(last updated 31 May 2026, after the IPL 2026 final)")
# Cricsheet name -> official record. inns = innings as the designated keeper; dis = dismissals; ct/st where published.
OFFICIAL = {
    "MS Dhoni":   {"inns": 271, "dis": 201, "ct": 154, "st": 47, "source": [WIKI, CT]},
    "KD Karthik": {"inns": 235, "dis": 174, "ct": 137, "st": 37, "source": [WIKI, CT]},
    "WP Saha":    {"inns": 149, "dis": 113, "ct": 87, "st": 26, "source": [WIKI, CT]},
    "RR Pant":    {"inns": 129, "dis": 111, "st": 24, "source": [CT, WIKI + " for the 24 stumpings"]},
    "RV Uthappa": {"inns": 114, "dis": 90, "st": 32, "source": [WIKI, CT]},
    "Q de Kock":  {"inns": 102, "dis": 87, "source": [CT]},
    "SV Samson":  {"inns": 127, "dis": 86, "source": [CT]},
    "PA Patel":   {"inns": 122, "dis": 81, "source": [CT]},
    "NV Ojha":    {"inns": 111, "dis": 75, "source": [CT]},
    "KL Rahul":   {"inns": 95, "dis": 69, "source": [CT]},
    "AC Gilchrist": {"inns": 80, "dis": 67, "source": [CT]},
    # Not on a published career list: built from official pieces. 53 dismissals at his 116th IPL match (5 May 2025,
    # his first match keeping for SRH), 1 more in SRH's last three 2025 matches (Klaasen's official 6 for the season
    # leave that catch to Kishan), and 8 in 11 innings in IPL 2026. Innings: 61 for MI 2018-2024 from the estimate
    # (its dismissals there are the official 49), 4 in 2025, 11 in 2026.
    "Ishan Kishan": {"inns": 76, "dis": 62, "st": 6, "source": [
        "ESPNcricinfo figures in Sportskeeda's 'Ishan Kishan vs Rishabh Pant: comparing stats after 116 IPL matches' (53 dismissals)",
        "ESPNcricinfo IPL 2026 keeping record and Wikipedia's '2026 Sunrisers Hyderabad season' (8 dismissals in 11 innings)"]},
}
# Both sources, where both give a figure (check 1). Wikipedia's tables (10 May 2026) for finished careers.
WIKI_FIGURES = {"MS Dhoni": (271, 201), "KD Karthik": (235, 174), "WP Saha": (149, 113), "RV Uthappa": (114, 90)}
CT_FIGURES = {n: (o["inns"], o["dis"]) for n, o in OFFICIAL.items() if CT in o["source"]}
# Official season figures (Wikipedia season articles, citing ESPNcricinfo) the estimate must equal exactly.
SEASON_CHECKS = [("Ishan Kishan", "MI", "2024", 9), ("H Klaasen", "SRH", "2025", 6), ("RR Pant", "DC", "2024", 16),
                 ("RR Pant", "LSG", "2026", 10), ("JM Sharma", "RCB", "2026", 17), ("SV Samson", "CSK", "2026", 6)]
# Official checkpoints: (keeper, last match date counted, dismissals) - Kishan's 53 at his 116th match.
CHECKPOINTS = [("Ishan Kishan", "2025-05-05", 53)]
# Team-seasons where the estimate's rule picks the wrong keeper: (team code, season) -> (keeper, why).
MAIN = {
    ("LSG", "2025"): ("RR Pant", "Pant captained and kept for LSG in 2025; his official 129 innings as keeper "
                                 "(to the end of 2026) need these matches"),
    ("SRH", "2026"): ("Ishan Kishan", "ESPNcricinfo's IPL 2026 keeping record lists Ishan Kishan as SRH's keeper"),
    ("SRH", "2025"): ("H Klaasen", "Wikipedia's '2025 Sunrisers Hyderabad season': Klaasen made SRH's keeping dismissals (6)"),
}
# Single matches where someone other than the team-season's keeper kept: Cricsheet match id -> (team, keeper, why).
MATCH = {
    # Kishan took the gloves on 5 May 2025 (first time for SRH; four catches, CricketCountry and News24 reports) and
    # kept for SRH's last three matches too: Klaasen's official 6 for the season are exactly his catches up to 2 May.
    "1473492": ("Sunrisers Hyderabad", "Ishan Kishan", "kept for SRH for the first time, 5 May 2025"),
    "1473499": ("Sunrisers Hyderabad", "Ishan Kishan", "kept for the rest of 2025 (see above)"),
    "1473503": ("Sunrisers Hyderabad", "Ishan Kishan", "kept for the rest of 2025 (see above)"),
    "1473505": ("Sunrisers Hyderabad", "Ishan Kishan", "kept for the rest of 2025 (see above)"),
}
TOLERANCE = 12


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ipl"); ap.add_argument("--intl")
    a = ap.parse_args()
    ipl_raw = fetch("ipl_json.zip", a.ipl)
    intl_raw = [fetch(n, os.path.join(a.intl, n) if a.intl else None) for n in INTL]

    # Who has ever stumped anyone (international cricket, by Cricsheet person id; IPL added below).
    stumper = collections.Counter()
    for raw in intl_raw:
        for m in matches(raw):
            reg = (m["info"].get("registry") or {}).get("people", {})
            for inn in m.get("innings", []):
                for ov in inn.get("overs", []):
                    for d in ov["deliveries"]:
                        for w in d.get("wickets", []):
                            if w["kind"] == "stumped":
                                for f in w.get("fielders", []):
                                    if not f.get("substitute") and f.get("name") in reg:
                                        stumper[reg[f["name"]]] += 1

    M = sorted(matches(ipl_raw), key=lambda m: (m["info"]["dates"][0], m["_id"]))
    def innings(m):
        for inn in m.get("innings", []):
            if not inn.get("super_over"):
                yield inn, [t for t in m["info"]["teams"] if t != inn["team"]][0]
    def wickets(inn):
        for ov in inn.get("overs", []):
            for d in ov["deliveries"]:
                yield from d.get("wickets", [])
    st_ts, ct_ts, st_t, ct_t = (collections.Counter() for _ in range(4))
    stumpings = collections.Counter()
    for m in M:
        reg = (m["info"].get("registry") or {}).get("people", {})
        for inn, fld in innings(m):
            T, S = H.code(fld), str(H.season_of(m["info"]))
            for w in wickets(inn):
                for f in w.get("fielders", []):
                    if f.get("substitute"):
                        continue
                    if w["kind"] == "stumped":
                        st_ts[(T, S, f["name"])] += 1; st_t[(T, f["name"])] += 1; stumpings[f["name"]] += 1
                        stumper[reg.get(f["name"], f["name"])] += 1
                    elif w["kind"] == "caught":
                        ct_ts[(T, S, f["name"])] += 1; ct_t[(T, f["name"])] += 1

    K = collections.defaultdict(lambda: {"inns": 0, "ct": 0, "st": 0, "seasons": collections.defaultdict(lambda: [0, 0, 0]),
                                         "teams": collections.Counter(), "ts": collections.Counter(), "dated": []})
    unknown = 0
    for m in M:
        reg = (m["info"].get("registry") or {}).get("people", {})
        for inn, fld in innings(m):
            T, S = H.code(fld), str(H.season_of(m["info"])); xi = m["info"]["players"][fld]
            here = collections.Counter(f["name"] for w in wickets(inn) if w["kind"] == "stumped"
                                       for f in w.get("fielders", []) if not f.get("substitute"))
            if m["_id"] in MATCH and MATCH[m["_id"]][0] == fld:
                k = MATCH[m["_id"]][1]
            elif here:
                k = here.most_common(1)[0][0]
            else:
                cands = [p for p in xi if stumper[reg.get(p, p)]]
                if not cands:
                    unknown += 1
                    continue
                k = max(cands, key=lambda p: (MAIN.get((T, S), ("",))[0] == p, 3 * st_ts[(T, S, p)] + ct_ts[(T, S, p)],
                                              3 * st_t[(T, p)] + ct_t[(T, p)], stumper[reg.get(p, p)], p))
            r = K[k]; r["inns"] += 1; r["teams"][T] += 1; s = r["seasons"][S]; s[0] += 1
            ts = r["ts"][(T, S)]
            for w in wickets(inn):
                for f in w.get("fielders", []):
                    if f.get("name") == k and not f.get("substitute") and w["kind"] in ("caught", "stumped"):
                        i = 1 if w["kind"] == "caught" else 2
                        s[i] += 1; r["ct" if i == 1 else "st"] += 1; r["dated"].append(m["info"]["dates"][0]); r["ts"][(T, S)] += 1

    bad = []
    for n in set(WIKI_FIGURES) & set(CT_FIGURES):                       # 1
        if WIKI_FIGURES[n] != CT_FIGURES[n]:
            bad.append(f"{n}: Wikipedia {WIKI_FIGURES[n]} vs CricTracker {CT_FIGURES[n]}")
    for n, o in OFFICIAL.items():
        if "st" in o and stumpings[n] != o["st"]:                       # 2
            bad.append(f"{n}: Cricsheet stumpings {stumpings[n]} vs official {o['st']}")
        if "ct" in o and o["ct"] + o["st"] != o["dis"]:
            bad.append(f"{n}: official catches and stumpings do not add up")
        est = K[n]["ct"] + K[n]["st"]
        if abs(est - o["dis"]) > TOLERANCE:                             # 3
            bad.append(f"{n}: estimated {est} dismissals vs official {o['dis']}")
    for n, T, S, v in SEASON_CHECKS:
        if K[n]["ts"][(T, S)] != v:
            bad.append(f"{n} {T} {S}: estimated {K[n]['ts'][(T, S)]} keeping dismissals vs official {v}")
    for n, upto, v in CHECKPOINTS:
        got = sum(1 for d in K[n]["dated"] if d <= upto)
        if got != v:
            bad.append(f"{n}: estimated {got} dismissals to {upto} vs official {v}")
    tenth = sorted((o["dis"] for o in OFFICIAL.values()), reverse=True)[9]
    for n, r in K.items():                                              # 4
        if n not in OFFICIAL and r["ct"] + r["st"] >= tenth:
            bad.append(f"{n}: estimated {r['ct'] + r['st']} dismissals, not in the official list (tenth: {tenth})")
    if bad:
        print("\n".join(bad))
        raise SystemExit(f"{len(bad)} checks failed; keepers.json not written")

    doc = {
        "source": {"official": "ESPNcricinfo (see each keeper's source)", "ipl": "https://cricsheet.org/downloads/ipl_json.zip",
                   "licence": "ODbL (Cricsheet)", "sha256": hashlib.sha256(ipl_raw).hexdigest(),
                   "built": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")},
        "method": {"official": "innings as the designated keeper, dismissals, catches and stumpings, as ESPNcricinfo publishes them",
                   "stumpings": "every stumping in Cricsheet's ball-by-ball records (exact; a stumping is always the keeper's)",
                   "estimate": "who kept in each innings, worked out from Cricsheet (see scripts/build_keepers.py); "
                               "per season [innings, catches, stumpings]; used for checks and to tell who is a keeper, never shown as a record",
                   "main": {f"{t} {s}": {"keeper": k, "why": why} for (t, s), (k, why) in MAIN.items()},
                   "match": {i: {"team": t, "keeper": k, "why": why} for i, (t, k, why) in MATCH.items()}},
        "official": OFFICIAL,
        "stumpings": dict(stumpings.most_common()),
        "estimate": {n: {"inns": r["inns"], "ct": r["ct"], "st": r["st"], "teams": dict(r["teams"].most_common()),
                         "seasons": {y: v for y, v in sorted(r["seasons"].items())}}
                     for n, r in sorted(K.items(), key=lambda x: -(x[1]["ct"] + x[1]["st"]))},
        "checks": {"seasons": [list(c) for c in SEASON_CHECKS], "checkpoints": [list(c) for c in CHECKPOINTS], "matches": len(M), "inningsWithoutKnownKeeper": unknown, "tolerance": TOLERANCE, "tenthOfficial": tenth,
                   "estimateVsOfficial": {n: [K[n]["ct"] + K[n]["st"], o["dis"]] for n, o in OFFICIAL.items()}},
    }
    with open(OUT, "w") as f:
        json.dump(doc, f, separators=(",", ":"))
    print(f"keepers.json: {len(OFFICIAL)} official records, {len(K)} keepers estimated, {len(M)} matches, "
          f"{unknown} innings without a known keeper")
    for n, o in OFFICIAL.items():
        print(f"  {n:14s} official {o['dis']:3d} (inns {o['inns']}) | estimated {K[n]['ct'] + K[n]['st']:3d} (inns {K[n]['inns']}) | stumpings {stumpings[n]}")


if __name__ == "__main__":
    main()
