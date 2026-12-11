#!/usr/bin/env python3
"""Build data/videos.json: the channel's Shorts and longer videos, newest first.

No API key and no quota: YouTube publishes a public feed of a channel's latest uploads, and a
video is a Short exactly when https://www.youtube.com/shorts/<id> answers without redirecting.
The feed only lists the latest 15 uploads, so earlier entries are kept from the previous build.

  data/videos-config.json   {"channelId": "UC...", "only": "overlytix"}   the channel to read (empty: manual list only) and,
                            because the channel also carries other subjects, the word an upload must carry to be listed
  data/videos-manual.json   {"items": [...]}         add or correct a video by hand; same fields as the output
  videos/posters/<id>.webp                           our own poster for a video, used when present

    python scripts/build_videos.py            # live
    python scripts/build_videos.py --offline  # no network: rebuild from the previous file and the manual list
"""
import argparse, datetime as dt, json, os, re, urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "videos.json")
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "media": "http://search.yahoo.com/mrss/"}
UA = "Mozilla/5.0 (compatible; OverlytixVideos/1.0; +https://github.com/PrashobhPaul/OverlytiX)"
ID = re.compile(r"^[A-Za-z0-9_-]{6,20}$")


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def parse_feed(xml_text):
    items = []
    for e in ET.fromstring(xml_text).findall("a:entry", NS):
        vid = (e.findtext("yt:videoId", "", NS) or "").strip()
        if ID.match(vid):
            title = " ".join((e.findtext("a:title", "", NS) or "").split())
            items.append({"id": vid, "title": title, "published": (e.findtext("a:published", "", NS) or "").strip(),
                          "text": title + " " + (e.findtext("media:group/media:description", "", NS) or "")})
    return items


def wanted(items, only):
    """The channel can carry other subjects. With `only` set, keep the uploads whose title or description names it."""
    key = (only or "").strip().lower()
    return [v for v in items if not key or key in v.get("text", v.get("title", "")).lower()]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def is_short(vid):
    """True when YouTube serves the video at /shorts/<id>; a normal video redirects to /watch."""
    opener = urllib.request.build_opener(NoRedirect)
    try:
        r = opener.open(urllib.request.Request(f"https://www.youtube.com/shorts/{vid}", method="HEAD", headers={"User-Agent": UA}), timeout=20)
        return r.status == 200
    except urllib.error.HTTPError as e:
        return False if 300 <= e.code < 400 else None
    except Exception:
        return None


def merge(previous, feed, manual, classify=None):
    by_id = {v["id"]: dict(v) for v in previous if ID.match(v.get("id", ""))}
    for v in feed:
        cur = by_id.setdefault(v["id"], {})
        cur.update({k: v[k] for k in ("id", "title", "published") if v.get(k)})
        if "kind" not in cur and classify:
            kind = classify(v["id"])
            if kind is not None:
                cur["kind"] = "short" if kind else "featured"
    for v in manual:
        if ID.match(v.get("id", "")):
            by_id.setdefault(v["id"], {}).update({k: v[k] for k in ("id", "title", "published", "kind", "poster", "length") if v.get(k)})
    items = []
    for v in by_id.values():
        if not v.get("title") or not v.get("published"):
            continue
        v.setdefault("kind", "featured")
        local = f"videos/posters/{v['id']}.webp"
        if "poster" not in v and os.path.isfile(os.path.join(ROOT, local)):
            v["poster"] = local
        items.append(v)
    return sorted(items, key=lambda v: v["published"], reverse=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); a = ap.parse_args()
    cfg = load(os.path.join(ROOT, "data", "videos-config.json"), {})
    manual = load(os.path.join(ROOT, "data", "videos-manual.json"), {}).get("items", [])
    prev = load(OUT, {})
    feed, feed_ok = [], None
    channel = (cfg.get("channelId") or "").strip()
    if channel and not a.offline:
        try:
            raw = urllib.request.urlopen(urllib.request.Request(
                f"https://www.youtube.com/feeds/videos.xml?channel_id={channel}", headers={"User-Agent": UA}), timeout=30).read()
            seen = parse_feed(raw)
            feed, feed_ok = wanted(seen, cfg.get("only")), True
            print(f"channel uploads in the feed: {len(seen)}, listed in the app: {len(feed)}")
        except Exception as e:
            feed_ok = False
            print("feed failed, keeping the previous list:", e)
    items = merge(prev.get("items", []), feed, manual, None if a.offline else is_short)
    if prev.get("items") == items and os.path.isfile(OUT):
        print(f"no change: {len(items)} videos"); return
    out = {"generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "channelId": channel, "feedOk": feed_ok, "items": items}
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"wrote {len(items)} videos ({sum(1 for v in items if v['kind'] == 'short')} shorts)")


if __name__ == "__main__":
    main()
