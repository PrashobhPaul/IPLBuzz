#!/usr/bin/env python3
"""IPL 2027 live auction poller -> data/auction/live-2027.json.

Source: the JSON API behind the official auction page (https://www.iplt20.com/auction/2027).
The page itself loads these three feeds, so the tracker reads exactly what iplt20.com shows:

    https://www.iplt20.com/api/bff/auction/<season>/sold     sold players, winning bid, team
    https://www.iplt20.com/api/bff/auction/<season>/unsold   unsold players
    https://www.iplt20.com/api/bff/auction/<season>/teams    official purse left, squad and overseas counts

One GET per feed per run, no retries, a 20 s timeout. Nothing is fetched outside the auction
window (AUCTION_WINDOWS, IST) unless --force is given.

Robustness: a feed that cannot be fetched, or whose format is not what we expect, is skipped and
the last good rows for that feed are kept; the error is recorded in source.errors. The file is
never blanked. Official rows always win; rows in data/auction/live-2027-manual.json (edited by
hand from the GitHub web UI) are merged in only for players the official feed does not list.

The file is rewritten only when its data changes (plus a heartbeat every 15 min while live), so
the workflow commits only real changes.
"""
import argparse, json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
TEAMS = ['CSK', 'MI', 'RCB', 'KKR', 'SRH', 'DC', 'PBKS', 'RR', 'GT', 'LSG']
FEEDS = ('sold', 'unsold', 'teams')
API = 'https://www.iplt20.com/api/bff/auction/{season}/{feed}'
PAGE = 'https://www.iplt20.com/auction/{season}'
UA = 'Mozilla/5.0 (compatible; auction-tracker/1.0; static site, polls every 5 min on auction day)'
# Auction day: 16 Dec 2026, 11:00 IST (official auction page / details feed). A spare second day
# covers an overrun or a postponement. Override with AUCTION_WINDOWS="start/end,start/end".
DEFAULT_WINDOWS = '2026-12-16T10:00+05:30/2026-12-17T01:30+05:30,2026-12-17T10:00+05:30/2026-12-18T01:30+05:30'
HEARTBEAT = timedelta(minutes=15)
DONE_IDLE = timedelta(minutes=60)
ROLE = {'batter': 'bat', 'bowler': 'bowl', 'all-rounder': 'ar', 'allrounder': 'ar', 'wicketkeeper': 'wk', 'wicket-keeper': 'wk'}


class FeedError(Exception):
    pass


def iso(dt):
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_iso(s):
    try:
        return datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None


def in_window(now, spec):
    for part in filter(None, (p.strip() for p in spec.split(','))):
        a, b = part.split('/')
        if parse_iso(a) <= now <= parse_iso(b):
            return True
    return False


# ── Fetch ──────────────────────────────────────────────────────────────────────
def fetch(season, feed, fixture_dir=None):
    if fixture_dir:
        path = os.path.join(fixture_dir, feed + '.json')
        if not os.path.exists(path):
            raise FeedError('fixture missing: ' + path)
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    url = API.format(season=season, feed=feed)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            if r.status != 200:
                raise FeedError('HTTP %s' % r.status)
            return json.loads(r.read().decode('utf-8'))
    except FeedError:
        raise
    except Exception as e:  # network, HTTP error, bad JSON
        raise FeedError('%s: %s' % (type(e).__name__, str(e)[:160]))


# ── Parse (strict: a feed that does not look right is rejected whole) ──────────
def _data(payload, season):
    if not isinstance(payload, dict) or not isinstance(payload.get('data'), dict):
        raise FeedError('no data object')
    d = payload['data']
    if d.get('seasonYear') not in (None, season, str(season)):
        raise FeedError('season %s, expected %s' % (d.get('seasonYear'), season))
    return d


def _players(d):
    rows = d.get('players')
    if not isinstance(rows, list):
        raise FeedError('no players list')
    meta = d.get('meta') or {}
    if isinstance(meta.get('total'), int) and meta['total'] > len(rows):
        raise FeedError('feed paginated: %d of %d rows' % (len(rows), meta['total']))
    return rows


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise FeedError('not a number: %r' % (x,))
    return round(float(x), 2)


def _name(p):
    n = p.get('displayName') or p.get('name')
    if not isinstance(n, str) or not n.strip():
        raise FeedError('player without a name')
    return ' '.join(n.split())


def _team_code(p):
    for k in ('soldTeam', 'team'):
        t = p.get(k)
        if isinstance(t, dict) and t.get('shortName') in TEAMS:
            return t['shortName']
    raise FeedError('sold row without a known team: %s' % _name(p))


