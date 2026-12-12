#!/usr/bin/env python3
"""Make Overlytix YouTube Shorts from the app's own data.

Each Short is a 1080 x 1920, 30 fps MP4, drawn by a page and captured frame by frame, so the result is identical on
every run: a branded ranking that builds from last place to first (scripts/video/short.html), or a debate in rounds
with a running score (scripts/video/debate.html). Each scene is encoded on its own and the scenes are joined.
Only our own artwork is used: the Overlytix logo, our team emblems and initials for players. No
official logos, no player photographs, no music (add a track from YouTube's own library when uploading).

Writes, for every Short:
  videos/out/<slug>.mp4            the video (not committed; attached to a GitHub Release by the workflow)
  videos/posters/<slug>.webp       its poster, for the in-app Videos rail
  videos/upload-kit.md             title, description and tags to paste into YouTube

    python scripts/video/make_shorts.py                 # all
    python scripts/video/make_shorts.py --only purse    # slugs containing "purse"
Needs: playwright (chromium) and ffmpeg.
"""
import argparse, csv, functools, http.server, json, os, re, subprocess, sys, threading
from fractions import Fraction
from collections import defaultdict
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT, POSTERS = os.path.join(ROOT, "videos", "out"), os.path.join(ROOT, "videos", "posters")
FPS = 30
CHROME = os.environ.get("CHROME_PATH")
NOTE = "Independent fan analytics. Not affiliated with the BCCI, the IPL or any team."
SEASON, AUCTION = "2026", "2027"


def J(rel):
    return json.load(open(os.path.join(ROOT, rel), encoding="utf-8"))


def rows_csv(rel):
    return list(csv.DictReader(open(os.path.join(ROOT, rel), encoding="utf-8-sig")))


def teams():
    return {t["abbr"]: t for t in rows_csv(f"data/seasons/{SEASON}/Teams.csv")}


def initials(name):
    parts = [p for p in name.replace("-", " ").split() if p]
    return (parts[0][0] + parts[-1][0]).upper() if len(parts) > 1 else name[:2].upper()


def team_of(file, key):
    """Each player's team in the season: the side they appeared for most often."""
    seen = defaultdict(lambda: defaultdict(int))
    for r in rows_csv(file):
        seen[r["player"]][r[key]] += 1
    return {p: max(c, key=c.get) for p, c in seen.items()}


def spec_purse():
    T, a = teams(), J(f"data/auction/{AUCTION}.json")
    order = sorted(a["teams"].items(), key=lambda kv: -kv[1]["purseLeft"])
    return {"slug": f"purse-race-{AUCTION}", "kicker": f"IPL {AUCTION} auction", "title": ["Who has the most", "money to spend?"],
            "format": "cr", "note": "Purse left per team, in rupees crore, from the league's retention lists and reported trades. " + NOTE,
            "cta": "Every team's purse, slots and best-value targets are in the app",
            "rows": [{"name": T[c]["name"], "emblem": c.lower(), "color": T[c]["color"], "value": v["purseLeft"]} for c, v in order],
            "yt": {"title": f"IPL {AUCTION} auction: which team has the most money left? #Shorts",
                   "description": f"Purse left for all ten teams going into the IPL {AUCTION} auction, biggest first. {order[0][0]} lead with Rs {order[0][1]['purseLeft']:.2f} crore.",
                   "tags": ["IPL auction", f"IPL {AUCTION}", "auction purse", "cricket analytics"]}}


def spec_steals():
    T, r = teams(), J(f"data/auction/report-{SEASON}.json")
    top = sorted(r["steals"], key=lambda s: -s["impact"]["total"])[:5]
    return {"slug": f"auction-steals-{SEASON}", "kicker": f"IPL {SEASON} auction, graded", "title": ["The five biggest", "bargains"],
            "format": "signed", "unit": "runs",
            "note": "Runs Added: how far each player moved his team's expected score across the season, against the price paid. " + NOTE,
            "cta": "Every buy of the auction is graded in the app",
            "rows": [{"name": s["name"], "initials": initials(s["name"]), "team": s["team"].lower(), "color": T[s["team"]]["color"],
                      "sub": f"\u20b9{s['price']:.2f} cr \u00b7 {T[s['team']]['name']}", "value": s["impact"]["total"]} for s in top],
            "yt": {"title": f"The 5 biggest bargains of the IPL {SEASON} auction #Shorts",
                   "description": f"Price paid against Runs Added across IPL {SEASON}. {top[0]['name']} cost Rs {top[0]['price']:.2f} crore and added {top[0]['impact']['total']:.0f} runs.",
                   "tags": ["IPL auction", f"IPL {SEASON}", "best value buys", "cricket analytics"]}}


def spec_runs():
    T = teams(); tm = team_of(f"data/seasons/{SEASON}/Batting.csv", "batting_team")
    total = defaultdict(int)
    for r in rows_csv(f"data/seasons/{SEASON}/Batting.csv"):
        total[r["player"]] += int(r["runs"] or 0)
    top = sorted(total.items(), key=lambda kv: -kv[1])[:5]
    return {"slug": f"top-run-scorers-{SEASON}", "kicker": f"IPL {SEASON}", "title": ["Top five", "run-scorers"], "format": "int", "unit": "runs",
            "note": "Season totals from ball-by-ball records (Cricsheet). " + NOTE, "cta": "Every innings, ball by ball, is in the app",
            "rows": [{"name": p, "initials": initials(p), "team": tm[p].lower(), "color": T[tm[p]]["color"], "sub": T[tm[p]]["name"], "value": v} for p, v in top],
            "yt": {"title": f"IPL {SEASON}: the top 5 run-scorers #Shorts",
                   "description": f"The five highest run-scorers of IPL {SEASON}. {top[0][0]} finished on top with {top[0][1]} runs.",
                   "tags": [f"IPL {SEASON}", "Orange Cap", "most runs", "cricket analytics"]}}


def spec_wickets():
    T = teams(); rows = rows_csv(f"data/seasons/{SEASON}/Bowling.csv")
    name_key = "player" if "player" in rows[0] else "bowler"
    team_key = "bowling_team" if "bowling_team" in rows[0] else [k for k in rows[0] if k.endswith("team")][0]
    seen, total = defaultdict(lambda: defaultdict(int)), defaultdict(int)
    for r in rows:
        total[r[name_key]] += int(r["wickets"] or 0); seen[r[name_key]][r[team_key]] += 1
    tm = {p: max(c, key=c.get) for p, c in seen.items()}
    top = sorted(total.items(), key=lambda kv: -kv[1])[:5]
    return {"slug": f"top-wicket-takers-{SEASON}", "kicker": f"IPL {SEASON}", "title": ["Top five", "wicket-takers"], "format": "int", "unit": "wkts",
            "note": "Season totals from ball-by-ball records (Cricsheet). " + NOTE, "cta": "Every spell, over by over, is in the app",
            "rows": [{"name": p, "initials": initials(p), "team": tm[p].lower(), "color": T[tm[p]]["color"], "sub": T[tm[p]]["name"], "value": v} for p, v in top],
            "yt": {"title": f"IPL {SEASON}: the top 5 wicket-takers #Shorts",
                   "description": f"The five leading wicket-takers of IPL {SEASON}. {top[0][0]} finished on top with {top[0][1]} wickets.",
                   "tags": [f"IPL {SEASON}", "Purple Cap", "most wickets", "cricket analytics"]}}


ROLE = {"bat": "batter", "bowl": "bowler", "ar": "all-rounder", "wk": "wicketkeeper"}
TARGET_TEAMS = ["CSK", "MI", "RCB", "SRH"]
ICON_GAMES = 100          # a released player with this many games for the team is its big gap, whatever his last season
GAP_SHARE = 0.08          # otherwise the released player with the biggest share of the team's 2026 runs plus wickets, if this big


def squad_roles():
    """Each player's role from the 2025 and 2026 squad lists (the later list wins), as bat / wk / ar / bowl. A blank
    role is worked out from his 2026 and 2025 numbers: a bowler if he bowled more balls than he faced."""
    role = {}
    for s in ("2025", "2026"):
        for r in rows_csv(f"data/seasons/{s}/Squads.csv"):
            v = r["role"].lower()
            if v:
                role[r["player"]] = "wk" if "wicket" in v else "ar" if "allrounder" in v else "bowl" if v == "bowler" else "bat"
            else:
                role.setdefault(r["player"], None)
    faced, bowled = defaultdict(int), defaultdict(int)
    for s in ("2025", "2026"):
        for r in rows_csv(f"data/seasons/{s}/Batting.csv"):
            faced[r["player"]] += int(r["balls"] or 0)
        for r in rows_csv(f"data/seasons/{s}/Bowling.csv"):
            o = str(r["overs"] or "0").split("."); bowled[r["player"]] += int(o[0]) * 6 + (int(o[1]) if len(o) > 1 and o[1] else 0)
    for p, v in role.items():
        if v is None:
            role[p] = "bowl" if bowled[p] > faced[p] else "bat"
    return role


def team_season(code, season=SEASON):
    """Runs, wickets and games for each player of one team in one season, and the team's totals."""
    runs, wkts, games = defaultdict(int), defaultdict(int), defaultdict(set)
    for r in rows_csv(f"data/seasons/{season}/Batting.csv"):
        if r["batting_team"] == code:
            runs[r["player"]] += int(r["runs"] or 0); games[r["player"]].add(r["match_no"])
    for r in rows_csv(f"data/seasons/{season}/Bowling.csv"):
        if r["bowling_team"] == code:
            wkts[r["player"]] += int(r["wickets"] or 0); games[r["player"]].add(r["match_no"])
    return runs, wkts, {p: len(m) for p, m in games.items()}, sum(runs.values()), sum(wkts.values())


def departures(code):
    """Everyone who played for the team in 2026 and is not in its 2027 squad: the players it released, and those it
    traded away (they appear, marked as traded, in another team's squad; their 2026 team comes from the 2026 squads)."""
    a = J(f"data/auction/{AUCTION}.json")
    team26 = {r["player"]: r["team"] for r in rows_csv(f"data/seasons/{SEASON}/Squads.csv")}
    out = [dict(x, via="released") for x in a["teams"][code]["released"]]
    for other, t in a["teams"].items():
        if other != code:
            out += [dict(r, via="traded", to=other) for r in t["retained"] if r.get("traded") and team26.get(r["name"]) == code]
    return out


COUNT = {1: "one", 2: "two", 3: "three"}


def lower_first(s):
    """Lower-case a sentence's first letter for use mid-sentence, leaving abbreviations ("MI's") alone."""
    return s if len(s) < 2 or s[1].isupper() or s[1] == "'" else s[0].lower() + s[1:]


def legend_key(name, code, L, to_cs):
    """The player's key in legends.json (Cricsheet's spelling): a known mapping, the name itself, or the one Cricsheet
    name with the same surname and first initial who played for this team ("Hardik Pandya" -> "HH Pandya")."""
    for k in (to_cs.get(name), name):
        if k and k in L:
            return k
    w = name.split()
    hits = [k for k, p in L.items() if k.split()[-1] == w[-1] and k.split()[0][0] == w[0][0] and code in p.get("teams", {})]
    return hits[0] if len(hits) == 1 else None


def big_gap(code):
    """The player whose departure leaves the biggest hole, by the first rule that applies: the team's 2026 captain if he
    left (released or traded); a franchise icon (ICON_GAMES or more games for the team); the one with the biggest share
    of the team's 2026 runs plus wickets, if that share is at least GAP_SHARE. None when the team kept everyone who
    mattered."""
    a, L = J(f"data/auction/{AUCTION}.json"), J("data/history/legends.json")["players"]
    to_cs = {v: k for k, v in J("data/names.json")["cricsheet"].items()}; to_cs.update(a.get("cricsheetNames", {}))
    runs, wkts, games, tr, tw = team_season(code)
    final = {p["name"]: p for p in a["finalList"]["players"]}
    same, captain = fair_same(), teams()[code].get("captain")
    best = None
    for x in departures(code):
        n = x["name"]; lg = L.get(legend_key(n, code, L, to_cs), {})
        franchise = lg.get("teams", {}).get(code, 0)
        share = runs[n] / max(1, tr) + wkts[n] / max(1, tw)
        key = (n == captain, franchise >= ICON_GAMES, franchise if franchise >= ICON_GAMES else share)
        if best is None or key > best[0]:
            best = (key, {"name": n, "captain": n == captain, "franchise": franchise, "share": share, "runs": runs[n], "wkts": wkts[n],
                          "games": games.get(n, 0), "seasons": len(lg.get("seasons", [])), "overseas": bool(x.get("overseas")),
                          "via": x["via"], "to": x.get("to"), "final": final.get(same.get(n, n)) if x["via"] == "released" else None,
                          "listed": same.get(n, n)})
    if not best or (not best[0][0] and not best[0][1] and best[1]["share"] < GAP_SHARE):
        return None
    g = best[1]
    g["rankRuns"] = 1 + sum(1 for v in runs.values() if v > g["runs"]); g["rankWkts"] = 1 + sum(1 for v in wkts.values() if v > g["wkts"])
    g["shareRuns"], g["shareWkts"] = g["runs"] / max(1, tr), g["wkts"] / max(1, tw)
    return g


def fair_same():
    """Released-list spellings that differ from the auction list (scripts/build_fair_prices.py SAME)."""
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from build_fair_prices import SAME
    return SAME


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def plan_buys(code, gap, roles):
    """Three buys for the team from our fair-price model: a like-for-like replacement for the big gap first (same
    role and, where it counts, overseas status), then the best fair value for each role the model says is short,
    then the model's own target list. Never more overseas players than the team has overseas places, and never a
    fair price above what the purse can carry while still filling the other places at the lowest base price."""
    a, f = J(f"data/auction/{AUCTION}.json"), J(f"data/auction/fair-{AUCTION}.json")
    t, ft = a["teams"][code], f["teams"][code]
    pool = sorted((p for p in f["players"] if p.get("inFinal") and p.get("fair") and p.get("role")), key=lambda p: -p["fair"])
    budget = t["purseLeft"] - 0.3 * max(0, t["slots"] - 3)        # the other places filled at the lowest base price
    picks, why, os_left = [], {}, t["overseasSlots"]
    skip = {gap["listed"]} if gap else set()                      # the replacement is someone else

    def take(p, reason):
        nonlocal os_left, budget
        picks.append(p); why[p["name"]] = reason; budget -= p["fair"]
        if p.get("overseas"):
            os_left -= 1

    def ok(p, role=None, overseas=None):
        left = 3 - len(picks) - 1                                  # buys still to come after this one, at the lowest base price
        return (p["name"] not in why and p["name"] not in skip and p["fair"] <= budget - 0.3 * left and (not p.get("overseas") or os_left > 0)
                and (role is None or p["role"] == role or (role == "bat?" and p["role"] in ("bat", "wk")))
                and (overseas is None or bool(p.get("overseas")) == overseas))

    if gap:
        role = roles.get(gap["name"], "bat")
        p = next((p for p in pool if ok(p, role, gap["overseas"] if role in ("bat", "bowl") else None)), None) or next((p for p in pool if ok(p, role)), None)
        if p:
            take(p, "replaces " + gap["name"].split()[-1])
    for role, n in sorted(ft["needs"].items(), key=lambda kv: -kv[1]):
        if len(picks) >= 3:
            break
        p = next((p for p in pool if ok(p, role)), None) or (next((p for p in pool if ok(p, "bat?")), None) if role == "bat" else None)
        if p:
            take(p, f"fills {'an' if ROLE[role][0] in 'aeiou' else 'a'} {ROLE[role]} place")
    for x in ft["targets"]:
        if len(picks) >= 3:
            break
        p = next((p for p in pool if p["name"] == x["name"]), None)
        if p and ok(p):
            take(p, "best value left")
    return [{"name": p["name"], "role": p["role"], "overseas": bool(p.get("overseas")), "fair": p["fair"], "base": p.get("base"), "why": why[p["name"]]} for p in picks[:3]]


