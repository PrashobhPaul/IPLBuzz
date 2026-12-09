#!/usr/bin/env python3
"""Tests for scripts/build_news.py. Run: python scripts/test_build_news.py

Uses real feed samples captured on 8 Dec 2026 (tests/fixtures/news/) plus small hand-made items."""
import datetime as dt
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_news as N  # noqa: E402

FX = os.path.join(ROOT, "tests", "fixtures", "news")
NOW = dt.datetime(2026, 12, 8, 10, 0, tzinfo=dt.timezone.utc)


def item(title, source="Example Times", site="example.com", hours_ago=1.0):
    return {"title": title, "source": source, "site": site, "url": "https://example.com/" + str(abs(hash((title, source)))),
            "time": N.iso(NOW - dt.timedelta(hours=hours_ago))}


def real_items():
    out = []
    for name, fixture in (("google-ipl", "google-ipl.xml"), ("cricinfo", "cricinfo.xml")):
        out += N.parse_feed(name, open(os.path.join(FX, fixture), "rb").read())
    return out


def build(items, previous=(), removed=None, manual=None):
    return N.build(items, list(previous), removed or {}, manual or {}, NOW)


def find(stories, phrase):
    return [s for s in stories if any(phrase.lower() in x["title"].lower() for x in s["sources"])]


class Parse(unittest.TestCase):
    def test_google_feed(self):
        items = N.parse_feed("google-ipl", open(os.path.join(FX, "google-ipl.xml"), "rb").read())
        self.assertEqual(len(items), 100)
        for it in items:
            self.assertTrue(it["title"] and it["source"] and it["url"].startswith("https://"))
            self.assertFalse(it["title"].endswith(" - " + it["source"]), it["title"])   # publisher suffix removed
            self.assertNotIn("\n", it["title"])

    def test_cricinfo_feed(self):
        items = N.parse_feed("cricinfo", open(os.path.join(FX, "cricinfo.xml"), "rb").read())
        self.assertGreater(len(items), 50)
        self.assertTrue(all(it["source"] == "ESPNcricinfo" for it in items))


class Filters(unittest.TestCase):
    def test_old_articles_redated_by_the_feed_are_dropped(self):
        when = "2026-12-07T04:00:00Z"
        for t in ("Is BCCI immune to coronavirus impact, even if IPL gets cancelled?",
                  "Which states have the most players in the IPL 2026 auction shortlist?",
                  "IPL 2025: Full list of retained players"):
            self.assertFalse(N.relevant({"title": t, "time": when}), t)
        for t in ("IPL 2027 auction: 282 players set to go under the hammer",
                  "Krunal Pandya on RCB winning IPL 2026 and what comes next",
                  "From 2008 To 2026: IPLs Most Expensive Auction Buys Every Year"):
            self.assertTrue(N.relevant({"title": t, "time": when}), t)

    def test_spam_and_gossip_dropped(self):
        for t in ("IPL 2027 Dream11 prediction and fantasy tips", "IPL final live streaming: where to watch",
                  "Abid Mushtaq Videos - IPL", "IPL star's net worth and luxury cars", "IPL betting odds for the auction",
                  "Happy birthday Ravindra Jadeja: A look at IPL salary", "Yashasvi Jaiswal Auction Price & Team - IPL 2025",
                  "Rajasthan Royals Squad - Auction Tracker IPL 2027"):
            self.assertFalse(N.relevant(item(t)), t)

    def test_cricket_only_feed_item_dropped(self):
        self.assertFalse(N.relevant(item("Rocchiccioli to debut in Perth; Boland picked over Hazlewood")))

    def test_ipl_items_kept(self):
        for t in ("BCCI clears PBKS-GT trade involving Shedge and Brar", "Punjab Kings name new head coach",
                  "IPL 2027 auction: 282 players set to go under the hammer"):
            self.assertTrue(N.relevant(item(t)), t)

    def test_team_tags(self):
        self.assertEqual(set(N.teams_in("BCCI clears PBKS-GT trade involving Shedge and Brar")), {"PBKS", "GT"})
        self.assertEqual(N.teams_in("Sunrisers Hyderabad sign a new bowling coach"), ["SRH"])
        self.assertEqual(N.teams_in("Miami weather delays the game"), [])          # 'MI' must be a whole word
        self.assertEqual(N.teams_in("Indian board to meet on Monday"), [])


