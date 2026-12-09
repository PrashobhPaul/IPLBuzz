#!/usr/bin/env python3
"""Build data/news.json: IPL news headlines grouped into stories, with a confidence label.

What it does, every run:
  1. Reads syndication feeds (Google News RSS searches and the ESPNcricinfo RSS feed).
     Only the headline, publisher, time and link are kept. No article text or images.
  2. Keeps IPL stories, drops betting/fantasy/stream spam and anything on the removal list.
  3. Groups headlines about the same story (weighted word overlap) so one story shows
     once with all its publishers.
  4. Labels each story by rule, never by guesswork:
       official         an IPL, BCCI or franchise site is among the sources
       widely-reported  three or more publishers
       reported         one or two publishers
       unconfirmed      the headlines use speculative wording (likely, set to, in talks, ?)
       analysis         opinion, explainers and lists rather than news
  5. Merges with the previous file so stories stay for WINDOW_DAYS, then writes the file
     only when something changed. If every feed fails, the last good file is kept and
     the error is recorded.

Owner controls (edit in the GitHub web editor):
  data/news-removed.json  {"contains": ["a few words of the headline"], "ids": ["story id"]}
                          Removes a story (for example a rumour that proved false) and
                          keeps it out on later runs.
  data/news-manual.json   {"items": [{"title": ..., "url": ..., "source": ..., "status": ...,
                          "date": "2026-12-08T10:00:00Z", "teams": ["CSK"]}]}
                          Adds a story by hand.

Run: python scripts/build_news.py            (uses the network)
     python scripts/build_news.py --offline  (uses tests/fixtures/news, for tests)
"""
import datetime as dt
import email.utils
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "news.json")
REMOVED = os.path.join(ROOT, "data", "news-removed.json")
MANUAL = os.path.join(ROOT, "data", "news-manual.json")
FIXTURES = os.path.join(ROOT, "tests", "fixtures", "news")

WINDOW_DAYS = 5          # how long a story stays
MAX_STORIES = 80
MAX_SOURCES_PER_STORY = 12
UA = "Mozilla/5.0 (compatible; Overlytix news builder; +https://github.com/PrashobhPaul/OverlytiX)"

GOOGLE = "https://news.google.com/rss/search?hl=en-IN&gl=IN&ceid=IN:en&q="
FEEDS = [
    ("google-ipl", GOOGLE + urllib.parse.quote("IPL when:2d"), "google-ipl.xml"),
    ("google-auction", GOOGLE + urllib.parse.quote('"IPL 2027" auction when:3d'), None),
    ("google-moves", GOOGLE + urllib.parse.quote("IPL trade OR retained OR released OR captain OR injury when:3d"), None),
    ("cricinfo", "https://www.espncricinfo.com/rss/content/story/feeds/0.xml", "cricinfo.xml"),
    # The same search, asked of each trusted publisher, so the feed is not thin once the others are left out.
    ("google-cricbuzz", GOOGLE + urllib.parse.quote("IPL site:cricbuzz.com when:3d"), None),
    ("google-cricinfo", GOOGLE + urllib.parse.quote("IPL site:espncricinfo.com when:3d"), None),
    ("google-official", GOOGLE + urllib.parse.quote("IPL site:iplt20.com OR site:bcci.tv when:5d"), None),
]

# An item from one of these sites makes a story "official".
OFFICIAL_SITES = ("iplt20.com", "bcci.tv", "chennaisuperkings.com", "mumbaiindians.com", "royalchallengers.com",
                  "kkr.in", "sunrisershyderabad.in", "delhicapitals.in", "punjabkingsipl.in", "rajasthanroyals.com",
                  "gujarattitansipl.com", "lucknowsupergiants.in")

# Owner's rule (9 Dec 2026): news comes only from reliable sources: the BCCI, the IPL, ESPNcricinfo and Cricbuzz,
# plus the teams' own sites (official announcements). data/news-sources.json can change the list without touching code.
TRUSTED_SITES = ("bcci.tv", "iplt20.com", "espncricinfo.com", "cricinfo.com", "espn.com", "espn.in", "cricbuzz.com") + OFFICIAL_SITES[2:]
SOURCES = os.path.join(ROOT, "data", "news-sources.json")


def trusted(item, sites):
    """True when the headline's publisher is on the list (an empty list means no restriction)."""
    site = (item.get("site") or "").lower()
    return not sites or any(site == s or site.endswith("." + s) for s in sites)


