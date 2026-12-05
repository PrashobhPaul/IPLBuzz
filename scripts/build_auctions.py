#!/usr/bin/env python3
"""Build data/auction/<season>.json for completed auctions (2025 onward).

Player-level prices come from Wikipedia's "List of <season> Indian Premier League
personnel changes", pinned to an exact revision so the build is reproducible.
They are accepted ONLY if they reconcile with the official iplt20.com figures
in OFFICIAL below (auction spend, players sold, overseas sold, top buys).
Any failed check stops the build; nothing unreconciled is written.
"""
import io, json, os, re, sys, urllib.parse, urllib.request
import pandas as pd

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "auction")
CODES = {"Chennai Super Kings": "CSK", "Delhi Capitals": "DC", "Gujarat Titans": "GT",
         "Kolkata Knight Riders": "KKR", "Lucknow Super Giants": "LSG", "Mumbai Indians": "MI",
         "Punjab Kings": "PBKS", "Rajasthan Royals": "RR", "Royal Challengers Bengaluru": "RCB",
         "Sunrisers Hyderabad": "SRH"}
ORDER = ["CSK", "DC", "GT", "KKR", "LSG", "MI", "PBKS", "RR", "RCB", "SRH"]

# Official figures, iplt20.com/auction/<season>, read 5 Dec 2026.
OFFICIAL = {
    2025: {"type": "Mega auction", "date": "2024-11-24", "dateEnd": "2024-11-25", "venue": "Jeddah",
           "purse": 120, "auctionSpend": 639.15, "totalSpend": 1197.6, "sold": 182, "overseasSold": 62,
           "uncappedSold": 79, "revid": 1375677821,
           "topBuys": [["Rishabh Pant", "LSG", 27], ["Shreyas Iyer", "PBKS", 26.75], ["Venkatesh Iyer", "KKR", 23.75],
                       ["Yuzvendra Chahal", "PBKS", 18], ["Arshdeep Singh", "PBKS", 18], ["Jos Buttler", "GT", 15.75],
                       ["KL Rahul", "DC", 14], ["Jofra Archer", "RR", 12.5], ["Trent Boult", "MI", 12.5],
                       ["Josh Hazlewood", "RCB", 12.5]],
           "purseLeft": {"CSK": 0.05, "DC": 0.2, "GT": 0.15, "KKR": 0.05, "LSG": 0.1, "MI": 0.2, "PBKS": 0.35,
                         "RR": 0.3, "RCB": 0.75, "SRH": 0.2}},
    2026: {"type": "Mini auction", "date": "2025-12-16", "venue": "Abu Dhabi",
           "purse": None, "auctionSpend": 215.45, "totalSpend": 1227.9, "sold": 77, "overseasSold": 29,
           "uncappedSold": 38, "revid": 1389658431,
           "topBuys": [["Cameron Green", "KKR", 25.2], ["Matheesha Pathirana", "KKR", 18], ["Kartik Sharma", "CSK", 14.2],
                       ["Prashant Veer", "CSK", 14.2], ["Liam Livingstone", "SRH", 13], ["Mustafizur Rahman", "KKR", 9.2],
                       ["Josh Inglis", "LSG", 8.6], ["Auqib Dar", "DC", 8.4], ["Ravi Bishnoi", "RR", 7.2],
                       ["Jason Holder", "GT", 7], ["Venkatesh Iyer", "RCB", 7]],
           "purseLeft": {"CSK": 2.4, "DC": 0.35, "GT": 1.95, "KKR": 0.45, "LSG": 4.55, "MI": 0.55, "PBKS": 3.5,
                         "RR": 2.65, "RCB": 0.25, "SRH": 5.45}},
}
# Buys missing from the Wikipedia auction table, taken from Wikipedia's team season
# pages; with them the list matches the official spend, count and overseas count exactly.
ADDITIONS = {2025: [
    {"name": "Moeen Ali", "country": "England", "team": "KKR", "price": 2.0,
     "source": "https://en.wikipedia.org/wiki/2025_Kolkata_Knight_Riders_season"},
    {"name": "Satyanarayana Raju", "country": "India", "team": "MI", "price": 0.3,
     "source": "https://en.wikipedia.org/wiki/2025_Mumbai_Indians_season"}]}
# 2025 retention rule, as reconciled to the official purses: capped retentions are charged the
# larger of their total salary and the slab total (18, 14, 11, 18, 14 crore for 1-5 players);
# each uncapped retention is charged the larger of its salary and 4 crore.
SLABS_CAPPED, SLAB_UNCAPPED = [18, 14, 11, 18, 14], 4

# Official spellings where Wikipedia's differ (same player; checked by team and season).
SAME = {"Auqib Nabi": "Auqib Dar", "Rasikh Salam Dar": "Rasikh Dar", "Allah Ghazanfar": "AM Ghazanfar"}