class Labels(unittest.TestCase):
    def test_official(self):
        st = build([item("IPL 2027 player auction list announced", "IPL", "iplt20.com"),
                    item("IPL 2027 player auction list announced by BCCI", "Example Times")])
        self.assertEqual(st[0]["status"], "official")
        self.assertEqual(st[0]["by"], "IPL")

    def test_unconfirmed_wording(self):
        for t in ("Punjab Kings set to sign new head coach", "Is Rinku Singh leaving Kolkata Knight Riders?",
                  "Mumbai Indians in talks with overseas pacer, say sources", "Royal Challengers likely to release opener"):
            self.assertEqual(build([item(t)])[0]["status"], "unconfirmed", t)

    def test_reported_and_widely_reported(self):
        one = build([item("Punjab Kings name Ricky Ponting head coach")])
        self.assertEqual(one[0]["status"], "reported")
        three = build([item("Punjab Kings name Ricky Ponting head coach", "A"),
                       item("Ricky Ponting named Punjab Kings head coach", "B"),
                       item("Punjab Kings appoint Ricky Ponting as head coach", "C")])
        self.assertEqual(len(three), 1)
        self.assertEqual(three[0]["status"], "widely-reported")
        self.assertEqual(three[0]["publishers"], 3)

    def test_analysis(self):
        for t in ("IPL 2027 auction: Top 5 uncapped Indian players shortlisted", "Why Delhi's Yash Dhull is the hottest name before IPL 2027 auction",
                  "IPL 2027: Who can CSK buy at the auction?", "Five players SRH can target at the IPL 2027 mini auction"):
            self.assertEqual(build([item(t)])[0]["status"], "analysis", t)
        for t in ("After IPL 2027 auction setback, Bangladesh board cancels NOCs of nine players",
                  "IPL 2027 auction - 282 players set to go under the hammer for 66 available slots"):
            self.assertNotEqual(build([item(t)])[0]["status"], "analysis", t)

    def test_label_follows_newest_wording(self):
        st = build([item("PBKS set to trade Shedge to Gujarat Titans for Gurnoor Brar", "A", hours_ago=30),
                    item("PBKS, GT in talks for Suryansh Shedge Gurnoor Brar swap", "B", hours_ago=28),
                    item("BCCI clears PBKS-GT trade involving Shedge and Brar", "C", hours_ago=2)])
        self.assertEqual(len(st), 1)
        self.assertEqual(st[0]["status"], "widely-reported")
        self.assertEqual(st[0]["title"], "BCCI clears PBKS-GT trade involving Shedge and Brar")


class Grouping(unittest.TestCase):
    def test_real_feed_groups_one_story_across_publishers(self):
        st = build(real_items())
        hit = find(st, "BCCI to hold IPL stakeholders' meeting in Goa on Dec 15; to fete Jay Shah")
        self.assertEqual(len(hit), 1)
        self.assertGreaterEqual(hit[0]["publishers"], 5)
        self.assertEqual(hit[0]["status"], "widely-reported")
        names = [x["name"] for x in hit[0]["sources"]]
        self.assertEqual(len(names), len(set(names)))             # one link per publisher

    def test_real_feed_trade_story(self):
        st = build(real_items())
        hit = find(st, "BCCI clears PBKS-GT trade involving Shedge and Brar")
        self.assertEqual(len(hit), 1)
        self.assertTrue({"PBKS", "GT"} <= set(hit[0]["teams"]))
        self.assertEqual(hit[0]["title"], "BCCI clears PBKS-GT trade involving Shedge and Brar")
        self.assertIn(hit[0]["status"], ("reported", "widely-reported"))

    def test_different_stories_stay_apart(self):
        st = build([item("Rohit is our captain, goal is to win title for MI: Tilak Varma on leadership ambitions"),
                    item("Krunal Pandya on RCB's ambition to win a third consecutive IPL title", "Other")])
        self.assertEqual(len(st), 2)
        st = build([item("'Score 600 runs': Sanju Samson gets massive IPL 2027 target to revive India T20I hopes"),
                    item("R Ashwin issues clear message to Sanju Samson after India snub, backs IPL redemption route", "Other")])
        self.assertEqual(len(st), 2)

    def test_same_team_is_not_the_same_story(self):
        # Real headlines, 6 to 9 Dec 2026: three different pieces that only share a team's name or the auction.
        st = build([item("₹47.45 crore and a wounded squad: How Lucknow Super Giants can engineer a turnaround in IPL 2027 auction"),
                    item("IPL 2027 Auction: Salary of players retained by Lucknow Super Giants (LSG)", "Other"),
                    item("IPL 2026: Big money, bigger questions for Lucknow Super Giants", "Third")])
        self.assertEqual(len(st), 3)
        # One story told two ways still groups on the player's name.
        st = build([item("Rishabh Pant retained by Lucknow Super Giants as captain"),
                    item("Lucknow Super Giants retain Rishabh Pant, confirm him as captain", "Other")])
        self.assertEqual(len(st), 1)

    def test_only_trusted_publishers_when_a_list_is_given(self):
        # Owner's rule: BCCI, IPL, ESPNcricinfo, Cricbuzz and the teams' own sites. Everything else is left out,
        # including stories already stored from other publishers.
        old = build(real_items())
        self.assertTrue(any(not N.trusted({"site": x["site"]}, N.TRUSTED_SITES) for s in old for x in s["sources"]))
        st = N.build(real_items(), old, {}, {}, NOW, N.TRUSTED_SITES)
        self.assertGreater(len(st), 3)
        for s in st:
            for x in s["sources"]:
                self.assertTrue(x["site"].endswith(N.TRUSTED_SITES), x["site"])
        self.assertTrue(N.trusted({"site": "www.cricbuzz.com"}, N.TRUSTED_SITES))
        self.assertFalse(N.trusted({"site": "notcricbuzz.com"}, N.TRUSTED_SITES))

    def test_the_publisher_of_the_shown_headline_is_always_listed(self):
        # 14 publishers carry it; the official one is the newest. Its link must survive the cap on stored links.
        its = [item("BCCI clears PBKS-GT trade involving Shedge and Brar", "Paper %d" % i, "paper%d.com" % i, hours_ago=20 - i) for i in range(14)]
        its.append(item("PBKS-GT complete player trade involving Suryansh Shedge and Gurnoor Brar", "IPL", "iplt20.com", hours_ago=1))
        st = build(its)
        self.assertEqual(len(st), 1)
        self.assertEqual(st[0]["by"], "IPL")
        self.assertIn("IPL", [x["name"] for x in st[0]["sources"]])
        self.assertLessEqual(len(st[0]["sources"]), N.MAX_SOURCES_PER_STORY)

    def test_match_squads_page_is_not_news(self):
        self.assertFalse(N.relevant(item("Cricket match squads | RCB vs GT, Final, IPL 2026")))
        self.assertFalse(N.relevant(item("- IPL", "IPL", "iplt20.com")))

    def test_espn_addresses_are_one_publisher(self):
        st = build([item("Perth Scorchers start sales process, to meet an IPL club in Chennai", "ESPN", "espn.com"),
                    item("Perth Scorchers start sales process, to meet an IPL club in Chennai", "ESPN India", "espn.in", 2),
                    item("Perth Scorchers start sales process, to meet an IPL club in Chennai", "ESPNcricinfo", "cricinfo.com", 3)])
        self.assertEqual((len(st), st[0]["status"]), (1, "reported"))

    def test_real_feed_has_no_spam(self):
        for s in build(real_items()):
            for x in s["sources"]:
                self.assertIsNone(N.JUNK.search(x["title"]), x["title"])


