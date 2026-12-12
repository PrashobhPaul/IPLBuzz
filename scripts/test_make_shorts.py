#!/usr/bin/env python3
"""Checks on the debate Short's numbers and words, worked out from the real data files (no rendering).
    python scripts/test_make_shorts.py"""
from fractions import Fraction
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


class Captains(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = m.spec_captains()
        cls.cap = m.J("data/history/captains.json")

    def test_data_passed_its_checks_and_titles_match_the_finals(self):
        self.assertTrue(self.cap["checks"]["passed"])
        won = {}
        for f in self.cap["finals"]:
            won[f["winnerCaptain"]] = won.get(f["winnerCaptain"], 0) + 1
        for c in self.cap["captains"]:
            self.assertEqual(won.get(c["name"], 0), c["titles"], c["name"])

    def test_contenders_are_the_captains_with_most_titles(self):
        names = [t["name"] for t in self.s["teams"]]
        rest = [c["titles"] for c in self.cap["captains"] if c["name"] not in names]
        self.assertGreaterEqual(min(c["titles"] for c in self.cap["captains"] if c["name"] in names), max(rest))

    def test_every_point_goes_to_the_best_value(self):
        for r in self.s["rounds"]:
            best = (min if r.get("lower") else max)(r["values"].values())
            self.assertEqual(sorted(r["winners"]), sorted(c for c, v in r["values"].items() if v == best), r["label"])

    def test_a_level_score_is_called_a_dead_heat(self):
        top = max(self.s["score"].values())
        leaders = [c for c, v in self.s["score"].items() if v == top]
        if len(leaders) > 1:
            self.assertIsNone(self.s["winner"]); self.assertTrue(self.s["finalLine"].startswith("Dead heat"))
        else:
            self.assertEqual(self.s["winner"], leaders[0])

    def test_players_are_initials_badges_and_text_fits_youtube(self):
        for t in self.s["teams"] + self.s["extra"]:
            self.assertTrue(t["initials"].isalpha() and t["initials"].isupper())
        self.assertLessEqual(len(self.s["yt"]["title"]), 100)
        self.assertLessEqual(len(self.s["yt"]["description"] + m.FOOT), 5000)



class Profiles(unittest.TestCase):
    """One captain against every team: the numbers must add up to his ESPNcricinfo record and to each other."""
    @classmethod
    def setUpClass(cls):
        cls.cap = m.J("data/history/captains.json")
        cls.specs = {n: m.spec_profile(n) for n in m.PROFILES}

    def test_opponent_records_add_up_to_the_captains_record(self):
        listed = {c["name"]: c for c in self.cap["captains"]}
        for n, s in self.specs.items():
            rows = s["rows"] + s["old"]
            c, miss = listed[n], self.cap["led"]["records"][n]["notInCricsheet"]
            self.assertEqual(sum(r["w"] for r in rows), c["w"], n)
            self.assertEqual(sum(r["l"] for r in rows), c["l"], n)
            self.assertEqual(sum(r["p"] for r in rows) + miss, c["m"], n)

    def test_favourite_and_toughest_are_the_best_and_worst_rates_over_eight_games(self):
        for n, s in self.specs.items():
            big = [r for r in s["rows"] + s["old"] if r["w"] + r["l"] >= 8]
            rate = lambda r: Fraction(r["w"], r["w"] + r["l"])
            self.assertEqual(rate(s["fav"]), max(rate(r) for r in big), n)
            self.assertEqual(rate(s["tough"]), min(rate(r) for r in big), n)
            self.assertNotEqual(s["fav"]["code"], s["tough"]["code"], n)

    def test_finals_match_the_official_finals(self):
        for n, s in self.specs.items():
            mine = [f for f in self.cap["finals"] if n in (f["winnerCaptain"], f["runnerUpCaptain"])]
            self.assertEqual([f["y"] for f in s["finals"]], [f["season"] for f in mine], n)
            self.assertEqual(sum(f["won"] for f in s["finals"]), [c for c in self.cap["captains"] if c["name"] == n][0]["titles"], n)

    def test_head_to_head_records_mirror_each_other(self):
        rec = {n: {r["code"]: (r["w"], r["l"]) for r in s["rivals"]} for n, s in self.specs.items()}
        code = {n: s["me"]["code"] for n, s in self.specs.items()}
        for a in self.specs:
            for b in self.specs:
                if a != b and code[b] in rec[a]:
                    self.assertEqual(rec[a][code[b]], tuple(reversed(rec[b][code[a]])), (a, b))

    def test_each_video_has_its_own_slug_and_finding_and_fits_youtube(self):
        slugs = [s["slug"] for s in self.specs.values()]
        self.assertEqual(len(set(slugs)), len(slugs))
        self.assertEqual(len({(s["fav"]["code"], s["tough"]["code"], s["fav"]["pct"]) for s in self.specs.values()}), len(self.specs))
        for s in self.specs.values():
            self.assertTrue(s["me"]["initials"].isalpha() and s["me"]["initials"].isupper())
            self.assertLessEqual(len(s["yt"]["title"]), 100)
            self.assertLessEqual(len(s["yt"]["description"] + m.FOOT), 5000)



class Legends(unittest.TestCase):
    """Greatest overseas / Indian batter and bowler: who is in, who scores, and what the twist claims."""
    @classmethod
    def setUpClass(cls):
        cls.L = m.J("data/history/legends.json")
        cls.ST = m.legend_stats()
        cls.specs = {(k, g): m.spec_legend(k, g) for k, g in m.LEGENDS}

    def test_records_were_checked_and_nationality_is_right_for_known_players(self):
        self.assertEqual(self.L["checks"]["playersMatchPlayersJson"], len(m.J("data/history/players.json")))
        nat = {n: p["nat"] for n, p in self.L["players"].items()}
        for n, g in {"V Kohli": "IND", "JJ Bumrah": "IND", "DA Warner": "OVS", "AB de Villiers": "OVS", "Rashid Khan": "OVS", "SP Narine": "OVS"}.items():
            self.assertEqual(nat[n], g, n)

    def test_contenders_rank_best_across_the_seven_measures_among_the_top_ten(self):
        for (k, g), s in self.specs.items():
            vol = "runs" if k == "bat" else "wkts"
            pool = {n: x for n, x in self.ST.items() if k in x and x["nat"] == g and len(x["seasons"]) >= m.LEGEND_MIN_SEASONS}
            field = sorted(pool, key=lambda n: -pool[n][k][vol])[:10]
            total = {n: 0.0 for n in field}
            for _, higher, get in m.LEGEND_MEASURES[k]:
                v = {n: float(get(pool[n][k])) for n in field}
                order = sorted(v.values(), reverse=higher)
                for n in field:
                    idx = [i + 1 for i, x in enumerate(order) if x == v[n]]
                    total[n] += sum(idx) / len(idx)
            inv = {v[0]: n for n, v in m.LEGEND_NAMES.items()}
            chosen = [inv[t["name"]] for t in s["teams"]]
            self.assertTrue(all(n in field for n in chosen), (k, g))
            self.assertLessEqual(max(total[n] for n in chosen), min(total[n] for n in field if n not in chosen), (k, g, total))
        names = {t["name"] for t in self.specs[("bat", "IND")]["teams"]}
        self.assertIn("Suresh Raina", names)

    def test_every_point_goes_to_the_best_value_and_the_score_adds_up(self):
        for key, s in self.specs.items():
            for r in s["rounds"]:
                best = (min if r.get("lower") else max)(r["values"].values())
                self.assertEqual(sorted(r["winners"]), sorted(c for c, v in r["values"].items() if v == best), (key, r["label"]))
            for c, pts in s["score"].items():
                self.assertEqual(pts, sum(c in r["winners"] for r in s["rounds"]), key)

    def test_twist_players_qualify_and_beat_all_three(self):
        inv = {v[0]: n for n, v in m.LEGEND_NAMES.items()}
        for (k, g), s in self.specs.items():
            names = [inv[t["name"]] for t in s["teams"]]
            for x in s["twist"]:
                n = inv[next(e["name"] for e in s["extra"] if e["code"] == x["team"])]
                st = self.ST[n]
                self.assertEqual(st["nat"], g); self.assertNotIn(n, names)
                self.assertGreaterEqual(len(st["seasons"]), m.LEGEND_MIN_SEASONS); self.assertGreaterEqual(st[k]["balls"], m.LEGEND_MIN_BALLS)

    def test_text_fits_youtube(self):
        for s in self.specs.values():
            self.assertLessEqual(len(s["yt"]["title"]), 100, s["yt"]["title"])
            self.assertLessEqual(len(s["yt"]["description"] + m.FOOT), 5000)
            self.assertEqual(len({t["code"] for t in s["teams"] + s["extra"]}), len(s["teams"]) + len(s["extra"]))



class ImpactPlayers(unittest.TestCase):
    """Best Impact Player batters and bowlers: who qualifies, the order, and what the rows say."""
    def test_every_appearance_is_an_impact_substitution_since_2023(self):
        L = m.J("data/history/legends.json")["players"]
        apps = [a for p in L.values() for a in p.get("impact", [])]
        self.assertGreater(len(apps), 500)
        self.assertTrue(all(a[0] >= "2023" for a in apps))

    def test_lists_follow_the_rule(self):
        R = m.impact_records()
        for kind in ("bat", "bowl"):
            order, rating, _ = m.impact_ranking(kind, R)
            s = m.spec_impact(kind); key = "balls" if kind == "bat" else "bb"
            for n in order:
                self.assertGreaterEqual(len(R[n]["seasons"]), m.IMPACT_MIN_SEASONS)
                self.assertGreaterEqual(R[n][key], m.IMPACT_MIN_BALLS)
            self.assertEqual([r["value"] for r in s["rows"]], sorted([r["value"] for r in s["rows"]], reverse=True))
            self.assertEqual(len(s["rows"]), 5)
            self.assertLessEqual(len(s["yt"]["title"]), 100)


class Keepers(unittest.TestCase):
    """Keeper-batters: the owner's line-up, official keeping figures, the debate and the rating."""
    @classmethod
    def setUpClass(cls):
        cls.KJ = m.J("data/history/keepers.json"); cls.KS = m.keeper_stats()
        cls.s, cls.r = m.spec_keepers(), m.spec_keepers_rank()

    def test_official_figures_and_cricsheet_stumpings_agree(self):
        for n, o in self.KJ["official"].items():
            if "st" in o:
                self.assertEqual(self.KJ["stumpings"][n], o["st"], n)
        self.assertEqual((self.KS["MS Dhoni"]["dis"], self.KS["MS Dhoni"]["st"], self.KS["MS Dhoni"]["ct"]), (201, 47, 154))
        self.assertEqual((self.KS["KD Karthik"]["dis"], self.KS["KD Karthik"]["ct"]), (174, 137))

    def test_line_up_is_the_owners_pick_and_contenders_rank_best(self):
        N, order, places = m.keeper_contenders(self.KS)
        self.assertEqual(sorted(order), sorted(m.KEEPER_LINEUP))
        self.assertNotIn("RV Uthappa", order); self.assertNotIn("WP Saha", order)
        self.assertEqual(N, order[:3])
        self.assertTrue(all(places[a] <= places[b] for a, b in zip(order, order[1:])))
        self.assertEqual(sum(places.values()), len(m.KEEPER_MEASURES) * sum(range(1, len(order) + 1)))   # places 1..n each round

    def test_every_point_goes_to_the_best_value_and_the_score_adds_up(self):
        for r in self.s["rounds"]:
            best = max(r["values"].values())
            self.assertEqual(sorted(r["winners"]), sorted(c for c, v in r["values"].items() if v == best), r["label"])
        self.assertEqual(sum(self.s["score"].values()), sum(len(r["winners"]) for r in self.s["rounds"]))

    def test_twist_names_only_the_line_up_and_rating_is_ordered(self):
        names = {m.LEGEND_NAMES[n][0] for n in m.KEEPER_LINEUP}
        for x in self.s["extra"]:
            self.assertIn(x["name"], names)
        vals = [r["value"] for r in self.r["rows"]]
        self.assertEqual(vals, sorted(vals, reverse=True)); self.assertEqual(len(vals), len(m.KEEPER_LINEUP))
        for s in (self.s, self.r):
            self.assertLessEqual(len(s["yt"]["title"]), 100)
            self.assertLessEqual(len(s["yt"]["description"] + m.FOOT), 5000)


M = m


class AuctionPlans(unittest.TestCase):
    """The team auction-plan Shorts (spec_plan): every number from the data, the rules for the big gap and the buys."""
    @classmethod
    def setUpClass(cls):
        cls.a = M.J(f"data/auction/{M.AUCTION}.json"); cls.f = M.J(f"data/auction/fair-{M.AUCTION}.json")
        cls.specs = {c: M.spec_plan(c) for c in M.TARGET_TEAMS}

    def test_squad_and_open_places_make_the_full_squad(self):
        for c, s in self.specs.items():
            t = self.a["teams"][c]
            self.assertEqual(len(s["squad"]), len(t["retained"]))
            self.assertEqual((s["open"], s["openOverseas"]), (t["slots"], t["overseasSlots"]))
            self.assertLessEqual(len(s["squad"]) + s["open"], 25)
            self.assertEqual(len({p["short"] for p in s["squad"]}), len(s["squad"]), c + ": two players share a short name")

    def test_big_gap_follows_the_rule(self):
        self.assertEqual(self.specs["MI"]["gap"]["name"], "Hardik Pandya")      # their 2026 captain, traded to Punjab Kings
        self.assertEqual(self.specs["MI"]["gap"]["status"], "Traded to Punjab Kings")
        self.assertEqual(self.specs["CSK"]["gap"]["name"], "MS Dhoni")          # a franchise icon: 100+ games for CSK
        self.assertEqual(self.specs["SRH"]["gap"]["name"], "Travis Head")       # the biggest share of 2026 runs and wickets
        self.assertIsNone(self.specs["RCB"]["gap"])                             # nobody they let go mattered much in 2026
        for c, s in self.specs.items():
            if s["gap"]:
                self.assertIn(s["gap"]["name"], [r["name"] for r in M.departures(c)])

    def test_departures_are_the_released_and_the_traded_away(self):
        for c in M.TARGET_TEAMS:
            names = [d["name"] for d in M.departures(c)]
            self.assertEqual(len(names), len(set(names)))
            self.assertTrue(set(r["name"] for r in self.a["teams"][c]["released"]) <= set(names))
            self.assertFalse(set(names) & set(r["name"] for r in self.a["teams"][c]["retained"]))
        self.assertIn(("Hardik Pandya", "traded", "PBKS"), [(d["name"], d["via"], d.get("to")) for d in M.departures("MI")])

    def test_buys_fit_the_purse_and_the_overseas_places_and_skip_the_gap(self):
        for c, s in self.specs.items():
            t, buys = self.a["teams"][c], s["buys"]
            self.assertTrue(1 <= len(buys) <= 3)
            self.assertLessEqual(sum(b["fair"] for b in buys) + 0.3 * max(0, t["slots"] - len(buys)), t["purseLeft"] + 1e-9)
            self.assertLessEqual(sum(1 for b in buys if b["overseas"]), t["overseasSlots"])
            self.assertEqual(len({b["name"] for b in buys}), len(buys))
            pool = {p["name"]: p for p in self.f["players"]}
            for b in buys:
                self.assertTrue(pool[b["name"]]["inFinal"])
                self.assertEqual(b["fair"], pool[b["name"]]["fair"])
            if s["gap"]:
                self.assertNotIn(M.fair_same().get(s["gap"]["name"], s["gap"]["name"]), [b["name"] for b in buys])

    def test_text_fits_youtube_and_players_are_initials(self):
        for c, s in self.specs.items():
            yt = s["yt"]
            self.assertLessEqual(len(yt["title"]), 100); self.assertLessEqual(len(yt["description"] + M.FOOT), 5000)
            self.assertLessEqual(len(",".join(yt["tags"])), 500)
            for p in s["squad"] + s["buys"]:
                self.assertEqual(p["initials"], M.initials(p["name"]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