def fetch(season, revid):
    cache = os.environ.get("WIKI_CACHE_DIR")
    if cache and os.path.exists(f"{cache}/wiki_{season}.html"):
        return open(f"{cache}/wiki_{season}.html").read()
    u = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "parse", "oldid": revid, "prop": "text", "format": "json", "formatversion": 2})
    req = urllib.request.Request(u, headers={"User-Agent": "IPLBuzz-data-builder (github.com/PrashobhPaul/IPLBuzz)"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())["parse"]["text"]


def clean(s):
    s = re.sub(r"\[\d+\]|[†‡*§]", "", str(s)).replace("\xa0", " ").strip()
    return SAME.get(s, s)


def crore(s):
    s = str(s)
    m = re.search(r"₹\s*([\d.]+)\s*crore", s)
    if m: return float(m.group(1))
    m = re.search(r"₹\s*([\d.]+)\s*lakh", s)
    if m: return round(float(m.group(1)) / 100, 4)
    return None


def build(season):
    O = OFFICIAL[season]
    html = fetch(season, O["revid"])
    tabs = pd.read_html(io.StringIO(html))
    cols = lambda t: [str(c) for c in t.columns]
    # Retentions: sub-tables with Player/Nationality/Salary, in team (alphabetical) order.
    ret_tabs = [t for t in tabs if cols(t) == ["No.", "Player", "Nationality", "Salary"]]
    containers = " ".join(" ".join(map(str, t.values.ravel())) for t in tabs if cols(t)[:2] == ["0", "1"] and "Salary" in " ".join(map(str, t.values.ravel())))
    team_order = sorted(CODES, key=lambda n: containers.find(n) if containers.find(n) >= 0 else 1e9)
    team_order = [n for n in team_order if containers.find(n) >= 0]
    # teams with nothing retained have no sub-table; align by first player name inside each container cell
    retained = {c: [] for c in ORDER}
    for t in ret_tabs:
        first = clean(t.iloc[0]["Player"])
        pos = containers.find(first)
        owner = max((n for n in team_order if 0 <= containers.find(n) <= pos), key=lambda n: containers.find(n))
        for _, r in t.iterrows():
            retained[CODES[owner]].append({"name": clean(r["Player"]), "country": clean(r["Nationality"]),
                                           "price": crore(r["Salary"])})
    # Auction buys
    team_col = f"{season} IPL team"
    sold = []
    for t in tabs:
        c = cols(t)
        price_col = next((x for x in c if x.startswith("Auctioned price")), None)
        if not price_col or team_col not in c: continue
        base_col = next(x for x in c if x.startswith("Base price"))
        prev_col = f"{season - 1} IPL team"
        for _, r in t.iterrows():
            team = clean(r[team_col])
            if team not in CODES: continue
            p = str(r[price_col]).replace(",", "")
            if not re.match(r"^\d+(\.\d+)?$", p): continue
            row = {"name": clean(r["Name"]), "country": clean(r["Country"]), "team": CODES[team],
                   "price": round(float(p) / 100, 4)}
            b = str(r[base_col]).replace(",", "")
            if re.match(r"^\d+(\.\d+)?$", b): row["base"] = round(float(b) / 100, 4)
            if "Role" in c: row["role"] = clean(r["Role"])
            if "Category" in c: row["category"] = clean(r["Category"])
            prev = clean(r.get(prev_col, ""))
            if prev in CODES: row["prevTeam"] = CODES[prev]
            sold.append(row)
    for a in ADDITIONS.get(season, []):
        sold.append({k: v for k, v in a.items()} | {"addedFrom": a["source"]})
        sold[-1].pop("source")
    # Retained capped/uncapped counts per team, from the page's summary table
    capped_counts = {}
    for t in tabs:
        c = cols(t)
        if len(c) >= 4 and "Retained" in c[1] and "Capped" in c[1]:
            for _, r in t.iterrows():
                tm = clean(r.iloc[0])
                if tm in CODES:
                    capped_counts[CODES[tm]] = (int(r.iloc[1]), int(r.iloc[2]))
    # Trades (2026 page has a trade table) and injury replacements
    trades, repl = [], []
    for t in tabs:
        c = cols(t)
        if c[:5] == ["Date", "Name", "Salary", "From", "To"]:
            for _, r in t.iterrows():
                if clean(r["From"]) in CODES and clean(r["To"]) in CODES:
                    trades.append({"name": clean(r["Name"]), "price": crore(r["Salary"]), "from": CODES[clean(r["From"])],
                                   "to": CODES[clean(r["To"])], "date": clean(r["Date"])})
        if "Replacement player" in c:
            for _, r in t.iterrows():
                team = clean(r["Team"])
                if team not in CODES: continue
                repl.append({"out": clean(r["Player"]), "outPrice": crore(r["Auctioned/retention price"]), "team": CODES[team],
                             "reason": clean(r["Reason"]), "in": clean(r["Replacement player"]),
                             "inPrice": crore(r[[x for x in c if x.startswith("Replacement player's price")][0]])})

    # ---------- reconciliation against official figures ----------
    checks, fails = [], []
    def chk(name, ok, detail):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        if not ok: fails.append(name)
    spend = round(sum(s["price"] for s in sold), 2)
    chk("auction spend", abs(spend - O["auctionSpend"]) < 0.06, f"list ₹{spend} cr vs official ₹{O['auctionSpend']} cr")
    chk("players sold", len(sold) == O["sold"], f"list {len(sold)} vs official {O['sold']}")
    os_sold = sum(1 for s in sold if s["country"] != "India")
    chk("overseas sold", os_sold == O["overseasSold"], f"list {os_sold} vs official {O['overseasSold']}")
    by = {(s["name"], s["team"]): s["price"] for s in sold}
    for n, t, p in O["topBuys"]:
        got = by.get((n, t))
        if got is None:  # a top buy may be listed under the retention-style table
            got = next((s["price"] for s in sold if s["name"] == n), None)
        chk(f"top buy {n}", got is not None and abs(got - p) < 0.01, f"list {got} vs official {p}")
    ret_total = round(sum(r["price"] or 0 for v in retained.values() for r in v), 2)
    checks.append({"check": "retention total (info)", "ok": True,
                   "detail": f"retained ₹{ret_total} cr + auction ₹{spend} cr = ₹{round(ret_total + spend, 2)} cr; official total spent ₹{O['totalSpend']} cr"})
    teams_charge = {}
    if season == 2025:
        ded_total = 0
        for c in ORDER:
            nc, nu = capped_counts.get(c, (len(retained[c]), 0))
            ranked = sorted(retained[c], key=lambda r: -r["price"])  # uncapped are the cheapest retentions
            capped, uncapped = ranked[:nc], ranked[nc:]
            for r in capped: r["capped"] = True
            for r in uncapped: r["capped"] = False
            charge = max(sum(r["price"] for r in capped), sum(SLABS_CAPPED[:nc])) + sum(max(r["price"], SLAB_UNCAPPED) for r in uncapped)
            teams_charge[c] = round(charge, 2)
            ded_total += charge
        chk("retention charges + auction = official total", abs(ded_total + spend - O["totalSpend"]) < 0.1, f"{round(ded_total + spend, 2)} vs {O['totalSpend']}")
        for c in ORDER:
            used = teams_charge[c] + sum(s["price"] for s in sold if s["team"] == c)
            chk(f"purse {c}", abs(O["purse"] - used - O["purseLeft"][c]) < 0.06, f"120 − {round(used, 2)} = {round(O['purse'] - used, 2)} vs official left {O['purseLeft'][c]}")

    teams = {c: {"retained": retained[c], "bought": [s for s in sold if s["team"] == c],
                 "tradedIn": [t for t in trades if t["to"] == c], "replacements": [r for r in repl if r["team"] == c],
                 "purseLeft": O["purseLeft"][c], **({"retentionCharge": teams_charge[c]} if c in teams_charge else {})} for c in ORDER}
    doc = {"season": season, "type": O["type"], "date": O["date"], "venue": O["venue"],
           "official": {k: O[k] for k in ("auctionSpend", "totalSpend", "sold", "overseasSold", "uncappedSold", "topBuys")},
           "teams": teams, "reconciliation": checks,
           "sources": [{"label": f"IPL {season} auction page (totals, top buys, purses left)", "url": f"https://www.iplt20.com/auction/{season}"},
                       {"label": f"Wikipedia, List of {season} IPL personnel changes, revision {O['revid']} (player-level prices)",
                        "url": f"https://en.wikipedia.org/w/index.php?oldid={O['revid']}"}]}
    print(f"{season}: sold {len(sold)}, spend {spend}, retained {sum(len(v) for v in retained.values())} (₹{ret_total} cr), trades {len(trades)}, replacements {len(repl)}")
    for c in checks:
        if not c["ok"] or "info" in c["check"]: print("  ", "OK " if c["ok"] else "FAIL", c["check"], "-", c["detail"])
    return doc, fails


def main():
    os.makedirs(OUT, exist_ok=True)
    bad = {}
    for season in sorted(OFFICIAL):
        doc, fails = build(season)
        if fails:
            bad[season] = fails
            continue
        with open(os.path.join(OUT, f"{season}.json"), "w") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
    if bad:
        print("NOT WRITTEN, failed reconciliation:", json.dumps(bad))
        sys.exit(1)


if __name__ == "__main__":
    main()
