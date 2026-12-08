/* IPLBuzz Hub — Auction 2027 + All-time History.
 * Data: data/auction/2027.json (official IPL advisories, hand-verified)
 *       data/history/*.json   (built from Cricsheet by .github/workflows/build-data.yml)
 * One derivation site per concept: anything computed here is computed once, in this file. */
(function () {
  'use strict';

  var AUCTION_URL = 'data/auction/2027.json';
  var H = 'data/history/';
  var AUCTION_START = new Date('2026-12-16T11:00:00+05:30');
  var EXTRA = {
    DCG: { name: 'Deccan Chargers', color: '#8a96a8', note: 'Hyderabad franchise, 2008-2012. Separate from Sunrisers.' }, KTK: { name: 'Kochi Tuskers Kerala', color: '#e86a1d' },
    PWI: { name: 'Pune Warriors', color: '#2f9be3' }, RPS: { name: 'Rising Pune Supergiant', color: '#c2187e' },
    GL: { name: 'Gujarat Lions', color: '#e04f16' }
  };
  var CURRENT = ['CSK', 'MI', 'RCB', 'KKR', 'SRH', 'DC', 'PBKS', 'RR', 'GT', 'LSG'];

  function team(c) {
    var T = (typeof TEAMS !== 'undefined' && TEAMS[c]) || EXTRA[c];
    return T || { name: c, color: '#4a5878' };
  }
  function loading(text, kind) {
    return window.Loader ? Loader.block(text, kind) : '<div class="hb-loading">' + text + '</div>';
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }
  function logo(c, cls) {
    var t = team(c);
    var src = window.Badges ? Badges.team(c, t.color) : '';
    if (src) return '<img class="hb-logo ' + (cls || '') + '" src="' + src + '" alt="' + esc(c) + '">';
    return '<span class="hb-logo hb-fb ' + (cls || '') + '" style="background:' + t.color + '">' + esc(c) + '</span>';
  }
  function cr(n) { return '₹' + Number(n).toFixed(2) + ' cr'; }
  function fmt(n) { return n == null ? '–' : Number(n).toLocaleString('en-IN'); }

  var cache = {};
  function getJSON(u) {
    if (!cache[u]) {
      cache[u] = fetch(u, { cache: 'no-cache' }).then(function (r) {
        if (!r.ok) throw new Error(u + ' ' + r.status);
        return r.json();
      });
      cache[u].catch(function () { delete cache[u]; });
    }
    return cache[u];
  }

  // ── Player matching: official full names → Cricsheet names ("Virat Kohli" → "V Kohli").
  // Only a single unambiguous candidate counts; otherwise we show no stats rather than guess.
  var idx = null, ALIAS = {};
  function buildIndex(players) {
    var bySur = {};
    Object.keys(players).forEach(function (n) {
      var p = n.split(' ');
      var sur = p[p.length - 1].toLowerCase();
      (bySur[sur] = bySur[sur] || []).push(n);
    });
    return { players: players, bySur: bySur };
  }
  function findCareer(full) {
    if (!idx) return null;
    if (ALIAS[full] && idx.players[ALIAS[full]]) return { name: ALIAS[full], rec: idx.players[ALIAS[full]] };
    if (idx.players[full]) return { name: full, rec: idx.players[full] };
    var parts = full.replace(/\./g, ' ').split(/\s+/).filter(Boolean);
    if (parts.length < 2) return null;
    var sur = parts[parts.length - 1].toLowerCase(), first = parts[0];
    var cands = (idx.bySur[sur] || []).filter(function (n) {
      var p = n.split(' ');
      if (p.length < 2) return false;
      if (p[0] === first) return true;
      return /^[A-Z]{1,3}$/.test(p[0]) && p[0].charAt(0) === first.charAt(0).toUpperCase();
    });
    var recent = cands.filter(function (n) { var s = idx.players[n].seasons; return s[s.length - 1] >= 2024; });
    var pick = recent.length === 1 ? recent[0] : (cands.length === 1 ? cands[0] : null);
    return pick ? { name: pick, rec: idx.players[pick] } : null;
  }
  function careerLine(full) {
    var c = findCareer(full);
    if (!c) return idx ? 'No IPL record found' : '';
    var r = c.rec, out = [r.m + (r.m === 1 ? ' IPL match' : ' IPL matches')];
    var bat = r.bat, bowl = r.bowl;
    var bowlFirst = bowl && bowl.wkts >= 10 && (!bat || bat.runs < bowl.wkts * 15);
    var b = bat && bat.runs >= 50 ? fmt(bat.runs) + ' runs · SR ' + bat.sr : null;
    var w = bowl && bowl.wkts > 0 ? bowl.wkts + (bowl.wkts === 1 ? ' wkt' : ' wkts') + ' · Econ ' + bowl.econ : null;
    if (bowlFirst) { if (w) out.push(w); if (b) out.push(b); } else { if (b) out.push(b); if (w) out.push(w); }
    return out.join(' · ');
  }

  // ═══════════════ AUCTION 2027 ═══════════════
  var timer = null;
  function countdownHTML() {
    var ms = AUCTION_START - Date.now();
    if (ms <= 0) {
      return ms > -12 * 3600e3 ? '<div class="hb-chip gold">Auction underway in Goa</div>' : '<div class="hb-chip">Auction complete</div>';
    }
    var d = Math.floor(ms / 864e5), h = Math.floor(ms / 36e5) % 24, m = Math.floor(ms / 6e4) % 60, s = Math.floor(ms / 1e3) % 60;
    return [[d, 'Days'], [h, 'Hrs'], [m, 'Min'], [s, 'Sec']].map(function (x) {
      return '<div><b>' + String(x[0]).padStart(2, '0') + '</b><span>' + x[1] + '</span></div>';
    }).join('');
  }
  function tick() {
    document.querySelectorAll('[data-hb-count]').forEach(function (el) { el.innerHTML = countdownHTML(); });
  }
  function startTimer() { if (!timer) timer = setInterval(tick, 1000); }

  function plCard(p, extra) {
    return '<div class="hb-p"><div><span>' + esc(p.name) + '</span>' +
      (p.overseas ? '<span class="hb-tag os">Overseas</span>' : '') +
      (p.traded ? '<span class="hb-tag tr">Traded in</span>' : '') +
      '<small>' + esc(careerLine(p.name)) + '</small></div>' + (extra || '') + '</div>';
  }

  function teamDetail(code, t, rules) {
    var squad = t.retained.length, os = t.retained.filter(function (p) { return p.overseas; }).length;
    var must = Math.max(0, rules.squadMin - squad);
    return '<div class="hb-card hb-team">' +
      '<div class="hb-thead">' + logo(code) + '<div><h3 style="margin:0">' + esc(team(code).name) + '</h3>' +
      '<div class="hb-chips"><span class="hb-chip gold">' + cr(t.purseLeft) + ' left</span>' +
      '<span class="hb-chip">' + squad + ' retained (' + os + ' overseas)</span>' +
      '<span class="hb-chip">' + t.slots + ' slots · ' + t.overseasSlots + ' overseas</span>' +
      (must ? '<span class="hb-chip warn">Must buy at least ' + must + '</span>' : '') + '</div></div></div>' +
      '<div class="hb-grp">Retained · ' + squad + '</div><div class="hb-plist">' + t.retained.map(function (p) { return plCard(p); }).join('') + '</div>' +
      '<div class="hb-grp">Released · ' + t.released.length + '</div><div class="hb-plist">' + t.released.map(function (p) { return plCard(p); }).join('') + '</div>' +
      '</div>';
  }

  // ── Auction pool with fair prices. Data: data/auction/fair-2027.json, built daily by
  // scripts/build_fair_prices.py (official final list when published, else the released players).
  var ROLE = { bat: 'Batter', bowl: 'Bowler', ar: 'All-rounder', wk: 'Keeper' };
  var ROLE_PL = {};
  Object.keys(ROLE).forEach(function (k) { ROLE_PL[k] = function (n) { var w = ROLE[k].toLowerCase(); return n === 1 ? w : w + 's'; }; });
  var poolState = { q: '', team: '', os: 'all', role: '', sort: 'fair', all: false };
  function crs(n) { return n == null ? '–' : '₹' + (Number(n) >= 10 ? Number(n).toFixed(1) : Number(n).toFixed(2)); }
  function sgn(n) { n = Number(n); return (n > 0 ? '+' : n < 0 ? '−' : '') + Math.abs(n).toFixed(0); }
  function stamp(iso) {
    var d = iso ? new Date(iso) : null;
    if (!d || isNaN(d)) return '';
    return d.toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: true }) + ' IST';
  }
  function poolRows(A, F) {
    if (F) return F.players.map(function (e) { return { p: e, from: e.releasedBy || null }; });
    var rows = [];
    Object.keys(A.teams).forEach(function (c) {
      A.teams[c].released.forEach(function (p) { rows.push({ p: { name: p.name, overseas: p.overseas, fair: null, why: 'fair prices not built yet' }, from: c }); });
    });
    return rows;
  }
  function fairLine(e) {
    var bits = [];
    if (e.role) bits.push(ROLE[e.role]);
    if (e.set) bits.push('Set ' + esc(e.set));
    if (e.base) bits.push('Base ' + crs(e.base));
    if (e.inFinal === false) bits.push('<span class="rc-neg">Not in the final list</span>');
    var line2;
    if (e.fair == null) line2 = esc(e.why || 'No IPL data 2025–26');
    else {
      var yrs = Object.keys(e.seasons || {});
      line2 = e.matches + (e.matches === 1 ? ' match' : ' matches') + ' in ' + yrs.join(' & ') + ' · ' +
        '<span class="' + (e.var >= 0 ? 'rc-pos' : 'rc-neg') + '">' + sgn(e.var) + '</span> runs over a fringe player' +
        (e.small ? ' · small sample' : '');
    }
    return '<div class="rc-line">' + bits.join(' · ') + '</div><div class="rc-line rc-dim">' + line2 + '</div>';
  }
  function fairCell(e) {
    if (e.fair == null) return '<td class="n rc-dim">–</td>';
    return '<td class="n"><b class="fp-v">' + crs(e.fair) + '</b><div class="rc-sm2">' + crs(e.lo) + '–' + crs(e.hi) + '</div>' +
      (e.atBase ? '<div class="rc-sm2">at base</div>' : '') + '</td>';
  }
  function renderPool(A, F) {
    var rows = poolRows(A, F);
    var q = poolState.q.toLowerCase();
    rows = rows.filter(function (r) {
      if (q && r.p.name.toLowerCase().indexOf(q) < 0 && String(r.p.alsoKnownAs || '').toLowerCase().indexOf(q) < 0) return false;
      if (poolState.team && r.from !== poolState.team && r.p.team26 !== poolState.team) return false;
      if (poolState.os === 'os' && !r.p.overseas) return false;
      if (poolState.os === 'ind' && r.p.overseas) return false;
      if (poolState.role && r.p.role !== poolState.role) return false;
      return true;
    });
    var key = {
      fair: function (r) { return r.p.fair == null ? -1 : r.p.fair + (r.p.var || 0) / 1e4; },
      value: function (r) { return r.p.var == null ? -1e9 : r.p.var; },
      base: function (r) { return r.p.base == null ? -1 : r.p.base + (r.p.fair || 0) / 1e3; },
      list: function (r) { return -(r.p.sr || 999); }
    }[poolState.sort] || function () { return 0; };
    rows.sort(function (a, b) { return ((a.p.inFinal === false) - (b.p.inFinal === false)) || key(b) - key(a); });
    var el = document.getElementById('hb-pool-body');
    if (!el) return;
    var total = rows.length, shown = poolState.all || q ? rows : rows.slice(0, 15);
    el.innerHTML = total ? '<div class="hb-scroll"><table class="hb-tbl fp-tbl"><thead><tr><th>Player</th><th class="n">Fair price</th>' +
      (F && F.finalList ? '<th class="n hide-sm">Base</th>' : '') + '</tr></thead><tbody>' +
      shown.map(function (r) {
        var e = r.p;
        return '<tr><td><b>' + esc(e.name) + '</b>' + (e.overseas ? '<span class="hb-tag os">Overseas</span>' : '') +
          (r.from ? '<span class="hb-tag st">Ex-' + esc(r.from) + '</span>' : '') +
          fairLine(e) + '</td>' + fairCell(e) +
          (F && F.finalList ? '<td class="n hide-sm">' + crs(e.base) + '</td>' : '') + '</tr>';
      }).join('') + '</tbody></table></div>' +
      (shown.length < total ? '<div style="text-align:center;margin-top:12px"><button class="hb-chip gold" id="hb-pool-more" style="cursor:pointer;font-size:13px;padding:6px 14px">Show all ' + total + '</button></div>' : '')
      : '<div class="hb-empty">No player matches that filter.</div>';
    var more = document.getElementById('hb-pool-more');
    if (more) more.onclick = function () { poolState.all = true; renderPool(A, F); };
  }
  function poolSection(A, F) {
    var T = A.totals, FL = F && F.finalList;
    var sub = FL
      ? 'The official final list: ' + FL.count + ' players for ' + T.slots + ' slots (' + T.overseasSlots + ' overseas). Fair price is our estimate, with a range; sort by fair price, value or base price.'
      : T.released + ' players released by the ten teams (' + T.releasedOverseas + ' overseas). The final list is not available yet, so this shows the released players.';
    return '<div class="hb-sec"><h3>' + (FL ? 'Auction pool · fair prices' : 'Released players') + '</h3><div class="hb-sub" style="margin:-6px 0 12px">' + sub + '</div>' +
      '<div class="hb-filters"><input class="hb-input" id="hb-pool-q" placeholder="Search a player" value="' + esc(poolState.q) + '">' +
      '<select class="hb-select" id="hb-pool-team"><option value="">All 2026 teams</option>' + CURRENT.map(function (c) { return '<option' + (poolState.team === c ? ' selected' : '') + '>' + c + '</option>'; }).join('') + '</select>' +
      '<select class="hb-select" id="hb-pool-role"><option value="">All roles</option>' + Object.keys(ROLE).map(function (k) { return '<option value="' + k + '"' + (poolState.role === k ? ' selected' : '') + '>' + ROLE[k] + '</option>'; }).join('') + '</select>' +
      '<span class="hb-seg" id="hb-pool-os">' + [['all', 'All'], ['ind', 'Indian'], ['os', 'Overseas']].map(function (x) { return '<button data-v="' + x[0] + '" class="' + (poolState.os === x[0] ? 'on' : '') + '">' + x[1] + '</button>'; }).join('') + '</span>' +
      (F ? '<span class="hb-seg" id="hb-pool-sort">' + [['fair', 'Fair price'], ['value', 'Value'], ['base', 'Base']].concat(FL ? [['list', 'List order']] : []).map(function (x) { return '<button data-v="' + x[0] + '" class="' + (poolState.sort === x[0] ? 'on' : '') + '">' + x[1] + '</button>'; }).join('') + '</span>' : '') +
      '</div><div class="hb-card" id="hb-pool-body"></div></div>';
  }
  function targetsSection(A, F) {
    if (!F) return '';
    var codes = Object.keys(A.teams).sort(function (a, b) { return A.teams[b].purseLeft - A.teams[a].purseLeft; });
    return '<div class="hb-sec"><h3>Best value targets</h3><div class="hb-sub" style="margin:-6px 0 12px">For each team: the players who add the most runs over a fringe player for the money, at fair price, within its slots, overseas slots and purse. A player in a role the retained squad is short of counts a little more (squad template: 2 keepers, 5 batters, 6 all-rounders, 8 bowlers). Value means runs per crore, so the priciest names are often left out.</div>' +
      '<div class="fp-grid">' + codes.map(function (c) {
        var t = A.teams[c], P = F.teams[c];
        if (!P) return '';
        return '<div class="hb-card fp-team" style="--c:' + team(c).color + '"><div class="hb-thead">' + logo(c, 'sm') +
          '<div style="min-width:0"><div class="hb-rname">' + esc(team(c).name) + '</div>' +
          '<div class="hb-chips"><span class="hb-chip gold">' + cr(t.purseLeft) + '</span><span class="hb-chip">' + t.slots + ' slots · ' + t.overseasSlots + ' overseas</span>' +
          (Object.keys(P.needs || {}).length ? '<span class="hb-chip warn">Short of ' + Object.keys(P.needs).map(function (k) { return P.needs[k] + ' ' + ROLE_PL[k](P.needs[k]); }).join(', ') + '</span>' : '') +
          '</div></div></div>' +
          (P.targets.length ? P.targets.slice(0, 5).map(function (x, i) {
            return '<div class="fp-li"><span class="hb-rk' + (i === 0 ? ' r1' : '') + '">' + (i + 1) + '</span><div style="min-width:0"><b>' + esc(x.name) + '</b>' +
              (x.overseas ? '<span class="hb-tag os">OS</span>' : '') +
              '<div class="rc-line rc-dim">' + (ROLE[x.role] || '') + (x.need ? ' <span class="fp-need">fills a gap</span>' : '') + ' · <span class="rc-pos">' + sgn(x.var) + '</span> runs</div></div>' +
              '<div class="n"><b class="fp-v">' + crs(x.fair) + '</b><div class="rc-sm2">' + crs(x.lo) + '–' + crs(x.hi) + '</div></div></div>';
          }).join('') : '<div class="hb-empty">No priced player fits.</div>') +
          '<div class="rc-line rc-dim" style="margin-top:8px">' + (P.targets.length > 5 ? (P.targets.length - 5) + ' more in the plan · ' : '') +
          'Plan costs ' + crs(P.spend) + ' cr' + (P.fill ? ', ' + P.fill + ' slot' + (P.fill > 1 ? 's' : '') + ' left for base-price picks' : '') + '</div></div>';
      }).join('') + '</div></div>';
  }
  function howSection(F) {
    if (!F) return '';
    var M = F.model, FL = F.finalList;
    return '<div class="hb-sec"><h3>How fair prices work</h3><div class="hb-card rc-how">' +
      '<p><b>Form.</b> Runs Added per match from IPL 2026 (60%) and 2025 (40%), times the matches a player usually plays (up to 14). Few matches pull a player toward a fringe player’s level. Value is the runs the player adds over a fringe player (those who played 1–4 games average ' + M.replacementPerMatch + ' a match).</p>' +
      '<p><b>Price.</b> A mini auction prices players against the others on offer, so the ' + M.curvePlayers + ' players in this pool with 2025–26 IPL data are ranked on value, and each rank is given the same rank among the ' + M.miniPrices + ' prices paid at the 2026 mini auction (median ₹' + M.miniMedian + ' cr, top ₹' + M.miniMax + ' cr). The best in a thin pool can go for star money. Mega-auction prices run higher and are not used. A fair price never goes below the official base price.</p>' +
      '<p><b>Range.</b> One standard error of the form estimate either side: the fewer matches, the wider the range.</p>' +
      '<p><b>Be careful.</b> Runs Added repeats weakly from one season to the next (r = ' + M.yearToYearR + ' over ' + M.yearToYearPlayers + ' players), and past prices barely track it (r = ' + M.priceImpactR + '), so read fair prices as a guide to recent IPL form, not a forecast. Players with no IPL matches in 2025–26 get no fair price. Fielding, keeping, captaincy, other leagues and international form are not counted.</p></div>' +
      '<div class="hb-note">' + (FL ? 'Pool: <a href="' + esc(FL.url) + '" target="_blank" rel="noopener">IPL final auction list, ' + esc(FL.date) + '</a> (<a href="' + esc(FL.pdf) + '" target="_blank" rel="noopener">PDF</a>), reconciled with the advisory’s counts. ' : 'The official final list could not be read, so the pool is the released players. ') +
      'Prices: 2026 mini auction. Form: <a href="https://cricsheet.org" target="_blank" rel="noopener">Cricsheet</a> ball-by-ball records (ODbL).</div></div>';
  }

  // Auction view = two tabs: the IPL 2027 hub (live) and report cards for past auctions.
  var LIVE_URL = 'data/auction/live-2027.json';
  var onAuctionDay = Date.now() > AUCTION_START - 2 * 3600e3 && Date.now() < AUCTION_START + 40 * 3600e3;
  var auctionTab = onAuctionDay ? 'track' : 'live';
  function renderAuction() {
    var host = document.getElementById('auction-content');
    if (!host) return;
    host.innerHTML = '<div class="hb" style="padding-bottom:0"><div class="atabs hb-atabs" id="hb-auc-tabs">' +
      [['live', 'IPL 2027 auction'], ['track', 'Live tracker'], ['report', 'Report cards 2025–26']].map(function (t) {
        return '<button class="atab' + (auctionTab === t[0] ? ' on' : '') + '" data-t="' + t[0] + '">' +
          (t[0] === 'track' ? '<i class="lt-dot"></i>' : '') + t[1] + '</button>';
      }).join('') + '</div></div><div id="hb-auc-body"></div>';
    host.querySelectorAll('#hb-auc-tabs .atab').forEach(function (b) {
      b.addEventListener('click', function () {
        if (auctionTab === b.getAttribute('data-t')) return;
        auctionTab = b.getAttribute('data-t');
        renderAuction();
      });
    });
    var body = document.getElementById('hb-auc-body');
    clearTimeout(trackTimer);
    if (auctionTab === 'report') renderReport(body); else if (auctionTab === 'track') renderTrack(body); else renderLive(body);
  }

  function renderLive(root) {
    root.innerHTML = loading('Loading the auction hub…', 'hub');
    Promise.all([getJSON(AUCTION_URL), getJSON(H + 'players.json').catch(function () { return null; }),
      getJSON('data/auction/fair-2027.json').catch(function () { return null; })]).then(function (res) {
      var A = res[0], F = res[2];
      ALIAS = A.cricsheetNames || {};
      if (res[1] && !idx) idx = buildIndex(res[1]);
      var codes = Object.keys(A.teams).sort(function (a, b) { return A.teams[b].purseLeft - A.teams[a].purseLeft; });
      var maxP = A.teams[codes[0]].purseLeft;
      var R = A.rules, T = A.totals, G = A.register;

      var html = '<div class="hb">' +
        '<div class="hb-hero reveal in"><div class="hb-kicker">IPL ' + A.season + ' · Player Auction</div>' +
        '<h2>The ' + esc(A.type.toLowerCase()) + ' is on</h2>' +
        '<div class="hb-meta"><span><b>Wed, 16 Dec 2026</b></span><span><b>' + esc(A.event.venue) + '</b></span><span><b>11:00 AM IST</b></span></div>' +
        '<div class="hb-count" data-hb-count>' + countdownHTML() + '</div>' +
        (F ? '<div class="hb-meta fp-stamp"><span>Data refreshed <b>' + esc(stamp(F.generatedAt)) + '</b></span></div>' : '') +
        '<div class="hb-kpis">' +
        '<div class="hb-kpi"><b>' + cr(T.purseLeft) + '</b><span>Combined purse</span></div>' +
        '<div class="hb-kpi"><b>' + T.slots + '</b><span>Slots to fill</span></div>' +
        '<div class="hb-kpi"><b>' + T.overseasSlots + '</b><span>Overseas slots</span></div>' +
        '<div class="hb-kpi"><b>' + fmt(G.total) + '</b><span>Players registered</span></div>' +
        '</div></div>' +

        '<div class="hb-sec"><h3>Purse race</h3><div class="hb-sub" style="margin:-6px 0 12px">Money left after retentions. Tap a team for its squad.</div><div class="hb-race">' +
        codes.map(function (c) {
          var t = A.teams[c], col = team(c).color, must = Math.max(0, R.squadMin - t.retained.length);
          return '<div class="hb-rrow" data-team="' + c + '">' + logo(c) +
            '<div><div class="hb-rname">' + esc(team(c).name) + '</div>' +
            '<div class="hb-bar"><i style="width:' + (100 * t.purseLeft / maxP).toFixed(1) + '%;background:linear-gradient(90deg,' + col + ',var(--gold))"></i></div>' +
            '<div class="hb-chips"><span class="hb-chip">' + t.slots + ' slots</span><span class="hb-chip">' + t.overseasSlots + ' overseas</span>' +
            '<span class="hb-chip">' + cr(t.purseLeft / t.slots) + ' per slot</span>' +
            (must ? '<span class="hb-chip warn">Must buy ' + must + '</span>' : '') + '</div></div>' +
            '<div class="hb-rnum"><b>' + Number(t.purseLeft).toFixed(2) + '</b><span>₹ crore</span></div></div>' +
            '<div class="hb-tslot" id="hb-team-' + c + '"></div>';
        }).join('') + '</div></div>' +

        poolSection(A, F) + targetsSection(A, F) +

        '<div class="hb-sec"><h3>Who is in the register</h3><div class="hb-card">' +
        '<div class="hb-sub" style="margin:0 0 10px">' + fmt(G.total) + ' players: ' + fmt(G.indian) + ' Indian and ' + G.overseas + ' overseas from ' + G.countries + ' countries.' + (F && F.finalList ? ' The official final list of ' + F.finalList.count + ' players (' + esc(F.finalList.date) + ') is the auction pool above.' : ' The final shortlist and sets come out before the auction.') + '</div>' +
        barList(G.categories) + '<div class="hb-grp">Overseas players by country</div>' +
        barList(Object.keys(G.byCountry).filter(function (k) { return k !== 'India'; }).reduce(function (o, k) { o[k] = G.byCountry[k]; return o; }, {})) +
        '</div></div>' +

        '<div class="hb-sec"><h3>Auction rules</h3><div class="hb-card"><div class="hb-kpis" style="margin-top:0">' +
        '<div class="hb-kpi"><b>' + cr(R.purse) + '</b><span>Purse per team</span></div>' +
        '<div class="hb-kpi"><b>' + R.squadMin + '–' + R.squadMax + '</b><span>Squad size</span></div>' +
        '<div class="hb-kpi"><b>' + R.overseasMax + '</b><span>Max overseas in squad</span></div>' +
        '<div class="hb-kpi"><b>' + (R.rtm ? 'Yes' : 'No') + '</b><span>Right to Match</span></div></div>' +
        '<div class="hb-note">At most ' + R.overseasInXI + ' overseas players in a playing XI. ' + esc(A.rulesSource) + '.</div></div></div>' +

        howSection(F) +
        '<div class="hb-note">Sources: ' + A.sources.map(function (s) { return '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.label) + '</a>'; }).join(' · ') +
        '. Checked ' + esc(A.verifiedAt) + '. ' + A.notes.map(esc).join(' ') +
        (idx ? ' Career figures are IPL only, from Cricsheet ball-by-ball records.' : ' Career figures load once the history data is built.') + '</div>' +
        '</div>';
      root.innerHTML = html;
      startTimer();
      renderPool(A, F);

      root.querySelectorAll('.hb-rrow').forEach(function (row) {
        row.addEventListener('click', function () {
          var c = row.getAttribute('data-team'), slot = document.getElementById('hb-team-' + c);
          if (slot.innerHTML) { slot.innerHTML = ''; return; }
          root.querySelectorAll('.hb-tslot').forEach(function (s) { s.innerHTML = ''; });
          slot.innerHTML = teamDetail(c, A.teams[c], R);
          slot.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        });
      });
      document.getElementById('hb-pool-q').addEventListener('input', function (e) { poolState.q = e.target.value; renderPool(A, F); });
      document.getElementById('hb-pool-team').addEventListener('change', function (e) { poolState.team = e.target.value; renderPool(A, F); });
      document.getElementById('hb-pool-role').addEventListener('change', function (e) { poolState.role = e.target.value; renderPool(A, F); });
      ['os', 'sort'].forEach(function (k) {
        document.querySelectorAll('#hb-pool-' + k + ' button').forEach(function (b) {
          b.addEventListener('click', function () {
            poolState[k] = b.getAttribute('data-v');
            document.querySelectorAll('#hb-pool-' + k + ' button').forEach(function (x) { x.classList.toggle('on', x === b); });
            renderPool(A, F);
          });
        });
      });
    }).catch(function (e) {
      root.innerHTML = '<div class="hb"><div class="hb-empty">The auction data could not load. Check your connection and try again.</div></div>';
      console.error(e);
    });
  }

  // ═══════════════ LIVE AUCTION TRACKER ═══════════════
  // Data: data/auction/live-2027.json, written by scripts/poll_auction.py (Live auction tracker
  // workflow) from the official iplt20.com auction feeds, with a hand-edited fallback file.
  var trackTimer = null, trackState = { all: false, team: null };
  var VERDICT = { bargain: ['Bargain', 'steal'], fair: ['Fair', 'fair'], over: ['Overpaid', 'over'], none: ['No fair price', 'st'] };
  function hhmm(iso) {
    var d = iso ? new Date(iso) : null;
    if (!d || isNaN(d)) return '–';
    return d.toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hour12: true }) + ' IST';
  }
  function fairIndex(F) {
    var m = {};
    if (F) F.players.forEach(function (p) { m[p.name] = p; });
    return m;
  }
  function verdict(r, FI) {
    var f = FI[r.player];
    if (!f || f.fair == null) return 'none';
    if (r.price < f.lo - 0.001) return 'bargain';
    if (r.price > f.hi + 0.001) return 'over';
    return 'fair';
  }
  function verdictChip(v) { return '<span class="rc-g ' + VERDICT[v][1] + '">' + VERDICT[v][0] + '</span>'; }
  function saleRow(r, FI) {
    var f = FI[r.player], v = verdict(r, FI);
    var bits = [esc(team(r.team).name)];
    if (r.set) bits.push('Set ' + esc(r.set));
    if (r.base != null) bits.push('Base ' + crs(r.base));
    return '<div class="lt-sale">' + logo(r.team) +
      '<div style="min-width:0"><b>' + esc(r.player) + '</b>' + (r.overseas ? '<span class="hb-tag os">OS</span>' : '') +
      (r.source === 'manual' ? '<span class="hb-tag st">Entered by hand</span>' : '') +
      '<div class="rc-line">' + bits.join(' · ') + '</div>' +
      '<div class="rc-line rc-dim">' + (f && f.fair != null ? 'Fair ' + crs(f.fair) + ' (' + crs(f.lo) + '–' + crs(f.hi) + ')' : (f ? 'No IPL data 2025–26' : 'Not in our fair-price pool')) +
      ' · seen ' + hhmm(r.seenAt) + '</div></div>' +
      '<div class="lt-px"><b>' + crs(r.price) + '</b><span>cr</span>' + verdictChip(v) + '</div></div>';
  }
  function trackPurses(L, A, FI) {
    var codes = Object.keys(L.purses).sort(function (a, b) {
      var pa = L.purses[a], pb = L.purses[b];
      return (pb.official ? pb.official.left : pb.left) - (pa.official ? pa.official.left : pa.left);
    });
    var maxP = Math.max.apply(null, codes.map(function (c) { return L.purses[c].start; }));
    return '<div class="hb-race">' + codes.map(function (c) {
      var e = L.purses[c], left = e.left, col = team(c).color;
      var buys = L.sold.filter(function (r) { return r.team === c; });
      var must = Math.max(0, A.rules.squadMin - e.squad);
      return '<div class="hb-rrow lt-row" data-team="' + c + '">' + logo(c) +
        '<div><div class="hb-rname">' + esc(team(c).name) + '</div>' +
        '<div class="hb-bar"><i style="width:' + Math.max(0, 100 * left / maxP).toFixed(1) + '%;background:linear-gradient(90deg,' + col + ',var(--gold))"></i></div>' +
        '<div class="hb-chips">' + (e.bought ? '<span class="hb-chip">' + e.bought + ' bought · ' + crs(e.spent) + ' cr</span>' : '') +
        '<span class="hb-chip">' + e.slotsLeft + ' slots left</span><span class="hb-chip">' + e.overseasLeft + ' overseas left</span>' +
        (must ? '<span class="hb-chip warn">Must buy ' + must + '</span>' : '') +
        (e.check === 'diff' ? '<span class="hb-chip warn">Official purse ' + crs(e.official.left) + ' cr</span>' : '') + '</div></div>' +
        '<div class="hb-rnum"><b>' + Number(left).toFixed(2) + '</b><span>₹ cr left</span></div></div>' +
        '<div class="hb-tslot" id="lt-team-' + c + '">' + (trackState.team === c ?
          '<div class="hb-card lt-buys">' + (buys.length ? buys.slice().reverse().map(function (r) { return saleRow(r, FI); }).join('') : '<div class="hb-empty">No buys yet.</div>') + '</div>' : '') + '</div>';
    }).join('') + '</div>';
  }
  function watchSection(A, F) {
    if (!F) return '';
    var codes = Object.keys(A.teams).sort(function (a, b) { return A.teams[b].purseLeft - A.teams[a].purseLeft; });
    return '<div class="hb-sec"><h3>What to watch</h3><div class="hb-sub" style="margin:-6px 0 12px">The three highest fair prices in each team’s best-value plan. When the bidding starts, each sale is marked Bargain, Fair or Overpaid against the fair range.</div>' +
      '<div class="fp-grid">' + codes.map(function (c) {
        var t = A.teams[c], P = F.teams[c];
        if (!P) return '';
        var top = P.targets.slice().sort(function (a, b) { return b.fair - a.fair; }).slice(0, 3);
        return '<div class="hb-card fp-team" style="--c:' + team(c).color + '"><div class="hb-thead">' + logo(c, 'sm') +
          '<div style="min-width:0"><div class="hb-rname">' + esc(team(c).name) + '</div>' +
          '<div class="hb-chips"><span class="hb-chip gold">' + cr(t.purseLeft) + '</span><span class="hb-chip">' + t.slots + ' slots · ' + t.overseasSlots + ' overseas</span></div></div></div>' +
          (top.length ? top.map(function (x, i) {
            return '<div class="fp-li"><span class="hb-rk' + (i === 0 ? ' r1' : '') + '">' + (i + 1) + '</span><div style="min-width:0"><b>' + esc(x.name) + '</b>' +
              (x.overseas ? '<span class="hb-tag os">OS</span>' : '') + '<div class="rc-line rc-dim">' + (ROLE[x.role] || '') + ' · base ' + crs(x.base) + '</div></div>' +
              '<div class="n"><b class="fp-v">' + crs(x.fair) + '</b><div class="rc-sm2">' + crs(x.lo) + '–' + crs(x.hi) + '</div></div></div>';
          }).join('') : '<div class="hb-empty">No priced player fits.</div>') + '</div>';
      }).join('') + '</div></div>';
  }
  function trackNote(L) {
    return '<div class="hb-note">Source: <a href="' + esc(L.source.page) + '" target="_blank" rel="noopener">official IPL auction page</a> (its sold, unsold and teams feeds), polled about every 5 minutes on auction day. ' +
      'GitHub can start scheduled runs late, so a sale can take longer to show here. This page refreshes itself every 60 seconds while the auction is live. ' +
      'Purses are each team’s official purse after retentions minus its buys, checked against the official purse figures. Sale times are when the tracker first saw the sale. ' +
      'Verdicts compare the price with our fair range (see How fair prices work in the IPL 2027 auction tab).</div>';
  }
  function renderTrack(root, quiet) {
    if (!quiet) root.innerHTML = loading('Loading the live tracker…', 'list');
    Promise.all([fetch(LIVE_URL + '?t=' + Date.now(), { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error(LIVE_URL + ' ' + r.status);
      return r.json();
    }), getJSON(AUCTION_URL), getJSON('data/auction/fair-2027.json').catch(function () { return null; })]).then(function (res) {
      if (auctionTab !== 'track' || !root.isConnected) return;
      var L = res[0], A = res[1], F = res[2], FI = fairIndex(F);
      var started = Date.now() >= AUCTION_START, pre = L.status === 'pre';
      var src = L.source || {}, errs = src.errors || [];
      var stale = L.status === 'live' && L.checked && Date.now() - new Date(L.checked) > 20 * 6e4;
      var counts = { bargain: 0, fair: 0, over: 0, none: 0 };
      L.sold.forEach(function (r) { counts[verdict(r, FI)]++; });
      var recent = L.sold.slice().reverse(), shown = trackState.all ? recent : recent.slice(0, 10);
      var top = L.sold.slice().sort(function (a, b) { return b.price - a.price; })[0];

      var html = '<div class="hb" id="hb-track">' +
        '<div class="hb-hero reveal in"><div class="hb-kicker">IPL ' + L.season + ' · Live auction tracker</div>' +
        '<h2>' + (L.status === 'done' ? 'Auction complete' : L.status === 'live' ? '<i class="lt-dot big"></i>Live from Goa' : started ? 'Waiting for the first sale' : 'Starts Wed 16 Dec, 11:00 AM IST') + '</h2>' +
        (pre && !started ? '<div class="hb-count" data-hb-count>' + countdownHTML() + '</div>' : '') +
        '<div class="hb-meta lt-stamp"><span>Updated <b>' + hhmm(L.updated) + '</b></span>' +
        (L.checked && L.checked !== L.updated ? '<span>Last checked <b>' + hhmm(L.checked) + '</b></span>' : '') +
        '<span>' + (src.ok ? 'Official feed OK' : src.lastOk ? 'Official feed last read ' + hhmm(src.lastOk) : 'Official feed not read yet') + '</span></div>' +
        (pre ? '' : '<div class="hb-kpis">' +
          '<div class="hb-kpi"><b>' + L.counts.sold + '</b><span>Sold</span></div>' +
          '<div class="hb-kpi"><b>' + crs(L.counts.spent) + ' cr</b><span>Spent</span></div>' +
          '<div class="hb-kpi"><b>' + L.counts.unsold + '</b><span>Unsold</span></div>' +
          '<div class="hb-kpi"><b>' + (top ? crs(top.price) + ' cr' : '–') + '</b><span>' + (top ? 'Top buy · ' + esc(top.player) : 'Top buy') + '</span></div></div>') +
        '</div>' +

        (errs.length ? '<div class="hb-card lt-warn">The official feed could not be read since ' + hhmm(errs[0].since) + ' (' + errs.map(function (e) { return esc(e.feed); }).join(', ') +
          '). Showing the last good data' + (L.counts.manual ? ', plus ' + L.counts.manual + ' row' + (L.counts.manual > 1 ? 's' : '') + ' entered by hand' : '') + '.</div>' : '') +
        (stale ? '<div class="hb-card lt-warn">No update for ' + Math.round((Date.now() - new Date(L.checked)) / 6e4) + ' minutes. GitHub may be running the scheduled poll late.</div>' : '') +

        (pre ? '' :
          '<div class="hb-sec"><h3>Latest sales</h3><div class="hb-chips lt-vsum" style="margin:-4px 0 12px">' +
          ['bargain', 'fair', 'over', 'none'].map(function (k) { return '<span class="rc-g ' + VERDICT[k][1] + '">' + VERDICT[k][0] + ' · ' + counts[k] + '</span>'; }).join('') + '</div>' +
          '<div class="hb-card lt-ticker">' + (shown.length ? shown.map(function (r) { return saleRow(r, FI); }).join('') : '<div class="hb-empty">No sales yet.</div>') + '</div>' +
          (recent.length > shown.length ? '<div style="text-align:center;margin-top:12px"><button class="hb-chip gold" id="lt-more" style="cursor:pointer;font-size:13px;padding:6px 14px">Show all ' + recent.length + ' sales</button></div>' : '') + '</div>') +

        '<div class="hb-sec"><h3>Purse race</h3><div class="hb-sub" style="margin:-6px 0 12px">' + (pre ? 'Money, slots and overseas slots each team takes into the auction.' : 'Money left, slots and overseas slots after each sale. Tap a team for its buys.') + '</div>' +
        trackPurses(L, A, FI) + '</div>' +

        (pre ? watchSection(A, F) :
          '<div class="hb-sec"><h3>Unsold · ' + L.unsold.length + '</h3><div class="hb-card">' + (L.unsold.length ? '<div class="lt-unsold">' + L.unsold.map(function (r) {
            return '<span class="lt-u">' + esc(r.player) + (r.overseas ? ' <i>OS</i>' : '') + (r.base != null ? ' <small>' + crs(r.base) + '</small>' : '') + '</span>';
          }).join('') + '</div><div class="rc-line rc-dim" style="margin-top:8px">Unsold players can come back in the accelerated rounds; a later sale moves them to the sales list.</div>' : '<div class="hb-empty">No unsold players yet.</div>') + '</div></div>') +
        trackNote(L) + '</div>';
      root.innerHTML = html;
      if (pre && !started) startTimer();
      var more = document.getElementById('lt-more');
      if (more) more.onclick = function () { trackState.all = true; renderTrack(root, true); };
      root.querySelectorAll('.lt-row').forEach(function (row) {
        row.addEventListener('click', function () {
          if (pre) return;
          var c = row.getAttribute('data-team');
          trackState.team = trackState.team === c ? null : c;
          renderTrack(root, true);
        });
      });
      // Refresh every 60 s while live (and from 30 min before the start, to catch the switch to live).
      clearTimeout(trackTimer);
      if (L.status === 'live' || (pre && Date.now() > AUCTION_START - 30 * 6e4)) {
        trackTimer = setTimeout(function refresh() {
          if (auctionTab !== 'track' || !root.isConnected) return;
          if (document.hidden) { trackTimer = setTimeout(refresh, 60e3); return; }
          renderTrack(root, true);
        }, 60e3);
      }
    }).catch(function (e) {
      if (!quiet) root.innerHTML = '<div class="hb"><div class="hb-empty">The live tracker could not load. Check your connection and try again.</div></div>';
      else { clearTimeout(trackTimer); trackTimer = setTimeout(function () { renderTrack(root, true); }, 60e3); }
      console.error(e);
    });
  }

  // ═══════════════ AUCTION REPORT CARDS (2025 mega, 2026 mini) ═══════════════
  // Data: data/auction/report-<season>.json, built by scripts/build_report_cards.py
  // from the reconciled auction lists and that season's Runs Added figures.
  var rcState = { year: 2025, team: null };
  var GRADE_CLS = { Steal: 'steal', Good: 'good', Fair: 'fair', Overpaid: 'over', Bust: 'bust' };
  var STATUS = { replaced: 'Did not play · replaced', partial: 'Partial season · replaced', unused: 'Did not play', limited: 'Too few games' };
  function signed(n, d) { n = Number(n); return (n > 0 ? '+' : n < 0 ? '−' : '') + Math.abs(n).toFixed(d == null ? 1 : d); }
  function price(n) { return '₹' + (Number(n) % 1 ? Number(n).toFixed(2).replace(/0$/, '') : Number(n)) + ' cr'; }
  function auctionMonth(d) {
    var t = d ? new Date(d + 'T12:00:00') : null;
    return t && !isNaN(t) ? t.toLocaleString('en-GB', { month: 'long', year: 'numeric' }) : '';
  }
  function gradeChip(b) {
    if (b.grade) return '<span class="rc-g ' + GRADE_CLS[b.grade] + '">' + b.grade + '</span>';
    return '<span class="rc-g st">' + (STATUS[b.status] || b.status) + '</span>';
  }
  function statLine(b) {
    var out = [b.m + (b.m === 1 ? ' match' : ' matches')];
    var bat = b.bat, bowl = b.bowl;
    var showBowl = bowl && (bowl.balls >= 24 || bowl.wkts > 0), showBat = bat && (bat.balls >= 10 || !showBowl);
    var batTxt = showBat ? fmt(bat.runs) + ' runs · SR ' + bat.sr : null;
    var bowlTxt = showBowl ? bowl.wkts + (bowl.wkts === 1 ? ' wkt' : ' wkts') + ' · Econ ' + bowl.econ : null;
    var bowlFirst = showBowl && (!showBat || bowl.balls / 6 > bat.balls / 3);
    if (bowlFirst) { if (bowlTxt) out.push(bowlTxt); if (batTxt) out.push(batTxt); }
    else { if (batTxt) out.push(batTxt); if (bowlTxt) out.push(bowlTxt); }
    return out.join(' · ');
  }
  function impactCell(b) {
    if (!b.m) return '<td class="n rc-dim">–</td>';
    return '<td class="n"><b class="' + (b.impact.total >= 0 ? 'rc-pos' : 'rc-neg') + '">' + signed(b.impact.total) + '</b>' +
      '<div class="rc-sm2">' + signed(b.impact.perMatch, 1) + '/m</div></td>';
  }
  function buyRow(b, kindTag) {
    var notes = [];
    if (b.expected != null) notes.push('Price curve expects ' + signed(b.expected, 0));
    if (b.small) notes.push('small sample');
    if (b.replaced) notes.push((b.status === 'graded' ? 'Replaced late' : 'Replaced') + ' (' + esc(b.replaced.reason) + (b.replaced.by ? ', by ' + esc(b.replaced.by) : '') + ')');
    if (b.per10 != null) notes.push('<span class="rc-only-sm">' + price(b.per10) + ' per 10 runs</span>');
    return '<tr><td><b>' + esc(b.name) + '</b>' + (kindTag || '') +
      '<div class="rc-line">' + esc(statLine(b)) + '</div>' +
      (notes.length ? '<div class="rc-line rc-dim">' + notes.join(' · ') + '</div>' : '') + '</td>' +
      '<td class="n">' + price(b.price) + '</td>' + impactCell(b) +
      '<td class="n hide-sm">' + (b.per10 != null ? price(b.per10) : '<span class="rc-dim">–</span>') + '</td>' +
      (kindTag === undefined ? '<td class="rc-gc">' + gradeChip(b) + '</td>' : '') + '</tr>';
  }
  function rcTeamDetail(code, t, R) {
    var mega = /mega/i.test(R.auction);
    var head = '<thead><tr><th>Player · ' + R.season + ' season</th><th class="n">Price</th><th class="n">Impact</th><th class="n hide-sm">₹ / 10 runs</th>';
    var keepNote = mega
      ? 'Retention prices are fixed slabs set by the IPL rules, not bids, so retentions are not graded.'
      : 'These players carried over on their existing contracts (or came by trade), so their prices are not bids and they are not graded.';
    return '<div class="hb-card rc-detail">' +
      '<div class="hb-thead">' + logo(code) + '<div><h3 style="margin:0">' + esc(team(code).name) + '</h3>' +
      '<div class="hb-chips"><span class="hb-chip gold">' + price(t.spend) + ' on ' + t.buys.length + ' buys</span>' +
      '<span class="hb-chip">' + t.graded + ' graded</span>' +
      (t.idleSpend ? '<span class="hb-chip warn">' + price(t.idleSpend) + ' on buys with under 5 games</span>' : '') +
      '<span class="hb-chip">Runs Added by buys ' + signed(t.impact) + '</span></div></div></div>' +
      '<div class="hb-grp">Auction buys</div><div class="hb-scroll"><table class="hb-tbl rc-tbl">' + head + '<th>Grade</th></tr></thead><tbody>' +
      t.buys.map(function (b) { return buyRow(b); }).join('') + '</tbody></table></div>' +
      (t.retained.length ? '<div class="hb-grp">' + (mega ? 'Retentions' : 'Retained squad and trades') + ' · not graded</div>' +
        '<div class="hb-sub" style="margin:4px 0 0;font-size:12px">' + keepNote + '</div>' +
        '<div class="hb-scroll"><table class="hb-tbl rc-tbl">' + head + '</tr></thead><tbody>' +
        t.retained.map(function (e) {
          var tag = e.kind === 'traded' ? '<span class="hb-tag tr">Traded in</span>' : '';
          if (e.status !== 'graded') tag += '<span class="hb-tag st">' + esc(STATUS[e.status]) + '</span>';
          return buyRow(e, tag);
        }).join('') + '</tbody></table></div>' : '') +
      '</div>';
  }
  function rcList(list, title, sub) {
    return '<div class="hb-card"><h3 style="margin-bottom:4px">' + title + '</h3><div class="hb-sub" style="margin:0 0 8px;font-size:12px">' + sub + '</div>' +
      list.map(function (b, i) {
        return '<div class="rc-li"><span class="hb-rk' + (i === 0 ? ' r1' : '') + '">' + (i + 1) + '</span>' + logo(b.team, 'sm') +
          '<div class="rc-li-main"><b>' + esc(b.name) + '</b><div class="rc-line">' + price(b.price) + ' · ' + b.m + ' matches · ' +
          signed(b.impact.total) + ' runs added</div></div>' + gradeChip(b) + '</div>';
      }).join('') + '</div>';
  }
  function renderReport(root) {
    root.innerHTML = loading('Loading report cards…', 'hub');
    var year = rcState.year;
    getJSON('data/auction/report-' + year + '.json').then(function (R) {
      if (rcState.year !== year) return;
      var codes = R.order, M = R.model, C = R.counts;
      var idle = 0, idleN = 0, spend = 0;
      codes.forEach(function (c) {
        R.teams[c].buys.forEach(function (b) {
          spend += b.price;
          if (b.status === 'unused' || b.status === 'replaced') { idle += b.price; idleN++; }
        });
      });
      var mega = /mega/i.test(R.auction);
      var html = '<div class="hb">' +
        '<div class="hb-hero"><div class="hb-kicker">IPL ' + R.season + ' · ' + esc(R.auction) + ' report cards</div>' +
        '<h2>Who bought well?</h2>' +
        '<div class="hb-meta"><span>Every buy from the ' + esc(auctionMonth(R.auctionDate)) + ' ' + (mega ? 'mega' : 'mini') + ' auction, graded on what it delivered in IPL ' + R.season + '.</span></div>' +
        '<div class="hb-filters" style="margin:14px 0 0"><span class="hb-seg" id="rc-year">' + [2025, 2026].map(function (y) {
          return '<button data-y="' + y + '" class="' + (y === year ? 'on' : '') + '">' + y + (y === 2025 ? ' mega' : ' mini') + '</button>';
        }).join('') + '</span></div>' +
        '<div class="hb-kpis">' +
        '<div class="hb-kpi"><b>' + M.gradedBuys + '</b><span>Buys graded</span></div>' +
        '<div class="hb-kpi"><b class="rc-pos">' + (C.Steal || 0) + '</b><span>Steals</span></div>' +
        '<div class="hb-kpi"><b class="rc-neg">' + (C.Bust || 0) + '</b><span>Busts</span></div>' +
        '<div class="hb-kpi"><b>' + price(idle) + '</b><span>On ' + idleN + ' buys who never played</span></div>' +
        '</div></div>' +

        '<div class="hb-sec"><h3>Team grades</h3><div class="hb-sub" style="margin:-6px 0 12px">Best to worst. Tap a team for every buy.</div><div class="rc-grid">' +
        codes.map(function (c, i) {
          var t = R.teams[c];
          var g = t.grade || '–';
          return '<div class="rc-card" data-team="' + c + '" style="--c:' + team(c).color + '">' +
            '<div class="rc-top">' + logo(c) + '<div class="rc-name"><div class="hb-rname">' + esc(team(c).name) + '</div>' +
            '<div class="hb-chips"><span class="hb-chip">' + price(t.spend) + ' · ' + t.buys.length + ' buys</span>' +
            '<span class="hb-chip">' + t.graded + ' graded</span>' +
            (t.thin ? '<span class="hb-chip warn">Thin sample</span>' : '') + '</div></div>' +
            '<div class="rc-letter g' + (t.grade || 'N') + '">' + g + '</div></div>' +
            (t.best ? '<div class="rc-bw"><span>Best</span><b>' + esc(t.best.name) + '</b>' + gradeChip(t.best) + '</div>' +
              (t.worst.name !== t.best.name ? '<div class="rc-bw"><span>Worst</span><b>' + esc(t.worst.name) + '</b>' + gradeChip(t.worst) + '</div>' : '')
              : '<div class="rc-bw"><span>No grade</span><b style="font-weight:400;color:var(--dim2)">None of its ' + t.buys.length + ' buys played 5 matches</b></div>') +
            '</div><div class="rc-slot" id="rc-slot-' + c + '"></div>';
        }).join('') + '</div></div>' +

        '<div class="hb-sec rc-two">' +
        rcList(R.steals, 'Top steals', 'Most runs added beyond what the price suggested') +
        rcList(R.busts, 'Biggest busts', 'Furthest below what the price suggested') + '</div>' +

        '<div class="hb-sec"><h3>How grades work</h3><div class="hb-card rc-how">' +
        '<p><b>Runs Added.</b> Every ball moves a side’s expected total. A batter gets credit for the runs and the balls used, a bowler for the runs and wickets that follow. Zero is an average IPL player that season. Fielding, keeping and captaincy are not counted.</p>' +
        '<p><b>Price curve.</b> Across the ' + M.gradedBuys + ' buys who played at least ' + M.minMatches + ' matches, we fit how many runs added a price usually buys (a curve on the log of the price). Each buy is then measured against that curve: <span class="rc-g steal">Steal</span> well above it, <span class="rc-g good">Good</span>, <span class="rc-g fair">Fair</span> close to it, <span class="rc-g over">Overpaid</span>, <span class="rc-g bust">Bust</span> well below.</p>' +
        '<p><b>Team grade.</b> The average of a team’s graded buys, weighted by what it paid, from A to E. “Thin sample” means fewer than 3 graded buys, or most of the money went on players with under 5 games.</p>' +
        '<p><b>Not graded.</b> Players who were replaced, never played, or played under 5 matches are listed but not graded. Retentions are shown with the same numbers but no grade, because their prices are not bids.</p>' +
        '<p><b>Limits.</b> One season of data per auction, and big buys are often bought for more than one season. Under 7 matches is flagged as a small sample. ' +
        (mega ? '' : 'A mini auction has few buys, so the 2026 price curve is flatter and team grades rest on one to four players each. ') +
        'The model sees only runs and wickets; it cannot see leadership, matchups or a player’s role.</p></div></div>' +

        '<div class="hb-note">Prices: ' + R.sources.map(function (s) { return '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.label) + '</a>'; }).join(' · ') +
        '. Season figures from <a href="https://cricsheet.org" target="_blank" rel="noopener">Cricsheet</a> ball-by-ball records (ODbL). Price curve: Runs Added = ' + M.a + ' + ' + M.b + ' × ln(price in ₹ crore), spread ±' + M.residualSd + '.</div>' +
        '</div>';
      root.innerHTML = html;

      root.querySelectorAll('#rc-year button').forEach(function (b) {
        b.addEventListener('click', function () {
          var y = Number(b.getAttribute('data-y'));
          if (y === rcState.year) return;
          rcState.year = y; rcState.team = null;
          renderReport(root);
        });
      });
      function open(c) {
        root.querySelectorAll('.rc-slot').forEach(function (s) { s.innerHTML = ''; });
        root.querySelectorAll('.rc-card').forEach(function (k) { k.classList.toggle('on', k.getAttribute('data-team') === c); });
        rcState.team = c;
        if (!c) return;
        var slot = document.getElementById('rc-slot-' + c);
        slot.innerHTML = rcTeamDetail(c, R.teams[c], R);
        return slot;
      }
      root.querySelectorAll('.rc-card').forEach(function (card) {
        card.addEventListener('click', function () {
          var c = card.getAttribute('data-team');
          var slot = open(rcState.team === c ? null : c);
          if (slot) slot.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        });
      });
      if (rcState.team) open(rcState.team);
    }).catch(function (e) {
      root.innerHTML = '<div class="hb"><div class="hb-empty">The report cards could not load. Check your connection and try again.</div></div>';
      console.error(e);
    });
  }

  function barList(obj) {
    var keys = Object.keys(obj).sort(function (a, b) { return obj[b] - obj[a]; });
    var max = obj[keys[0]] || 1;
    return keys.map(function (k) {
      return '<div class="hb-hbar"><span>' + esc(k) + '</span><div class="hb-bar"><i style="width:' + (100 * obj[k] / max).toFixed(1) + '%;background:var(--grad-gold)"></i></div><b style="text-align:right">' + fmt(obj[k]) + '</b></div>';
    }).join('');
  }

  // ═══════════════ HISTORY 2008 → ═══════════════
  var REC_TABS = [
    ['mostRuns', 'Most runs'], ['mostWickets', 'Most wickets'], ['mostSixes', 'Most sixes'], ['mostHundreds', 'Most 100s'],
    ['highestScores', 'Highest scores'], ['bestFigures', 'Best bowling'], ['highestTotals', 'Highest totals'],
    ['lowestTotals', 'Lowest totals'], ['bestStrikeRate', 'Best strike rate'], ['bestEconomy', 'Best economy'], ['mostPOM', 'Player of the Match']
  ];
  function teamsCell(ts) { return '<span class="hb-pl">' + (ts || []).slice(-3).map(function (t) { return logo(t, 'sm'); }).join('') + '</span>'; }
  function recTable(key, list) {
    var head, row;
    var rk = function (i) { return '<td><span class="hb-rk' + (i === 0 ? ' r1' : '') + '">' + (i + 1) + '</span></td>'; };
    switch (key) {
      case 'mostRuns': case 'mostSixes': case 'mostHundreds': case 'bestStrikeRate':
        head = '<th></th><th>Player</th><th class="hide-sm">Teams</th><th class="n hide-sm">Inns</th><th class="n">Runs</th><th class="n hide-sm">Avg</th><th class="n">SR</th><th class="n hide-sm">100s</th><th class="n hide-sm">6s</th>';
        row = function (r, i) { return '<tr>' + rk(i) + '<td><b>' + esc(r.player) + '</b><div class="hb-sub" style="margin:0">' + esc(r.seasons) + '</div></td><td class="hide-sm">' + teamsCell(r.teams) + '</td><td class="n hide-sm">' + r.inns + '</td><td class="n"><b>' + fmt(r.runs) + '</b></td><td class="n hide-sm">' + (r.avg || '–') + '</td><td class="n">' + r.sr + '</td><td class="n hide-sm">' + r['100'] + '</td><td class="n hide-sm">' + r['6s'] + '</td></tr>'; };
        break;
      case 'mostWickets': case 'bestEconomy':
        head = '<th></th><th>Player</th><th class="hide-sm">Teams</th><th class="n hide-sm">Inns</th><th class="n">Wkts</th><th class="n hide-sm">Avg</th><th class="n">Econ</th><th class="n">Best</th>';
        row = function (r, i) { return '<tr>' + rk(i) + '<td><b>' + esc(r.player) + '</b><div class="hb-sub" style="margin:0">' + esc(r.seasons) + '</div></td><td class="hide-sm">' + teamsCell(r.teams) + '</td><td class="n hide-sm">' + r.inns + '</td><td class="n"><b>' + r.wkts + '</b></td><td class="n hide-sm">' + (r.avg || '–') + '</td><td class="n">' + r.econ + '</td><td class="n">' + r.bb + '</td></tr>'; };
        break;
      case 'highestScores':
        head = '<th></th><th>Player</th><th class="n">Runs</th><th class="n">Balls</th><th class="n hide-sm">4s/6s</th><th>Match</th>';
        row = function (r, i) { return '<tr>' + rk(i) + '<td><span class="hb-pl">' + logo(r.team, 'sm') + '<b>' + esc(r.player) + '</b></span></td><td class="n"><b>' + r.runs + (r.notOut ? '*' : '') + '</b></td><td class="n">' + r.balls + '</td><td class="n hide-sm">' + r.f4 + '/' + r.f6 + '</td><td style="color:var(--dim2)">vs ' + esc(r.vs) + ', ' + r.season + '</td></tr>'; };
        break;
      case 'bestFigures':
        head = '<th></th><th>Player</th><th class="n">Figures</th><th class="n">Overs</th><th>Match</th>';
        row = function (r, i) { return '<tr>' + rk(i) + '<td><span class="hb-pl">' + logo(r.team, 'sm') + '<b>' + esc(r.player) + '</b></span></td><td class="n"><b>' + r.wkts + '/' + r.runs + '</b></td><td class="n">' + r.overs + '</td><td style="color:var(--dim2)">vs ' + esc(r.vs) + ', ' + r.season + '</td></tr>'; };
        break;
      case 'highestTotals': case 'lowestTotals':
        head = '<th></th><th>Team</th><th class="n">Total</th><th class="n">Overs</th><th>Match</th>';
        row = function (r, i) { return '<tr>' + rk(i) + '<td><span class="hb-pl">' + logo(r.team, 'sm') + '<b>' + esc(team(r.team).name) + '</b></span></td><td class="n"><b>' + r.runs + '/' + r.wkts + '</b></td><td class="n">' + r.overs + '</td><td style="color:var(--dim2)">vs ' + esc(r.vs) + ', ' + r.season + '</td></tr>'; };
        break;
      default:
        head = '<th></th><th>Player</th><th class="hide-sm">Teams</th><th class="n">Awards</th>';
        row = function (r, i) { return '<tr>' + rk(i) + '<td><b>' + esc(r.player) + '</b></td><td class="hide-sm">' + teamsCell(r.teams) + '</td><td class="n"><b>' + r.pom + '</b></td></tr>'; };
    }
    return '<div class="hb-scroll"><table class="hb-tbl"><thead><tr>' + head + '</tr></thead><tbody>' + list.slice(0, 25).map(row).join('') + '</tbody></table></div>';
  }

  var h2hState = { a: 'CSK', b: 'MI' };
  function h2hHTML(h2h) {
    var a = h2hState.a, b = h2hState.b, r = (h2h[a] || {})[b];
    if (!r || a === b) return '<div class="hb-empty">Pick two different teams.</div>';
    return '<div class="hb-h2h"><div>' + logo(a) + '<div class="big" style="color:' + team(a).color + '">' + r.w + '</div><div class="hb-sub">' + esc(team(a).name) + '</div></div>' +
      '<div class="hb-sub">' + r.p + ' played' + (r.t ? '<br>' + r.t + ' tied' : '') + (r.nr ? '<br>' + r.nr + ' no result' : '') + '</div>' +
      '<div>' + logo(b) + '<div class="big" style="color:' + team(b).color + '">' + r.l + '</div><div class="hb-sub">' + esc(team(b).name) + '</div></div></div>';
  }

  function renderHistory() {
    var root = document.getElementById('history-content');
    if (!root) return;
    root.innerHTML = loading('Loading IPL history…', 'hub');
    Promise.all(['seasons', 'records', 'teams', 'h2h', 'meta'].map(function (n) { return getJSON(H + n + '.json'); })).then(function (res) {
      var S = res[0], R = res[1], TM = res[2], HH = res[3], M = res[4];
      var newest = S[S.length - 1], oldest = S[0];
      var titles = Object.keys(TM).filter(function (c) { return TM[c].titles.length; })
        .sort(function (a, b) { return TM[b].titles.length - TM[a].titles.length || TM[b].finals.length - TM[a].finals.length; });
      var leader = R.mostRuns[0], wleader = R.mostWickets[0];
      var html = '<div class="hb">' +
        '<div class="hb-hero reveal"><div class="hb-kicker">Indian Premier League · ' + oldest.season + '–' + newest.season + '</div>' +
        '<h2>Every season. Every record.</h2>' +
        '<div class="hb-kpis"><div class="hb-kpi"><b>' + S.length + '</b><span>Seasons</span></div>' +
        '<div class="hb-kpi"><b>' + fmt(M.matches) + '</b><span>Matches</span></div>' +
        '<div class="hb-kpi"><b>' + fmt(leader.runs) + '</b><span>Most runs · ' + esc(leader.player) + '</span></div>' +
        '<div class="hb-kpi"><b>' + wleader.wkts + '</b><span>Most wickets · ' + esc(wleader.player) + '</span></div></div></div>' +

        '<div class="hb-sec"><h3>Title count</h3><div class="hb-titles">' + titles.map(function (c) {
          var t = TM[c];
          return '<div class="hb-title">' + logo(c) + '<div><b>' + t.titles.length + '</b><div class="hb-sub" style="margin:0">' + esc(team(c).name) + '</div><div class="hb-sub" style="margin:0;font-size:11.5px">' + t.titles.join(', ') + '</div>' +
            (team(c).note ? '<div class="hb-sub" style="margin:2px 0 0;font-size:11px;opacity:.8">' + esc(team(c).note) + '</div>' : '') + '</div></div>';
        }).join('') + '</div></div>' +

        '<div class="hb-sec"><h3>Champions, season by season</h3><div class="hb-seasons">' + S.slice().reverse().map(function (s) {
          return '<div class="hb-season" style="--c:' + team(s.champion).color + '"><div class="hb-yr">' + s.season + '</div>' +
            '<div class="hb-champ">' + logo(s.champion, 'sm') + esc(team(s.champion).name) + '</div>' +
            '<div class="hb-line">Beat <b>' + esc(team(s.runnerUp).name) + '</b>' + (s.final.result ? ' · ' + esc(s.final.result.replace(s.champion + ' ', '')) : '') + '</div>' +
            '<div class="hb-line">Orange Cap <b>' + esc(s.orangeCap.player) + '</b> ' + s.orangeCap.runs + '<br>Purple Cap <b>' + esc(s.purpleCap.player) + '</b> ' + s.purpleCap.wkts + '</div></div>';
        }).join('') + '</div></div>' +

        '<div class="hb-sec"><h3>All-time records</h3><div class="atabs" id="hb-rec-tabs">' +
        REC_TABS.map(function (t, i) { return '<button class="atab' + (i === 0 ? ' on' : '') + '" data-k="' + t[0] + '">' + t[1] + '</button>'; }).join('') +
        '</div><div class="hb-card" id="hb-rec-body">' + recTable('mostRuns', R.mostRuns) + '</div></div>' +

        '<div class="hb-sec"><h3>Head to head</h3><div class="hb-card"><div class="hb-filters" style="justify-content:center">' +
        sel('hb-h2h-a', h2hState.a) + '<span class="hb-sub" style="align-self:center">vs</span>' + sel('hb-h2h-b', h2hState.b) +
        '</div><div id="hb-h2h-body">' + h2hHTML(HH) + '</div></div></div>' +

        '<div class="hb-sec"><h3>All-time team records</h3><div class="hb-card hb-scroll"><table class="hb-tbl"><thead><tr><th>Team</th><th class="n">P</th><th class="n">W</th><th class="n">L</th><th class="n hide-sm">T</th><th class="n hide-sm">NR</th><th class="n">Win %</th><th class="n">Titles</th></tr></thead><tbody>' +
        Object.keys(TM).sort(function (a, b) { return (TM[a].defunct - TM[b].defunct) || (TM[b].winPct - TM[a].winPct); }).map(function (c) {
          var t = TM[c];
          return '<tr><td><span class="hb-pl">' + logo(c, 'sm') + '<b>' + esc(team(c).name) + '</b>' + (t.defunct ? '<span class="hb-tag tr">Defunct</span>' : '') + '</span></td><td class="n">' + t.p + '</td><td class="n">' + t.w + '</td><td class="n">' + t.l + '</td><td class="n hide-sm">' + t.t + '</td><td class="n hide-sm">' + t.nr + '</td><td class="n"><b>' + (t.winPct == null ? '–' : t.winPct) + '</b></td><td class="n">' + t.titles.length + '</td></tr>';
        }).join('') + '</tbody></table></div></div>' +

        '<div class="hb-note">Built from <a href="https://cricsheet.org" target="_blank" rel="noopener">Cricsheet</a> ball-by-ball records (ODbL), ' + fmt(M.matches) + ' matches, updated ' + esc(M.generatedAt.slice(0, 10)) + '. ' + esc(M.note) +
        ' Tied matches decided by a Super Over count as wins. ' +
        (M.verification.mismatches.length
          ? 'Checked against official records; these differ and are shown as computed: ' + M.verification.mismatches.map(function (x) { return x.season + ' ' + x.field + ' (official ' + esc(x.official) + ', data ' + esc(x.computed) + ')'; }).join('; ') + '.'
          : 'Champions and Orange and Purple Cap winners match the official records.') + '</div></div>';
      root.innerHTML = html;

      root.querySelectorAll('#hb-rec-tabs .atab').forEach(function (b) {
        b.addEventListener('click', function () {
          root.querySelectorAll('#hb-rec-tabs .atab').forEach(function (x) { x.classList.toggle('on', x === b); });
          var k = b.getAttribute('data-k');
          document.getElementById('hb-rec-body').innerHTML = recTable(k, R[k] || []);
        });
      });
      ['a', 'b'].forEach(function (s) {
        document.getElementById('hb-h2h-' + s).addEventListener('change', function (e) {
          h2hState[s] = e.target.value;
          document.getElementById('hb-h2h-body').innerHTML = h2hHTML(HH);
        });
      });
    }).catch(function (e) {
      root.innerHTML = '<div class="hb"><div class="hb-empty">IPL history is still being built. Check back shortly.</div></div>';
      console.error(e);
    });
  }
  function sel(id, v) {
    return '<select class="hb-select" id="' + id + '">' + CURRENT.map(function (c) { return '<option value="' + c + '"' + (c === v ? ' selected' : '') + '>' + esc(team(c).name) + '</option>'; }).join('') + '</select>';
  }

  // ═══════════════ HOME BANNER ═══════════════
  function homeBanner() {
    var home = document.getElementById('home-content');
    if (!home || home.querySelector('.hb-home')) return;
    var div = document.createElement('div');
    div.className = 'hb hb-home';
    div.style.paddingBottom = '0';
    div.innerHTML = '<div class="hb-hero" style="cursor:pointer"><div class="hb-kicker">Next up · IPL 2027 Player Auction</div>' +
      '<h2>Wed 16 Dec · Goa</h2><div class="hb-meta"><span>Purses, slots, retentions and the released pool for all ten teams</span></div>' +
      '<div class="hb-count" data-hb-count>' + countdownHTML() + '</div>' +
      '<div class="hb-chips" style="margin-top:12px"><span class="hb-chip gold">Open the Auction Hub →</span></div></div>';
    div.firstChild.addEventListener('click', function () { showView('auction'); });
    home.insertBefore(div, home.firstChild);
    startTimer();
  }

  window.Hub = {
    renderAuction: renderAuction, renderHistory: renderHistory, homeBanner: homeBanner,
    auctionTab: function (t) { auctionTab = t === 'report' || t === 'track' ? t : 'live'; }
  };
})();
