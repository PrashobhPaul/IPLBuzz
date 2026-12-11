#!/usr/bin/env python3
"""Expert talk: which auction players the expert channels are discussing, and for which team.

Reads the public upload feeds of the channels in data/experts-config.json (YouTube's own RSS; no API key) and links the
names in each video's TITLE to our auction pool, by rule (descriptions are not read: they carry links to other videos,
which put the wrong names on a clip):
  a player's full name, or a surname that only one player in the pool has (and that is not an everyday word)
  a team's name or short name (the same table the news builder uses)
When a video names one team, the players it names are "discussed for" that team.

What is kept: the video's title, channel, date and link, and the names found. Never the description, never a transcript,
never a picture, and the video itself is never fetched. What an expert says inside a video is not in its title, so the
owner can add picks by hand in data/experts-manual.json ({"picks": [{"team", "player", "channel", "id", "title", "published"}]}). A title that asks a question ("Should CSK target X?")
is a discussion, not a recommendation, so the app says "discussed", never "recommended".

Writes data/experts.json. Run by the Expert talk Action; safe to run by hand.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_news import TEAMS  # noqa: E402  (code -> (names regex, short name))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "data", "experts-config.json")
OUT = os.path.join(ROOT, "data", "experts.json")
MANUAL = os.path.join(ROOT, "data", "experts-manual.json")
AUCTION = "2027"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "media": "http://search.yahoo.com/mrss/"}
UA = "Mozilla/5.0 (compatible; OverlytixExpertTalk/1.0; +https://prashobhpaul.github.io/OverlytiX/)"
WINDOW_DAYS = 21
ABOUT = re.compile(r"\b(IPL|auction|retention|retained|released|trade)\b", re.I)
EVERYDAY = set("khan singh sharma kumar yadav patel reddy head short young little hope stone chase wood best brown green white black king "
               "marsh curran smith miller little root salt jacks livingstone".split()) - {"livingstone", "jacks", "salt", "root", "marsh", "curran", "miller", "smith"}


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def norm(s):
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower()).split())


def parse_feed(xml_text):
    out = []
    for e in ET.fromstring(xml_text).findall("a:entry", NS):
        vid = (e.findtext("yt:videoId", "", NS) or "").strip()
        title = " ".join((e.findtext("a:title", "", NS) or "").split())
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) and title:
            out.append({"id": vid, "title": title, "published": (e.findtext("a:published", "", NS) or "").strip()})
    return out


def read_feed(query):
    return parse_feed(urllib.request.urlopen(urllib.request.Request("https://www.youtube.com/feeds/videos.xml?" + query, headers={"User-Agent": UA}), timeout=30).read())


def merge_feeds(uploads, long_form, shorts):
    """One list of a channel's recent uploads from its three feeds (each holds the latest 15), with Shorts marked.
    Reading the long-video and Shorts lists separately means a burst of Shorts cannot push a video out unseen."""
    by = {}
    for e in list(uploads) + list(long_form):
        by.setdefault(e["id"], dict(e))
    for e in shorts:
        by.setdefault(e["id"], dict(e))["short"] = True
    return sorted(by.values(), key=lambda e: e["published"], reverse=True)


def pool_index(fair):
    """Names we can recognise: every player on the final auction list, by full name and, when it is his alone, by surname."""
    players = [p for p in (fair or {}).get("players", []) if p.get("inFinal") is not False]
    full, last = {}, {}
    for p in players:
        for n in filter(None, [p["name"], p.get("alsoKnownAs")]):
            full[norm(n)] = p["name"]
        last.setdefault(norm(p["name"]).split()[-1], []).append(p["name"])
    surname = {k: v[0] for k, v in last.items() if len(v) == 1 and len(k) >= 5 and k not in EVERYDAY}
    return full, surname


def link(text, full, surname):
    """(team codes, player names) found in a video's title."""
    padded = " " + norm(text) + " "
    found = [name for key, name in full.items() if " " + key + " " in padded]
    for key, name in surname.items():
        if name not in found and " " + key + " " in padded:
            found.append(name)
    teams = [code for code, (names, abbr) in TEAMS.items() if re.search(r"\b(?:%s|%s)\b" % (names, re.escape(abbr)), text, re.I)]
    return teams, sorted(set(found))