# Never shown: betting, fantasy tips, stream links, galleries, video index pages,
# and private-life gossip (the feed is about cricket, not players' personal lives).
JUNK = re.compile(r"\b(dream11|fantasy (?:tips|team|xi|prediction)|betting|bet365|odds|satta|casino|"
                  r"live stream(?:ing)?|where to watch|watch online|free stream|telecast|"
                  r"prediction today|who will win today|photos?|gallery|wallpapers?|"
                  r"net worth|birthday|girlfriend|boyfriend|wife|husband|wedding|dating|divorce|"
                  r"fashion|lifestyle|pocket money|luxury (?:car|house|home)s?|"
                  r"auction price (?:&|and) team|auction tracker|live scores?|scorecard|points table|"
                  r"player profile|squad list|match squads)\b|videos? - ipl$|(?:stats|profile|squad|schedule) - ipl(?: 20\d\d)?$", re.I)

IPL_HINT = re.compile(r"\b(ipl|indian premier league|auction|franchise)\b", re.I)

TEAMS = {
    "CSK": (r"chennai super kings", r"CSK"), "MI": (r"mumbai indians", r"MI"),
    "RCB": (r"royal challengers", r"RCB"), "KKR": (r"kolkata knight riders|knight riders", r"KKR"),
    "SRH": (r"sunrisers", r"SRH"), "DC": (r"delhi capitals", r"DC"),
    "PBKS": (r"punjab kings", r"PBKS"), "RR": (r"rajasthan royals", r"RR"),
    "GT": (r"gujarat titans", r"GT"), "LSG": (r"lucknow super giants|super giants", r"LSG"),
}

SPECULATIVE = re.compile(r"\b(likely|unlikely|may|might|could|set to|expected to|reportedly|rumou?rs?|rumou?red|"
                         r"in talks|eyeing|eyes|linked (?:with|to)|speculation|sources?|possible|possibly|"
                         r"poised to|tipped to|in line (?:for|to)|on the radar)\b|\?", re.I)
LEAD_IN = re.compile(r"^\s*ipl(?: 20\d\d)?(?: mini| mega)?(?:[- ]auction)?(?: 20\d\d)?\s*[:|,-]\s*", re.I)
_NUM = r"(?:\d{1,2}|two|three|four|five|six|seven|eight|nine|ten|top \d{1,2})"
ANALYSIS = re.compile(r"^(?:why|how|what|who|which|where|when)\b|"
                      r"^(?:from .{3,60}?,\s*)?" + _NUM + r"\s+(?:[\w'’-]+\s+){0,5}(?:players?|batters?|bowlers?|all-?rounders?|performers?|stars?|"
                      r"cricketers?|names?|picks?|buys?|things|reasons|teams|options|targets|replacements)\b|"
                      r"\b(explained|explainer|analysis|opinion|preview|predicted|strongest|ideal|best (?:xi|playing)|"
                      r"playing xi|swot|ranking|ranked|takeaways|talking points|full list|complete list|list of|"
                      r"all you need to know|things to know|purse stack|puzzle|jigsaws?|mock auction|"
                      r"who (?:can|could|might|should)|(?:can|could|should|might) (?:target|buy|attract|break))\b", re.I)

STOP = set("a an the and or of in on at to for from by with as is are was were be been it its this that these those "
           "after before ahead amid over into out up off than then not no new his her their our your he she they we "
           "you i has have had will would says said say told".split())


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def iso(d):
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=40).read()


def domain(url):
    try:
        h = urllib.parse.urlparse(url).netloc.lower()
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


def publisher(source, site):
    """One name per publisher, whichever of its addresses carried the headline."""
    return "ESPNcricinfo" if source == "Cricinfo" or (site or "").endswith(("espn.com", "espn.in", "cricinfo.com")) else source


def parse_feed(name, raw):
    """RSS bytes -> list of {title, source, site, url, time}. Titles are cleaned of the publisher suffix."""
    items = []
    root = ET.fromstring(raw)
    for it in root.iter("item"):
        title = " ".join((it.findtext("title") or "").split())
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate") or ""
        if not title or not link:
            continue
        try:
            when = email.utils.parsedate_to_datetime(pub).astimezone(dt.timezone.utc)
        except (TypeError, ValueError):
            continue
        src = it.find("source")
        if src is not None and (src.text or "").strip():
            source, site = src.text.strip(), domain(src.get("url") or "")
            if title.endswith(" - " + source):
                title = title[: -len(" - " + source)].strip()
        else:
            source, site = ("ESPNcricinfo", "espncricinfo.com") if name == "cricinfo" else (domain(link), domain(link))
        source = publisher(source, site)
        items.append({"title": title, "source": source, "site": site, "url": link, "time": iso(when)})
    return items


def tokens(title):
    words = re.findall(r"[a-z0-9]+", title.lower().replace("’", "").replace("'", ""))
    out = set()
    for w in words:
        if w in STOP or (len(w) < 3 and not w.isdigit()):
            continue
        if len(w) > 4 and w.endswith("s"):
            w = w[:-1]
        out.add(w)
    return out


