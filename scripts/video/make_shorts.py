#!/usr/bin/env python3
"""Make Overlytix YouTube Shorts from the app's own data.

Each Short is a 1080 x 1920, 30 fps MP4: a branded ranking that builds from last place to first,
drawn by scripts/video/short.html and captured frame by frame, so the result is identical on every run.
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
import argparse, csv, functools, http.server, json, os, subprocess, sys, threading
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


SPECS = [spec_purse, spec_steals, spec_runs, spec_wickets] + [(lambda c=c: spec_targets(c)) for c in TARGET_TEAMS]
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


def render(page, base, spec, mp4):
    page.add_init_script("window.SPEC = " + json.dumps(spec))
    page.goto(f"{base}/scripts/video/short.html", wait_until="load")
    page.evaluate("window.READY")
    duration, poster_at = page.evaluate("window.DURATION"), page.evaluate("window.POSTER_AT")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS),
                           "-movflags", "+faststart", "-an", mp4], stdin=subprocess.PIPE)
    frames = int(round(duration * FPS))
    for f in range(frames):
        page.evaluate("window.render(%f)" % (f / FPS))
        ff.stdin.write(page.screenshot(type="jpeg", quality=93))
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg failed for " + mp4)
    page.evaluate("window.render(%f)" % poster_at)
    png = mp4[:-4] + ".poster.png"
    page.screenshot(path=png)
    return duration, png


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default=""); a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True); os.makedirs(POSTERS, exist_ok=True)
    specs = [s for s in (f() for f in SPECS) if a.only in s["slug"]]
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
            kit += [f"## {spec['slug']}.mp4 ({duration:.0f} seconds)", "", f"**Title:** {yt['title']}", "", "**Description:**", "", "```", yt["description"] + FOOT, "```", "",
                    "**Tags:** " + ", ".join(yt["tags"]), ""]
        b.close()
    srv.shutdown()
    if not a.only:
        open(os.path.join(ROOT, "videos", "upload-kit.md"), "w", encoding="utf-8").write("\n".join(kit))


if __name__ == "__main__":
    main()
