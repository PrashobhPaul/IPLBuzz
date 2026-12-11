#!/usr/bin/env python3
"""Captaincy record of every IPL captain since 2008  ->  data/history/captains.json

Cricsheet's ball-by-ball records do not say who captained, so each captain's record (matches, won, lost, tied,
no result, titles) is read from Wikipedia's "List of Indian Premier League captains", which lists ESPNcricinfo's
captaincy figures. The captain of each side in every final is listed below (FINALS), from the record of each final.

Nothing is written unless every check passes:
  - every captain's matches = won + lost + tied + no result, and won and lost add up across the list;
  - the list's titles add up to the number of finals in data/history/seasons.json;
  - each final's two teams match seasons.json, and each final's captain led that team in that season according
    to the list (the team is among his teams, the season between his first and last);
  - the titles counted from FINALS equal the list's titles, captain by captain.
If the page cannot be read, or any check fails, the existing file is kept and the script exits with an error.

    python scripts/build_captains.py              # read the live page
    python scripts/build_captains.py --wiki FILE  # read a saved copy of the page's wikitext
"""
import argparse, datetime, hashlib, json, os, re, sys, time, urllib.request
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "history", "captains.json")
PAGE = "List_of_Indian_Premier_League_captains"
RAW = f"https://en.wikipedia.org/w/index.php?title={PAGE}&action=raw"
UA = "OverlytixBot/1.0 (https://prashobhpaul.github.io/OverlytiX/)"

# The list's team abbreviations -> the codes in data/history (Delhi and Punjab kept one code through their renames).
TEAM = {"CSK": "CSK", "MI": "MI", "RCB": "RCB", "KKR": "KKR", "RR": "RR", "SRH": "SRH", "GT": "GT", "LSG": "LSG",
        "DC": "DC", "DD": "DC", "PBKS": "PBKS", "KXIP": "PBKS", "DCH": "DCG", "RPS": "RPS", "PWI": "PWI", "GL": "GL",
        "KTK": "KTK", "KTK ": "KTK"}

# Season: (captain of the champions, captain of the runners-up), names as the list spells them.
FINALS = {
    2008: ("Shane Warne", "MS Dhoni"), 2009: ("Adam Gilchrist", "Anil Kumble"), 2010: ("MS Dhoni", "Sachin Tendulkar"),
    2011: ("MS Dhoni", "Daniel Vettori"), 2012: ("Gautam Gambhir", "MS Dhoni"), 2013: ("Rohit Sharma", "MS Dhoni"),
    2014: ("Gautam Gambhir", "George Bailey"), 2015: ("Rohit Sharma", "MS Dhoni"), 2016: ("David Warner", "Virat Kohli"),
    2017: ("Rohit Sharma", "Steven Smith"), 2018: ("MS Dhoni", "Kane Williamson"), 2019: ("Rohit Sharma", "MS Dhoni"),
    2020: ("Rohit Sharma", "Shreyas Iyer"), 2021: ("MS Dhoni", "Eoin Morgan"), 2022: ("Hardik Pandya", "Sanju Samson"),
    2023: ("MS Dhoni", "Hardik Pandya"), 2024: ("Shreyas Iyer", "Pat Cummins"), 2025: ("Rajat Patidar", "Shreyas Iyer"),
    2026: ("Rajat Patidar", "Shubman Gill"),
}


def fetch():
    for attempt in range(4):
        try:
            req = urllib.request.Request(RAW, headers={"User-Agent": UA})
            return urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
        except Exception as e:                   # Wikipedia answers 429 when busy: wait and try again
            print(f"  page read failed ({e}); retrying", file=sys.stderr)
            time.sleep(30 * (attempt + 1))
    raise SystemExit("could not read the captains list; keeping the existing file")


def clean(x):
    x = re.sub(r"\{\{ref label[^}]*\}\}|\{\{efn[^}]*\}\}|<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", x)
    x = re.sub(r"\{\{sortname\|([^|}]*)\|([^|}]*)[^}]*\}\}", r"\1 \2", x)
    x = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", x)
    x = re.sub(r"\{\{cr\|([A-Z]+)\}\}", r"\1", x)
    x = re.sub(r"<br\s*/?>", "/", x)
    x = re.sub(r'(scope|style)\s*=\s*"?[^|"]*"?\s*', "", x)
    return x


