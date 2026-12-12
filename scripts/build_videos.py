#!/usr/bin/env python3
"""Build data/videos.json: the Overlytix Shorts and longer videos, newest first.

The source is the channel's OverlytiX playlist (owner, 12 Dec 2026): what is in the playlist is what the app
shows. No API key and no quota. The job reads the playlist's public page for its members, and each new
member's public page for its title, publish date and visibility.

A video is listed once it is in the playlist AND public. Unlisted videos and private ones (a release scheduled
for later) wait until they go public, so the app follows the channel's release plan, and their ids are never
written to the public file. "Public" is read from the channel's own Shorts and Videos tabs, which list public
uploads only: YouTube answers a GitHub runner's request for a public video's page with a sign-in check (seen 12 Dec
2026), so the video's page gives its title and date when it can, and the time it was first seen public when not. A video taken out of the playlist leaves the app on the next run. When the playlist
cannot be read, the previous list is kept as it is.

Posters: our own videos/posters/<id>.webp when present, else the video's own YouTube thumbnail, copied once into
videos/posters/<id>.webp (360 px wide WebP), so the app still loads nothing from YouTube until a video is tapped.

YouTube's RSS feeds answered 503 to GitHub's runners on 12 Dec 2026, so they are only a fallback, used when no
playlist is set: the channel feed, filtered by the word in `only`.

  data/videos-config.json   {"channelId": "UC...", "playlist": "OverlytiX", "playlistId": "PL...", "only": "overlytix"}
                            playlistId may be left empty: the playlist is then found by its name on the channel
  data/videos-manual.json   {"items": [...]}   add or correct a video by hand; same fields as the output

    python scripts/build_videos.py                     # live
    python scripts/build_videos.py --offline           # no network: rebuild from the previous file and the manual list
    python scripts/build_videos.py --include-unlisted --dry-run   # check: list Unlisted members too, write nothing
"""
import argparse, datetime as dt, io, json, os, re, time, urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "videos.json")
POSTERS = os.path.join(ROOT, "videos", "posters")
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "media": "http://search.yahoo.com/mrss/"}
UA = "Mozilla/5.0 (compatible; OverlytixVideos/1.0; +https://github.com/PrashobhPaul/OverlytiX)"
ID = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
PLAYLIST_ID = re.compile(r"^(PL|OL|UU|FL)[A-Za-z0-9_-]{10,60}$")
POSTER_WIDTH = 360


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def fetch(url, tries=3, binary=False):
    """GET with a short retry: YouTube answers 503 now and then."""
    last = None
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en"})
            raw = urllib.request.urlopen(req, timeout=30).read()
            return raw if binary else raw.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001 - any failure is retried, then reported by the caller
            last = e
            time.sleep(4 * (n + 1))
    raise last


# ---------------------------------------------------------------------------------------------- page parsing

def _json_after(html, name):
    """The object assigned to `var <name> = {...};` in a YouTube page, or None."""
    m = re.search(r"var " + re.escape(name) + r"\s*=\s*\{", html)
    if not m:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(html, m.end() - 1)
        return obj
    except ValueError:
        return None


def _text(t):
    if isinstance(t, str):
        return t
    if isinstance(t, dict):
        if "simpleText" in t:
            return t["simpleText"]
        if "runs" in t:
            return "".join(r.get("text", "") for r in t["runs"])
        if "content" in t:
            return t["content"]
    return ""


def _walk(o, fn):
    if isinstance(o, dict):
        fn(o)
        for v in o.values():
            _walk(v, fn)
    elif isinstance(o, list):
        for v in o:
            _walk(v, fn)


def clean_title(title):
    """Titles as the app shows them: one space between words, hashtags dropped."""
    return " ".join(w for w in (title or "").split() if not w.startswith("#")).strip(" -|·")


def find_playlist(channel_html, name):
    """The id of the channel's playlist called `name` (case ignored), from the channel's playlists page."""
    data, want, found = _json_after(channel_html, "ytInitialData"), (name or "").strip().lower(), []
    if not data or not want:
        return None

    def fn(o):
        lv = o.get("lockupViewModel")
        if isinstance(lv, dict) and lv.get("contentType") == "LOCKUP_CONTENT_TYPE_PLAYLIST":
            title = _text(lv.get("metadata", {}).get("lockupMetadataViewModel", {}).get("title", {}))
            found.append((title, lv.get("contentId")))
        for k in ("gridPlaylistRenderer", "playlistRenderer"):
            if isinstance(o.get(k), dict):
                found.append((_text(o[k].get("title")), o[k].get("playlistId")))
    _walk(data, fn)
    for title, pid in found:
        if title.strip().lower() == want and PLAYLIST_ID.match(pid or ""):
            return pid
    return None