def teams_in(title):
    found = []
    for code, (names, abbr) in TEAMS.items():
        if re.search(r"\b(?:" + names + r")\b", title, re.I) or re.search(r"\b" + abbr + r"\b", title):
            found.append(code)
    return found


OLD_NEWS = re.compile(r"\b(?:coronavirus|covid|lockdown)\b", re.I)
SEASON_YEAR = re.compile(r"\bIPL[ -]?(20\d\d)\b", re.I)


def stale(item):
    """Search feeds sometimes re-date old articles. Drop a headline that names a past season:
    any season two or more years back, or an auction for a season that has already been played."""
    t = item["title"]
    if OLD_NEWS.search(t):
        return True
    when = parse_iso(item["time"])
    upcoming = when.year + 1 if when.month >= 7 else when.year   # the auction is held the winter before
    for y in SEASON_YEAR.findall(t):
        y = int(y)
        if y <= when.year - 1 or (y < upcoming and re.search(r"auction", t, re.I)):
            return True
    return False


def relevant(item):
    t = item["title"]
    if JUNK.search(t) or stale(item) or len(re.findall(r"[A-Za-z0-9]+", t)) < 3:    # "- IPL" is a page, not a headline
        return False
    return bool(IPL_HINT.search(t) or teams_in(t))


# Words that say nothing about which story a headline belongs to.
GENERIC = set("ipl 2025 2026 2027 2028 auction mini mega team player india indian premier league cricket cricketer "
              "season franchise t20 t20i star big massive huge news live update report former ex says make "
              "year day time first last top win won title captain run wicket match game final trophy cup world record "
              "bat bowl batter bowler squad coach fan deal price crore lakh target hope call back set get got take put "
              "spotlight goal third consecutive ambition leadership".split())


# The words of the team names. Two headlines about the same team are not, for that alone, the same story:
# counting them made unrelated pieces look like one story carried by many publishers.
TEAM_WORDS = set("chennai mumbai bengaluru bangalore kolkata hyderabad delhi punjab rajasthan gujarat lucknow".split())
for _names, _abbr in TEAMS.values():
    TEAM_WORDS |= tokens(_names.replace("|", " ")) | {_abbr.lower()}


def same_story(a, b):
    """Two headlines are one story when they share enough distinctive words (team names do not count)."""
    a, b = a - GENERIC - TEAM_WORDS, b - GENERIC - TEAM_WORDS
    shared = a & b
    if len(shared) < 2 or not a or not b:
        return 0.0
    ratio = len(shared) / min(len(a), len(b))
    if (len(shared) >= 3 and ratio >= 0.3) or ratio >= 0.66:
        return ratio
    return 0.0


def cluster(items):
    """Greedy grouping, oldest first: an item joins the group holding its closest headline."""
    for it in items:
        it["_tok"] = tokens(it["title"])
    groups = []
    for it in sorted(items, key=lambda x: x["time"]):
        best, best_s = None, 0.0
        for g in groups:
            s = max(same_story(it["_tok"], m["_tok"]) for m in g)
            if s > best_s:
                best, best_s = g, s
        if best is not None:
            best.append(it)
        else:
            groups.append([it])
    return groups


def classify(members):
    """members are oldest first. The label follows the newest wording, so a story that
    starts as speculation and is later reported plainly moves up."""
    publishers = {m["source"] for m in members}
    if any(m["site"].endswith(OFFICIAL_SITES) for m in members):
        return "official"
    titles = [m["title"] for m in members]
    if sum(1 for t in titles if ANALYSIS.search(LEAD_IN.sub("", t))) * 2 > len(titles):
        return "analysis"
    newest = parse_iso(members[-1]["time"])
    recent = [m["title"] for m in members if newest - parse_iso(m["time"]) <= dt.timedelta(hours=12)]
    if sum(1 for t in recent if SPECULATIVE.search(t)) * 2 >= len(recent):
        return "unconfirmed"
    return "widely-reported" if len(publishers) >= 3 else "reported"


def story_id(title):
    key = " ".join(sorted(tokens(title)))
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]