def spec_plan(code):
    """A team's IPL 2027 auction plan in one Short, from our own data: the squad so far with the open places, the
    money and room left, the big gap (see big_gap), three buys from our fair-price model (see plan_buys) and the
    shopping list. Players appear only as initials badges, the team only as our own emblem."""
    T, a, f = teams(), J(f"data/auction/{AUCTION}.json"), J(f"data/auction/fair-{AUCTION}.json")
    t, ft, tm, roles = a["teams"][code], f["teams"][code], T[code], squad_roles()
    name, colour = tm["name"], tm["color"]
    def last(n):                                                  # "Quinton de Kock" -> "de Kock"
        w = n.split()
        return " ".join(w[-2:]) if len(w) > 2 and w[-2].lower() in ("de", "du", "van", "der", "da", "di") else w[-1]
    surnames = defaultdict(list)
    for r in t["retained"]:
        surnames[last(r["name"])].append(r["name"])
    def short(n):                                                 # surname; first name when two share it (Rohit, Raghu)
        same = surnames[last(n)]
        if len(same) == 1 or " " not in n:
            return last(n)
        firsts = [x.split()[0] for x in same]
        return n.split()[0] if firsts.count(n.split()[0]) == 1 else n.split()[0][0] + ". " + last(n)
    order = {"bat": 0, "wk": 1, "ar": 2, "bowl": 3}
    squad = sorted(({"name": r["name"], "short": short(r["name"]), "initials": initials(r["name"]), "role": roles.get(r["name"], "bat"),
                     "overseas": bool(r.get("overseas")), "traded": bool(r.get("traded"))} for r in t["retained"]),
                   key=lambda p: (order[p["role"]], p["overseas"], p["short"]))
    purses = sorted((x["purseLeft"] for x in a["teams"].values()), reverse=True)
    rank = 1 + sum(1 for v in purses if v > t["purseLeft"])
    gap = big_gap(code)
    buys = plan_buys(code, gap, roles)
    money = lambda v: f"₹{v:.2f} cr" if v >= 1 else f"₹{v * 100:.0f} lakh"
    gap_spec = None
    if gap:
        lines, most = [], lambda k: f"{code}'s most" if k == 1 else f"{code}'s {ordinal(k)} most"
        if gap["captain"]:
            lines.append(f"{code}'s captain in {SEASON}" + (f" · {gap['franchise']} games for {code}" if gap["franchise"] else ""))
        elif gap["franchise"] >= ICON_GAMES:
            lines.append(f"{gap['franchise']} games for {code} over {gap['seasons']} IPL seasons")
        if gap["games"]:
            if gap["shareRuns"] >= 0.05 and gap["shareWkts"] >= 0.05:        # an all-rounder: both halves of his game
                lines.append(f"{gap['runs']} runs and {gap['wkts']} wickets in {SEASON}")
            elif gap["shareRuns"] >= gap["shareWkts"]:
                lines.append(f"{gap['runs']} runs in {SEASON}, {most(gap['rankRuns'])}")
            else:
                lines.append(f"{gap['wkts']} wickets in {SEASON}, {most(gap['rankWkts'])}")
        else:
            lines.append(f"Did not play in {SEASON}")
        status = (f"Traded to {T[gap['to']]['name']}" if gap["via"] == "traded"
                  else f"In the auction · base {money(gap['final']['base'])}" if gap["final"] else "Not in this auction")
        gap_spec = {"name": gap["name"], "initials": initials(gap["name"]), "lines": lines, "status": status, "back": bool(gap["final"]),
                    "captain": gap["captain"]}
    needs = ft["needs"]
    plan = [f"{n} {ROLE[r]}{'s' if n > 1 else ''}" for r, n in sorted(needs.items(), key=lambda kv: -kv[1])]
    plan.append(f"{t['overseasSlots']} overseas player{'s' if t['overseasSlots'] != 1 else ''}" if t["overseasSlots"] else "No overseas places left")
    question = (f"Who replaces {gap['name'] if gap['captain'] else gap['name'].split()[-1]}?" if gap      # a captain by his full name
                else f"Spend big or spread {money(t['purseLeft'])}?")
    total_fair = sum(b["fair"] for b in buys)
    lead = buys[0] if buys else None
    timing = {"hook": 4.2, "squad": 8.5, "money": 5.5, "gap": 6.5 if gap_spec else 0, "buys": 9.0, "plan": 6.0, "ask": 3.6, "outro": 3.4}
    T0, vo = 0.0, []
    for k in ("hook", "squad", "money", "gap", "buys", "plan", "ask", "outro"):
        if not timing[k]:
            continue
        line = {"hook": f"{name}{chr(39) if name.endswith('s') else chr(39) + 's'} plan for the IPL {AUCTION} auction, worked out from the data.",
                "squad": f"They kept {len(t['retained'])} players. That leaves {t['slots']} places to fill.",
                "money": f"{money(t['purseLeft'])} to spend, the {ordinal(rank)} biggest purse, with {t['overseasSlots']} overseas places.",
                "gap": (f"The big gap: {gap['name']}. " + ". ".join(l.replace(" · ", ", ") for l in lines) + ". "
                        + (gap_spec["status"] + "." if gap["via"] == "traded" else "")).strip() if gap else "",
                "buys": (f"Our model's first {COUNT[len(buys)]} buy{'s' if len(buys) > 1 else ''}: " + ", ".join(b["name"] for b in buys) + ".") if buys else "",
                "plan": "So the shopping list: " + ", ".join(plan) + ".",
                "ask": f"Who should {code} buy first? Tell us in the comments.",
                "outro": "Every team's plan is in the Overlytix app."}[k]
        if line:
            vo.append((round(T0 + 0.3, 1), line))
        T0 += timing[k]
    hook_line = f"{len(t['retained'])} kept · {t['slots']} to buy · {money(t['purseLeft'])}"
    yt_title = (f"{code}'s IPL {AUCTION} auction plan: life after {gap['name']}? {t['slots']} spots, {money(t['purseLeft'])} #Shorts" if gap and (gap["franchise"] >= ICON_GAMES or gap["captain"])
                else f"{code}'s IPL {AUCTION} auction plan: who replaces {gap['name'].split()[-1]}? #Shorts" if gap
                else f"{code}'s IPL {AUCTION} auction plan: {t['slots']} spots, {money(t['purseLeft'])} to spend #Shorts")
    return {"slug": f"auction-plan-{code.lower()}-{AUCTION}", "page": "plan.html", "kicker": "Auction plan", "code": code,
            "team": {"code": code, "name": name, "color": colour, "shown": shown(colour), "emblem": code.lower()},
            "title": [f"{code}'s auction", "plan"], "sub": f"IPL {AUCTION} auction · Goa · 16 Dec", "hookLine": hook_line,
            "squad": squad, "open": t["slots"], "openOverseas": t["overseasSlots"], "kept": len(t["retained"]),
            "money": {"purse": f"{t['purseLeft']:.2f}", "rank": ordinal(rank), "slots": t["slots"], "overseas": t["overseasSlots"]},
            "gap": gap_spec, "buys": [dict(b, initials=initials(b["name"]), roleText=("overseas " if b["overseas"] else "") + ROLE[b["role"]],
                                           fairText=money(b["fair"]), baseText=money(b["base"]) if b.get("base") else "") for b in buys],
            "plan": plan, "question": question, "ask": f"Who should {code} buy first?", "askSub": "Tell us in the comments",
            "cta": "Every team's auction plan is in the app", "timing": timing, "voiceover": vo,
            "note": f"Squads, purses and the auction list: official IPL releases. Fair price is our estimate from past performance, not a forecast of any bid. {NOTE}",
            "yt": {"title": yt_title,
                   "description": f"{name} kept {len(t['retained'])} players and go into the IPL {AUCTION} auction with Rs {t['purseLeft']:.2f} crore "
                                  f"(the {ordinal(rank)} biggest purse) for {t['slots']} places, {t['overseasSlots']} of them overseas. "
                                  + (f"The big gap: {gap['name']} ({'; '.join(lower_first(l).replace(' · ', ', ') for l in gap_spec['lines'])}), {lower_first(gap_spec['status'])}. " if gap else "They kept everyone who mattered in 2026. ")
                                  + (f"Our fair-price model's first {COUNT[len(buys)]} buy{'s' if len(buys) > 1 else ''}: {', '.join(b['name'] + ' (' + money(b['fair']) + ')' for b in buys)}. " if buys else "")
                                  + f"Shopping list: {', '.join(plan)}. "
                                  "Fair price is our estimate from past performance, not a prediction of any bid.",
                   "tags": [f"{code}", name, f"{code} auction", f"IPL {AUCTION} auction", "IPL auction", f"{code} auction plan", f"{code} squad {AUCTION}",
                            f"{code} retained players", "IPL auction 2027", "auction strategy", "cricket analytics", "Overlytix"]
                           + ([gap["name"]] if gap else []) + [b["name"] for b in buys]}}


def spec_targets(code):
    """One team's best-value auction targets, from our own fair-price model. The player rows carry no team emblem:
    nobody has bought him yet."""
    T, a, f = teams(), J(f"data/auction/{AUCTION}.json"), J(f"data/auction/fair-{AUCTION}.json")
    t, ft, name = a["teams"][code], f["teams"][code], T[code]["name"]
    top = ft["targets"][:5]
    try:                                                    # who is talking about whom for this team (scripts/build_expert_talk.py)
        talk = {x["player"]: sorted({b["channel"] + (" (fan view)" if b.get("kind") == "fan" else "") for b in x["by"]}) for x in J("data/experts.json").get("teams", {}).get(code, [])}
    except (OSError, ValueError):
        talk = {}
    said = sorted({c for v in talk.values() for c in v})
    kicker = f"IPL {AUCTION} auction · {name}"
    money = lambda v: f"₹{v * 100:.0f} lakh" if v < 1 else f"₹{v:g} cr"      # short, so it fits under a short bar
    needs = ", ".join(f"{n} {ROLE.get(r, r)}{'s' if n > 1 else ''}" for r, n in ft["needs"].items()) or "nothing in particular"
    return {"slug": f"auction-targets-{code.lower()}-{AUCTION}", "kicker": kicker if len(kicker) <= 40 else name, "title": ["Best-value buys", f"for {code}"], "format": "cr",
            "note": f"₹{t['purseLeft']:.2f} crore for {t['slots']} places ({t['overseasSlots']} overseas). Short of: {needs}. "
                    "Bars show our fair price, an estimate from past performance and not a forecast of the bid. "
                    + ("In the talk: " + "; ".join(f"{n} ({', '.join(v)})" for n, v in talk.items()) + ". " if talk else "") + NOTE,
            "cta": "Fair prices for every player in the auction are in the app",
            "rows": [{"name": p["name"], "initials": initials(p["name"]), "color": T[code]["color"],
                      "sub": ("overseas " if p.get("overseas") else "") + ROLE.get(p["role"], p["role"]) + (" · in the talk" if p["name"] in talk else f" · base {money(p['base'])}"), "value": p["fair"]} for p in top],
            "yt": {"title": f"IPL {AUCTION} auction: the best-value buys for {name} #Shorts",
                   "description": f"{name} go into the IPL {AUCTION} auction with Rs {t['purseLeft']:.2f} crore for {t['slots']} places ({t['overseasSlots']} overseas) and are short of {needs}. "
                                  f"These are the best-value targets in our fair-price model, led by {top[0]['name']} at Rs {top[0]['fair']:.2f} crore. "
                                  "Fair price is our estimate from past performance, not a prediction of what anyone will bid."
                                  + (f" Players being talked about for them, from the video titles of {', '.join(said)}: {', '.join(talk)}." if talk else ""),
                   "tags": ["IPL auction", f"IPL {AUCTION}", name, "auction targets", "cricket analytics"]}}


ABOUT = {"Against each other": "head-to-head", "Star power": "Orange and Purple Caps won by their players", "Tiebreak": "a head-to-head tiebreak"}
COMMON = {"Sharma", "Singh", "Kumar", "Khan", "Patel", "Yadav", "Pandya", "Chahar", "Mishra", "Pathan"}