def parse_sold(payload, season):
    d = _data(payload, season)
    out = []
    for p in _players(d):
        if str(p.get('status', 'sold')).lower() != 'sold':
            continue
        price = _num(p.get('winningBid'))
        if price <= 0:
            raise FeedError('sold row without a price: %s' % _name(p))
        out.append({'player': _name(p), 'team': _team_code(p), 'price': price,
                    'base': _num(p['basePrice']) if p.get('basePrice') is not None else None,
                    'overseas': bool(p.get('isOverseas')), 'role': ROLE.get(str(p.get('role', '')).lower()),
                    'rtm': bool(p.get('rtmUsed'))})
    names = [r['player'] for r in out]
    if len(names) != len(set(names)):
        raise FeedError('a player is listed as sold twice')
    return d.get('auctionStatus'), out


def parse_unsold(payload, season):
    d = _data(payload, season)
    out = []
    for p in _players(d):
        if str(p.get('status', 'unsold')).lower() != 'unsold':
            continue
        out.append({'player': _name(p), 'base': _num(p['basePrice']) if p.get('basePrice') is not None else None,
                    'overseas': bool(p.get('isOverseas')), 'role': ROLE.get(str(p.get('role', '')).lower())})
    return d.get('auctionStatus'), out


def parse_teams(payload, season):
    d = _data(payload, season)
    teams = d.get('teams')
    if not isinstance(teams, list):
        raise FeedError('no teams list')
    out = {}
    for t in teams:
        c = t.get('shortName')
        if c not in TEAMS:
            raise FeedError('unknown team %r' % (c,))
        out[c] = {'left': _num(t.get('purseRemaining')), 'players': int(t.get('totalPlayers')),
                  'overseas': int(t.get('overseas')), 'bought': int(t.get('playersBought'))}
    if sorted(out) != sorted(TEAMS):
        raise FeedError('teams feed lists %d teams' % len(out))
    return d.get('auctionStatus'), out


PARSERS = {'sold': parse_sold, 'unsold': parse_unsold, 'teams': parse_teams}


def map_status(raw, n_sold):
    s = str(raw or '').lower()
    if s in ('completed', 'complete', 'finished', 'done', 'closed'):
        return 'done'
    if s in ('upcoming', 'scheduled', 'not_started', 'pre', ''):
        return 'live' if n_sold else ('pre' if s else None)
    return 'live'  # live / ongoing / in_progress / anything new: the auction has started


# ── Baseline (purses after retentions, final list) ─────────────────────────────
def load_baseline(path):
    with open(path, encoding='utf-8') as f:
        A = json.load(f)
    teams = {}
    for c in TEAMS:
        t = A['teams'][c]
        teams[c] = {'start': t['purseLeft'], 'slots': t['slots'], 'overseasSlots': t['overseasSlots'],
                    'retained': len(t['retained']), 'retainedOverseas': sum(1 for p in t['retained'] if p.get('overseas'))}
    players = {p['name']: p for p in (A.get('finalList') or {}).get('players', [])}
    return {'season': A['season'], 'start': A['event']['date'] + 'T' + A['event'].get('startIST', '11:00') + ':00+05:30',
            'teams': teams, 'players': players}


# ── Merge ──────────────────────────────────────────────────────────────────────
def _enrich(row, base):
    p = base['players'].get(row['player'])
    if p:
        row['set'] = p.get('setCode') or p.get('set')
        row['lot'] = p.get('sr')
        if row.get('base') is None:
            row['base'] = p.get('base')
        if row.get('role') is None:
            row['role'] = p.get('role')
        if 'overseas' not in row:
            row['overseas'] = bool(p.get('overseas'))
    return row


def read_manual(path, base, checks):
    """Hand-entered rows. Each sold row: {"player", "team", "price"}; unsold: a name or {"player"}."""
    if not path or not os.path.exists(path):
        return [], []
    try:
        with open(path, encoding='utf-8') as f:
            txt = f.read()
        M = json.loads(txt) if txt.strip() else {}
    except Exception as e:
        checks.append({'check': 'manual file', 'ok': False, 'detail': 'could not read it: %s' % str(e)[:120]})
        return [], []
    sold, unsold, bad = [], [], []
    for r in M.get('sold') or []:
        try:
            name = ' '.join(str(r['player']).split())
            team, price = str(r['team']).upper().strip(), float(r['price'])
        except Exception:
            bad.append(str(r)[:60]); continue
        if team not in TEAMS or price <= 0 or (base['players'] and name not in base['players']):
            bad.append(name); continue
        p = base['players'].get(name, {})
        sold.append({'player': name, 'team': team, 'price': round(price, 2), 'base': p.get('base'),
                     'overseas': bool(p.get('overseas')), 'role': p.get('role'), 'rtm': False})
    for r in M.get('unsold') or []:
        name = ' '.join(str(r.get('player') if isinstance(r, dict) else r).split())
        if base['players'] and name not in base['players']:
            bad.append(name); continue
        p = base['players'].get(name, {})
        unsold.append({'player': name, 'base': p.get('base'), 'overseas': bool(p.get('overseas')), 'role': p.get('role')})
    if bad:
        checks.append({'check': 'manual rows', 'ok': False,
                       'detail': 'skipped (name not on the official list, unknown team or no price): ' + ', '.join(bad[:10])})
    return sold, unsold


