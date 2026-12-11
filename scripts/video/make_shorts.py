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
    def top(values, higher=True):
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

    v = {c: round(100 * len(TM[c]["titles"]) / len(TM[c]["finals"]), 1) for c in C}; w = top(v)
    rounds.append({"kind": "donut", "label": "Finals won", "q": "Who wins the final once they are in it?", "values": v, "winners": w,
                   "items": {c: {"of": f"{len(TM[c]['titles'])} of {len(TM[c]['finals'])}"} for c in C},
                   "verdict": f"Point to {both(w)}: won {len(TM[w[0]]['titles'])} of {len(TM[w[0]]['finals'])} finals",
                   "say": f"Round three: finals won. {say(w)} won {len(TM[w[0]]['titles'])} of their {len(TM[w[0]]['finals'])}. Point to {say(w)}."})

    v = {c: TM[c]["winPct"] for c in C}; w = top(v)
    rounds.append({"kind": "bars", "label": "Win rate", "q": f"Who wins most often, every game since {first}?", "values": v, "winners": w,
                   "items": {c: {"sub": f"{TM[c]['w']} won · {TM[c]['l']} lost"} for c in C},
                   "verdict": f"Point to {both(w)}: won {v[w[0]]:g}% of games",
                   "say": f"Round four: win rate, every game. {say(w)}, {v[w[0]]:g} per cent. Point to {say(w)}."})

    pairs = [(a, b, H2H[a][b]["w"], H2H[b][a]["w"]) for i, a in enumerate(C) for b in C[i + 1:]]
    won = {c: sum(H2H[c][o]["w"] for o in other(c)) for c in C}
    lost = {c: sum(H2H[c][o]["l"] for o in other(c)) for c in C}
    v = {c: round(100 * won[c] / (won[c] + lost[c]), 1) for c in C}; w = top(v)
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
        best = max(hv.values()); w = [c for c in lead if hv[c] == best]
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


SPECS = [spec_debate, spec_purse, spec_steals, spec_runs, spec_wickets] + [(lambda c=c: spec_targets(c)) for c in TARGET_TEAMS]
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
