import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pulse as P  # noqa: E402
import tracker_loop as L  # noqa: E402

UTC = dt.timezone.utc


def t(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=UTC) if "+" not in s else dt.datetime.fromisoformat(s)


def run(created, status="completed", conclusion="success", title=""):
    return {"created": t(created), "status": status, "conclusion": conclusion, "title": title}


WINDOWS = P.windows_from_workflow('  AUCTION_WINDOWS: "2026-12-16T10:00+05:30/2026-12-17T01:30+05:30,2026-12-17T10:00+05:30/2026-12-18T01:30+05:30"')


class Due(unittest.TestCase):
    def test_every_thirty_minutes(self):
        rule = {"every": 30}
        self.assertTrue(P.due(rule, [run("2026-12-10T11:14:00")], t("2026-12-11T00:24:00")))      # 13 hours late: due
        self.assertFalse(P.due(rule, [run("2026-12-11T00:10:00")], t("2026-12-11T00:24:00")))     # ran 14 minutes ago
        self.assertTrue(P.due(rule, [run("2026-12-10T23:57:00")], t("2026-12-11T00:24:00")))      # 27 min: due, a little early
        self.assertTrue(P.due(rule, [], t("2026-12-11T00:24:00")))                                  # never ran

    def test_never_twice_at_once(self):
        self.assertFalse(P.due({"every": 30}, [run("2026-12-10T11:14:00", status="in_progress", conclusion=None)], t("2026-12-11T00:24:00")))

    def test_daily(self):
        rule = {"daily": (2, 0)}
        late = [run("2026-12-10T16:30:00")]                                        # yesterday's run, started 14 h late
        self.assertFalse(P.due(rule, late, t("2026-12-11T01:00:00")))              # today's 02:00 has not come
        self.assertTrue(P.due(rule, late, t("2026-12-11T02:05:00")))
        self.assertFalse(P.due(rule, [run("2026-12-11T02:06:00")] + late, t("2026-12-11T09:00:00")))   # done today
        failed = [run("2026-12-11T02:06:00", conclusion="failure")] + late
        self.assertFalse(P.due(rule, failed, t("2026-12-11T02:40:00")))           # failed: wait an hour
        self.assertTrue(P.due(rule, failed, t("2026-12-11T03:10:00")))            # then try again

    def test_weekly(self):
        rule = {"weekly": (0, 1, 30)}                                               # Mondays 01:30 UTC
        last = [run("2026-12-07T10:18:00")]                                         # Monday 7 Dec, late
        self.assertFalse(P.due(rule, last, t("2026-12-11T00:24:00")))
        self.assertTrue(P.due(rule, last, t("2026-12-14T01:35:00")))


class Auction(unittest.TestCase):
    def test_windows_are_read_from_the_workflow(self):
        self.assertEqual(WINDOWS[0][0], t("2026-12-16T04:30:00"))
        self.assertEqual(len(WINDOWS), 2)

    def test_what_pulse_starts(self):
        self.assertIsNone(P.auction(t("2026-12-11T00:24:00"), WINDOWS, [], None))                  # five days out
        self.assertEqual(P.auction(t("2026-12-15T00:00:00"), WINDOWS, [], None), "standby")       # 28 hours out
        self.assertEqual(P.auction(t("2026-12-16T04:20:00"), WINDOWS, [], None), "live")          # 10 minutes before
        self.assertEqual(P.auction(t("2026-12-16T12:00:00"), WINDOWS, [], {"status": "live"}), "live")
        busy = [run("2026-12-16T04:00:00", status="in_progress", conclusion=None, title="Live auction tracker (standby)")]
        self.assertIsNone(P.auction(t("2026-12-16T05:00:00"), WINDOWS, busy, None))               # already running
        once = [run("2026-12-16T05:00:00", status="in_progress", conclusion=None, title="Live auction tracker (schedule)")]
        self.assertEqual(P.auction(t("2026-12-16T05:01:00"), WINDOWS, once, None), "live")         # a single poll is not the long run
        self.assertIsNone(P.auction(t("2026-12-16T21:00:00"), WINDOWS, [], {"status": "done"}))   # finished
        self.assertIsNone(P.auction(t("2026-12-18T00:00:00"), WINDOWS, [], None))                 # all over


class Tracker(unittest.TestCase):
    def test_steps(self):
        deadline = t("2026-12-15T05:40:00")
        self.assertEqual(L.next_step(t("2026-12-15T00:00:00"), WINDOWS, deadline), ("wait", deadline, "hand over"))
        deadline = t("2026-12-16T06:00:00")
        self.assertEqual(L.next_step(t("2026-12-16T01:00:00"), WINDOWS, deadline), ("wait", t("2026-12-16T04:15:00"), "poll"))
        self.assertEqual(L.next_step(t("2026-12-16T04:20:00"), WINDOWS, deadline)[0], "poll")
        self.assertEqual(L.next_step(t("2026-12-18T00:00:00"), WINDOWS, deadline), ("stop", "no auction window ahead"))

    def test_pushes_are_spaced_except_when_the_status_changes(self):
        at = t("2026-12-16T06:00:00")
        self.assertTrue(L.should_push(True, None, at, "live", "upcoming"))
        self.assertFalse(L.should_push(True, at - dt.timedelta(minutes=2), at, "live", "live"))
        self.assertTrue(L.should_push(True, at - dt.timedelta(minutes=2), at, "done", "live"))
        self.assertTrue(L.should_push(True, at - dt.timedelta(minutes=5), at, "live", "live"))
        self.assertFalse(L.should_push(False, None, at, "live", "live"))


if __name__ == "__main__":
    unittest.main()