def build(base, got, errors, prev, manual_path, now):
    """got: {feed: (rawStatus, rows)} for the feeds fetched OK this run; errors: {feed: message}."""
    prev = prev or {}
    checks = []
    prev_rows = {r['player']: r for r in prev.get('sold', [])}

    # Official rows: this run's feed, else the last good official rows.
    if 'sold' in got:
        off_sold = got['sold'][1]
    else:
        off_sold = [r for r in prev.get('sold', []) if r.get('source') == 'official']
    if 'unsold' in got:
        off_unsold = got['unsold'][1]
    else:
        off_unsold = [r for r in prev.get('unsold', []) if r.get('source') == 'official']
    official_teams = got['teams'][1] if 'teams' in got else (prev.get('officialTeams') or None)

    man_sold, man_unsold = read_manual(manual_path, base, checks)
    sold, seen = [], set()
    for r in off_sold:
        r = dict(r, source='official'); seen.add(r['player']); sold.append(r)
    for r in man_sold:
        if r['player'] in seen:
            o = next(x for x in sold if x['player'] == r['player'])
            if (o['team'], o['price']) != (r['team'], r['price']):
                checks.append({'check': 'manual vs official', 'ok': False,
                               'detail': '%s: manual %s %.2f, official %s %.2f (official used)' % (r['player'], r['team'], r['price'], o['team'], o['price'])})
            continue
        seen.add(r['player']); sold.append(dict(r, source='manual'))
    unsold, useen = [], set()
    for src, rows in (('official', off_unsold), ('manual', man_unsold)):
        for r in rows:
            if r['player'] in seen or r['player'] in useen:
                continue  # sold later (e.g. accelerated round) or already listed
            useen.add(r['player']); unsold.append(dict(r, source=src))

    # Order of sale: the feed is sorted by price, so a sale's time is when this tracker first saw it.
    for r in sold:
        _enrich(r, base)
        pr = prev_rows.get(r['player'])
        r['seenAt'] = pr.get('seenAt') if pr and pr.get('seenAt') else iso(now)
    for r in unsold:
        _enrich(r, base)
    sold.sort(key=lambda r: (r['seenAt'], r.get('lot') or 9999, r['player']))
    unsold.sort(key=lambda r: (r.get('lot') or 9999, r['player']))

    # Purses: official purse after retentions minus this auction's spends, checked against the feed.
    purses = {}
    for c in TEAMS:
        b = base['teams'][c]
        mine = [r for r in sold if r['team'] == c]
        spent = round(sum(r['price'] for r in mine), 2)
        os_b = sum(1 for r in mine if r['overseas'])
        e = {'start': b['start'], 'spent': spent, 'left': round(b['start'] - spent, 2), 'bought': len(mine),
             'squad': b['retained'] + len(mine), 'slotsLeft': b['slots'] - len(mine),
             'overseasLeft': b['overseasSlots'] - os_b, 'overseas': b['retainedOverseas'] + os_b}
        if official_teams and c in official_teams:
            o = official_teams[c]
            e['official'] = {'left': o['left'], 'squad': o['players'], 'overseas': o['overseas']}
            e['check'] = 'ok' if abs(o['left'] - e['left']) < 0.005 and o['players'] == e['squad'] and o['overseas'] == e['overseas'] else 'diff'
        purses[c] = e
    diffs = [c for c in TEAMS if purses[c].get('check') == 'diff']
    if official_teams:
        checks.append({'check': 'purses vs official teams feed', 'ok': not diffs,
                       'detail': 'all 10 teams match' if not diffs else 'differs for ' + ', '.join(
                           '%s (ours %.2f, official %.2f)' % (c, purses[c]['left'], purses[c]['official']['left']) for c in diffs)})
    over = [c for c in TEAMS if purses[c]['left'] < -0.004 or purses[c]['slotsLeft'] < 0 or purses[c]['overseasLeft'] < 0]
    if over:
        checks.append({'check': 'purse and slot limits', 'ok': False, 'detail': 'over a limit: ' + ', '.join(over)})

    # Status
    raw = next((got[f][0] for f in ('sold', 'teams', 'unsold') if f in got and got[f][0]), None)
    status = map_status(raw, len(sold)) if raw is not None else None
    if status is None:
        status = prev.get('status') or 'pre'
        if status == 'pre' and sold:
            status = 'live'

    # Errors: keep the first-seen time of an ongoing error so the file only changes when it changes.
    perr = {e['feed']: e for e in (prev.get('source') or {}).get('errors', [])}
    errs = [{'feed': f, 'error': m, 'since': perr[f]['since'] if f in perr and perr[f]['error'] == m else iso(now)}
            for f, m in sorted(errors.items())]
    psrc = prev.get('source') or {}
    season = base['season']
    return {
        'season': season,
        'status': status,
        'officialStatus': raw if raw is not None else prev.get('officialStatus'),
        'start': base['start'],
        'updated': None, 'checked': None,
        'source': {'label': 'iplt20.com auction feeds (the JSON behind the official auction page)',
                   'page': PAGE.format(season=season),
                   'feeds': API.format(season=season, feed='{sold,unsold,teams}'),
                   'ok': not errs and bool(got),
                   'lastOk': iso(now) if got else psrc.get('lastOk'),
                   'errors': errs},
        'counts': {'sold': len(sold), 'unsold': len(unsold), 'spent': round(sum(r['price'] for r in sold), 2),
                   'overseasSold': sum(1 for r in sold if r['overseas']),
                   'manual': sum(1 for r in sold if r['source'] == 'manual') + sum(1 for r in unsold if r['source'] == 'manual')},
        'sold': sold, 'unsold': unsold, 'purses': purses,
        'officialTeams': official_teams,
        'checks': checks,
    }


