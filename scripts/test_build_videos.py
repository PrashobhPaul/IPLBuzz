import json, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_videos as V

FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
 <entry><id>yt:video:AAAAAAAAAAA</id><yt:videoId>AAAAAAAAAAA</yt:videoId><title>Who has the most money?  #shorts</title><published>2026-12-10T10:00:00+00:00</published></entry>
 <entry><id>yt:video:BBBBBBBBBBB</id><yt:videoId>BBBBBBBBBBB</yt:videoId><title>Auction value explained</title><published>2026-12-09T10:00:00+00:00</published></entry>
 <entry><yt:videoId>bad id!</yt:videoId><title>x</title><published>2026-12-01T00:00:00+00:00</published></entry>
</feed>"""


class Videos(unittest.TestCase):
    def test_feed_is_parsed_and_bad_ids_dropped(self):
        items = V.parse_feed(FEED)
        self.assertEqual([v["id"] for v in items], ["AAAAAAAAAAA", "BBBBBBBBBBB"])
        self.assertEqual(items[0]["title"], "Who has the most money? #shorts")

    def test_only_videos_that_name_the_app_are_listed(self):
        # The channel also carries data-science videos; the cricket app must list only its own.
        feed = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
 <entry><yt:videoId>AAAAAAAAAA1</yt:videoId><title>IPL 2027 auction: who has the most money?</title><published>2026-12-10T10:00:00+00:00</published>
  <media:group><media:description>Purse left, team by team. Independent analysis by Overlytix. App: https://prashobhpaul.github.io/OverlytiX/</media:description></media:group></entry>
 <entry><yt:videoId>BBBBBBBBBB2</yt:videoId><title>Gradient boosting explained</title><published>2026-12-09T10:00:00+00:00</published>
  <media:group><media:description>A data science tutorial.</media:description></media:group></entry>
 <entry><yt:videoId>CCCCCCCCCC3</yt:videoId><title>Overlytix: top run-scorers of 2026</title><published>2026-12-08T10:00:00+00:00</published></entry>
</feed>"""
        items = V.parse_feed(feed)
        self.assertEqual([v["id"] for v in V.wanted(items, "overlytix")], ["AAAAAAAAAA1", "CCCCCCCCCC3"])
        self.assertEqual(len(V.wanted(items, "")), 3)
        self.assertNotIn("text", V.merge([], V.wanted(items, "overlytix"), [], classify=lambda vid: True)[0])

    def test_newest_first_and_kinds(self):
        out = V.merge([], V.parse_feed(FEED), [], classify=lambda vid: vid.startswith("A"))
        self.assertEqual([(v["id"][0], v["kind"]) for v in out], [("A", "short"), ("B", "featured")])

    def test_earlier_videos_are_kept_when_they_leave_the_feed(self):
        prev = [{"id": "CCCCCCCCCCC", "title": "Old one", "published": "2026-11-01T00:00:00+00:00", "kind": "featured"}]
        out = V.merge(prev, V.parse_feed(FEED), [], classify=lambda vid: False)
        self.assertEqual(out[-1]["id"], "CCCCCCCCCCC")
        self.assertEqual(len(out), 3)

    def test_manual_list_adds_and_corrects(self):
        manual = [{"id": "BBBBBBBBBBB", "kind": "short"}, {"id": "DDDDDDDDDDD", "title": "By hand", "published": "2026-12-11T00:00:00+00:00", "kind": "short"}]
        out = V.merge([], V.parse_feed(FEED), manual, classify=lambda vid: False)
        self.assertEqual(out[0]["id"], "DDDDDDDDDDD")
        self.assertEqual({v["id"]: v["kind"] for v in out}["BBBBBBBBBBB"], "short")

    def test_a_kind_already_known_is_not_looked_up_again(self):
        prev = [{"id": "AAAAAAAAAAA", "title": "t", "published": "2026-12-10T10:00:00+00:00", "kind": "short"}]
        calls = []
        V.merge(prev, V.parse_feed(FEED), [], classify=lambda vid: calls.append(vid) or False)
        self.assertEqual(calls, ["BBBBBBBBBBB"])


FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures", "videos")
PLAYLIST = "PLeT46Z_hmRTcZQV8bheduhlNOVP2CZBS3"


def fixture(name):
    return open(os.path.join(FIX, name), encoding="utf-8").read()


