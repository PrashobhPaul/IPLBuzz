#!/usr/bin/env python3
"""Tests for scripts/poll_auction.py. Run: python scripts/test_poll_auction.py

Uses the real IPL 2026 auction feeds captured from iplt20.com (tests/fixtures/auction-2026/)
and a simulated 2027 mid-auction feed in the same format (scripts/sim_auction_feed.py)."""
import json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import poll_auction as P  # noqa: E402
import sim_auction_feed as SIM  # noqa: E402

FX26 = os.path.join(ROOT, 'tests', 'fixtures', 'auction-2026')
# Purse each team took into the 2026 mini auction (IPL retention advisory, Nov 2025; total Rs 237.55 cr).
PRE_2026 = {'CSK': 43.4, 'DC': 21.8, 'GT': 12.9, 'KKR': 64.3, 'LSG': 22.95, 'MI': 2.75, 'PBKS': 11.5,
            'RR': 16.05, 'RCB': 16.4, 'SRH': 25.5}


def save(obj, p):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def load(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.out = os.path.join(self.tmp, 'live.json')
        self.manual = os.path.join(self.tmp, 'manual.json')

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_poll(self, *args, season=2027, baseline=None):
        argv = ['--season', str(season), '--out', self.out, '--manual', self.manual] + list(args)
        if baseline:
            argv += ['--baseline', baseline]
        self.assertEqual(P.main(argv), 0)
        return load(self.out)


class Real2026(Base):
    """The parser on the real, completed 2026 feeds reproduces the official totals."""

    def baseline(self):
        teams = load(os.path.join(FX26, 'teams.json'))['data']['teams']
        sold = load(os.path.join(FX26, 'sold.json'))['data']['players']
        A = {'season': 2026, 'event': {'date': '2025-12-16', 'startIST': '14:30'}, 'finalList': {'players': []}, 'teams': {}}
        for t in teams:
            c = t['shortName']
            bought_os = sum(1 for p in sold if p['soldTeam']['shortName'] == c and p['isOverseas'])
            n_ret = t['totalPlayers'] - t['playersBought']
            A['teams'][c] = {'purseLeft': PRE_2026[c], 'slots': 25 - n_ret, 'overseasSlots': 8 - (t['overseas'] - bought_os),
                             'retained': [{'overseas': i < t['overseas'] - bought_os} for i in range(n_ret)]}
        path = os.path.join(self.tmp, '2026.json')
        save(A, path)
        return path

    def test_totals_and_purses(self):
        d = self.run_poll('--fixture-dir', FX26, '--now', '2025-12-16T15:00:00Z', season=2026, baseline=self.baseline())
        official = load(os.path.join(ROOT, 'data', 'auction', '2026.json'))['official']
        self.assertEqual(d['status'], 'done')
        self.assertEqual(d['counts']['sold'], official['sold'])                  # 77
        self.assertEqual(d['counts']['overseasSold'], official['overseasSold'])  # 29
        self.assertAlmostEqual(d['counts']['spent'], official['auctionSpend'])   # 215.45
        self.assertEqual(d['counts']['unsold'], 292)
        top = max(d['sold'], key=lambda r: r['price'])
        self.assertEqual((top['player'], top['team'], top['price']), tuple(official['topBuys'][0]))
        # Every team's purse left (pre-auction purse minus buys) matches the official teams feed.
        for c, e in d['purses'].items():
            self.assertEqual(e['check'], 'ok', c)
        self.assertTrue(all(c['ok'] for c in d['checks']), d['checks'])


class Sim2027(Base):
    def stage(self, lots):
        out = os.path.join(self.tmp, 'sim%d' % lots)
        SIM.main(lots, out)
        return out

    def test_live_progress_keeps_sale_order(self):
        d1 = self.run_poll('--fixture-dir', self.stage(15), '--now', '2026-12-16T06:30:00Z')
        self.assertEqual(d1['status'], 'live')
        first = {r['player'] for r in d1['sold']}
        d2 = self.run_poll('--fixture-dir', self.stage(30), '--now', '2026-12-16T07:30:00Z')
        self.assertGreater(len(d2['sold']), len(d1['sold']))
        for r in d2['sold']:
            self.assertEqual(r['seenAt'], '2026-12-16T06:30:00Z' if r['player'] in first else '2026-12-16T07:30:00Z')
            self.assertTrue(r['set'])
        self.assertEqual([r['seenAt'] for r in d2['sold']], sorted(r['seenAt'] for r in d2['sold']))
        self.assertTrue(all(e['check'] == 'ok' for e in d2['purses'].values()))
        self.assertEqual(d2['updated'], '2026-12-16T07:30:00Z')

    def test_feed_down_keeps_last_good(self):
        good = self.run_poll('--fixture-dir', self.stage(30), '--now', '2026-12-16T07:30:00Z')
        broken = os.path.join(self.tmp, 'broken')
        os.makedirs(broken)
        save({'status': 200, 'data': {'seasonYear': 2027}}, os.path.join(broken, 'unsold.json'))  # wrong format
        # sold.json and teams.json missing = unreachable
        d = self.run_poll('--fixture-dir', broken, '--now', '2026-12-16T07:35:00Z')
        self.assertEqual(d['sold'], good['sold'])
        self.assertEqual(d['unsold'], good['unsold'])
        self.assertEqual(d['status'], 'live')
        self.assertFalse(d['source']['ok'])
        self.assertEqual(sorted(e['feed'] for e in d['source']['errors']), ['sold', 'teams', 'unsold'])
        self.assertEqual(d['source']['lastOk'], good['source']['lastOk'])
        # Feed back: errors clear.
        d = self.run_poll('--fixture-dir', self.stage(30), '--now', '2026-12-16T07:40:00Z')
        self.assertTrue(d['source']['ok'])
        self.assertEqual(d['source']['errors'], [])

    def test_manual_rows(self):
        sim = self.stage(30)
        sold = load(os.path.join(sim, 'sold.json'))['data']['players']
        lot = load(os.path.join(ROOT, 'data', 'auction', '2027.json'))['finalList']['players']
        taken = {p['displayName'] for p in sold} | {p['displayName'] for p in load(os.path.join(sim, 'unsold.json'))['data']['players']}
        fresh = [p for p in lot if p['name'] not in taken and not p['overseas']]
        save({'sold': [{'player': fresh[0]['name'], 'team': 'dc', 'price': 1.5},
                            {'player': sold[0]['displayName'], 'team': 'MI', 'price': 0.5},  # clashes with official
                            {'player': 'Not A Real Player', 'team': 'CSK', 'price': 1}],
                   'unsold': [fresh[1]['name']]}, self.manual)
        d = self.run_poll('--fixture-dir', sim, '--now', '2026-12-16T07:30:00Z')
        m = [r for r in d['sold'] if r['source'] == 'manual']
        self.assertEqual([(r['player'], r['team'], r['price']) for r in m], [(fresh[0]['name'], 'DC', 1.5)])
        self.assertIn(fresh[1]['name'], [r['player'] for r in d['unsold'] if r['source'] == 'manual'])
        off = next(r for r in d['sold'] if r['player'] == sold[0]['displayName'])
        self.assertEqual(off['source'], 'official')
        details = ' '.join(c['detail'] for c in d['checks'] if not c['ok'])
        self.assertIn('official used', details)
        self.assertIn('Not A Real Player', details)
        # The manual sale is counted in DC's purse, so ours differs from the official feed: flagged.
        self.assertEqual(d['purses']['DC']['check'], 'diff')

    def test_manual_only_when_feed_never_worked(self):
        lot = load(os.path.join(ROOT, 'data', 'auction', '2027.json'))['finalList']['players']
        save({'sold': [{'player': lot[0]['name'], 'team': 'KKR', 'price': 3.2}]}, self.manual)
        d = self.run_poll('--fixture-dir', os.path.join(self.tmp, 'nothing'), '--now', '2026-12-16T06:00:00Z')
        self.assertEqual(d['status'], 'live')
        self.assertEqual(d['counts']['sold'], 1)
        self.assertEqual(d['purses']['KKR']['spent'], 3.2)

    def test_outside_window_and_no_change(self):
        d = self.run_poll('--now', '2026-12-10T06:00:00Z')  # no network outside the window
        self.assertEqual(d['status'], 'pre')
        self.assertEqual(d['counts']['sold'], 0)
        mtime = os.path.getmtime(self.out)
        os.utime(self.out, (mtime - 100, mtime - 100))
        self.run_poll('--now', '2026-12-10T07:00:00Z')
        self.assertEqual(os.path.getmtime(self.out), mtime - 100)  # unchanged file is not rewritten
        A = load(os.path.join(ROOT, 'data', 'auction', '2027.json'))
        for c, e in d['purses'].items():
            self.assertEqual((e['left'], e['slotsLeft'], e['overseasLeft']),
                             (A['teams'][c]['purseLeft'], A['teams'][c]['slots'], A['teams'][c]['overseasSlots']))

    def test_window(self):
        w = P.DEFAULT_WINDOWS
        self.assertTrue(P.in_window(P.parse_iso('2026-12-16T05:30:00Z'), w))   # 11:00 IST
        self.assertTrue(P.in_window(P.parse_iso('2026-12-16T19:30:00Z'), w))   # 01:00 IST next day
        self.assertFalse(P.in_window(P.parse_iso('2026-12-16T04:00:00Z'), w))  # 09:30 IST
        self.assertFalse(P.in_window(P.parse_iso('2026-12-18T00:00:00Z'), w))

    def test_status_map(self):
        self.assertEqual(P.map_status('upcoming', 0), 'pre')
        self.assertEqual(P.map_status('upcoming', 3), 'live')
        self.assertEqual(P.map_status('live', 0), 'live')
        self.assertEqual(P.map_status('in_progress', 0), 'live')
        self.assertEqual(P.map_status('completed', 70), 'done')


class Committed(unittest.TestCase):
    def test_committed_files(self):
        live = load(os.path.join(ROOT, 'data', 'auction', 'live-2027.json'))
        self.assertIn(live['status'], ('pre', 'live', 'done'))
        man = load(os.path.join(ROOT, 'data', 'auction', 'live-2027-manual.json'))
        self.assertIsInstance(man.get('sold'), list)
        self.assertIsInstance(man.get('unsold'), list)


if __name__ == '__main__':
    unittest.main(verbosity=2)