def _core(d):
    d = json.loads(json.dumps(d))
    for k in ('updated', 'checked'):
        d.pop(k, None)
    (d.get('source') or {}).pop('lastOk', None)
    return json.dumps(d, sort_keys=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--season', type=int, default=2027)
    ap.add_argument('--baseline', default=None, help='data/auction/<season>.json')
    ap.add_argument('--out', default=None)
    ap.add_argument('--manual', default=None)
    ap.add_argument('--fixture-dir', default=None, help='read sold/unsold/teams .json from here instead of iplt20.com')
    ap.add_argument('--force', action='store_true', help='fetch even outside the auction window')
    ap.add_argument('--now', default=None, help='ISO time (tests)')
    a = ap.parse_args(argv)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    baseline = a.baseline or os.path.join(root, 'data', 'auction', '%d.json' % a.season)
    out = a.out or os.path.join(root, 'data', 'auction', 'live-%d.json' % a.season)
    manual = a.manual if a.manual is not None else os.path.join(root, 'data', 'auction', 'live-%d-manual.json' % a.season)
    now = parse_iso(a.now) if a.now else datetime.now(timezone.utc)

    base = load_baseline(baseline)
    prev = None
    if os.path.exists(out):
        try:
            with open(out, encoding='utf-8') as f:
                prev = json.load(f)
        except Exception as e:
            print('previous file unreadable (%s); starting fresh' % e)

    windows = os.environ.get('AUCTION_WINDOWS') or DEFAULT_WINDOWS
    do_fetch = a.force or bool(a.fixture_dir) or in_window(now, windows)
    if do_fetch and prev and prev.get('status') == 'done' and not a.force and not a.fixture_dir:
        last = parse_iso(prev.get('updated'))
        if last and now - last > DONE_IDLE:
            do_fetch = False
            print('auction complete and unchanged for over an hour; not polling')
    got, errors = {}, {}
    if do_fetch:
        for feed in FEEDS:
            try:
                got[feed] = PARSERS[feed](fetch(a.season, feed, a.fixture_dir), a.season)
            except FeedError as e:
                errors[feed] = str(e)
        print('fetched: %s; errors: %s' % (', '.join(sorted(got)) or 'none', errors or 'none'))
    else:
        print('outside the auction window (%s): merging manual rows only' % windows)

    new = build(base, got, errors, prev, manual, now)
    if not do_fetch and prev:  # keep the last fetch's source record untouched
        new['source'] = prev.get('source', new['source'])
        new['officialStatus'] = prev.get('officialStatus')
    changed = prev is None or _core(new) != _core(prev)
    beat = (not changed and new['status'] == 'live' and do_fetch and
            (parse_iso((prev or {}).get('checked')) or now - HEARTBEAT) <= now - HEARTBEAT)
    if not changed and not beat:
        print('no change: %s, %d sold, %d unsold' % (new['status'], new['counts']['sold'], new['counts']['unsold']))
        return 0
    new['updated'] = iso(now) if changed else prev.get('updated')
    new['checked'] = iso(now)
    tmp = out + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(new, f, ensure_ascii=False, indent=1)
        f.write('\n')
    os.replace(tmp, out)
    print('%s: %s, %d sold (%.2f cr), %d unsold%s' % ('wrote' if changed else 'heartbeat', new['status'], new['counts']['sold'],
                                                     new['counts']['spent'], new['counts']['unsold'],
                                                     '; checks: ' + '; '.join(c['detail'] for c in new['checks'] if not c['ok']) if any(not c['ok'] for c in new['checks']) else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
