import datetime as dt
import json
import unittest

import build_expert_talk as X

NOW = dt.datetime(2026, 12, 10, 0, 0, tzinfo=dt.timezone.utc)
FAIR = {"players": [{"name": "Ben Stokes"}, {"name": "Trent Boult"}, {"name": "Shahrukh Khan"}, {"name": "Rashid Khan"}, {"name": "Tim Southee", "inFinal": False}]}


def feed(*rows):
    body = "".join(f"<entry><yt:videoId>{i}</yt:videoId><title>{t}</title><published>{d}T10:00:00+00:00</published>"
                   f"<media:group><media:description>SECRET-DESCRIPTION Shahrukh Khan to Mumbai Indians</media:description></media:group></entry>" for i, t, d in rows)
    return ('<?xml version="1.0"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" '
            'xmlns="http://www.w3.org/2005/Atom">' + body + "</feed>")


class ExpertTalk(unittest.TestCase):
    def build(self, *rows, manual=()):
        return X.build([("R Ashwin", X.parse_feed(feed(*rows)))], FAIR, NOW, manual)

    def test_names_in_a_title_are_linked_to_the_team_it_names(self):
        d = self.build(("AAAAAAAAAA1", "Should CSK Target Ben Stokes? Who Will Land Trent Boult? | CSK&apos;s Probable Bids", "2026-12-08"))
        self.assertEqual([x["player"] for x in d["teams"]["CSK"]], ["Ben Stokes", "Trent Boult"])
        self.assertEqual(d["teams"]["CSK"][0]["by"][0]["channel"], "R Ashwin")

    def test_short_team_names_and_surnames_work(self):
        d = self.build(("BBBBBBBBBB2", "RCB WILL GO ALL OUT FOR BOULT! #iplauction", "2026-12-09"))
        self.assertEqual([x["player"] for x in d["teams"]["RCB"]], ["Trent Boult"])

    def test_what_is_left_out(self):
        d = self.build(("CCCCCCCCCC3", "PDOGG EXPLAINS NEW ZEALAND&apos;S DECLARATION GAMBLE! #indvsnz", "2026-12-09"),   # not about the league or a team
                       ("DDDDDDDDDD4", "IPL auction: will Khan go big? And Southee?", "2026-12-09"),                # a shared surname; a player not in the auction
                       ("EEEEEEEEEE5", "Should CSK Target Ben Stokes?", "2026-11-01"))                              # too old
        self.assertEqual((d["items"], d["teams"]), ([], {}))

    def test_the_description_is_never_read_or_stored(self):
        d = self.build(("AAAAAAAAAA1", "IPL 2027: Who can CSK buy at the auction?", "2026-12-08"))
        self.assertEqual(d["items"][0]["players"], [])                       # the description named a player and another team
        self.assertEqual(d["items"][0]["teams"], ["CSK"])
        self.assertNotIn("SECRET", json.dumps(d))

    def test_shorts_are_followed_and_marked(self):
        rows = X.parse_feed(feed(("AAAAAAAAAA1", "IPL 2027: Who can CSK buy at the auction?", "2026-12-08")))
        shorts = X.parse_feed(feed(("BBBBBBBBBB2", "RCB WILL GO ALL OUT FOR TRENT BOULT! #iplauction", "2026-12-09")))
        merged = X.merge_feeds(rows, rows, shorts + rows[:0])
        self.assertEqual([(e["id"], bool(e.get("short"))) for e in merged], [("BBBBBBBBBB2", True), ("AAAAAAAAAA1", False)])
        d = X.build([("R Ashwin", merged)], FAIR, NOW)
        self.assertEqual([(i["id"], i["short"]) for i in d["items"]], [("BBBBBBBBBB2", True), ("AAAAAAAAAA1", False)])
        self.assertTrue(d["teams"]["RCB"][0]["by"][0]["short"])

    def test_the_owners_notes_are_added(self):
        d = self.build(manual=[{"team": "SRH", "player": "Trent Boult", "channel": "Cricbuzz", "id": "FCApCXh39Ng", "title": "Who can SRH buy?", "published": "2026-12-08"}])
        self.assertTrue(d["teams"]["SRH"][0]["by"][0]["curated"])


if __name__ == "__main__":
    unittest.main()
