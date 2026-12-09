import os, sys, unittest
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


if __name__ == "__main__":
    unittest.main()