def build(feeds, fair, now, manual=(), kinds=None):
    """feeds: [(channel name, [entries])]. Returns the document written to data/experts.json."""
    full, surname = pool_index(fair)
    kinds = kinds or {}                                     # channel -> "expert" or "fan"
    cutoff, items, by_team = now - dt.timedelta(days=WINDOW_DAYS), [], {}
    for channel, entries in feeds:
        for e in entries:
            try:
                when = dt.datetime.fromisoformat(e["published"].replace("Z", "+00:00"))
            except ValueError:
                continue
            teams, players = link(e["title"], full, surname)
            if when < cutoff or not (ABOUT.search(e["title"]) or teams) or not (teams or players):
                continue
            item = {"id": e["id"], "title": e["title"], "channel": channel, "published": e["published"],
                    "url": "https://www.youtube.com/watch?v=" + e["id"], "teams": teams, "players": players, "kind": kinds.get(channel, "expert"), "short": bool(e.get("short"))}
            items.append(item)
            if len(teams) == 1:
                for p in players:
                    by_team.setdefault(teams[0], {}).setdefault(p, []).append({"channel": channel, "kind": kinds.get(channel, "expert"), "id": e["id"], "title": e["title"], "published": e["published"], "short": bool(e.get("short"))})
    for m in manual:                                        # the owner's own notes from watching a video
        if m.get("team") in TEAMS and m.get("player") and m.get("channel"):
            by_team.setdefault(m["team"], {}).setdefault(m["player"], []).append(
                {"channel": m["channel"], "kind": kinds.get(m["channel"], m.get("kind", "expert")), "id": m.get("id", ""), "title": m.get("title", ""), "published": m.get("published", ""), "curated": True})
    items.sort(key=lambda i: i["published"], reverse=True)
    teams_out = {code: [{"player": p, "by": sorted(v, key=lambda b: b["published"], reverse=True)}
                        for p, v in sorted(named.items(), key=lambda kv: (-len({b["channel"] for b in kv[1]}), kv[0]))]
                 for code, named in sorted(by_team.items())}
    return {"generatedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "season": AUCTION, "windowDays": WINDOW_DAYS,
            "note": "Players named in the titles of expert channels' videos, and the owner's notes. Discussed, not recommended.",
            "items": items[:80], "teams": teams_out}


def main():
    cfg, now, feeds, health = load(CONFIG, {}), dt.datetime.now(dt.timezone.utc), [], []
    for ch in cfg.get("channels", []):
        try:
            cid, extra = ch["channelId"], []
            uploads = read_feed("channel_id=" + cid)
            for prefix in ("UULF", "UUSH"):                  # YouTube's own lists of a channel's long videos and of its Shorts
                try:
                    extra.append(read_feed("playlist_id=" + prefix + cid[2:]))
                except Exception:
                    extra.append([])                         # the uploads feed above still covers the channel
            entries = merge_feeds(uploads, extra[0], extra[1])
            feeds.append((ch["name"], entries)); health.append({"channel": ch["name"], "ok": True, "uploads": len(entries)})
        except Exception as e:                               # one channel failing must not empty the file
            health.append({"channel": ch["name"], "ok": False, "error": str(e)[:120]})
    prev = load(OUT, {})
    if not any(h["ok"] for h in health) and prev.get("items"):
        print("no channel could be read; keeping the stored file"); return
    doc = build(feeds, load(os.path.join(ROOT, "data", "auction", f"fair-{AUCTION}.json"), {}), now, load(MANUAL, {}).get("picks", []),
                {ch["name"]: ch.get("kind", "expert") for ch in cfg.get("channels", [])})
    doc["channels"] = health
    same = {k: v for k, v in doc.items() if k != "generatedAt"} == {k: v for k, v in prev.items() if k != "generatedAt"}
    if not same:
        json.dump(doc, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{'no change' if same else 'updated'}: {len(doc['items'])} videos, {sum(len(v) for v in doc['teams'].values())} team-player links")


if __name__ == "__main__":
    main()