def playlist_members(html):
    """Members the public sees, in playlist order: [{id, title, kind}], how many are hidden, and whether the
    page was cut short (more than one page of videos). None when the page holds no playlist data."""
    data = _json_after(html, "ytInitialData")
    if not data or "contents" not in data:
        return None
    members, seen, state = [], set(), {"more": False}

    def add(vid, title, kind):
        if ID.match(vid or "") and vid not in seen:
            seen.add(vid)
            members.append({"id": vid, "title": clean_title(title), "kind": kind})

    def fn(o):
        s = o.get("shortsLockupViewModel")
        if isinstance(s, dict):
            ep = s.get("onTap", {}).get("innertubeCommand", {}).get("reelWatchEndpoint", {})
            title = _text(s.get("overlayMetadata", {}).get("primaryText", {})) or (s.get("accessibilityText") or "").split(",")[0]
            add(ep.get("videoId"), title, "short")
        r = o.get("playlistVideoRenderer")
        if isinstance(r, dict):
            add(r.get("videoId"), _text(r.get("title")), None)
        lv = o.get("lockupViewModel")
        if isinstance(lv, dict) and lv.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO":
            add(lv.get("contentId"), _text(lv.get("metadata", {}).get("lockupMetadataViewModel", {}).get("title", {})), None)
        if "continuationItemRenderer" in o:
            state["more"] = True
    _walk(data.get("contents"), fn)
    hidden = 0
    for a in data.get("alerts") or []:
        m = re.search(r"(\d+)\s+unavailable", _text((a.get("alertWithButtonRenderer") or a.get("alertRenderer") or {}).get("text")))
        if m:
            hidden += int(m.group(1))
    return {"members": members, "hidden": hidden, "more": state["more"]}


def public_ids(html):
    """The video ids on a channel's Shorts or Videos tab: public uploads only, since Unlisted and private videos never
    appear there. None when the page holds no channel data."""
    data = _json_after(html, "ytInitialData")
    if not data or "contents" not in data:
        return None
    ids = set()

    def fn(o):
        s = o.get("shortsLockupViewModel")
        if isinstance(s, dict):
            ids.add(s.get("onTap", {}).get("innertubeCommand", {}).get("reelWatchEndpoint", {}).get("videoId"))
        for k in ("reelItemRenderer", "videoRenderer", "gridVideoRenderer"):
            if isinstance(o.get(k), dict):
                ids.add(o[k].get("videoId"))
        lv = o.get("lockupViewModel")
        if isinstance(lv, dict) and lv.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO":
            ids.add(lv.get("contentId"))
    _walk(data.get("contents"), fn)
    return {i for i in ids if ID.match(i or "")}


def utc_iso(stamp):
    """YouTube's publish stamp (any offset) as UTC ISO text, so the list sorts correctly as text."""
    try:
        t = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat()


def video_details(html):
    """Title, publish time and visibility from a video's public page. public is True only for a public video;
    Unlisted, private or unreadable pages give False."""
    p = _json_after(html, "ytInitialPlayerResponse") or {}
    mf = p.get("microformat", {}).get("playerMicroformatRenderer", {})
    vd = p.get("videoDetails", {})
    status = p.get("playabilityStatus", {}).get("status")
    if not mf or status == "LOGIN_REQUIRED" or vd.get("isPrivate"):
        return {"public": False}
    out = {"public": mf.get("isUnlisted") is False,
           "title": clean_title(vd.get("title") or _text(mf.get("title"))),
           "published": utc_iso(mf.get("publishDate") or mf.get("uploadDate") or "")}
    if str(vd.get("lengthSeconds", "")).isdigit():
        out["length"] = int(vd["lengthSeconds"])
    return out


# ------------------------------------------------------------------------------------------- RSS (fallback)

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


# ------------------------------------------------------------------------------------------------ the list

def merge(previous, feed, manual, classify=None):
    by_id = {v["id"]: dict(v) for v in previous if ID.match(v.get("id", ""))}
    for v in feed:
        cur = by_id.setdefault(v["id"], {})
        cur.update({k: v[k] for k in ("id", "title", "published", "kind", "length") if v.get(k)})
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


def from_playlist(previous, page, details_of, include_unlisted=False, public=None, now=None):
    """The listed videos from a read of the playlist page. previous: the last list (its public videos are not
    looked up again). details_of(id) -> video_details(...) for a member not yet known as public. public: the ids on
    the channel's public tabs (None when they could not be read: the video page's own visibility decides). A public
    video whose page gave no date is dated now, the first time it was seen public."""
    now = now or dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    known = {v["id"]: v for v in previous if ID.match(v.get("id", ""))}
    listed, waiting = [], 0
    for m in page["members"]:
        old = known.get(m["id"])
        if old and old.get("published") and old.get("title"):
            listed.append({"id": m["id"], "title": old["title"], "published": old["published"],
                           "kind": old.get("kind") or m["kind"], **({"length": old["length"]} if old.get("length") else {})})
            continue
        d = details_of(m["id"]) or {"public": False}
        is_public = (m["id"] in public) if public is not None else d.get("public")
        if not (is_public or include_unlisted) or not (d.get("published") or is_public):
            waiting += 1
            continue
        item = {"id": m["id"], "title": d.get("title") or m["title"], "published": d.get("published") or now}
        if m["kind"]:
            item["kind"] = m["kind"]
        if d.get("length"):
            item["length"] = d["length"]
        listed.append(item)
    return listed, waiting


