#!/usr/bin/env python3
"""Checks on the debate Short's numbers and words, worked out from the real data files (no rendering).
    python scripts/test_make_shorts.py"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "video"))
import make_shorts as m


class Debate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = m.spec_debate()

    def test_contenders_are_the_three_teams_with_most_titles(self):
        tm = m.J("data/history/teams.json")
        codes = [t["code"] for t in self.s["teams"]]
        rest = [c for c, t in tm.items() if c not in codes and not t.get("defunct")]
        self.assertEqual(len(codes), 3)
        self.assertGreaterEqual(min(len(tm[c]["titles"]) for c in codes), max(len(tm[c]["titles"]) for c in rest))

    def test_every_point_goes_to_the_best_value(self):
        for r in self.s["rounds"]:
            if r["label"] == "Tiebreak" or not r["winners"]:
                continue
            best = max(r["values"].values())
            self.assertEqual(sorted(r["winners"]), sorted(c for c, v in r["values"].items() if v == best), r["label"])

    def test_score_adds_up_and_names_one_winner_or_none(self):
        for c, pts in self.s["score"].items():
            self.assertEqual(pts, sum(c in r["winners"] for r in self.s["rounds"]))
        top = max(self.s["score"].values())
        leaders = [c for c, v in self.s["score"].items() if v == top]
        self.assertEqual(self.s["winner"], leaders[0] if len(leaders) == 1 else None)

    def test_voiceover_follows_the_scenes(self):
        t = [x[0] for x in self.s["voiceover"]]
        self.assertEqual(t, sorted(t))
        tm = self.s["timing"]
        total = tm["hook"] + tm["round"] * len(self.s["rounds"]) + tm["final"] + (tm["twist"] if self.s["twist"] else 0) + tm["ask"] + tm["outro"]
        self.assertLess(t[-1], total)
        self.assertLessEqual(total, 180, "a Short can be at most three minutes")

    def test_upload_text_fits_youtube(self):
        yt = self.s["yt"]
        self.assertLessEqual(len(yt["title"]), 100)
        self.assertLessEqual(len(yt["description"] + m.FOOT), 5000)
        self.assertLessEqual(len(",".join(yt["tags"])), 500)
        self.assertIn("Overlytix", m.FOOT, "the app lists only uploads that name Overlytix")

    def test_players_appear_only_as_names(self):
        for r in self.s["rounds"]:
            for items in (r.get("items") or {}).values():
                for it in items if isinstance(items, list) else [items]:
                    self.assertFalse({"photo", "image", "img"} & set(it), r["label"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