def shown(hexcolor, floor=0.36):
    """A team colour bright enough to read on the navy page: mixed with white until its luminance reaches `floor`."""
    r, g, b = (int(hexcolor.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lum = lambda r, g, b: 0.2126 * r + 0.7152 * g + 0.0722 * b
    k = 0.0
    while lum(*(c + (1 - c) * k for c in (r, g, b))) < floor and k < 1:
        k += 0.02
    return "#" + "".join(f"{round((c + (1 - c) * k) * 255):02x}" for c in (r, g, b))


def spec_debate():
    """All-time debate in rounds: the three teams with the most titles, compared on seven records from every match
    since 2008 (data/history). One point per round; a tie shares the point; a tie at the top after seven rounds goes to
    a tiebreak on head-to-head. Every number, winner and sentence is worked out here from the data files."""
    T, H = teams(), (lambda f: J(f"data/history/{f}.json"))
    seasons, TM, H2H, meta = H("seasons"), H("teams"), H("h2h"), H("meta")
    display = J("data/names.json").get("cricsheet", {})
    first, last = seasons[0]["season"], seasons[-1]["season"]
    live = [c for c, t in TM.items() if not t.get("defunct") and c in T]
    C = sorted(live, key=lambda c: (-len(TM[c]["titles"]), -len(TM[c]["finals"]), -TM[c]["winPct"]))[:3]
    name = {c: T[c]["name"] for c in C}
    city = {c: T[c].get("city") or T[c]["name"] for c in T}
    other = lambda c: [o for o in C if o != c]
    def top(values, higher=True):              # values may be exact Fractions: winners never ride on rounding
        best = (max if higher else min)(values.values())
        return [c for c in C if values[c] == best]
    def both(ws):
        return ws[0] if len(ws) == 1 else " and ".join([", ".join(ws[:-1]), ws[-1]]) if len(ws) > 2 else f"{ws[0]} and {ws[1]}"
    def say(ws):                                  # cities, as fans say them, for the voiceover script
        return both([city[c] for c in ws])
    def each(values):
        return ", ".join(f"{city[c]} {values[c]:g}" for c in C)
    rounds = []

    v = {c: len(TM[c]["titles"]) for c in C}; w = top(v)
    rounds.append({"kind": "shelf", "label": "Titles", "q": "Who has lifted the trophy most often?", "values": v, "winners": w,
                   "items": {c: [{"y": y} for y in TM[c]["titles"]] for c in C},
                   "verdict": f"Point to {both(w)}: {v[w[0]]} titles" + (" each" if len(w) > 1 else ""),
                   "say": f"Round one: titles. {each(v)}. " + (f"A point each to {say(w)}." if len(w) > 1 else f"Point to {say(w)}.")})

    v = {c: len(TM[c]["finals"]) for c in C}; w = top(v)
    rounds.append({"kind": "pills", "label": "Finals reached", "q": "Who keeps getting to the big night?", "values": v, "winners": w,
                   "items": {c: [{"y": y, "won": y in TM[c]["titles"]} for y in TM[c]["finals"]] for c in C},
                   "verdict": f"Point to {both(w)}: {v[w[0]]} finals" + (" each" if len(w) > 1 else ""),
                   "say": f"Round two: finals reached. {each(v)}. Point to {say(w)}."})

    v = {c: round(100 * len(TM[c]["titles"]) / len(TM[c]["finals"]), 1) for c in C}; w = top({c: Fraction(len(TM[c]["titles"]), len(TM[c]["finals"])) for c in C})
    rounds.append({"kind": "donut", "label": "Finals won", "q": "Who wins the final once they are in it?", "values": v, "winners": w,
                   "items": {c: {"of": f"{len(TM[c]['titles'])} of {len(TM[c]['finals'])}"} for c in C},
                   "verdict": f"Point to {both(w)}: won {len(TM[w[0]]['titles'])} of {len(TM[w[0]]['finals'])} finals",
                   "say": f"Round three: finals won. {say(w)} won {len(TM[w[0]]['titles'])} of their {len(TM[w[0]]['finals'])}. Point to {say(w)}."})

    v = {c: TM[c]["winPct"] for c in C}; w = top({c: Fraction(TM[c]["w"], TM[c]["w"] + TM[c]["l"]) for c in C})
    rounds.append({"kind": "bars", "label": "Win rate", "q": f"Who wins most often, every game since {first}?", "values": v, "winners": w,
                   "items": {c: {"sub": f"{TM[c]['w']} won · {TM[c]['l']} lost"} for c in C},
                   "verdict": f"Point to {both(w)}: won {v[w[0]]:g}% of games",
                   "say": f"Round four: win rate, every game. {say(w)}, {v[w[0]]:g} per cent. Point to {say(w)}."})

    pairs = [(a, b, H2H[a][b]["w"], H2H[b][a]["w"]) for i, a in enumerate(C) for b in C[i + 1:]]
    won = {c: sum(H2H[c][o]["w"] for o in other(c)) for c in C}
    lost = {c: sum(H2H[c][o]["l"] for o in other(c)) for c in C}
    v = {c: round(100 * won[c] / (won[c] + lost[c]), 1) for c in C}; w = top({c: Fraction(won[c], won[c] + lost[c]) for c in C})
    rounds.append({"kind": "h2h", "label": "Against each other", "q": "Who comes out on top when they meet?", "values": v, "winners": w,
                   "pairs": [{"a": a, "b": b, "wa": wa, "wb": wb} for a, b, wa, wb in pairs],
                   "items": {c: {"sub": f"{won[c]} of {won[c] + lost[c]}"} for c in C},
                   "verdict": f"Point to {both(w)}: won {round(v[w[0]])}% against the other two",
                   "say": f"Round five: against each other. {say(w)} win {round(v[w[0]])} per cent. Point to {say(w)}."})

    v = {c: max(TM[c]["titles"]) for c in C}; w = top(v)
    rounds.append({"kind": "timeline", "label": "Latest title", "q": "Who has been champion most recently?", "values": v, "winners": w,
                   "span": [first, last], "items": {c: [{"y": y} for y in TM[c]["titles"]] for c in C},
                   "verdict": f"Point to {both(w)}: champions in {v[w[0]]}",
                   "say": f"Round six: latest title. {say(w)}, champions in {v[w[0]]}. Point to {say(w)}."})

    caps = {c: [] for c in C}
    for s in seasons:
        for kind in ("orange", "purple"):
            x = s.get(kind + "Cap") or {}
            if x.get("team") in caps:
                full = display.get(x["player"], x["player"]).split()
                who = full[-1] if full[-1] not in COMMON or len(full) == 1 else f"{full[0][0]} {full[-1]}"
                caps[x["team"]].append({"y": s["season"], "kind": kind, "who": who})
    for c in C:
        caps[c].sort(key=lambda x: (x["y"], x["kind"]))
    v = {c: len(caps[c]) for c in C}; w = top(v)
    split = lambda c: f"{sum(x['kind'] == 'orange' for x in caps[c])} Orange, {sum(x['kind'] == 'purple' for x in caps[c])} Purple"
    rounds.append({"kind": "caps", "label": "Star power", "q": "Whose players won the Orange and Purple Caps?", "values": v, "winners": w,
                   "items": caps, "verdict": f"Point to {both(w)}: {v[w[0]]} caps ({split(w[0])})",
                   "say": f"Last round: Orange and Purple Caps. {say(w)}'s players have {v[w[0]]}. Point to {say(w)}."})

    score = {c: sum(c in r["winners"] for r in rounds) for c in C}
    lead = top(score)
    if len(lead) > 1:                             # a tie at the top: settled on head-to-head between the tied teams
        hw = {c: sum(H2H[c][o]["w"] for o in lead if o != c) for c in lead}
        hl = {c: sum(H2H[c][o]["l"] for o in lead if o != c) for c in lead}
        hv = {c: round(100 * hw[c] / max(1, hw[c] + hl[c]), 1) for c in lead}
        exact = {c: Fraction(hw[c], max(1, hw[c] + hl[c])) for c in lead}
        best = max(exact.values()); w = [c for c in lead if exact[c] == best]
        w = w if len(w) == 1 else []
        rounds.append({"kind": "h2h", "label": "Tiebreak", "q": "Level on points: who wins when they meet?", "values": {c: hv.get(c, 0) for c in C}, "winners": w,
                       "pairs": [{"a": a, "b": b, "wa": H2H[a][b]["w"], "wb": H2H[b][a]["w"]} for i, a in enumerate(lead) for b in lead[i + 1:]],
                       "items": {c: {"sub": f"{hw[c]} of {hw[c] + hl[c]}" if c in lead else "out"} for c in C},
                       "verdict": f"Tiebreak to {w[0]}" if w else "Still level: too close to call",
                       "say": f"Level on points, so it goes to head to head. " + (f"{say(w)} edge it." if w else "Still level.")})
        score = {c: sum(c in r["winners"] for r in rounds) for c in C}
        lead = top(score)
    winner = lead[0] if len(lead) == 1 else None

    # The other side of the argument, from the data: the best finals record among the rest, and their finals against the winner.
    twist = []
    if winner:
        rest = [c for c in C if c != winner]
        r = max(rest, key=lambda c: len(TM[c]["titles"]) / len(TM[c]["finals"]))
        met = [s for s in seasons if {s["champion"], s["runnerUp"]} == {winner, r}]
        beat = sum(s["champion"] == r for s in met)
        line = f"{r} won {len(TM[r]['titles'])} of their {len(TM[r]['finals'])} finals"
        line += f", and {beat} of the {len(met)} against {winner}." if met and beat * 2 > len(met) else "."
        twist.append({"team": r, "text": line, "say": f"But {city[r]} won {len(TM[r]['titles'])} of their {len(TM[r]['finals'])} finals"
                      + (f", and {beat} of {len(met)} against {city[winner]}." if met and beat * 2 > len(met) else ".")})
    recent = [s for s in seasons[-2:] if s["champion"] not in C]
    if recent:
        ch = recent[-1]["champion"]; yrs = [s["season"] for s in recent if s["champion"] == ch]
        nm = T[ch]["name"] if ch in T else ch
        twist.append({"team": ch, "text": f"And the last {'two titles' if len(yrs) == 2 else 'title'}? None of the three: {nm} won {' and '.join(map(str, yrs))}.",
                      "say": f"And the last {'two titles' if len(yrs) == 2 else 'title'}? {city.get(ch, nm)}."})

    games = meta.get("matches") or sum(meta.get("matchesBySeason", {}).values())
    teams_out = [{"code": c, "name": name[c], "color": T[c]["color"], "shown": shown(T[c]["color"]), "emblem": c.lower()} for c in C]
    extra = {x["team"]: {"code": x["team"], "name": T[x["team"]]["name"], "shown": shown(T[x["team"]]["color"]), "emblem": x["team"].lower()}
             for x in twist if x["team"] not in C and x["team"] in T}
    final_line = f"The data picks {name[winner]}" if winner else "Too close to call"
    slug = f"greatest-team-{first}-{last}"
    timing = {"hook": 6.0, "round": 8.5, "final": 5.5, "twist": 7.0, "ask": 4.0, "outro": 3.4}
    t = timing["hook"]
    vo = [(0, f"{', '.join(city[c] for c in C)}. Who's the greatest IPL team? {len(rounds)} rounds. Every match since {first}.")]
    for r in rounds:
        vo.append((t, r["say"])); t += timing["round"]
    vo.append((t, f"Final score: {', '.join(f'{city[c]} {score[c]}' for c in C)}. " + (f"The data picks {city[winner]}." if winner else "Too close to call.")))
    t += timing["final"]
    if twist:
        vo.append((t, " ".join(x["say"] for x in twist)))
    t += timing["twist"]
    vo.append((t, "So who's your greatest? Tell us in the comments.")); t += timing["ask"]
    vo.append((t, f"Every record since {first} is in the Overlytix app."))
    return {"slug": slug, "page": "debate.html", "kicker": "Data lab", "title": ["Who is the IPL's", "greatest team?"],
            "intro": f"The three teams with the most titles · {len(rounds)} rounds · {games:,} matches since {first}",
            "rule": "One point a round. A tie shares the point.", "teams": teams_out, "extra": list(extra.values()),
            "rounds": rounds, "score": score, "winner": winner, "finalLine": final_line, "twist": twist,
            "ask": "Who's your greatest?", "askSub": "Tell us in the comments",
            "cta": f"Every record since {first} is in the Overlytix app",
            "note": f"Every IPL match {first}–{last} from Cricsheet ball-by-ball records (ODbL); champions and caps checked against the official record. " + NOTE,
            "timing": timing, "voiceover": vo,
            "yt": {"title": f"Who is the IPL's greatest team? {' vs '.join(C)} in {len(rounds)} rounds #Shorts",
                   "description": f"{', '.join(name[c] for c in C[:-1])} and {name[C[-1]]}, the three teams with the most IPL titles, compared over "
                                  f"{len(rounds)} rounds using every match since {first} ({games:,} matches): "
                                  + ", ".join(ABOUT.get(r["label"], r["label"].lower()) for r in rounds) + ". "
                                  + f"Final score: {', '.join(f'{c} {score[c]}' for c in C)}. {final_line}. "
                                  + " ".join(x["text"] for x in twist) + " Who's your greatest? Tell us in the comments.",
                   "tags": ["IPL", "IPL records", "IPL all time records", " vs ".join(C)] + [name[c] for c in C] + ["IPL history", "cricket analytics"]}}


SHORT = {"MS Dhoni": "Dhoni", "Rohit Sharma": "Rohit", "Virat Kohli": "Kohli", "Gautam Gambhir": "Gambhir",
         "Shreyas Iyer": "Shreyas", "Hardik Pandya": "Hardik", "Rajat Patidar": "Patidar", "Sachin Tendulkar": "Sachin"}
ORD = lambda n: f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def captain_badge(n, CP, FIN, T):
    """An initials badge for a captain, in the colour of the team he won with (else the first he led)."""
    won = [f["winner"] for f in FIN if f["winnerCaptain"] == n]
    team = max(set(won), key=won.count) if won else CP[n]["teams"][0]
    col = shown(T[team]["color"]) if team in T else "#9fb0d6"
    r, g, b = (int(col[i:i + 2], 16) / 255 for i in (1, 3, 5))
    sh = SHORT.get(n, n.split()[-1])
    return {"code": sh.upper(), "name": n, "label": sh.upper(), "shown": col, "team": team,
            "initials": "".join(w if w.isupper() and len(w) <= 3 else w[0] for w in n.replace(".", "").split()).upper(),
            "ink": "#0b1530" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.45 else "#ffffff",
            "sub": " · ".join(CP[n]["teams"]), "emblem": team.lower()}


def spec_profile(n):
    """One captain against every IPL team: his record as captain against each opponent, the favourite and the
    toughest (at least 8 games), the big games (finals and playoffs) and his record against the other great captains.
    Games are from data/history/captains.json ("led": spells checked against ESPNcricinfo's totals)."""
    T, H = teams(), (lambda f: J(f"data/history/{f}.json"))
    seasons, CAP, HT = H("seasons"), H("captains"), H("teams")
    first, last = seasons[0]["season"], seasons[-1]["season"]
    CP, FIN, LEDR = {c["name"]: c for c in CAP["captains"]}, CAP["finals"], CAP["led"]["records"]
    c, R = CP[n], LEDR[n]
    me = captain_badge(n, CP, FIN, T); sh = SHORT.get(n, n.split()[-1])
    pct = lambda r: 100 * r["w"] / max(1, r["w"] + r["l"])
    def team(code):
        if code in T:
            return {"code": code, "name": T[code]["name"], "shown": shown(T[code]["color"]), "emblem": code.lower()}
        return {"code": code, "name": HT.get(code, {}).get("name") or code, "shown": "#6b7a99", "initials": code, "ink": "#ffffff", "label": code}
    opp = R["byOpponent"]
    few = lambda o: opp[o]["w"] + opp[o]["l"] < 5           # a handful of games: listed after the rest, marked
    cur = sorted([o for o in opp if o in T], key=lambda o: (few(o), -Fraction(opp[o]["w"], max(1, opp[o]["w"] + opp[o]["l"])), -opp[o]["p"]))
    gone = sorted([o for o in opp if o not in T], key=lambda o: -opp[o]["p"])
    rows = [{"code": o, **opp[o], "pct": round(pct(opp[o])), "few": few(o)} for o in cur]
    old = [{"code": o, **opp[o]} for o in gone]
    big = [o for o in opp if opp[o]["w"] + opp[o]["l"] >= 8]
    fav = max(big, key=lambda o: (Fraction(opp[o]["w"], opp[o]["w"] + opp[o]["l"]), opp[o]["p"]))
    tough = min(big, key=lambda o: (Fraction(opp[o]["w"], opp[o]["w"] + opp[o]["l"]), -opp[o]["p"]))
    fins = [{"y": f["season"], "won": f["winnerCaptain"] == n} for f in FIN if n in (f["winnerCaptain"], f["runnerUpCaptain"])]
    po = R["playoffs"]
    rivals = []
    for other, OR in LEDR.items():
        if other == n:
            continue
        theirs = {(g["date"], g["team"]) for g in OR["log"]}
        meets = [g["res"] for g in R["log"] if (g["date"], g["opp"]) in theirs]
        if meets:
            w, l = meets.count("w"), meets.count("l")
            rivals.append({"who": captain_badge(other, CP, FIN, T), "w": w, "l": l, "t": meets.count("t"), "nr": meets.count("nr"), "p": len(meets)})
    TT = {o: team(o) for o in list(opp)}
    rec = lambda r: f"{r['w']}–{r['l']}" + (f" ({r['t']} tied)" if r.get("t") else "")
    RENAMED = {"DC": ("Delhi Daredevils", 2019), "PBKS": ("Kings XI Punjab", 2021)}   # same franchise, earlier name
    def was(code):
        if code in RENAMED and any(g["opp"] == code and int(g["date"][:4]) < RENAMED[code][1] for g in R["log"]):
            return f"{RENAMED[code][0]} until {RENAMED[code][1] - 1}"
        return ""
    games = lambda r: f"won {r['w']} of {r['p']} games" + (f" ({r['p'] - r['w'] - r['l']} tied or no result)" if r["p"] != r["w"] + r["l"] else "")
    lines = {"fav": games(opp[fav]), "tough": games(opp[tough])}
    overall = round(100 * c["w"] / (c["w"] + c["l"]))
    rv = "; ".join(f"against {SHORT.get(x['who']['name'], x['who']['name'])}'s sides {rec(x)}" for x in rivals)
    timing = {"hook": 5.5, "table": 15.5, "fav": 6.0, "tough": 6.0, "big": 8.0, "ask": 4.0, "outro": 3.4}
    t = 0.0; vo = []
    vo.append((t, f"{n} as captain, against every IPL team. {c['m']} games, {c['w']} wins, {c['titles']} titles.")); t += timing["hook"]
    vo.append((t, f"Here's his record against each side, best first. Top of the list: {TT[cur[0]]['name']}.")); t += timing["table"]
    vo.append((t, f"Favourite opponent: {TT[fav]['name']}. He {lines['fav']}.")); t += timing["fav"]
    vo.append((t, f"Toughest: {TT[tough]['name']}. He {lines['tough']}.")); t += timing["tough"]
    fw = sum(x["won"] for x in fins)
    vo.append((t, (f"Finals: {fw} from {len(fins)}, never lost one" if fw == len(fins) else f"Finals: {fw} won, {len(fins) - fw} lost")
               + f". Playoffs: {po['w']} wins in {po['p']}. " + " ".join(f"Against {SHORT.get(x['who']['name'], x['who']['name'])}'s sides: {rec(x)}." for x in rivals))); t += timing["big"]
    vo.append((t, f"Which {sh} win do you remember most? Tell us in the comments.")); t += timing["ask"]
    vo.append((t, f"Every record since {first} is in the Overlytix app."))
    slug = f"captain-{sh.lower()}-vs-every-team-{first}-{last}"
    return {"slug": slug, "page": "profile.html", "kicker": "Data lab", "me": me, "teams": list(TT.values()) + [x["who"] for x in rivals],
            "title": [n, "vs every IPL team"], "stats": f"{c['m']} games as captain · {c['w']} wins · {c['titles']} title{'s' if c['titles'] != 1 else ''}",
            "rows": rows, "old": old, "overall": overall, "fav": {"code": fav, **opp[fav], "pct": round(pct(opp[fav])), "line": lines["fav"], "was": was(fav)},
            "tough": {"code": tough, **opp[tough], "pct": round(pct(opp[tough])), "line": lines["tough"], "was": was(tough)},
            "finals": fins, "playoffs": po, "rivals": [{"code": x["who"]["code"], "w": x["w"], "l": x["l"], "t": x["t"], "p": x["p"]} for x in rivals],
            "ask": f"Which {sh} win do you remember most?", "askSub": "Tell us in the comments",
            "cta": f"Every record since {first} is in the Overlytix app", "timing": timing, "voiceover": vo,
            "note": f"Games as captain: Cricsheet ball-by-ball records with the captaincy spells checked against ESPNcricinfo's totals"
                    + (f" (one game abandoned without a ball is not in Cricsheet)" if R["notInCricsheet"] else "") + ". " + NOTE,
            "yt": {"title": f"{n} as captain vs every IPL team #Shorts",
                   "description": f"{n}'s record as IPL captain against every team, {first}–{last}: {c['m']} games, {c['w']} wins, {c['titles']} titles. "
                                  f"Favourite opponent: {TT[fav]['name']} ({lines['fav']}). Toughest: {TT[tough]['name']} ({lines['tough']}). "
                                  f"Finals: {sum(x['won'] for x in fins)} won, {len(fins) - sum(x['won'] for x in fins)} lost. Playoffs: {po['w']} won, {po['l']} lost. "
                                  + (rv[0].upper() + rv[1:] + ". " if rv else "") + f"Which {sh} win do you remember most? Tell us in the comments.",
                   "tags": ["IPL", "IPL captains", n, f"{n} captaincy", f"{sh} vs every team", "IPL records", "cricket analytics"]}}


def spec_captains():
    """The same debate, for captains: the three IPL captains with the most titles, compared on seven records.
    Captaincy figures come from data/history/captains.json (scripts/build_captains.py: ESPNcricinfo's figures as
    listed by Wikipedia, every final's captains checked against our finals). One point a round, shared on a tie; a
    level score after seven rounds stays level (there is no fair head-to-head of captains to break it). Players are
    shown only as initials badges in their team's colour."""
    T, H = teams(), (lambda f: J(f"data/history/{f}.json"))
    seasons, CAP = H("seasons"), H("captains")
    first, last = seasons[0]["season"], seasons[-1]["season"]
    CP, FIN = {c["name"]: c for c in CAP["captains"]}, CAP["finals"]
    titles = lambda n: [f["season"] for f in FIN if f["winnerCaptain"] == n]
    finals = lambda n: [{"y": f["season"], "won": f["winnerCaptain"] == n, "vs": f["runnerUpCaptain"] if f["winnerCaptain"] == n else f["winnerCaptain"]}
                        for f in FIN if n in (f["winnerCaptain"], f["runnerUpCaptain"])]
    ranked = sorted(CP, key=lambda n: (-CP[n]["titles"], -len(finals(n)), -CP[n]["m"]))
    N = ranked[:3]
    sh = lambda n: SHORT.get(n, n.split()[-1])
    def home(n):                                   # the team he won with, else the first he led
        won = [f["winner"] for f in FIN if f["winnerCaptain"] == n]
        return max(set(won), key=won.count) if won else CP[n]["teams"][0]
    def person(n):
        team = home(n); col = shown(T[team]["color"]) if team in T else "#9fb0d6"
        r, g, b = (int(col[i:i + 2], 16) / 255 for i in (1, 3, 5))
        initials = "".join(w if w.isupper() and len(w) <= 3 else w[0] for w in n.replace(".", "").split()).upper()
        return {"code": sh(n).upper(), "name": n, "label": sh(n).upper(), "shown": col, "team": team,
                "initials": initials, "ink": "#0b1530" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.45 else "#ffffff",
                "sub": " · ".join(CP[n]["teams"]), "emblem": team.lower()}
    P = {n: person(n) for n in N}
    code = {n: P[n]["code"] for n in N}
    def top(exact, higher=True):
        best = (max if higher else min)(exact.values())
        return [n for n in N if exact[n] == best]
    def both(ws):
        ws = [sh(n) for n in ws]
        return ws[0] if len(ws) == 1 else ", ".join(ws[:-1]) + " and " + ws[-1]
    each = lambda vals: ", ".join(f"{sh(n)} {vals[n]}" for n in N)
    K = lambda d: {code[n]: v for n, v in d.items()}           # the page keys contenders by their code
    rounds = []
    def add(kind, label, q, values, winners, items, verdict, say, **extra):
        rounds.append({"kind": kind, "label": label, "q": q, "values": K(values), "winners": [code[n] for n in winners],
                       "items": K(items), "verdict": verdict, "say": say, **extra})

    v = {n: len(titles(n)) for n in N}; w = top(v)
    add("shelf", "Titles", "Who has lifted the trophy most often as captain?", v, w, {n: [{"y": y} for y in titles(n)] for n in N},
        f"Point to {both(w)}: {v[w[0]]} titles" + (" each" if len(w) > 1 else ""),
        f"Round one: titles as captain. {each(v)}. " + (f"A point each to {both(w)}." if len(w) > 1 else f"Point to {both(w)}."))

    v = {n: len(finals(n)) for n in N}; w = top(v)
    add("pills", "Finals led", "Who led his side to the most finals?", v, w, {n: finals(n) for n in N},
        f"Point to {both(w)}: {v[w[0]]} finals" + (" each" if len(w) > 1 else ""),
        f"Round two: finals as captain. {each(v)}. Point to {both(w)}.")

    tf = {n: (len(titles(n)), len(finals(n))) for n in N}
    w = top({n: Fraction(*tf[n]) for n in N})
    add("donut", "Finals won", "Who wins the final once he gets there?", {n: round(100 * tf[n][0] / tf[n][1], 1) for n in N}, w,
        {n: {"of": f"{tf[n][0]} of {tf[n][1]}"} for n in N},
        f"Point to {both(w)}: " + ("won every final" if all(tf[x][0] == tf[x][1] for x in w) else f"won {tf[w[0]][0]} of {tf[w[0]][1]} finals"),
        f"Round three: finals won. {both(w)} " + ("never lost one" if all(tf[x][0] == tf[x][1] for x in w) else f"won {tf[w[0]][0]} of {tf[w[0]][1]}") + f". Point to {both(w)}.")

    w = top({n: Fraction(CP[n]["w"], CP[n]["m"] - CP[n]["nr"]) for n in N})
    add("bars", "Win rate", "Who wins most often as captain?", {n: CP[n]["pct"] for n in N}, w,
        {n: {"sub": f"{CP[n]['w']} won · {CP[n]['l']} lost" + (f" · {CP[n]['t']} tied" if CP[n]["t"] else "")} for n in N},
        f"Point to {both(w)}: won {CP[w[0]]['pct']:.1f}% of games", f"Round four: win rate as captain. {both(w)}, {CP[w[0]]['pct']:.1f} per cent. Point to {both(w)}.", fmt="pct")

    met = {n: [x for x in finals(n) if x["vs"] in N] for n in N}
    if any(met.values()):
        v = {n: sum(x["won"] for x in met[n]) for n in N}; w = top(v)
        beat = {n: [x["vs"] for x in met[n] if x["won"]] for n in w}
        most = {n: max(set(beat[n]), key=beat[n].count) for n in w if beat[n]}
        add("pills", "Finals against each other", "When two of them met in a final, who won?", v, w,
            {n: [{"y": x["y"], "won": x["won"]} for x in met[n]] for n in N},
            f"Point to {both(w)}: " + "; ".join(f"beat {sh(most[n])} in {beat[n].count(most[n])} final{'s' if beat[n].count(most[n]) > 1 else ''}" for n in w if n in most),
            f"Round five: finals against each other. " + " ".join(f"{sh(n)} beat {sh(most[n])} {beat[n].count(most[n])} times." for n in w if n in most) + f" Point to {both(w)}.",
            count="won")

    v = {n: CP[n]["m"] for n in N}; w = top(v)
    add("bars", "Games as captain", "Who was trusted with the job the longest?", v, w,
        {n: {"sub": f"{CP[n]['first']}–{CP[n]['last']} · {P[n]['sub']}"} for n in N},
        f"Point to {both(w)}: {v[w[0]]} games in charge", f"Round six: games as captain. {both(w)}, {v[w[0]]}. Point to {both(w)}.",
        fmt="int", scale=max(v.values()))

    v = {n: min(titles(n)) - CP[n]["first"] + 1 for n in N}; w = top(v, higher=False)
    add("bars", "Quickest to a title", "How soon after taking charge did he win it?", v, w,
        {n: {"sub": f"captain from {CP[n]['first']}, champion in {min(titles(n))}", "label": f"{ORD(v[n])} season"} for n in N},
        f"Point to {both(w)}: champion in his {ORD(v[w[0]])} season in charge",
        f"Last round: quickest to a title. {both(w)} won it in his {ORD(v[w[0]])} season as captain. Point to {both(w)}.",
        fmt="ord", scale=max(v.values()), lower=True)

    score = {n: sum(code[n] in r["winners"] for r in rounds) for n in N}
    lead = top(score); winner = lead[0] if len(lead) == 1 else None
    final_line = f"The data picks {winner}" if winner else f"Dead heat: {both(lead)}, {score[lead[0]]} each"

    twist, extra = [], {}
    best = max(N, key=lambda n: (Fraction(*tf[n]), tf[n][1]))
    if best != winner:
        beaten = [x["vs"] for x in finals(best) if x["won"] and x["vs"] in N]
        rival = max(set(beaten), key=beaten.count) if beaten else None
        txt = (f"{sh(best)} never lost a final: {tf[best][0]} from {tf[best][1]}" if tf[best][0] == tf[best][1]
               else f"{sh(best)} won {tf[best][0]} of {tf[best][1]} finals")
        txt += f", {beaten.count(rival)} of them against {sh(rival)}." if rival and beaten.count(rival) > 1 else "."
        twist.append({"team": code[best], "text": txt, "say": f"{sh(best)} never lost a final: {tf[best][0]} from {tf[best][1]}." if tf[best][0] == tf[best][1] else f"{sh(best)} won {tf[best][0]} of {tf[best][1]} finals."})
    nxt = next((n for n in ranked[3:] if CP[n]["titles"] and CP[n]["last"] == last), None)
    if nxt:
        yrs = CP[nxt]["last"] - CP[nxt]["first"] + 1
        p = person(nxt); extra[p["code"]] = p
        txt = (f"The new name: {nxt}, {CP[nxt]['titles']} title{'s' if CP[nxt]['titles'] > 1 else ''} in {'his first ' + str(yrs) + ' seasons' if yrs > 1 else 'his first season'} "
               f"as captain, winning {CP[nxt]['pct']:.0f}% of games.")
        twist.append({"team": p["code"], "text": txt, "say": f"And watch {sh(nxt)}: {CP[nxt]['titles']} titles in {yrs} seasons."})

    timing = {"hook": 6.0, "round": 8.5, "final": 5.5, "twist": 7.0, "ask": 4.0, "outro": 3.4}
    t = timing["hook"]
    vo = [(0, f"{', '.join(sh(n) for n in N)}. Who's the greatest IPL captain? {len(rounds)} rounds. Every season since {first}.")]
    for r in rounds:
        vo.append((t, r["say"])); t += timing["round"]
    vo.append((t, f"Final score: {each(score)}. " + (f"The data picks {sh(winner)}." if winner else f"A dead heat between {both(lead)}.")))
    t += timing["final"]
    if twist:
        vo.append((t, ("But " if winner else "And ") + " ".join(x["say"] for x in twist)))
    t += timing["twist"]
    vo.append((t, "So who's your greatest captain? Settle it in the comments.")); t += timing["ask"]
    vo.append((t, f"Every record since {first} is in the Overlytix app."))
    slug = f"greatest-captain-{first}-{last}"
    read = CAP["source"]["read"][:10]
    return {"slug": slug, "page": "debate.html", "kicker": "Data lab", "title": ["Who is the IPL's", "greatest captain?"],
            "intro": f"The three captains with the most titles · {len(rounds)} rounds · every IPL season since {first}",
            "rule": "One point a round. A tie shares the point.", "teams": [P[n] for n in N], "extra": list(extra.values()),
            "rounds": rounds, "score": K(score), "winner": code[winner] if winner else None, "finalLine": final_line,
            "twistHead": "But…" if winner else "And…", "twist": twist,
            "ask": "Who's your greatest captain?", "askSub": "Settle it in the comments",
            "cta": f"Every record since {first} is in the Overlytix app",
            "note": f"Captaincy record: ESPNcricinfo figures as listed on Wikipedia (read {read}); every final {first}–{last} checked against Cricsheet records. " + NOTE,
            "timing": timing, "voiceover": vo,
            "yt": {"title": f"Who is the IPL's greatest captain? {' vs '.join(sh(n) for n in N)} in {len(rounds)} rounds #Shorts",
                   "description": f"{', '.join(N[:-1])} and {N[-1]}, the three captains with the most IPL titles, compared over {len(rounds)} rounds: "
                                  + ", ".join(r["label"].lower() for r in rounds) + ". "
                                  + f"Final score: {each(score)}. {final_line}. " + " ".join(x["text"] for x in twist)
                                  + " Who's your greatest captain? Settle it in the comments.",
                   "tags": ["IPL", "IPL captains", "greatest IPL captain", " vs ".join(sh(n) for n in N)] + N + ["IPL records", "cricket analytics"]}}


# Display names for players who appear in the greatest-player debates: Cricsheet name -> (full name, short, initials[, label]).
# A player the data puts forward who is missing here (and from data/names.json) stops the build, so add him first.
LEGEND_NAMES = {
    "DA Warner": ("David Warner", "Warner", "DW"), "AB de Villiers": ("AB de Villiers", "de Villiers", "ABD", "ABD"),
    "CH Gayle": ("Chris Gayle", "Gayle", "CG"), "SP Narine": ("Sunil Narine", "Narine", "SN"),
    "DJ Bravo": ("Dwayne Bravo", "Bravo", "DB"), "Rashid Khan": ("Rashid Khan", "Rashid", "RK"),
    "SL Malinga": ("Lasith Malinga", "Malinga", "LM"), "V Kohli": ("Virat Kohli", "Kohli", "VK"),
    "RG Sharma": ("Rohit Sharma", "Rohit", "RS"), "S Dhawan": ("Shikhar Dhawan", "Dhawan", "SD"),
    "YS Chahal": ("Yuzvendra Chahal", "Chahal", "YC"), "B Kumar": ("Bhuvneshwar Kumar", "Bhuvneshwar", "BK", "BHUVI"),
    "PP Chawla": ("Piyush Chawla", "Chawla", "PC"), "AD Russell": ("Andre Russell", "Russell", "AR"),
    "DP Conway": ("Devon Conway", "Conway", "DC"), "V Sehwag": ("Virender Sehwag", "Sehwag", "VS"),
    "B Sai Sudharsan": ("Sai Sudharsan", "Sai Sudharsan", "SS", "SUDHARSAN"), "JJ Bumrah": ("Jasprit Bumrah", "Bumrah", "JB"),
    "Harshit Rana": ("Harshit Rana", "Harshit", "HR", "HARSHIT"), "DW Steyn": ("Dale Steyn", "Steyn", "DS"),
    "KL Rahul": ("KL Rahul", "Rahul", "KLR"), "R Ashwin": ("Ravichandran Ashwin", "Ashwin", "RA"),
    "SK Raina": ("Suresh Raina", "Raina", "SR"), "JC Buttler": ("Jos Buttler", "Buttler", "JB"),
    "F du Plessis": ("Faf du Plessis", "du Plessis", "FDP", "FAF"), "H Klaasen": ("Heinrich Klaasen", "Klaasen", "HK"),
    "MJ Santner": ("Mitchell Santner", "Santner", "MS"), "V Suryavanshi": ("Vaibhav Sooryavanshi", "Sooryavanshi", "VS"),
    "Abhishek Sharma": ("Abhishek Sharma", "Abhishek", "AS"), "HV Patel": ("Harshal Patel", "Harshal", "HP"),
    "K Rabada": ("Kagiso Rabada", "Rabada", "KR"), "TA Boult": ("Trent Boult", "Boult", "TB"),
    "S Sreesanth": ("Sreesanth", "Sreesanth", "S"), "MS Dhoni": ("MS Dhoni", "Dhoni", "MSD"),
    "MM Patel": ("Munaf Patel", "Munaf", "MP"), "A Kumble": ("Anil Kumble", "Kumble", "AK"),
    "A Mishra": ("Amit Mishra", "Mishra", "AM"), "Harbhajan Singh": ("Harbhajan Singh", "Harbhajan", "HS"),
    "Imran Tahir": ("Imran Tahir", "Tahir", "IT"), "KK Cooper": ("Kevon Cooper", "Cooper", "KC"),
    "Sameer Rizvi": ("Sameer Rizvi", "Rizvi", "SR"), "SE Rutherford": ("Sherfane Rutherford", "Rutherford", "SR"),
    "Ashutosh Sharma": ("Ashutosh Sharma", "Ashutosh", "AS"), "P Simran Singh": ("Prabhsimran Singh", "Prabhsimran", "PS"),
    "M Pathirana": ("Matheesha Pathirana", "Pathirana", "MP"), "VG Arora": ("Vaibhav Arora", "Arora", "VA"),
    "Ravi Bishnoi": ("Ravi Bishnoi", "Bishnoi", "RB"), "Suyash Sharma": ("Suyash Sharma", "Suyash", "SS"),
    "Yash Thakur": ("Yash Thakur", "Thakur", "YT"), "M Siddharth": ("Manimaran Siddharth", "Siddharth", "MS"),
    "D Padikkal": ("Devdutt Padikkal", "Padikkal", "DP"), "A Badoni": ("Ayush Badoni", "Badoni", "AB"),
    "S Dube": ("Shivam Dube", "Dube", "SD"), "KV Sharma": ("Karn Sharma", "Karn", "KS"),
    "KD Karthik": ("Dinesh Karthik", "Karthik", "DK"), "RR Pant": ("Rishabh Pant", "Pant", "RP"),
    "WP Saha": ("Wriddhiman Saha", "Saha", "WS"), "RV Uthappa": ("Robin Uthappa", "Uthappa", "RU"),
    "Q de Kock": ("Quinton de Kock", "de Kock", "QDK", "DE KOCK"), "SV Samson": ("Sanju Samson", "Samson", "SS"),
    "PA Patel": ("Parthiv Patel", "Parthiv", "PP", "PARTHIV"), "NV Ojha": ("Naman Ojha", "Ojha", "NO"),
    "AC Gilchrist": ("Adam Gilchrist", "Gilchrist", "AG"), "JM Sharma": ("Jitesh Sharma", "Jitesh", "JS", "JITESH"),
    "Ishan Kishan": ("Ishan Kishan", "Kishan", "IK"), "KC Sangakkara": ("Kumar Sangakkara", "Sangakkara", "KS"),
}
LEGENDS = [("bat", "OVS"), ("bowl", "OVS"), ("bat", "IND"), ("bowl", "IND")]
LEGEND_MIN_SEASONS = 2          # the owner's rule: two or more IPL seasons
LEGEND_MIN_BALLS = 500          # and, for a player put forward on a rate (average, strike rate, economy), 500 balls
LEGEND_FIELD = 10               # contenders come from the group's ten leading run-scorers (wicket-takers)
# The seven measures, as the rounds use them: (key, higher is better, value from a player's batting/bowling record).
# Owner, 11 Dec 2026: no playoff measure; caps, strike rate, average, top-5 finishes in a season and match-winning
# impact (Player of the Match awards) must count.
LEGEND_MEASURES = {
    "bat": [("runs", True, lambda b: b["runs"]), ("avg", True, lambda b: b["avg"]), ("quick", True, lambda b: b["quick"]),
            ("f50", True, lambda b: b["f50"]), ("caps", True, lambda b: len(b["caps"])), ("top5", True, lambda b: len(b["top5"])),
            ("pom", True, lambda b: b["pom"])],
    "bowl": [("wkts", True, lambda b: b["wkts"]), ("saved", True, lambda b: b["saved"]), ("sr", False, lambda b: b["sr"]),
             ("bavg", False, lambda b: b["bavg"]), ("caps", True, lambda b: len(b["caps"])), ("top5", True, lambda b: len(b["top5"])),
             ("pom", True, lambda b: b["pom"])],
}


def legend_contenders(ST, k, group):
    """The group's ten leading run-scorers (wicket-takers) with two or more seasons, each ranked on the seven measures
    (a tie shares the average place); the three with the lowest total of places are the contenders, best first."""
    vol = "runs" if k == "bat" else "wkts"
    pool = {n: s for n, s in ST.items() if k in s and s["nat"] == group and len(s["seasons"]) >= LEGEND_MIN_SEASONS}
    field = sorted(pool, key=lambda n: (-pool[n][k][vol], n))[:LEGEND_FIELD]
    places = {n: Fraction(0) for n in field}
    for _, higher, get in LEGEND_MEASURES[k]:
        vals = {n: get(pool[n][k]) for n in field}
        for n in field:
            better = sum(1 for x in field if (vals[x] > vals[n] if higher else vals[x] < vals[n]))
            same = sum(1 for x in field if vals[x] == vals[n])
            places[n] += better + Fraction(same + 1, 2)
    return sorted(field, key=lambda n: (places[n], -pool[n][k][vol], n))[:3], field, places


def legend_stats():
    """Career numbers for every player from data/history/legends.json (scripts/build_legends.py)."""
    L = J("data/history/legends.json"); LG = L["league"]; caps = {}; POM = J("data/history/players.json")
    for s in J("data/history/seasons.json"):
        caps.setdefault(("orange", s["orangeCap"]["player"]), []).append(s["season"])
        caps.setdefault(("purple", s["purpleCap"]["player"]), []).append(s["season"])
    # Top-5 finishes: seasons in which fewer than five players made more runs (took more wickets) than he did.
    top5 = {"bat": {}, "bowl": {}}
    for k, i in (("bat", 1), ("bowl", 3)):
        by = {}
        for n, p in L["players"].items():
            for y, r in p[k].items():
                by.setdefault(y, []).append((r[i], n))
        for y, rows in by.items():
            for v, n in rows:
                if v and sum(1 for x, _ in rows if x > v) < 5:
                    top5[k].setdefault(n, []).append(int(y))
    out = {}
    for n, p in L["players"].items():
        st = {"nat": p["nat"], "countries": p["countries"], "seasons": p["seasons"], "teams": list(p["teams"])}
        if p["bat"]:
            rows = p["bat"]; t = lambda i: sum(r[i] for r in rows.values())
            par = sum(r[2] * LG[y]["runsPerBall"] for y, r in rows.items())
            best = max(rows.items(), key=lambda x: (x[1][1], -int(x[0])))
            po = p.get("batPlayoff", [0, 0, 0, 0])
            st["bat"] = {"inns": t(0), "runs": t(1), "balls": t(2), "outs": t(3), "f50": t(4) + t(5), "c100": t(5),
                         "avg": Fraction(t(1), max(1, t(3))), "sr": 100 * t(1) / max(1, t(2)), "quick": (t(1) / par - 1) if par else 0.0,
                         "best": (best[1][1], int(best[0])), "caps": caps.get(("orange", n), []), "po": po,
                         "top5": sorted(top5["bat"].get(n, [])), "pom": POM.get(n, {}).get("pom", 0), "m": POM.get(n, {}).get("m", 0)}
        if p["bowl"]:
            rows = p["bowl"]; t = lambda i: sum(r[i] for r in rows.values())
            par = sum(r[1] * LG[y]["econ"] / 6 for y, r in rows.items())
            best = max(rows.items(), key=lambda x: (x[1][3], -int(x[0])))
            po = p.get("bowlPlayoff", [0, 0, 0, 0])
            st["bowl"] = {"inns": t(0), "balls": t(1), "runs": t(2), "wkts": t(3), "dots": t(4), "econ": 6 * t(2) / t(1),
                          "saved": 6 * (par - t(2)) / t(1), "sr": Fraction(t(1), max(1, t(3))), "dotPct": 100 * t(4) / t(1),
                          "best": (best[1][3], int(best[0])), "caps": caps.get(("purple", n), []), "po": po,
                          "bavg": Fraction(t(2), max(1, t(3))), "top5": sorted(top5["bowl"].get(n, [])),
                          "pom": POM.get(n, {}).get("pom", 0), "m": POM.get(n, {}).get("m", 0)}
        out[n] = st
    return out


def spec_legend(kind, group):
    """Who is the IPL's greatest overseas / Indian batter / bowler? The three players of that group with the most IPL
    runs (or wickets) and two or more seasons, compared over seven rounds, one point a round (shared on a tie). Rates
    are compared with the league in the same seasons, so the eras are fair to each other. The twist names players
    outside the three who beat all three on a rate measure (two or more seasons and at least 500 balls)."""
    T, ST = teams(), legend_stats()
    seasons = J("data/history/seasons.json"); first, last = seasons[0]["season"], seasons[-1]["season"]
    k = kind; vol = "runs" if k == "bat" else "wkts"
    who = "batter" if k == "bat" else "bowler"; grp = "overseas" if group == "OVS" else "Indian"
    elig = {n: s for n, s in ST.items() if k in s and len(s["seasons"]) >= LEGEND_MIN_SEASONS}
    pool = {n: s for n, s in elig.items() if s["nat"] == group}
    N, field, places = legend_contenders(ST, k, group)
    # A player with no known nationality must not be one who would have changed the video.
    for n, s in elig.items():
        if s["nat"] is None and s[k][vol] >= pool[field[-1]][k][vol]:
            raise SystemExit(f"{n} has no nationality but would be in the field; add him to build_legends.NATIONALITY")
    names = J("data/names.json")["cricsheet"]
    def nm(n):
        if n in LEGEND_NAMES:
            return LEGEND_NAMES[n]
        raise SystemExit(f"Add {n!r} to LEGEND_NAMES (full name, short name, initials)")
    sh = lambda n: nm(n)[1]
    used = []
    SPARE = ["#1fb5a8", "#e0a526", "#c45bd8", "#9fb0d6"]     # when every team colour of his clashes with another contender's
    def colour(n, clash):
        for code, col in [(c, shown(T[c]["color"])) for c in ST[n]["teams"] if c in T] + [("-", x) for x in SPARE]:
            rgb = [int(col[i:i + 2], 16) for i in (1, 3, 5)]
            if not clash or col == SPARE[-1] or all(sum((a - b) ** 2 for a, b in zip(rgb, u)) > 70 ** 2 for u in used):
                if clash:
                    used.append(rgb)
                return code, col
    def person(n, clash=True):            # contenders take colours that tell them apart on the scoreboard
        full, short, ini = nm(n)[:3]; label = (nm(n)[3] if len(nm(n)) > 3 else short).upper()
        team, col = colour(n, clash)
        r, g, b = (int(col[i:i + 2], 16) / 255 for i in (1, 3, 5))
        yrs = f"{ST[n]['seasons'][0]}–{ST[n]['seasons'][-1]}"
        sub = (" / ".join(ST[n]["countries"]) if group == "OVS" else " · ".join(ST[n]["teams"][:2])) + " · " + yrs
        return {"code": label.replace(" ", ""), "name": full, "label": label, "shown": col, "team": team, "initials": ini,
                "ink": "#0b1530" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.45 else "#ffffff", "sub": sub, "emblem": team.lower() if team in T else ""}
    # Colours go first to whoever played most for his main team, so the RCB red goes to de Villiers (156 games), not Gayle.
    P = {n: person(n) for n in sorted(N, key=lambda n: -max(J("data/history/legends.json")["players"][n]["teams"].values()))}
    code = {n: P[n]["code"] for n in N}
    S = {n: ST[n][k] for n in N}
    def top(exact, higher=True):
        best = (max if higher else min)(exact.values())
        return [n for n in N if exact[n] == best]
    def both(ws):
        ws = [sh(n) for n in ws]
        return ws[0] if len(ws) == 1 else ", ".join(ws[:-1]) + " and " + ws[-1]
    each = lambda vals, f=str: ", ".join(f"{sh(n)} {f(vals[n])}" for n in N)
    K = lambda d: {code[n]: v for n, v in d.items()}
    rounds = []; ordn = ["Round one", "Round two", "Round three", "Round four", "Round five", "Round six", "Last round"]
    def add(kind_, label, q, values, winners, items, verdict, say, **extra):
        i = len(rounds)
        rounds.append({"kind": kind_, "label": label, "q": q, "values": K(values), "winners": [code[n] for n in winners],
                       "items": K(items), "verdict": verdict, "say": f"{ordn[i] if i < 6 else ordn[-1]}: {say} Point to {both(winners)}.", **extra})
    pt = lambda w: f"Point to {both(w)}"
    span = lambda n: f"{ST[n]['seasons'][0]}–{ST[n]['seasons'][-1]}"
    yy = lambda ys: " ".join("’" + str(y)[2:] for y in ys)
    def common_rounds(chart, cap, kind_, leader):
        """Caps, top-5 finishes and Player of the Match awards: the same three rounds for batters and bowlers."""
        if any(S[n]["caps"] for n in N):
            v = {n: len(S[n]["caps"]) for n in N}; w = top(v)
            add("caps", f"{cap} Caps", f"Who finished a season as the {leader} most often?", v, w,
                {n: [{"kind": kind_, "y": y} for y in S[n]["caps"]] for n in N},
                f"{pt(w)}: {v[w[0]]} {cap} Cap{'s' if v[w[0]] > 1 else ''}", f"{cap} Caps. {each(v)}.")
        v = {n: len(S[n]["top5"]) for n in N}; w = top(v)
        add("bars", "Top-5 seasons", f"Who finished in the season's top five {chart} most often?", v, w,
            {n: {"sub": yy(S[n]["top5"]) or "never"} for n in N},
            f"{pt(w)}: top five in {v[w[0]]} seasons", f"seasons in the top five {chart}. {each(v)}.", fmt="int", scale=max(max(v.values()), 1))
        v = {n: S[n]["pom"] for n in N}; w = top(v)
        add("bars", "Match-winner", "Who won the most Player of the Match awards?", v, w,
            {n: {"sub": f"in {S[n]['m']} matches"} for n in N},
            f"{pt(w)}: {v[w[0]]} Player of the Match awards", f"match-winning days: Player of the Match awards. {each(v)}.",
            fmt="int", scale=max(max(v.values()), 1))
    if k == "bat":
        v = {n: S[n]["runs"] for n in N}; w = top(v)
        add("bars", "Runs", f"Who has made the most runs?", v, w, {n: {"sub": f"{S[n]['inns']} innings · {span(n)}"} for n in N},
            f"{pt(w)}: {v[w[0]]:,} runs", f"runs. {each(v)}.", fmt="int", scale=max(v.values()))
        w = top({n: S[n]["avg"] for n in N})
        add("bars", "Average", "Who scores most before he gets out?", {n: round(float(S[n]["avg"]), 1) for n in N}, w,
            {n: {"sub": f"{S[n]['runs']:,} runs, out {S[n]['outs']} times", "label": f"{float(S[n]['avg']):.1f}"} for n in N},
            f"{pt(w)}: averages {float(S[w[0]]['avg']):.1f}", f"batting average. {each({n: f'{float(S[n][chr(97)+chr(118)+chr(103)]):.1f}' for n in N})}.",
            fmt="label", scale=max(float(S[n]["avg"]) for n in N))
        w = top({n: S[n]["quick"] for n in N})
        q = {n: round(100 * S[n]["quick"], 1) for n in N}
        add("bars", "Faster than his era", "Who scored quickest, against the batters of his own seasons?", q, w,
            {n: {"sub": f"strike rate {S[n]['sr']:.1f}", "label": f"{q[n]:+.1f}%"} for n in N},
            f"{pt(w)}: {q[w[0]]:.1f}% quicker than the league",
            f"scoring rate against the league in the same seasons. {sh(w[0])} scored {q[w[0]]:.0f} per cent quicker than the average batter.",
            fmt="label", scale=max(max(q.values()), 1))
        v = {n: S[n]["f50"] for n in N}; w = top(v)
        add("bars", "50-plus scores", "Who goes on to a big score most often?", v, w,
            {n: {"sub": f"{S[n]['c100']} hundreds · {S[n]['f50'] - S[n]['c100']} fifties"} for n in N},
            f"{pt(w)}: {v[w[0]]} scores of 50 or more", f"scores of fifty or more. {each(v)}.", fmt="int", scale=max(v.values()))
        common_rounds("run-scorers", "Orange", "orange", "top run-scorer")
    else:
        v = {n: S[n]["wkts"] for n in N}; w = top(v)
        add("bars", "Wickets", "Who has taken the most wickets?", v, w, {n: {"sub": f"{S[n]['inns']} innings · {span(n)}"} for n in N},
            f"{pt(w)}: {v[w[0]]} wickets", f"wickets. {each(v)}.", fmt="int", scale=max(v.values()))
        w = top({n: S[n]["saved"] for n in N})
        q = {n: round(S[n]["saved"], 2) for n in N}
        lab = lambda x: f"{abs(x):.2f} {'cheaper' if x >= 0 else 'dearer'}"
        add("bars", "Cheaper than his era", "Who was hardest to score off, against the bowlers of his own seasons?", q, w,
            {n: {"sub": f"economy {S[n]['econ']:.2f} · runs an over against the league", "label": lab(q[n])} for n in N},
            f"{pt(w)}: {q[w[0]]:.2f} runs an over cheaper than the league",
            f"economy against the league in the same seasons. {sh(w[0])} gave away {q[w[0]]:.2f} runs an over fewer than the average bowler.",
            fmt="label", scale=max(max(q.values()), 0.01))
        w = top({n: S[n]["sr"] for n in N}, higher=False)
        add("bars", "Strike rate", "Who takes a wicket most often?", {n: round(float(S[n]["sr"]), 1) for n in N}, w,
            {n: {"sub": "balls per wicket", "label": f"{float(S[n]['sr']):.1f}"} for n in N},
            f"{pt(w)}: a wicket every {float(S[w[0]]['sr']):.1f} balls",
            f"strike rate. {sh(w[0])} takes a wicket every {float(S[w[0]]['sr']):.1f} balls.", fmt="label", scale=max(float(S[n]["sr"]) for n in N), lower=True)
        w = top({n: S[n]["bavg"] for n in N}, higher=False)
        add("bars", "Average", "Who gives away the fewest runs for each wicket?", {n: round(float(S[n]["bavg"]), 1) for n in N}, w,
            {n: {"sub": f"{S[n]['runs']:,} runs for {S[n]['wkts']} wickets", "label": f"{float(S[n]['bavg']):.1f}"} for n in N},
            f"{pt(w)}: {float(S[w[0]]['bavg']):.1f} runs a wicket",
            f"bowling average. {sh(w[0])} gives away {float(S[w[0]]['bavg']):.1f} runs for each wicket.",
            fmt="label", scale=max(float(S[n]["bavg"]) for n in N), lower=True)
        common_rounds("wicket-takers", "Purple", "purple", "top wicket-taker")

    score = {n: sum(code[n] in r["winners"] for r in rounds) for n in N}
    lead = top(score); winner = lead[0] if len(lead) == 1 else None
    final_line = f"The data picks {nm(winner)[0]}" if winner else f"Dead heat: {both(lead)}, {score[lead[0]]} each"

    # The twist: players outside the three who beat all three on a rate (2+ seasons, 500+ balls), up to two.
    rate = {n: s for n, s in pool.items() if n not in N and s[k]["balls"] >= LEGEND_MIN_BALLS and (k == "bat" or s[k]["wkts"])}
    anyone = {n: s for n, s in elig.items() if s[k]["balls"] >= LEGEND_MIN_BALLS}
    if k == "bat":
        tests = [("quick", True, lambda n, s: f"Quickest of all against his own era: {nm(n)[0]}, {100 * s['quick']:.0f}% faster than the league in {len(ST[n]['seasons'])} seasons.",
                  lambda n, s: f"{sh(n)} scored {100 * s['quick']:.0f} per cent faster than his era."),
                 ("avg", True, lambda n, s: f"Best average: {nm(n)[0]}, {float(s['avg']):.1f} in {len(ST[n]['seasons'])} seasons.",
                  lambda n, s: f"{sh(n)} averages {float(s['avg']):.1f}.")]
    else:
        tests = [("saved", True, lambda n, s: f"Cheapest against his own era: {nm(n)[0]}, {s['saved']:.2f} runs an over below the league.",
                  lambda n, s: f"{sh(n)} was the cheapest of all against his era."),
                 ("sr", False, lambda n, s: f"Quickest to wickets: {nm(n)[0]}, one every {float(s['sr']):.1f} balls in {len(ST[n]['seasons'])} seasons.",
                  lambda n, s: f"{sh(n)} takes a wicket every {float(s['sr']):.1f} balls."),
                 ("bavg", False, lambda n, s: f"Best average: {nm(n)[0]}, {float(s['bavg']):.1f} runs a wicket in {len(ST[n]['seasons'])} seasons.",
                  lambda n, s: f"{sh(n)} averages {float(s['bavg']):.1f} with the ball.")]
    twist, extra, picked = [], {}, set()
    for key, higher, text, say in tests:
        if len(twist) == 2 or not rate:
            break
        pick = (max if higher else min)(rate, key=lambda n: (rate[n][k][key], rate[n][k]["balls"]) if higher else (rate[n][k][key], -rate[n][k]["balls"]))
        beats = all((rate[pick][k][key] > S[n][key]) if higher else (rate[pick][k][key] < S[n][key]) for n in N)
        for n, s in anyone.items():       # nobody with an unknown nationality may beat the player we name
            if s["nat"] is None and ((s[k][key] > rate[pick][k][key]) if higher else (s[k][key] < rate[pick][k][key])):
                raise SystemExit(f"{n} has no nationality but leads {key}; add him to build_legends.NATIONALITY")
        if beats and pick not in picked:
            picked.add(pick); p = person(pick, clash=False); extra[p["code"]] = p
            twist.append({"team": p["code"], "text": text(pick, rate[pick][k]), "say": say(pick, rate[pick][k])})

    timing = {"hook": 6.0, "round": 8.5, "final": 5.5, "twist": 7.0, "ask": 4.0, "outro": 3.4}
    t = timing["hook"]
    title2 = f"{grp} {who}?"
    vo = [(0, f"{', '.join(nm(n)[0] for n in N)}. Who's the IPL's greatest {grp} {who}? {len(rounds)} rounds, every season since {first}.")]
    for r in rounds:
        vo.append((t, r["say"])); t += timing["round"]
    vo.append((t, f"Final score: {each(score)}. " + (f"The data picks {sh(winner)}." if winner else f"A dead heat between {both(lead)}.")))
    t += timing["final"]
    if twist:
        vo.append((t, ("But " if winner else "And ") + " ".join(x["say"] for x in twist)))
    t += timing["twist"]
    vo.append((t, f"So who's your greatest {grp} {who}? Settle it in the comments.")); t += timing["ask"]
    vo.append((t, f"Every record since {first} is in the Overlytix app."))
    most = "runs" if k == "bat" else "wickets"
    return {"slug": f"greatest-{grp.lower()}-{who}-{first}-{last}", "page": "debate.html", "kicker": "Data lab",
            "title": ["Who is the IPL's greatest", title2],
            "intro": f"The best 3 of the top 10 {'run-scorers' if k == 'bat' else 'wicket-takers'} · {len(rounds)} rounds · every season since {first}",
            "rule": "One point a round. A tie shares the point.", "teams": [P[n] for n in N], "extra": list(extra.values()),
            "rounds": rounds, "score": K(score), "winner": code[winner] if winner else None, "finalLine": final_line,
            "twistHead": "But…" if winner else "And…", "twist": twist,
            "ask": f"Who's your greatest {grp} {who}?", "askSub": "Settle it in the comments",
            "cta": f"Every record since {first} is in the Overlytix app",
            "note": (f"Cricsheet ball-by-ball records {first}–{last}. Eligible: {LEGEND_MIN_SEASONS}+ seasons; outsiders named on a rate need "
                     f"{LEGEND_MIN_BALLS}+ balls. Rates are compared with the league in the same seasons. " + NOTE),
            "timing": timing, "voiceover": vo,
            "yt": {"title": f"Who is the IPL's greatest {grp} {who}? {' vs '.join(sh(n) for n in N)} #Shorts",
                   "description": f"{', '.join(nm(n)[0] for n in N[:-1])} and {nm(N[-1])[0]}: of the ten {grp} {who}s with the most IPL {most} "
                                  f"({first}–{last}, two or more seasons), these three rank best across the seven rounds. Head to head: "
                                  + ", ".join(r["label"].lower() for r in rounds) + ". "
                                  + f"Final score: {each(score)}. {final_line}. " + " ".join(x["text"] for x in twist)
                                  + f" Strike rates and economy rates are compared with the league in the same seasons, so every era is judged fairly. "
                                  + f"Who's your greatest {grp} {who}? Settle it in the comments.",
                   "tags": ["IPL", f"greatest IPL {who}", f"best {grp} {who} IPL", f"IPL {grp} players", " vs ".join(sh(n) for n in N)]
                           + [nm(n)[0] for n in N] + ["IPL records", "cricket analytics"]}}


# The line-up is the owner's pick (12 Dec 2026): five star keeper-batters, not Uthappa or Saha (Kishan left out too, by
# his choice, for a tighter clip). The data ranks them.
KEEPER_LINEUP = ["MS Dhoni", "KD Karthik", "RR Pant", "SV Samson", "KL Rahul"]
NUMBER = {3: "three", 4: "four", 5: "five", 6: "six", 7: "seven"}
# Owner, 12 Dec 2026: most dismissals, most stumpings, most runs, strike rate against his era, and so on.
# (key, higher is better); values from keeper_stats().
KEEPER_MEASURES = [("dis", True), ("st", True), ("rate", True), ("runs", True), ("quick", True), ("avg", True), ("pom", True)]


def keeper_stats():
    """Official keeping records (data/history/keepers.json, ESPNcricinfo) with Cricsheet's stumpings and batting."""
    KJ, ST = J("data/history/keepers.json"), legend_stats()
    out = {}
    for n, o in KJ["official"].items():
        b, st = ST[n]["bat"], KJ["stumpings"].get(n, 0)
        out[n] = {"dis": o["dis"], "inns": o["inns"], "st": st, "ct": o["dis"] - st, "rate": Fraction(o["dis"], o["inns"]),
                  "runs": b["runs"], "bat_inns": b["inns"], "balls": b["balls"], "outs": b["outs"], "avg": b["avg"], "sr": b["sr"],
                  "quick": b["quick"], "pom": b["pom"], "m": b["m"], "seasons": ST[n]["seasons"]}
    return out


def keeper_contenders(KS):
    """The line-up, each ranked on the seven measures (a tie shares the average place); the three with the lowest total
    of places are the contenders, best first. Returns (contenders, line-up best first, places)."""
    for n in KEEPER_LINEUP:
        if n not in KS or len(KS[n]["seasons"]) < LEGEND_MIN_SEASONS:
            raise SystemExit(f"{n} needs an official keeping record in keepers.json and two or more seasons")
    pool = {n: KS[n] for n in KEEPER_LINEUP}
    field = list(KEEPER_LINEUP)
    places = {n: Fraction(0) for n in field}
    for key, higher in KEEPER_MEASURES:
        for n in field:
            v = pool[n][key]
            better = sum(1 for x in field if (pool[x][key] > v if higher else pool[x][key] < v))
            same = sum(1 for x in field if pool[x][key] == v)
            places[n] += better + Fraction(same + 1, 2)
    order = sorted(field, key=lambda n: (places[n], -pool[n]["dis"], n))
    return order[:3], order, places


def spec_keepers():
    """Who is the IPL's greatest keeper-batter? The best three of the owner's line-up (KEEPER_LINEUP), over seven rounds: dismissals, stumpings, dismissals per innings kept, runs, scoring rate against his era,
    average and Player of the Match awards. Keeping figures are ESPNcricinfo's (Cricsheet does not record who kept);
    stumpings and batting come from Cricsheet and match the official record. The twist names keepers from the
    line-up who missed the top three despite ranking first or second of the six on a total."""
    T, KS, ST = teams(), keeper_stats(), legend_stats()
    seasons = J("data/history/seasons.json"); first, last = seasons[0]["season"], seasons[-1]["season"]
    N, field, places = keeper_contenders(KS)
    def nm(n):
        if n in LEGEND_NAMES:
            return LEGEND_NAMES[n]
        raise SystemExit(f"Add {n!r} to LEGEND_NAMES (full name, short name, initials)")
    sh = lambda n: nm(n)[1]
    used = []
    SPARE = ["#1fb5a8", "#e0a526", "#c45bd8", "#9fb0d6"]
    def colour(n, clash):
        for code, col in [(c, shown(T[c]["color"])) for c in ST[n]["teams"] if c in T] + [("-", x) for x in SPARE]:
            rgb = [int(col[i:i + 2], 16) for i in (1, 3, 5)]
            if not clash or col == SPARE[-1] or all(sum((a - b) ** 2 for a, b in zip(rgb, u)) > 70 ** 2 for u in used):
                if clash:
                    used.append(rgb)
                return code, col
    def person(n, clash=True):
        full, short, ini = nm(n)[:3]; label = (nm(n)[3] if len(nm(n)) > 3 else short).upper()
        team, col = colour(n, clash)
        r, g, b = (int(col[i:i + 2], 16) / 255 for i in (1, 3, 5))
        sub = " · ".join(ST[n]["teams"][:2]) + f" · {ST[n]['seasons'][0]}–{ST[n]['seasons'][-1]}"
        return {"code": label.replace(" ", ""), "name": full, "label": label, "shown": col, "team": team, "initials": ini,
                "ink": "#0b1530" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.45 else "#ffffff", "sub": sub, "emblem": team.lower() if team in T else ""}
    LJ = J("data/history/legends.json")["players"]
    P = {n: person(n) for n in sorted(N, key=lambda n: -max(LJ[n]["teams"].values()))}
    code = {n: P[n]["code"] for n in N}
    S = {n: KS[n] for n in N}
    def top(exact, higher=True):
        best = (max if higher else min)(exact.values())
        return [n for n in N if exact[n] == best]
    def both(ws):
        ws = [sh(n) for n in ws]
        return ws[0] if len(ws) == 1 else ", ".join(ws[:-1]) + " and " + ws[-1]
    each = lambda vals, f=str: ", ".join(f"{sh(n)} {f(vals[n])}" for n in N)
    K = lambda d: {code[n]: v for n, v in d.items()}
    rounds = []; ordn = ["Round one", "Round two", "Round three", "Round four", "Round five", "Round six", "Last round"]
    def add(kind_, label, q, values, winners, items, verdict, say, **extra):
        i = len(rounds)
        rounds.append({"kind": kind_, "label": label, "q": q, "values": K(values), "winners": [code[n] for n in winners],
                       "items": K(items), "verdict": verdict, "say": f"{ordn[i] if i < 6 else ordn[-1]}: {say} Point to {both(winners)}.", **extra})
    pt = lambda w: f"Point to {both(w)}"
    span = lambda n: f"{S[n]['seasons'][0]}–{S[n]['seasons'][-1]}"

    v = {n: S[n]["dis"] for n in N}; w = top(v)
    add("bars", "Dismissals", "Who has taken the most catches and stumpings behind the stumps?", v, w,
        {n: {"sub": f"{S[n]['ct']} catches · {S[n]['st']} stumpings"} for n in N},
        f"{pt(w)}: {v[w[0]]} dismissals", f"dismissals as wicketkeeper. {each(v)}.", fmt="int", scale=max(v.values()))
    v = {n: S[n]["st"] for n in N}; w = top(v)
    add("bars", "Stumpings", "Whose hands are quickest at the stumps?", v, w,
        {n: {"sub": f"in {S[n]['inns']} innings as keeper"} for n in N},
        f"{pt(w)}: {v[w[0]]} stumpings", f"stumpings. {each(v)}.", fmt="int", scale=max(v.values()))
    w = top({n: S[n]["rate"] for n in N})
    add("bars", "Per innings", "Who makes the most of every innings behind the stumps?", {n: round(float(S[n]["rate"]), 2) for n in N}, w,
        {n: {"sub": f"{S[n]['dis']} in {S[n]['inns']} innings", "label": f"{float(S[n]['rate']):.2f}"} for n in N},
        f"{pt(w)}: {float(S[w[0]]['rate']):.2f} dismissals an innings",
        f"dismissals per innings kept. {sh(w[0])} makes {float(S[w[0]]['rate']):.2f} an innings.",
        fmt="label", scale=max(float(S[n]["rate"]) for n in N))
    v = {n: S[n]["runs"] for n in N}; w = top(v)
    add("bars", "Runs", "Who has made the most runs?", v, w, {n: {"sub": f"{S[n]['bat_inns']} innings · {span(n)}"} for n in N},
        f"{pt(w)}: {v[w[0]]:,} runs", f"runs. {each(v)}.", fmt="int", scale=max(v.values()))
    w = top({n: S[n]["quick"] for n in N})
    q = {n: round(100 * S[n]["quick"], 1) for n in N}
    add("bars", "Faster than his era", "Who scored quickest, against the batters of his own seasons?", q, w,
        {n: {"sub": f"strike rate {S[n]['sr']:.1f}", "label": f"{q[n]:+.1f}%"} for n in N},
        f"{pt(w)}: {q[w[0]]:.1f}% quicker than the league",
        f"scoring rate against the league in the same seasons. {sh(w[0])} scored {q[w[0]]:.0f} per cent quicker than the average batter.",
        fmt="label", scale=max(max(q.values()), 1))
    w = top({n: S[n]["avg"] for n in N})
    add("bars", "Average", "Who scores most before he gets out?", {n: round(float(S[n]["avg"]), 1) for n in N}, w,
        {n: {"sub": f"{S[n]['runs']:,} runs, out {S[n]['outs']} times", "label": f"{float(S[n]['avg']):.1f}"} for n in N},
        f"{pt(w)}: averages {float(S[w[0]]['avg']):.1f}", "batting average. " + ", ".join(f"{sh(n)} {float(S[n]['avg']):.1f}" for n in N) + ".",
        fmt="label", scale=max(float(S[n]["avg"]) for n in N))
    v = {n: S[n]["pom"] for n in N}; w = top(v)
    add("bars", "Match-winner", "Who won the most Player of the Match awards?", v, w,
        {n: {"sub": f"in {len(S[n]['seasons'])} seasons"} for n in N},
        f"{pt(w)}: {v[w[0]]} Player of the Match awards", f"match-winning days: Player of the Match awards. {each(v)}.",
        fmt="int", scale=max(max(v.values()), 1))

    score = {n: sum(code[n] in r["winners"] for r in rounds) for n in N}
    lead = top(score); winner = lead[0] if len(lead) == 1 else None
    final_line = f"The data picks {nm(winner)[0]}" if winner else f"Dead heat: {both(lead)}, {score[lead[0]]} each"

    # The twist: a keeper of the six who misses the top three despite ranking first or second on a total.
    TOTALS = [("dis", "dismissals"), ("st", "stumpings"), ("runs", "runs"), ("pom", "Player of the Match awards")]
    twist, extra = [], {}
    above = lambda n, key: sum(1 for x in field if KS[x][key] > KS[n][key])     # keepers of the line-up ahead of him
    of = f"of the {NUMBER[len(field)]}"
    for n in field[3:]:
        hits = [(lab, KS[n][key], above(n, key)) for key, lab in TOTALS if above(n, key) <= 1]
        if hits and len(twist) < 2:
            p = person(n, clash=False); extra[n] = p
            ranks = {r for _, _, r in hits}
            what = " and ".join(f"{v:,} {lab}" for lab, v, _ in hits)
            rank = "the most" if ranks == {0} else "the second-most" if ranks == {1} else "among the most"
            twist.append({"team": p["code"], "text": f"{nm(n)[0]} has {rank} {of}: {what}. Still outside the top three.",
                          "say": f"{sh(n)} has {rank} {of}, {what}, and still misses the top three."})

    timing = {"hook": 6.0, "round": 8.5, "final": 5.5, "twist": 7.0, "ask": 4.0, "outro": 3.4}
    t = timing["hook"]
    vo = [(0, f"{', '.join(nm(n)[0] for n in N)}. Who's the IPL's greatest keeper-batter? {len(rounds)} rounds, every season since {first}.")]
    for r in rounds:
        vo.append((t, r["say"])); t += timing["round"]
    vo.append((t, f"Final score: {each(score)}. " + (f"The data picks {sh(winner)}." if winner else f"A dead heat between {both(lead)}.")))
    t += timing["final"]
    if twist:
        vo.append((t, ("But " if winner else "And ") + " ".join(x["say"] for x in twist))); t += timing["twist"]
    vo.append((t, "So who's your greatest keeper-batter? Settle it in the comments.")); t += timing["ask"]
    vo.append((t, f"Every record since {first} is in the Overlytix app."))
    six = ", ".join(nm(n)[0] for n in field[:-1]) + f" and {nm(field[-1])[0]}"; cnt = NUMBER[len(field)]
    return {"slug": f"greatest-keeper-batter-{first}-{last}", "page": "debate.html", "kicker": "Data lab",
            "title": ["Who is the IPL's greatest", "keeper-batter?"],
            "intro": f"The best 3 of {len(field)} star keeper-batters · {len(rounds)} rounds · every season since {first}",
            "rule": "One point a round. A tie shares the point.", "teams": [P[n] for n in N], "extra": list(extra.values()),
            "rounds": rounds, "score": K(score), "winner": code[winner] if winner else None, "finalLine": final_line,
            "twistHead": "But…" if winner else "And…", "twist": twist,
            "ask": "Who's your greatest keeper-batter?", "askSub": "Settle it in the comments",
            "cta": f"Every record since {first} is in the Overlytix app",
            "note": (f"Keeping: ESPNcricinfo records. Stumpings and batting: Cricsheet ball-by-ball {first}–{last}. "
                     f"Scoring rates are compared with the league in the same seasons. " + NOTE),
            "timing": timing, "voiceover": vo,
            "yt": {"title": f"Who is the IPL's greatest keeper-batter? {' vs '.join(sh(n) for n in N)} #Shorts",
                   "description": f"{cnt.capitalize()} of the IPL's star keeper-batters: {six}. The three who rank best across the seven rounds go head to head: "
                                  + ", ".join(r["label"].lower() for r in rounds) + ". "
                                  + f"Final score: {each(score)}. {final_line}. " + " ".join(x["text"] for x in twist)
                                  + f" Keeping figures are ESPNcricinfo's (all IPL seasons {first}–{last}); scoring rates are compared with the "
                                  + "league in the same seasons. Who's your greatest keeper-batter? Settle it in the comments.",
                   "tags": ["IPL", "IPL wicketkeepers", "greatest IPL wicketkeeper", "IPL keeper-batters", " vs ".join(sh(n) for n in N)]
                           + [nm(n)[0] for n in field] + ["IPL records", "cricket analytics"]}}


def spec_keepers_rank():
    """The owner's line-up of keeper-batters (KEEPER_LINEUP) rated out of 100: average place over the seven measures."""
    T, KS, ST = teams(), keeper_stats(), legend_stats()
    seasons = J("data/history/seasons.json"); first, last = seasons[0]["season"], seasons[-1]["season"]
    _, order, places = keeper_contenders(KS)
    k = len(KEEPER_MEASURES)
    rating = {n: round(100 * (1 - (float(places[n]) / k - 1) / (len(order) - 1))) for n in order}
    LJ = J("data/history/legends.json")["players"]
    rows = []
    for n in order:
        s = KS[n]; team = max(LJ[n]["teams"], key=LJ[n]["teams"].get)
        rows.append({"name": LEGEND_NAMES[n][0], "initials": LEGEND_NAMES[n][2], "team": team.lower(), "color": T[team]["color"],
                     "sub": f"{s['dis']} dismissals · {s['runs']:,} runs · avg {float(s['avg']):.1f}",
                     "value": rating[n]})
    lead = KS[order[0]]
    meas = "dismissals, stumpings, dismissals per innings, runs, scoring rate against his era, average, Player of the Match awards"
    names = ", ".join(LEGEND_NAMES[n][0] for n in order)
    return {"slug": f"keeper-batters-rated-{first}-{last}", "kicker": f"IPL {first}–{last}",
            "title": ["Keeper-batters,", "rated"], "format": "int", "unit": "/100", "t0": 3.0, "step": 3.6,
            "note": (f"Rating: average place among the {NUMBER[len(order)]} over {meas}. Keeping: ESPNcricinfo records. Stumpings and batting: "
                     f"Cricsheet ball-by-ball. " + NOTE),
            "cta": "Every keeper's record is in the app",
            "rows": rows,
            "yt": {"title": "The IPL's star keeper-batters, rated: " + ", ".join(LEGEND_NAMES[n][1] for n in order[:3]) + " #Shorts",
                   "description": (f"{NUMBER[len(order)].capitalize()} of the IPL's star keeper-batters, {first}–{last}, rated out of 100 by their average place over seven measures: "
                                   f"{meas}. The order: " + ", ".join(f"{LEGEND_NAMES[n][0]} {rating[n]}" for n in order)
                                   + f". Number one: {LEGEND_NAMES[order[0]][0]}, {lead['dis']} dismissals, {lead['st']} stumpings and {lead['runs']:,} runs. "
                                   + "Keeping figures are ESPNcricinfo's; scoring rates are compared with the league in the same seasons. "
                                   + "Who's top of your list?"),
                   "tags": ["IPL", "IPL wicketkeepers", "IPL keeper-batters", "best IPL wicketkeeper", "cricket analytics"]
                           + [LEGEND_NAMES[n][0] for n in order]}}


IMPACT_MIN_SEASONS = 2     # owner's rule for player videos: two or more seasons (here, seasons used as an Impact Player)
IMPACT_MIN_BALLS = 100     # and 100 balls faced (or bowled) as an Impact Player, so a cameo cannot top the list
# Five measures for each list, in matches where he came on as the Impact Player substitute: (label, higher is better, value).
IMPACT_MEASURES = {
    "bat": [("runs", True, lambda p: p["runs"]), ("average", True, lambda p: Fraction(p["runs"], max(1, p["out"]))),
            ("strike rate against the league", True, lambda p: p["runs"] / p["par"]), ("50-plus scores", True, lambda p: p["f50"]),
            ("Player of the Match awards", True, lambda p: p["pom"])],
    "bowl": [("wickets", True, lambda p: p["w"]), ("average", False, lambda p: Fraction(p["rc"], p["w"]) if p["w"] else Fraction(10 ** 9)),
             ("economy against the league", True, lambda p: (p["parb"] - p["rc"]) / p["bb"]), ("3-wicket hauls", True, lambda p: p["w3"]),
             ("Player of the Match awards", True, lambda p: p["pom"])],
}


def impact_records():
    """Each player's numbers in matches where he came on as the Impact Player substitute (legends.json "impact")."""
    L = J("data/history/legends.json"); LG = L["league"]; out = {}
    for n, p in L["players"].items():
        if not p.get("impact"):
            continue
        r = defaultdict(int); r["seasons"] = sorted({int(a[0][:4]) for a in p["impact"]}); r["teams"] = defaultdict(int)
        for date, team, runs, balls, o, batted, bb, rc, w, pom in p["impact"]:
            y = date[:4]
            r["apps"] += 1; r["teams"][team] += 1; r["pom"] += pom
            r["inns"] += batted; r["runs"] += runs; r["balls"] += balls; r["out"] += o; r["f50"] += runs >= 50
            r["par"] += balls * LG[y]["runsPerBall"]
            r["binns"] += bb > 0; r["bb"] += bb; r["rc"] += rc; r["w"] += w; r["w3"] += w >= 3; r["parb"] += bb * LG[y]["econ"] / 6
        out[n] = r
    return out


def impact_ranking(kind, R=None):
    """Eligible players ranked by their average place over the five measures (a tie shares the average place)."""
    R = R or impact_records(); key = "balls" if kind == "bat" else "bb"
    field = [n for n, r in R.items() if len(r["seasons"]) >= IMPACT_MIN_SEASONS and r[key] >= IMPACT_MIN_BALLS]
    places = {n: Fraction(0) for n in field}
    for _, higher, get in IMPACT_MEASURES[kind]:
        v = {n: get(R[n]) for n in field}
        for n in field:
            better = sum(1 for x in field if (v[x] > v[n] if higher else v[x] < v[n]))
            places[n] += better + Fraction(sum(1 for x in field if v[x] == v[n]) + 1, 2)
    k = len(IMPACT_MEASURES[kind])
    rating = {n: round(100 * (1 - (float(places[n]) / k - 1) / max(1, len(field) - 1))) for n in field}
    order = sorted(field, key=lambda n: (places[n], -R[n]["runs" if kind == "bat" else "w"], n))
    return order, rating, R


def spec_impact(kind):
    """The best Impact Player substitutes since the rule began in 2023: batters or bowlers, top five."""
    T = teams(); order, rating, R = impact_ranking(kind)
    names = J("data/names.json")["cricsheet"]
    full = lambda n: LEGEND_NAMES[n][0] if n in LEGEND_NAMES else names.get(n) or (_ for _ in ()).throw(SystemExit(f"Add {n!r} to LEGEND_NAMES"))
    seasons = sorted({y for r in R.values() for y in r["seasons"]}); first, last = seasons[0], seasons[-1]
    top = order[:5]; rows = []
    for n in top:
        r = R[n]; team = max(r["teams"], key=r["teams"].get)
        if kind == "bat":
            sub = f"{r['runs']} runs · SR {100 * r['runs'] / r['balls']:.0f} · avg {r['runs'] / max(1, r['out']):.1f} · {r['inns']} inns"
        else:
            sub = f"{r['w']} wkts · econ {6 * r['rc'] / r['bb']:.2f} · avg {r['rc'] / max(1, r['w']):.1f} · {r['binns']} inns"
        rows.append({"name": full(n), "initials": LEGEND_NAMES[n][2] if n in LEGEND_NAMES else initials(full(n)), "team": team.lower(),
                     "color": T[team]["color"], "sub": sub, "value": rating[n]})
    who = "batters" if kind == "bat" else "bowlers"; lead = R[top[0]]
    meas = ", ".join(m[0] for m in IMPACT_MEASURES[kind])
    best = (f"{full(top[0])}: {lead['runs']} runs in {lead['inns']} innings off the bench" if kind == "bat"
            else f"{full(top[0])}: {lead['w']} wickets in {lead['binns']} innings off the bench")
    return {"slug": f"impact-player-{who}-{first}-{last}", "kicker": f"Impact Player rule, {first}–{last}",
            "title": ["Best Impact Player", who], "format": "int", "unit": "/100", "t0": 3.0, "step": 3.6,
            "note": (f"Only matches where he came on as the Impact Player (Cricsheet replacement records). Eligible: {IMPACT_MIN_SEASONS}+ seasons "
                     f"as Impact Player and {IMPACT_MIN_BALLS}+ balls. Rating: average place over {meas}. " + NOTE),
            "cta": "Every Impact Player innings is in the app",
            "rows": rows,
            "yt": {"title": f"The best Impact Player {who} since {first} #Shorts",
                   "description": (f"Who has made the biggest difference coming off the bench since the Impact Player rule began in {first}? "
                                   f"Only the matches where each player came on as the Impact Player count, and he needs {IMPACT_MIN_SEASONS} or more "
                                   f"seasons as one and at least {IMPACT_MIN_BALLS} balls. The rating out of 100 is his average place over {meas}. "
                                   f"Number one: {best}. Who would you pick as your Impact Player?"),
                   "tags": ["IPL", "Impact Player", f"IPL Impact Player {who}", "IPL impact player rule", "cricket analytics"] + [full(n) for n in top[:3]]}}


PROFILES = ["MS Dhoni", "Rohit Sharma", "Gautam Gambhir"]
SPECS = [(lambda c=c: spec_plan(c)) for c in TARGET_TEAMS] + [spec_keepers, spec_keepers_rank] + [(lambda k=k: spec_impact(k)) for k in ("bat", "bowl")] + [(lambda k=k, g=g: spec_legend(k, g)) for k, g in LEGENDS] + [(lambda n=n: spec_profile(n)) for n in PROFILES] + [spec_captains, spec_debate, spec_purse, spec_steals, spec_runs, spec_wickets] + [(lambda c=c: spec_targets(c)) for c in TARGET_TEAMS]
FOOT = ("\n\nOverlytix is independent fan analytics, not affiliated with the BCCI, the IPL or any team. "
        "Team emblems are original artwork. Data: Cricsheet (ODbL) and official league releases.\n"
        "Full analysis: https://prashobhpaul.github.io/OverlytiX/\n\n#Shorts #IPL #Cricket #CricketAnalytics")


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=ROOT)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def encode(page, first, last, mp4):
    """Frames first..last-1 into one file. Written under a temporary name and renamed only when ffmpeg succeeds,
    so a stopped render never leaves a short file that still plays."""
    part = mp4[:-4] + ".part.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS),
                           "-an", part], stdin=subprocess.PIPE)
    for f in range(first, last):
        page.evaluate("window.render(%f)" % (f / FPS))
        ff.stdin.write(page.screenshot(type="jpeg", quality=92))
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg failed for " + mp4)
    os.replace(part, mp4)