def build(items, previous, removed, manual, now, sites=()):
    cutoff = now - dt.timedelta(days=WINDOW_DAYS)
    # previous stories come back as their source items, so they regroup with today's items
    seen, pool, first_id = set(), [], {}
    for st in previous:
        for s in st.get("sources", []):
            it = {"title": s["title"], "source": publisher(s["name"], s.get("site", "")), "site": s.get("site", ""), "url": s["url"], "time": s["time"]}
            first_id[(it["source"], it["title"])] = st["id"]
            pool.append(it)
    pool += [dict(it, source=publisher(it["source"], it.get("site", ""))) for it in items]
    fresh = []
    for it in pool:
        key = (it["source"], it["title"].lower())
        if key in seen or parse_iso(it["time"]) < cutoff or not relevant(it) or not trusted(it, sites):
            continue
        seen.add(key)
        fresh.append(it)

    phrases = [p.lower() for p in removed.get("contains", []) if p and p.strip()]
    gone = set(removed.get("ids", []))
    stories = []
    for g in cluster(fresh):
        g.sort(key=lambda m: m["time"])
        plain = [m for m in g if not SPECULATIVE.search(m["title"]) and not ANALYSIS.search(LEAD_IN.sub("", m["title"]))]
        lead = next((m for m in g if m["site"].endswith(OFFICIAL_SITES)), (plain or g)[-1])   # official, else newest plain headline
        sid = next((first_id[(m["source"], m["title"])] for m in g if (m["source"], m["title"]) in first_id), story_id(g[0]["title"]))
        if sid in gone or any(p in m["title"].lower() for p in phrases for m in g):
            continue
        by_pub = {}
        for m in g:                                   # one link per publisher: its newest headline
            by_pub[m["source"]] = m
        srcs = sorted(by_pub.values(), key=lambda m: m["time"])
        if len(srcs) > MAX_SOURCES_PER_STORY:         # keep the newest links, and always the publisher whose headline is shown
            shown = [m for m in srcs if m["source"] == lead["source"]][:1]
            srcs = sorted(shown + [m for m in srcs if m not in shown][-(MAX_SOURCES_PER_STORY - len(shown)):], key=lambda m: m["time"])
        teams = []
        for m in g:
            for c in teams_in(m["title"]):
                if c not in teams:
                    teams.append(c)
        stories.append({
            "id": sid, "title": lead["title"], "by": lead["source"], "status": classify(g), "teams": teams,
            "firstSeen": g[0]["time"], "lastUpdate": g[-1]["time"], "publishers": len(by_pub),
            "sources": [{"name": m["source"], "site": m["site"], "url": m["url"], "title": m["title"], "time": m["time"]} for m in srcs],
        })
    for m in manual.get("items", []):
        if not m.get("title") or not m.get("url"):
            continue
        when = m.get("date") or iso(now)
        sid = "m" + story_id(m["title"])
        if sid in gone or parse_iso(when) < cutoff:
            continue
        stories.append({"id": sid, "title": m["title"], "by": m.get("source") or "Overlytix",
                        "status": m.get("status") if m.get("status") in ("official", "widely-reported", "reported", "unconfirmed", "analysis") else "reported",
                        "teams": m.get("teams") or teams_in(m["title"]), "firstSeen": when, "lastUpdate": when, "publishers": 1, "manual": True,
                        "sources": [{"name": m.get("source") or "Overlytix", "site": domain(m["url"]), "url": m["url"], "title": m["title"], "time": when}]})
    stories.sort(key=lambda s: s["lastUpdate"], reverse=True)
    return stories[:MAX_STORIES]


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def main():
    offline = "--offline" in sys.argv
    now = now_utc()
    prev = load(OUT, {})
    items, feeds = [], []
    for name, url, fixture in FEEDS:
        try:
            if offline:
                if not fixture:
                    continue
                raw = open(os.path.join(FIXTURES, fixture), "rb").read()
            else:
                raw = fetch(url)
            got = parse_feed(name, raw)
            items += got
            feeds.append({"feed": name, "ok": True, "items": len(got)})
        except Exception as e:  # noqa: BLE001 - any feed failure is recorded, never fatal
            feeds.append({"feed": name, "ok": False, "error": f"{type(e).__name__}: {e}"[:200]})
    if offline and items:      # fixtures are old: judge the window from their newest item
        now = max(parse_iso(i["time"]) for i in items) + dt.timedelta(minutes=5)

    if not any(f["ok"] for f in feeds):
        if prev:               # keep the last good stories; record the error once
            if prev.get("feeds") != feeds:
                prev["feeds"] = feeds
                json.dump(prev, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("All feeds failed; kept the last good file.")
            return 0
        print("All feeds failed and there is no earlier file.")
        return 1

    sites = tuple(x.lower() for x in load(SOURCES, {}).get("sites", [])) or TRUSTED_SITES
    stories = build(items, prev.get("stories", []), load(REMOVED, {}), load(MANUAL, {}), now, sites)
    counts = {}
    for s in stories:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    same = [(s["id"], s["status"], s["publishers"], s["lastUpdate"]) for s in stories] == \
           [(s["id"], s["status"], s["publishers"], s["lastUpdate"]) for s in prev.get("stories", [])]
    health = lambda fs: [(f["feed"], f["ok"]) for f in fs or []]   # item counts change every run; they are not a change
    if same and health(prev.get("feeds")) == health(feeds):
        print("No change.")
        return 0
    out = {"generatedAt": iso(now), "windowDays": WINDOW_DAYS, "counts": counts, "feeds": feeds, "stories": stories}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(stories)} stories", counts, feeds)
    return 0


if __name__ == "__main__":
    sys.exit(main())