def only_members(previous, page):
    """A video taken out of the playlist leaves the app (the manual list is applied after this)."""
    ids = {m["id"] for m in page["members"]}
    return [v for v in previous if v.get("id") in ids]


def poster_from_youtube(vid, kind, save_dir=POSTERS):
    """Copy the video's own YouTube thumbnail once, as a small WebP. Returns the app path, or None."""
    path = os.path.join(save_dir, f"{vid}.webp")
    if os.path.isfile(path):
        return f"videos/posters/{vid}.webp"
    try:
        from PIL import Image
    except ImportError:
        print("Pillow is not installed: no poster for", vid)
        return None
    names = ["oardefault.jpg", "frame0.jpg"] if kind == "short" else ["maxresdefault.jpg", "hqdefault.jpg"]
    for name in names:
        try:
            raw = fetch(f"https://i.ytimg.com/vi/{vid}/{name}", tries=2, binary=True)
            img = Image.open(io.BytesIO(raw)).convert("RGB")
        except Exception:  # noqa: BLE001 - try the next size
            continue
        if img.width < 120:
            continue
        img = img.resize((POSTER_WIDTH, round(img.height * POSTER_WIDTH / img.width)), Image.LANCZOS)
        os.makedirs(save_dir, exist_ok=True)
        img.save(path, "WEBP", quality=72, method=6)
        return f"videos/posters/{vid}.webp"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--include-unlisted", action="store_true", help="for checks only: list Unlisted members too")
    ap.add_argument("--dry-run", action="store_true", help="print the list, write nothing")
    a = ap.parse_args()
    cfg = load(os.path.join(ROOT, "data", "videos-config.json"), {})
    manual = load(os.path.join(ROOT, "data", "videos-manual.json"), {}).get("items", [])
    prev = load(OUT, {})
    previous = prev.get("items", [])
    channel = (cfg.get("channelId") or "").strip()
    playlist_id = (cfg.get("playlistId") or prev.get("playlistId") or "").strip()
    out = {"channelId": channel}
    feed, feed_ok, classify = [], None, None if a.offline else is_short

    if a.offline:
        pass
    elif cfg.get("playlist") or playlist_id:
        out["source"] = "playlist"
        try:
            if not PLAYLIST_ID.match(playlist_id):
                playlist_id = find_playlist(fetch(f"https://www.youtube.com/channel/{channel}/playlists"), cfg.get("playlist")) or ""
                print("playlist found by name:", playlist_id or "not found")
            page = playlist_members(fetch(f"https://www.youtube.com/playlist?list={playlist_id}")) if playlist_id else None
            if page is None:
                raise ValueError("the playlist page held no playlist data")

            def details_of(vid):
                try:
                    return video_details(fetch(f"https://www.youtube.com/watch?v={vid}"))
                except Exception as e:  # noqa: BLE001 - this one waits for the next run
                    print("could not read", vid, e)
                    return None
            public = None
            for tab in ("shorts", "videos"):
                try:
                    ids = public_ids(fetch(f"https://www.youtube.com/channel/{channel}/{tab}"))
                except Exception as e:  # noqa: BLE001 - the video pages decide instead
                    print(f"channel {tab} tab could not be read:", e); ids = None
                if ids is not None:
                    public = (public or set()) | ids
            print("public uploads on the channel's tabs:", "unread" if public is None else len(public))
            feed, waiting = from_playlist(previous, page, details_of, a.include_unlisted, public)
            previous = only_members(previous, page)
            feed_ok = True
            out["playlistId"] = playlist_id
            print(f"playlist {playlist_id}: {len(page['members'])} visible, {page['hidden']} private, "
                  f"listed {len(feed)}, waiting to go public {waiting}" + (" (more than one page: only the first is read)" if page["more"] else ""))
        except Exception as e:  # noqa: BLE001 - keep the previous list as it is
            feed_ok = False
            out["playlistId"] = playlist_id
            print("playlist could not be read, keeping the previous list:", e)
    elif channel:
        try:
            seen = parse_feed(fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel}"))
            feed, feed_ok = wanted(seen, cfg.get("only")), True
            print(f"channel uploads in the feed: {len(seen)}, listed in the app: {len(feed)}")
        except Exception as e:  # noqa: BLE001
            feed_ok = False
            print("feed failed, keeping the previous list:", e)

    items = merge(previous, feed, manual, classify)
    if not a.offline and not a.dry_run:
        for v in items:
            if "poster" not in v:
                p = poster_from_youtube(v["id"], v.get("kind"))
                if p:
                    v["poster"] = p
    if a.dry_run:
        print(json.dumps(items, indent=1, ensure_ascii=False))
        return
    if prev.get("items") == items and os.path.isfile(OUT) and {k: prev.get(k) for k in out} == out:
        print(f"no change: {len(items)} videos"); return
    out.update({"generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "feedOk": feed_ok, "items": items})
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"wrote {len(items)} videos ({sum(1 for v in items if v['kind'] == 'short')} shorts)")


if __name__ == "__main__":
    main()
