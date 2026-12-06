#!/usr/bin/env python3
"""Simulated IPL 2027 live feed, for tests and the UI check only (never read by the app).

Writes tests/fixtures/auction-2027-sim/{sold,unsold,teams}.json in the exact format of the
official iplt20.com auction feeds (see tests/fixtures/auction-2026/, captured from the real
2026 feeds). Prices are the real IPL 2026 mini-auction prices from data/auction/2026.json,
handed out to the first lots of the official 2027 list, so a mid-auction state looks real:
some sales above, at and below the fair range, a few unsold players, purses and slots that
stay within the official limits. Deterministic: same input, same output.
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'tests', 'fixtures', 'auction-2027-sim')
NAMES = {'CSK': 'Chennai Super Kings', 'MI': 'Mumbai Indians', 'RCB': 'Royal Challengers Bengaluru',
         'KKR': 'Kolkata Knight Riders', 'SRH': 'Sunrisers Hyderabad', 'DC': 'Delhi Capitals',
         'PBKS': 'Punjab Kings', 'RR': 'Rajasthan Royals', 'GT': 'Gujarat Titans', 'LSG': 'Lucknow Super Giants'}
ROLE = {'bat': 'Batter', 'bowl': 'Bowler', 'ar': 'All-Rounder', 'wk': 'Wicketkeeper'}
LOTS = 30  # lots auctioned so far in the simulation (about two hours in)


def main(lots_done=LOTS, out=OUT):
    A = json.load(open(os.path.join(ROOT, 'data/auction/2027.json')))
    F = json.load(open(os.path.join(ROOT, 'data/auction/fair-2027.json')))
    P26 = json.load(open(os.path.join(ROOT, 'data/auction/2026.json')))
    prices26 = sorted((b['price'] for t in P26['teams'].values() for b in t['bought']), reverse=True)
    fair = {p['name']: p for p in F['players']}
    lots = sorted(A['finalList']['players'], key=lambda p: p['sr'])[:lots_done]
    teams = {c: {'left': t['purseLeft'], 'slots': t['slots'], 'os': t['overseasSlots'], 'n': len(t['retained']),
                 'osn': sum(1 for p in t['retained'] if p.get('overseas'))} for c, t in A['teams'].items()}
    order = list(A['teams'])
    sold, unsold, k = [], [], 0
    for i, p in enumerate(lots):
        f = fair.get(p['name']) or {}
        if i % 4 == 3 or (i % 5 == 4 and not f.get('fair')):
            unsold.append(p); continue
        # price: a real 2026 price, rank-matched to the fair price, nudged to give bargains and overpays
        if f.get('fair'):
            if f['lo'] > p['base'] and i % 2 == 0:  # a steal: under the fair range where the range sits above base
                target = max(p['base'], f['lo'] * 0.6)
                price = max([x for x in prices26 if x <= target] or [p['base']])
            else:
                target = f['fair'] * (1.0, 1.0, 2.4)[i % 3]
                price = min(prices26, key=lambda x: abs(x - target))
        else:
            price = prices26[len(prices26) // 2 + (i * 7) % (len(prices26) // 2)]
        price = max(price, p['base'])
        buyer = None
        for j in range(len(order)):
            c = order[(k + j) % len(order)]
            t = teams[c]
            if t['slots'] > 0 and t['left'] >= price and (not p['overseas'] or t['os'] > 0):
                buyer = c; break
        if not buyer:
            unsold.append(p); continue
        k += 1
        t = teams[buyer]
        t['left'] = round(t['left'] - price, 2); t['slots'] -= 1; t['n'] += 1
        if p['overseas']:
            t['os'] -= 1; t['osn'] += 1
        sold.append((p, buyer, price))

    def player(p, extra):
        d = {'id': str(1000 + p['sr']), 'displayName': p['name'], 'nationality': p['country'], 'isOverseas': p['overseas'],
             'role': ROLE.get(p['role'], 'Batter'), 'capped': p['status'] == 'Capped', 'basePrice': p['base'],
             'basePriceDisplay': '₹%g Cr' % p['base'], 'rtmUsed': False, 'age': p.get('age')}
        d.update(extra)
        return d

    def team(c):
        return {'id': c, 'name': NAMES[c], 'shortName': c}

    head = {'competition': 'ipl', 'seasonYear': 2027, 'auctionStatus': 'live'}
    srows = [player(p, {'winningBid': pr, 'winningBidDisplay': '₹%g Cr' % pr, 'status': 'sold', 'squadStatus': 'new',
                        'team': team(c), 'soldTeam': team(c)}) for p, c, pr in sorted(sold, key=lambda x: -x[2])]
    urows = [player(p, {'status': 'unsold'}) for p in unsold]
    trows = [dict(team(c), purseTotal=130, purseSpent=round(130 - teams[c]['left'], 2), purseRemaining=teams[c]['left'],
                  totalPlayers=teams[c]['n'], playersBought=teams[c]['n'] - len(A['teams'][c]['retained']),
                  overseas=teams[c]['osn']) for c in sorted(teams)]
    os.makedirs(out, exist_ok=True)
    for name, body in (('sold', dict(head, meta={'total': len(srows), 'page': 1, 'limit': 400, 'totalPages': 1}, players=srows)),
                       ('unsold', dict(head, meta={'total': len(urows), 'page': 1, 'limit': 400, 'totalPages': 1}, players=urows)),
                       ('teams', dict(head, teams=trows))):
        with open(os.path.join(out, name + '.json'), 'w', encoding='utf-8') as fh:
            json.dump({'status': 200, 'data': body, 'error': {}}, fh, ensure_ascii=False, indent=1)
    print('simulated %d sold (%.2f cr), %d unsold' % (len(srows), sum(x[2] for x in sold), len(urows)))


def make_live():
    """tests/fixtures/live-2027-sim.json: the poller run on two simulated stages (15 lots at
    12:00 IST, 30 lots at 13:15 IST) plus one hand-entered sale, as the UI check loads it."""
    import shutil, tempfile, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import poll_auction as P
    tmp = tempfile.mkdtemp()
    try:
        out, manual = os.path.join(tmp, 'live.json'), os.path.join(tmp, 'manual.json')
        main(15, os.path.join(tmp, 's15'))
        P.main(['--fixture-dir', os.path.join(tmp, 's15'), '--out', out, '--manual', manual, '--now', '2026-12-16T06:30:00Z'])
        A = json.load(open(os.path.join(ROOT, 'data/auction/2027.json')))
        lots = sorted(A['finalList']['players'], key=lambda p: p['sr'])
        pick = next(p for p in lots[40:] if not p['overseas'])
        with open(manual, 'w', encoding='utf-8') as f:
            json.dump({'sold': [{'player': pick['name'], 'team': 'DC', 'price': max(pick['base'], 1.5)}], 'unsold': []}, f)
        P.main(['--fixture-dir', OUT, '--out', out, '--manual', manual, '--now', '2026-12-16T07:45:00Z'])
        shutil.copy(out, os.path.join(ROOT, 'tests', 'fixtures', 'live-2027-sim.json'))
    finally:
        shutil.rmtree(tmp)


if __name__ == '__main__':
    if sys.argv[1:] == ['--live']:
        make_live(); raise SystemExit
    main(int(sys.argv[1]) if len(sys.argv) > 1 else LOTS, sys.argv[2] if len(sys.argv) > 2 else OUT)