def render(page, base, spec, mp4):
    """One file per scene (a page that lists window.SCENES), joined without re-encoding; a page with no scenes is one scene.
    Every scene file has the same size, frame rate and encoder settings, and each fades in and out within itself."""
    page.add_init_script("window.SPEC = " + json.dumps(spec))
    page.goto(f"{base}/scripts/video/{spec.get('page', 'short.html')}", wait_until="load")
    page.evaluate("window.READY")
    duration, poster_at = page.evaluate("window.DURATION"), page.evaluate("window.POSTER_AT")
    scenes = page.evaluate("window.SCENES || [[0, window.DURATION]]")
    parts_dir = os.path.join(OUT, ".parts", spec["slug"]); os.makedirs(parts_dir, exist_ok=True)
    parts = []
    for k, (a, b) in enumerate(scenes):
        part = os.path.join(parts_dir, f"scene-{k:02d}.mp4")
        encode(page, int(round(a * FPS)), int(round(b * FPS)), part)
        parts.append(part)
    if len(parts) == 1:
        joined = parts[0]
    else:
        listing = os.path.join(parts_dir, "scenes.txt")
        open(listing, "w").write("".join(f"file '{os.path.basename(x)}'\n" for x in parts))
        joined = os.path.join(parts_dir, "joined.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", joined], check=True)
    tmp = mp4[:-4] + ".part.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", joined, "-c", "copy", "-movflags", "+faststart", tmp], check=True)
    os.replace(tmp, mp4)
    for x in os.listdir(parts_dir):
        os.remove(os.path.join(parts_dir, x))
    os.rmdir(parts_dir)
    page.evaluate("window.render(%f)" % poster_at)
    png = mp4[:-4] + ".poster.png"
    page.screenshot(path=png)
    return duration, png