class Playlist(unittest.TestCase):
    """Real pages read from YouTube by a GitHub runner on 12 Dec 2026 (tests/fixtures/videos). Opaque tokens and
    links were dropped and the Unlisted videos' ids replaced (AAAAAAAAAA1..3), so nothing unreleased can be found."""

    def test_the_playlist_is_found_by_its_name(self):
        page = fixture("channel-playlists.html")
        self.assertEqual(V.find_playlist(page, "OverlytiX"), PLAYLIST)
        self.assertEqual(V.find_playlist(page, "overlytix"), PLAYLIST)
        self.assertIsNone(V.find_playlist(page, "Cricket"))

    def test_members_are_read_from_the_real_page(self):
        page = V.playlist_members(fixture("playlist.html"))
        self.assertEqual([m["id"] for m in page["members"]], ["AAAAAAAAAA1", "AAAAAAAAAA2", "AAAAAAAAAA3"])
        self.assertEqual({m["kind"] for m in page["members"]}, {"short"})
        self.assertEqual(page["members"][0]["title"], "GG vs IPL Teams")   # hashtags are not part of the title
        self.assertEqual(page["hidden"], 2)                                # the two private, scheduled Shorts
        self.assertFalse(page["more"])

    def test_a_page_without_playlist_data_is_a_failed_read(self):
        self.assertIsNone(V.playlist_members("<html><body>Before you continue to YouTube</body></html>"))

    def test_unlisted_and_private_videos_are_not_public(self):
        d = V.video_details(fixture("watch-unlisted.html"))
        self.assertFalse(d["public"])
        self.assertEqual(d["published"], "2026-12-11T19:27:39+00:00")       # YouTube's Pacific time, as UTC
        self.assertEqual((d["title"], d["length"]), ("GG vs IPL Teams", 48))
        self.assertEqual(V.video_details(fixture("watch-private.html")), {"public": False})

    def test_a_public_video_is_public(self):
        d = V.video_details(fixture("watch-unlisted.html").replace('"isUnlisted":true', '"isUnlisted":false'))
        self.assertTrue(d["public"])

    def details(self, public=(), unlisted=()):
        def of(vid):
            if vid in public or vid in unlisted:
                return {"public": vid in public, "title": "Video " + vid[-1], "published": f"2026-12-1{vid[-1]}T07:30:00+00:00", "length": 48}
            return {"public": False}
        return of

    def test_only_public_members_are_listed(self):
        page = V.playlist_members(fixture("playlist.html"))
        listed, waiting = V.from_playlist([], page, self.details(public={"AAAAAAAAAA1"}, unlisted={"AAAAAAAAAA2"}))
        self.assertEqual([v["id"] for v in listed], ["AAAAAAAAAA1"])
        self.assertEqual(listed[0]["kind"], "short")
        self.assertEqual(waiting, 2)
        listed, _ = V.from_playlist([], page, self.details(public={"AAAAAAAAAA1"}, unlisted={"AAAAAAAAAA2"}), include_unlisted=True)
        self.assertEqual([v["id"] for v in listed], ["AAAAAAAAAA1", "AAAAAAAAAA2"])

    def test_waiting_videos_never_reach_the_public_file(self):
        page = V.playlist_members(fixture("playlist.html"))
        listed, _ = V.from_playlist([], page, self.details(public={"AAAAAAAAAA3"}, unlisted={"AAAAAAAAAA1"}))
        out = json.dumps(V.merge([], listed, [], classify=None))
        self.assertIn("AAAAAAAAAA3", out)
        self.assertNotIn("AAAAAAAAAA1", out)
        self.assertNotIn("AAAAAAAAAA2", out)

    def test_the_channel_shorts_tab_lists_only_public_uploads(self):
        # The real Shorts tab on 12 Dec 2026, 18:03 IST: the two Shorts that went public at 17:00 IST, none of the Unlisted.
        self.assertEqual(V.public_ids(fixture("channel-shorts.html")), {"e1fGhNnFfd0", "OBwXbAyQDYM"})
        self.assertIsNone(V.public_ids("<html>Before you continue to YouTube</html>"))

    def test_the_channel_tabs_decide_who_is_public_when_video_pages_are_walled(self):
        # A GitHub runner gets a sign-in check for a public video's page (12 Dec 2026): no date, no visibility.
        page = V.playlist_members(fixture("playlist.html"))
        walled = lambda vid: {"public": False}
        listed, waiting = V.from_playlist([], page, walled, public={"AAAAAAAAAA2"}, now="2026-12-12T12:30:00+00:00")
        self.assertEqual([(v["id"], v["published"], v["title"]) for v in listed], [("AAAAAAAAAA2", "2026-12-12T12:30:00+00:00", page["members"][1]["title"])])
        self.assertEqual(waiting, 2)
        listed, _ = V.from_playlist([], page, self.details(unlisted={"AAAAAAAAAA1"}), public=set())   # Unlisted stays out
        self.assertEqual(listed, [])

    def test_a_video_already_listed_is_not_looked_up_again(self):
        page = V.playlist_members(fixture("playlist.html"))
        prev = [{"id": "AAAAAAAAAA1", "title": "Known", "published": "2026-12-13T07:30:00+00:00", "kind": "short"}]
        calls = []
        listed, _ = V.from_playlist(prev, page, lambda vid: calls.append(vid) or {"public": False})
        self.assertEqual(calls, ["AAAAAAAAAA2", "AAAAAAAAAA3"])
        self.assertEqual(listed[0]["title"], "Known")

    def test_a_video_taken_out_of_the_playlist_leaves_the_app(self):
        page = V.playlist_members(fixture("playlist.html"))
        prev = [{"id": "AAAAAAAAAA1", "title": "In", "published": "2026-12-13T07:30:00+00:00", "kind": "short"},
                {"id": "ZZZZZZZZZZ9", "title": "Out", "published": "2026-12-12T07:30:00+00:00", "kind": "short"}]
        self.assertEqual([v["id"] for v in V.only_members(prev, page)], ["AAAAAAAAAA1"])

    def test_poster_is_copied_once_as_a_small_webp(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        import io, tempfile
        buf = io.BytesIO(); Image.new("RGB", (1080, 1920), (20, 40, 110)).save(buf, "JPEG")
        calls, real = [], V.fetch
        V.fetch = lambda url, tries=3, binary=False: calls.append(url) or buf.getvalue()
        try:
            with tempfile.TemporaryDirectory() as d:
                self.assertEqual(V.poster_from_youtube("AAAAAAAAAA1", "short", d), "videos/posters/AAAAAAAAAA1.webp")
                self.assertEqual(Image.open(os.path.join(d, "AAAAAAAAAA1.webp")).size, (360, 640))
                V.poster_from_youtube("AAAAAAAAAA1", "short", d)
        finally:
            V.fetch = real
        self.assertEqual(calls, ["https://i.ytimg.com/vi/AAAAAAAAAA1/oardefault.jpg"])


if __name__ == "__main__":
    unittest.main()