class OwnerControls(unittest.TestCase):
    ITEMS = [item("Punjab Kings set to sign new head coach", "A"), item("Mumbai Indians retain their captain", "B")]

    def test_remove_by_phrase_and_stay_removed(self):
        st = build(self.ITEMS, removed={"contains": ["sign new head coach"]})
        self.assertEqual([s["title"] for s in st], ["Mumbai Indians retain their captain"])
        again = build(self.ITEMS, previous=st, removed={"contains": ["SIGN NEW HEAD COACH"]})   # case-insensitive, next run
        self.assertEqual(len(again), 1)

    def test_remove_by_id(self):
        st = build(self.ITEMS)
        gone = st[0]["id"]
        self.assertEqual(len(build(self.ITEMS, removed={"ids": [gone]})), 1)

    def test_blank_phrase_removes_nothing(self):
        self.assertEqual(len(build(self.ITEMS, removed={"contains": ["", "  "]})), 2)

    def test_manual_item(self):
        st = build([], manual={"items": [{"title": "Chennai Super Kings announce a new batting coach", "url": "https://example.org/x",
                                         "source": "Team release", "status": "official"}]})
        self.assertEqual(len(st), 1)
        self.assertEqual((st[0]["status"], st[0]["teams"], st[0]["by"]), ("official", ["CSK"], "Team release"))


class Lifecycle(unittest.TestCase):
    def test_old_items_expire(self):
        st = build([item("Punjab Kings name Ricky Ponting head coach", hours_ago=24 * (N.WINDOW_DAYS + 1))])
        self.assertEqual(st, [])

    def test_previous_stories_persist_and_keep_their_id(self):
        first = build([item("Punjab Kings name Ricky Ponting head coach", "A", hours_ago=20)])
        second = build([item("Ricky Ponting named Punjab Kings head coach", "B", hours_ago=1)], previous=first)
        self.assertEqual(len(second), 1)
        self.assertEqual(second[0]["id"], first[0]["id"])
        self.assertEqual(second[0]["publishers"], 2)

    def test_newest_first_and_capped(self):
        st = build(real_items())
        times = [s["lastUpdate"] for s in st]
        self.assertEqual(times, sorted(times, reverse=True))
        self.assertLessEqual(len(st), N.MAX_STORIES)


if __name__ == "__main__":
    unittest.main(verbosity=1)