def kit_section(spec, yt, duration):
    """The upload-kit entry for one Short: title, description, tags and, where the Short has one, the voiceover script."""
    section = [f"## {spec['slug']}.mp4 ({duration:.0f} seconds)", "", f"**Title:** {yt['title']}", "", "**Description:**", "", "```", yt["description"] + FOOT, "```", "",
               "**Tags:** " + ", ".join(yt["tags"]), ""]
    if spec.get("voiceover"):
        section += ["**Voiceover (optional, in your own voice):** in the YouTube app, open the Short in the editor, tap Voiceover and read each line "
                    "from its time. Your own commentary is what YouTube looks for in an original channel. If you record it, mute the music under it.", ""]
        section += [f"- `{int(t // 60)}:{t % 60:04.1f}` {line}" for t, line in spec["voiceover"]] + [""]
    return section


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default=""); a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True); os.makedirs(POSTERS, exist_ok=True)
    specs = [s for s in (f() for f in SPECS) if a.only in s["slug"]]
    sections = {}
    srv = serve(); base = f"http://127.0.0.1:{srv.server_address[1]}"
    kit = ["# Upload kit for Overlytix Shorts", "",
           "Upload each file from the YouTube app as a Short. Paste the title and description. Add a track from YouTube's own audio library if you want sound: the videos are silent on purpose, so no music licence is involved.",
           "After uploading, add the video's id to `data/videos-manual.json` with `\"poster\": \"videos/posters/<slug>.webp\"` so the app shows our poster (or set the channel id in `data/videos-config.json` and the app lists new uploads by itself).", ""]
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]) if CHROME else p.chromium.launch()
        for spec in specs:
            yt = spec.pop("yt")
            ctx = b.new_context(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
            page = ctx.new_page()
            mp4 = os.path.join(OUT, spec["slug"] + ".mp4")
            duration, png = render(page, base, spec, mp4)
            ctx.close()
            webp = os.path.join(POSTERS, spec["slug"] + ".webp")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-vf", "scale=540:960", "-quality", "82", webp], check=True)
            os.remove(png)
            print(f"{spec['slug']}: {duration:.1f}s, {os.path.getsize(mp4) / 1e6:.1f} MB")
            section = kit_section(spec, yt, duration)
            kit += section
            sections[spec["slug"]] = section
        b.close()
    srv.shutdown()
    path = os.path.join(ROOT, "videos", "upload-kit.md")
    if not a.only:
        open(path, "w", encoding="utf-8").write("\n".join(kit))
    elif os.path.exists(path):                    # a partial run: replace (or add) only the sections it rendered
        text = open(path, encoding="utf-8").read()
        for slug, section in sections.items():
            block = "\n".join(section) + "\n"
            m = re.search(r"^## " + re.escape(slug) + r"\.mp4.*?(?=^## |\Z)", text, flags=re.S | re.M)
            text = text[:m.start()] + block + text[m.end():] if m else text.rstrip("\n") + "\n\n" + block
        open(path, "w", encoding="utf-8").write(text)


if __name__ == "__main__":
    main()