def parse(wiki):
    a = wiki.index("|+Indian Premier League captains")
    table = wiki[a:wiki.index("\n|}", a)]
    rows = table.split("\n|-")[2:]               # [0] caption, [1] header row
    keys = ["name", "nat", "first", "last", "m", "teams", "w", "l", "t", "nr", "pct", "titles"]
    out = []
    for r in rows:
        cells = [c.strip().lstrip("|").strip() for c in re.split(r"\|\||!!|\n\s*[!|]", "\n" + clean(r))]
        cells = [c for c in cells if c]
        if len(cells) not in (11, 12):
            raise SystemExit(f"unexpected row in the captains list: {cells}")
        d = dict(zip(keys, cells + [""] * (12 - len(cells))))
        d["name"] = re.sub(r"\s+", " ", d["name"]).strip()
        for k in ("first", "last", "m", "w", "l", "t", "nr"):
            d[k] = int(d[k])
        d["titles"] = int(d["titles"]) if d["titles"].isdigit() else 0
        teams = [t.strip() for t in d["teams"].split("/") if t.strip()]
        unknown = [t for t in teams if t not in TEAM]
        if unknown:
            raise SystemExit(f"unknown team abbreviation {unknown} for {d['name']}")
        d["teams"] = sorted({TEAM[t] for t in teams})
        d["pct"] = round(100 * d["w"] / max(1, d["m"] - d["nr"]), 2)     # won / games with a result (ties not won)
        out.append(d)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", help="a saved copy of the page's wikitext")
    a = ap.parse_args()
    wiki = open(a.wiki, encoding="utf-8").read() if a.wiki else fetch()
    caps = parse(wiki)
    by = {c["name"]: c for c in caps}
    seasons = json.load(open(os.path.join(ROOT, "data", "history", "seasons.json")))
    meta = json.load(open(os.path.join(ROOT, "data", "history", "meta.json")))
    bad = []
    for c in caps:
        if c["m"] != c["w"] + c["l"] + c["t"] + c["nr"]:
            bad.append(f"{c['name']}: matches do not add up")
    W, L = sum(c["w"] for c in caps), sum(c["l"] for c in caps)
    if W != L:
        bad.append(f"won {W} and lost {L} across the list differ")
    if sum(c["titles"] for c in caps) != len(seasons):
        bad.append(f"titles in the list {sum(c['titles'] for c in caps)} != finals in seasons.json {len(seasons)}")
    finals = []
    for s in seasons:
        y = s["season"]
        if y not in FINALS:
            bad.append(f"{y}: final captains not listed"); continue
        for side, team, name in (("winner", s["champion"], FINALS[y][0]), ("runner-up", s["runnerUp"], FINALS[y][1])):
            c = by.get(name)
            if not c:
                bad.append(f"{y} {side}: {name} is not in the list")
            elif team not in c["teams"] or not c["first"] <= y <= c["last"]:
                bad.append(f"{y} {side}: {name} did not lead {team} in {y} according to the list")
        finals.append({"season": y, "winner": s["champion"], "winnerCaptain": FINALS[y][0],
                       "runnerUp": s["runnerUp"], "runnerUpCaptain": FINALS[y][1]})
    won = Counter(f["winnerCaptain"] for f in finals)
    for c in caps:
        if won.get(c["name"], 0) != c["titles"]:
            bad.append(f"{c['name']}: {won.get(c['name'], 0)} titles from the finals, {c['titles']} in the list")
    if bad:
        raise SystemExit("captains not written:\n  " + "\n  ".join(bad))
    doc = {
        "source": {"page": f"https://en.wikipedia.org/wiki/{PAGE}", "figures": "ESPNcricinfo captaincy records, as listed on the page",
                   "read": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                   "sha256": hashlib.sha256(wiki.encode("utf-8")).hexdigest()},
        "method": "pct = won / (matches - no result); a tie is not a win. Finals captains checked against data/history/seasons.json.",
        "checks": {"captains": len(caps), "matchesListed": sum(c["m"] for c in caps) // 2, "matchesInHistory": meta.get("matches"),
                   "titles": len(finals), "passed": True},
        "captains": caps, "finals": finals,
    }
    old = json.load(open(OUT)) if os.path.exists(OUT) else None
    if old and old.get("captains") == caps and old.get("finals") == finals:
        print("captains unchanged"); return
    json.dump(doc, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"captains.json: {len(caps)} captains, {len(finals)} finals, all checks passed")


if __name__ == "__main__":
    main()
