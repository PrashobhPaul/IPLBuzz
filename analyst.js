/* Overlytix Analyst: answers questions from the app's own data. No language model, no server, no cost per question.

   How a question is answered (a hybrid, in this order):
     1. Read      spelling is repaired against the app's vocabulary; phrases become concepts ("strike rate", "player of the match")
     2. Link      names in the question are matched to players, teams, seasons, matches and grounds (fuzzy, initials, nicknames)
     3. Compute   a precise question ("Kohli v GT", "most sixes for CSK", "purse left") is worked out from the tables
     4. Search    anything else is ranked against every fact the app holds (BM25 with fuzzy terms); the closest facts are shown
     5. Decline   if nothing scores, it says so and offers what it can answer
   Data files are fetched only when a question needs them. Nothing typed leaves the device. All text shown is escaped here.

   Analyst.answer(text) -> Promise<safe HTML> */
(function () {
  'use strict';
  // Each data file is fetched once and shared. A file that is not there (404) is remembered as missing;
  // a read that failed (offline, the service worker's 503, server trouble) is forgotten, so the next question tries again.
  var files = {};
  function get(path, kind) {
    var k = kind + ':' + path;
    if (files[k]) return files[k];
    var p = fetch(path).then(function (r) {
      if (r.ok) return r[kind]();
      if (r.status === 404) return null;
      throw new Error('HTTP ' + r.status);
    }).catch(function () { if (files[k] === p) delete files[k]; return null; });
    return (files[k] = p);
  }
  function J(p) { return get(p, 'json'); }
  function T(p) { return get(p, 'text'); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function norm(s) { return String(s || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim(); }
  function cr(v) { return '₹' + (+v).toFixed(2) + ' cr'; }
  function num(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
  function ord(n) { return n + (n % 10 === 1 && n !== 11 ? 'st' : n % 10 === 2 && n !== 12 ? 'nd' : n % 10 === 3 && n !== 13 ? 'rd' : 'th'); }
  function plural(n, w, many) { return n + ' ' + (n == 1 ? w : (many || w + 's')); }
  function ago(iso) { var h = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 3600000)); return h < 1 ? 'just now' : h < 24 ? h + 'h ago' : Math.round(h / 24) + 'd ago'; }
  function ask(label, q) { return '<button type="button" class="cb-ask" data-ask="' + esc(q || label) + '">' + esc(label) + '</button>'; }
  function go(label, view) { return '<button type="button" class="cb-go" data-go="' + esc(view) + '">' + esc(label) + '</button>'; }
  function openMatch(label, id) { return '<button type="button" class="cb-go" data-match="' + esc(id) + '">' + esc(label) + '</button>'; }
  function list(items) { return '<ol class="cb-list">' + items.map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ol>'; }
  function dim(s) { return '<span class="cb-dim">' + s + '</span>'; }
  function uniq(a) { return (a || []).filter(function (v, i) { return a.indexOf(v) === i; }); }
  function lastOf(n) { var p = n.split(' '); return p[p.length - 1]; }

  // Edit distance with a swap counted as one slip; gives up past `max`.
  function slips(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return max + 1;
    var prev2 = null, prev = [], cur, i, j;
    for (j = 0; j <= b.length; j++) prev[j] = j;
    for (i = 1; i <= a.length; i++) {
      cur = [i]; var best = cur[0];
      for (j = 1; j <= b.length; j++) {
        var c = a[i - 1] === b[j - 1] ? 0 : 1;
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + c);
        if (prev2 && i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) cur[j] = Math.min(cur[j], prev2[j - 2] + 1);
        if (cur[j] < best) best = cur[j];
      }
      if (best > max) return max + 1;
      prev2 = prev; prev = cur;
    }
    return prev[b.length];
  }
  function near(word, target) { var max = target.length >= 7 ? 2 : 1; return word === target || (target.length >= 5 && slips(word, target, max) <= max); }

  // ── 1. Reading: phrases and words become concepts ──
  var PHRASES = [[/\bstrike rates?\b/g, 'strikerate'], [/\b(player|man) of the match\b|\b(pom|potm|motm|mom|mvp)\b/g, 'pom'], [/\bhead (to|2) head\b/g, 'h2h'],
    [/\bhalf centur(y|ies)\b|\b50s\b/g, 'fifties'], [/\bcentur(y|ies)\b|\b100s\b|\btons?\b/g, 'hundreds'], [/\borange cap\b/g, 'orangecap'], [/\bpurple cap\b/g, 'purplecap'],
    [/\b(highest|top|best) (individual )?scores?\b/g, 'highscore'], [/\bbest (bowling figures|bowling|figures|spells?)\b/g, 'bestfig'], [/\bruns added\b/g, 'impact'],
    [/\b(of )?all time\b|\b(in )?ipl history\b|\bin history\b|\bcareer\b|\boverall\b|\bever\b/g, 'alltime'], [/\b(base|reserve) price\b/g, 'baseprice'], [/\bfair (price|value)s?\b/g, 'fairprice'],
    [/\bpower ?play\b/g, 'powerplay'], [/\bdeath overs?\b|\bat the death\b|\bslog overs?\b/g, 'death'], [/\bmiddle overs?\b/g, 'middle'], [/\b(last|previous) (season|year)\b/g, 'lastseason'],
    [/\bpoints? table\b|\bstandings\b|\bleague table\b/g, 'table'], [/\bnet run rate\b/g, 'nrr'], [/\bfinal (auction )?list\b|\bauction list\b|\bauction pool\b/g, 'finallist'],
    [/\bqualifier (one|1)\b|\bq1\b/g, 'qualifier1'], [/\bqualifier (two|2)\b|\bq2\b/g, 'qualifier2'], [/\b(first|opening) (match|game)\b/g, 'opening'], [/\ball ?rounders?\b/g, 'allrounder'],
    [/\bwicket ?keepers?\b|\bkeepers?\b/g, 'keeper'], [/\bwho will win\b|\bwill win\b/g, 'predict'], [/\bthis week\b|\btoday\b|\byesterday\b/g, 'recent'], [/\bin the talk\b|\bexpert (talk|views?|picks?|opinions?)\b|\bfan views?\b/g, 'experts']];
  var SYN = {};
  function syn(canon, words) { SYN[canon] = canon; words.split(' ').forEach(function (w) { SYN[w] = canon; }); }
  syn('runs', 'run scored scorer scorers scoring'); syn('wickets', 'wicket wkt wkts'); syn('sixes', 'six maximums hitter hitters'); syn('fours', 'four boundary boundaries');
  syn('average', 'avg'); syn('strikerate', 'strike sr'); syn('economy', 'econ eco economical'); syn('hundreds', 'hundred'); syn('fifties', 'fifty');
  syn('price', 'prices sold bought paid cost costs salary fetched fetch bid'); syn('captain', 'skipper captained captaincy'); syn('coach', 'coaches');
  syn('venue', 'venues stadium ground grounds'); syn('champion', 'champions winner winners trophy trophies title titles'); syn('won', 'win wins beat defeated');
  syn('news', 'headlines latest rumour rumours rumor rumors update updates happening buzz'); syn('trade', 'trades traded transfer transfers swap swapped');
  syn('injury', 'injured injuries fitness'); syn('catches', 'catch caught fielder fielders fielding'); syn('stumpings', 'stumping stumped'); syn('ducks', 'duck'); syn('dismiss', 'dismissed dismissal dismissals dismisses'); syn('experts', 'expert pundit pundits analysts linked'); syn('replace', 'replaced replacement replacements'); syn('retain', 'retained retention retentions kept'); syn('release', 'released releases'); syn('squad', 'squads players roster lineup');
  syn('purse', 'budget money funds'); syn('auction', 'auctions'); syn('slots', 'slot vacancies'); syn('target', 'targets'); syn('bargain', 'bargains steal steals');
  syn('bust', 'overpaid flop flops busts waste wasted'); syn('costliest', 'expensive priciest'); syn('most', 'top highest best leading maximum leader leaders biggest largest');
  syn('least', 'lowest fewest worst smallest'); syn('compare', 'vs versus comparison better'); syn('predict', 'prediction predictions favourite favourites favorite favorites');
  syn('score', 'scores scorecard result results summary'); syn('partnership', 'partnerships stand stands'); syn('playoffs', 'playoff qualify qualified'); syn('total', 'totals');
  syn('margin', 'margins closest narrowest'); syn('overseas', 'foreign foreigners'); syn('uncapped', ''); syn('capped', ''); syn('history', 'record records'); syn('eliminator', '');
  syn('final', 'finals'); syn('toss', ''); syn('impact', ''); syn('bowling', 'bowler bowlers'); syn('batting', 'batter batters batsman batsmen'); syn('schedule', 'fixtures fixture');
  syn('orangecap', 'orange'); syn('purplecap', 'purple'); syn('table', ''); syn('nrr', ''); syn('h2h', ''); syn('pom', ''); syn('alltime', ''); syn('recent', '');
  delete SYN['']; PHRASES.forEach(function (p) { SYN[p[1]] = SYN[p[1]] || p[1]; });
  var PLAIN_WORDS = {}; ('about between against during after before first second third number there their which where would should could player season match matches innings today games india indian ' +
    'happened single double chase chased defend defended fielding catch catches stump stumping ducks debut young youngest oldest height people thing things other another every never always still since until ' +
    'while again maybe really actually please thanks thank hello going doing making think know want need tell show give name names played playing plays count listed lists').split(' ').forEach(function (w) { PLAIN_WORDS[w] = 1; });
  var STOP = {}; ('a an the is are was were be been am do does did has have had of in on at to for from by with and or but if then than that this these those it its his her their they them he she we you your my our me i ' +
    'what which who whom whose when where why how many much tell show give list get find please can could would should will about there here any all some us up out so as into per vs ipl').split(' ').forEach(function (w) { STOP[w] = 1; });
  var SYNKEYS = Object.keys(SYN);
  function mend(w) {
    if (w.length < 5 || SYN[w] || PLAIN_WORDS[w] || STOP[w] || /\d/.test(w)) return w;
    var best = null, max = w.length >= 6 ? 2 : 1;
    SYNKEYS.forEach(function (k) { if (k.length < 5 || k.charAt(0) !== w.charAt(0)) return; var d = slips(w, k, max); if (d <= max && (!best || d < best.d)) best = { k: k, d: d }; });
    return best ? best.k : w;
  }

  // ── 2. Linking: teams, players, seasons ──
  var ALIAS = [['CSK', 'chennai super kings|super kings|chennai|csk'], ['MI', 'mumbai indians|mumbai|mi'], ['RCB', 'royal challengers bengaluru|royal challengers bangalore|royal challengers|bengaluru|bangalore|rcb'],
    ['KKR', 'kolkata knight riders|knight riders|kolkata|kkr'], ['SRH', 'sunrisers hyderabad|sunrisers|hyderabad|srh'], ['DC', 'delhi capitals|delhi daredevils|daredevils|capitals|delhi|dc'],
    ['PBKS', 'punjab kings|kings xi punjab|kings xi|punjab|pbks|kxip'], ['RR', 'rajasthan royals|rajasthan|royals|rr'], ['GT', 'gujarat titans|titans|gujarat|gt'], ['LSG', 'lucknow super giants|super giants|lucknow|lsg'],
    ['DCG', 'deccan chargers|deccan|chargers'], ['KTK', 'kochi tuskers kerala|kochi tuskers|kochi|tuskers'], ['PWI', 'pune warriors india|pune warriors'], ['RPS', 'rising pune supergiants|rising pune supergiant|rising pune'], ['GL', 'gujarat lions|lions']];
  var OLDNAME = { DCG: 'Deccan Chargers', KTK: 'Kochi Tuskers Kerala', PWI: 'Pune Warriors', RPS: 'Rising Pune Supergiant', GL: 'Gujarat Lions' };
  var TA = []; ALIAS.forEach(function (r) { r[1].split('|').forEach(function (a) { TA.push({ a: a, code: r[0] }); }); }); TA.sort(function (x, y) { return y.a.length - x.a.length; });
  function teamsIn(q) {
    var s = ' ' + q + ' ', found = [];
    TA.forEach(function (t) {
      var i = s.indexOf(' ' + t.a + ' ');
      while (i >= 0) {
        if (!found.some(function (f) { return f.code === t.code; })) found.push({ code: t.code, at: i });
        s = s.slice(0, i + 1) + new Array(t.a.length + 1).join('#') + s.slice(i + 1 + t.a.length); i = s.indexOf(' ' + t.a + ' ');
      }
    });
    return { codes: found.sort(function (a, b) { return a.at - b.at; }).map(function (f) { return f.code; }), rest: s.replace(/#+/g, ' ').replace(/\s+/g, ' ').trim() };
  }
  function tname(code) { return (typeof TEAMS !== 'undefined' && TEAMS[code] && TEAMS[code].name) || OLDNAME[code] || code; }

  // Ordinary words that are also somebody's name: never enough on their own to mean a player.
  var PLAIN = {}; ('will head short young little hope stone chase may wood best brown green white black king singh kumar khan sharma yadav patel reddy ' +
    'week season team teams with from about show tell give list most all any are was has have his her their not you can me my our out new old big major').split(' ').forEach(function (w) { PLAIN[w] = 1; });
  var NICK = { sky: 'suryakumar yadav', msd: 'ms dhoni', thala: 'ms dhoni', mahi: 'ms dhoni', hitman: 'rohit sharma', abd: 'ab de villiers', boom: 'jasprit bumrah' };
  function mk(name, team) { var n = norm(name), all = n.split(' '); return { name: name, team: team, n: n, parts: all.filter(function (x) { return x.length > 2; }), ini: all.length > 1 && all[0].length <= 3 ? all[0] : '' }; }
  function playersIn(tokens, q, pool, weigh) {
    var out = [], padded = ' ' + q + ' ';
    pool.forEach(function (p) {
      if (!p.parts.length) return;
      var score = 0, last = p.parts[p.parts.length - 1], first = p.parts[0];
      if (padded.indexOf(' ' + p.n + ' ') >= 0) score = 10;
      else tokens.forEach(function (w) {
        if (NICK[w] === p.n) { score += 10; return; }
        if (w === p.ini && w.length === 2) { score += 2; return; }
        if (w.length < 3) return;
        if (w === last) score += PLAIN[w] ? 1.2 : 3;
        else if (w === first) score += PLAIN[w] ? 0.8 : 2;
        else if (!PLAIN[w] && !SYN[w] && w.length >= 5 && (near(w, last) || near(w, first))) score += 1.6;
        else if (p.parts.length > 2 && p.parts.indexOf(w) > 0 && !PLAIN[w]) score += 1.5;
      });
      if (score >= 1.2) out.push({ p: p, score: score });
    });
    out.sort(function (a, b) { return b.score - a.score || weigh(b.p) - weigh(a.p); });
    return out;
  }

  // ── Seasons: the one on screen, or another one the app holds scorecards for ──
  var packs = {};
  function pack(y, matches, points) {
    var keep = MATCHES, st, pom;
    MATCHES = matches;                                   // the page's own stat builders read this; swapped and restored in one go
    try { st = buildPlayerStats(); pom = getPlayerOfMatchStats() || []; } finally { MATCHES = keep; }
    var by = {};
    st.bat.forEach(function (b) { (by[b.name] = by[b.name] || { name: b.name, team: b.team }).bat = b; });
    st.bowl.forEach(function (b) { (by[b.name] = by[b.name] || { name: b.name, team: b.team }).bowl = b; });
    pom = (Array.isArray(pom) ? pom : Object.keys(pom).map(function (k) { return pom[k]; })).slice().sort(function (a, b) { return b.awards - a.awards; });
    pom.forEach(function (p) { if (by[p.name]) by[p.name].pom = p.awards; });
    return { y: String(y), label: 'IPL ' + y, live: matches === keep, matches: matches, done: matches.filter(function (m) { return m.status === 'completed'; }), points: points, bat: st.bat, bowl: st.bowl, pom: pom, by: by,
      players: Object.keys(by).map(function (k) { return by[k]; }) };
  }
  function season(y) {
    y = String(y || CONFIG.season);
    if (y === String(CONFIG.season)) { if (!packs.live || packs.live.matches !== MATCHES) packs.live = pack(y, MATCHES, POINTS); return Promise.resolve(packs.live); }
    return packs[y] || (packs[y] = J('./data/seasons/index.json').then(function (ix) {
      if (!ix || !(ix.seasons || []).some(function (s) { return String(s.season) === y; })) return null;
      var p = seasonPaths(y);
      return Promise.all([p.schedule, p.points, p.batting, p.bowling, p.fow, p.partnerships].map(T)).then(function (f) {
        if (!f[0] || !f[2]) return null;
        var rows = f.map(function (t) { return t ? parseCSV(t) : []; }), g = function (i) { return groupRows(rows[i], ['match_no', 'innings']); }, bat = g(2), bowl = g(3), fow = g(4), part = g(5);
        var matches = rows[0].map(function (r) {
          var no = +r.no, done = String(r.completed).toLowerCase() === 'true';
          return { id: 'm' + no, no: no, date: (r.date || '') + ' ' + y, venue: r.venue, t1: r.t1, t2: r.t2, status: done ? 'completed' : 'upcoming', stage: r.stage || '', toss: r.toss || '', result: r.result || '',
            playerOfMatch: (r.pom || '').split('·')[0].trim(), t1score: r.t1score || '', t1ov: r.t1ov || '', t2score: r.t2score || '', t2ov: r.t2ov || '',
            inn1: buildInnings(no, 1, r.inn1_team || r.t1, r.t1score, bat, bowl, fow, part), inn2: buildInnings(no, 2, r.inn2_team || r.t2, r.t2score, bat, bowl, fow, part) };
        });
        return pack(y, matches, rows[1].map(function (r) { return { team: r.team, p: +r.m, w: +r.w, l: +r.l, nr: +r.nr, pts: +r.pts, nrr: r.nrr }; }));
      });
    }));
  }
  function weight(p) { return (p.bat ? +p.bat.runs || 0 : 0) + (p.bowl ? (+p.bowl.wkts || 0) * 25 : 0); }
  function poolOf(S, a27, fair) {
    if (S._pool && S._a === a27 && S._f === fair) return S._pool;
    var seen = {}, pool = [], cs = (a27 && a27.cricsheetNames) || {};
    function add(name, team, also) { var n = norm(name); if (!n || seen[n] || (also && seen[norm(also)])) return; seen[n] = 1; pool.push(mk(name, team)); }
    S.players.forEach(function (p) { add(p.name, p.team); });
    if (a27) Object.keys(a27.teams).forEach(function (c) { var t = a27.teams[c]; (t.retained || []).forEach(function (p) { add(p.name || p, c, cs[p.name || p]); }); (t.released || []).forEach(function (p) { add(p.name || p, null, cs[p.name || p]); }); });
    if (fair) (fair.players || []).forEach(function (p) { add(p.name, null, p.alsoKnownAs || cs[p.name]); });
    S._pool = pool; S._a = a27; S._f = fair;
    return pool;
  }

  // Career records (2008 on) use scorecard names ("V Kohli"); this ties them to the names shown in the app.
  var HIST = null;
  function hist() {
    return HIST || (HIST = Promise.all([J('./data/history/players.json'), J('./data/names.json')]).then(function (d) {
      var P = d[0] || {}, rev = {}, cs = (d[1] && d[1].cricsheet) || {}, byLast = {};
      Object.keys(cs).forEach(function (k) { rev[norm(cs[k])] = k; });
      Object.keys(P).forEach(function (k) { var l = lastOf(norm(k)); (byLast[l] = byLast[l] || []).push(k); });
      return { P: P, rev: rev, byLast: byLast, pool: Object.keys(P).map(function (k) { var t = P[k].teams || []; return mk(k, t[t.length - 1] || null); }) };
    }));
  }
  function nameWords(x, p) { var own = p.n.split(' '); return x.toks.filter(function (w) { return w.length >= 2 && !STOP[w] && !SYN[mend(w)] && !PLAIN_WORDS[w] && !/^\d+$/.test(w) && own.indexOf(w) < 0 && w !== p.ini && !(x.keep[w] && own.indexOf(w) < 0 && false); }); }
  function fromHistory(x, H) {
    var o = playersIn(x.toks, x.toks.join(' '), H.pool, function (p) { return H.P[p.name] ? H.P[p.name].m : 0; }), a = o[0];
    if (!a || a.score < 3) return { list: o };
    var extra = nameWords(x, a.p);
    return { list: o, hit: a.score >= 10 || !extra.length || (a.p.ini && extra.every(function (w) { return a.p.ini.indexOf(w.charAt(0)) >= 0; })) ? a : null };
  }
  function careerKey(H, p) {
    var n = norm(p.name);
    if (H.rev[n] && H.P[H.rev[n]]) return H.rev[n];
    if (H.P[p.name]) return p.name;
    var c = (H.byLast[lastOf(n)] || []).filter(function (k) { return norm(k).charAt(0) === n.charAt(0); });
    if (c.length > 1 && p.team) { var t = c.filter(function (k) { return (H.P[k].teams || []).indexOf(p.team) >= 0; }); if (t.length) c = t; }
    return c.sort(function (a, b) { return H.P[b].m - H.P[a].m; })[0] || null;
  }

  // ── 3. Computed answers ──
  function batLine(b) {
    return 'Batting: <b>' + b.runs + ' runs</b>' + (b.inn ? ' in ' + plural(b.inn, 'innings', 'innings') : '') + (b.avg != null ? ', average ' + esc(b.avg) : '') + (b.sr != null ? ', strike rate ' + esc(b.sr) : '') +
      ', best ' + b.hs + (b.hsNo ? '*' : '') + ((+b.hundreds || +b.fifties) ? ' (' + (+b.hundreds ? plural(b.hundreds, 'hundred') + ', ' : '') + plural(+b.fifties || 0, 'fifty', 'fifties') + ')' : '') +
      (b.sixes != null ? ', ' + b.fours + ' fours, ' + b.sixes + ' sixes' : '') + '.';
  }
  function bowlLine(w) { return 'Bowling: <b>' + plural(w.wkts, 'wicket') + '</b>, economy ' + esc(w.econ) + (w.best ? ', best ' + esc(w.best) : '') + '.'; }
  var METRIC = { runs: ['bat', 'runs', 'runs'], sixes: ['bat', 'sixes', 'sixes'], fours: ['bat', 'fours', 'fours'], hundreds: ['bat', 'hundreds', 'hundreds'], fifties: ['bat', 'fifties', 'fifties'], strikerate: ['bat', 'sr', 'strike rate'],
    average: ['bat', 'avg', 'batting average'], highscore: ['bat', 'hs', 'highest score'], wickets: ['bowl', 'wkts', 'wickets'], economy: ['bowl', 'econ', 'economy rate'], bestfig: ['bowl', 'best', 'best figures'], orangecap: ['bat', 'runs', 'runs'], purplecap: ['bowl', 'wkts', 'wickets'] };
  function focusOf(c) { return Object.keys(METRIC).filter(function (k) { return c[k]; })[0]; }

  function status27(x, p) {
    var a = x.a27, fair = x.fair, key = norm(p.name), official = {}, lines = [];
    if (!a) return lines;
    Object.keys(a.cricsheetNames || {}).forEach(function (o) { official[norm(a.cricsheetNames[o])] = norm(o); });
    var same = function (v) { var n = norm(v.name || v); return n === key || n === official[key] || (v.alsoKnownAs && norm(v.alsoKnownAs) === key); };
    var f = fair && (fair.players || []).filter(same)[0], placed = false;
    Object.keys(a.teams).forEach(function (code) {
      var t = a.teams[code], r = (t.retained || []).filter(same)[0], l = (t.released || []).filter(same)[0];
      if (r) { placed = true; lines.push('IPL ' + a.season + ': <b>retained by ' + esc(tname(code)) + '</b>' + (r.traded ? ' (arrived by trade)' : '') + '.'); }
      if (l) { placed = true; lines.push('IPL ' + a.season + ': <b>released by ' + esc(tname(code)) + '</b>' + (f && f.inFinal === false ? '. He is <b>not on the final auction list</b>, so he is not up for sale.' : ' and in the auction' + (f && f.base ? ', reserve price ' + cr(f.base) : '') + '.')); }
    });
    if (!placed && f && f.inFinal) lines.push('IPL ' + a.season + ': <b>in the auction</b>' + (f.country ? ', ' + esc(f.country) : '') + (f.base ? ', reserve price ' + cr(f.base) : '') + '.');
    if (f && f.fair != null && f.inFinal !== false) lines.push('Our fair price: <b>' + cr(f.fair) + '</b> (range ' + cr(f.lo) + ' to ' + cr(f.hi) + ')' + (f.small ? ', from a small sample' : '') + '.');
    else if (f && f.inFinal && f.fair == null) lines.push(dim('No fair price: ' + esc(f.why || 'not enough IPL data') + '.'));
    else if (f && f.fair != null) lines.push(dim('Had he entered, our model would have priced him at ' + cr(f.fair) + '.'));
    return lines;
  }

  function playerCard(x, hit, others, bare) {
    var S = x.S, p = S.by[hit.p.name] || { name: hit.p.name, team: hit.p.team }, focus = focusOf(x.c), lines = [];
    if (focus && !bare) {
      var m = METRIC[focus], row = p[m[0]];
      lines.push(row && row[m[1]] != null ? '<b>' + esc(p.name) + '</b>: <b>' + esc(row[m[1]]) + (focus === 'highscore' && row.hsNo ? '*' : '') + '</b> ' + m[2] + ' in ' + S.label + '.' : '<b>' + esc(p.name) + '</b> has no ' + (m[0] === 'bat' ? 'batting' : 'bowling') + ' figures in ' + S.label + '.');
    } else lines.push('<b>' + esc(p.name) + '</b>' + (p.team ? ' (' + esc(tname(p.team)) + ')' : '') + ', ' + S.label);
    if (p.bat && +p.bat.inn > 0) lines.push(batLine(p.bat));
    if (p.bowl && (+p.bowl.wkts > 0 || +p.bowl.balls >= 24)) lines.push(bowlLine(p.bowl));
    if (p.pom) lines.push('Player of the Match: ' + plural(p.pom, 'award') + '.');
    if (!p.bat && !p.bowl) lines.push('He did not play in ' + S.label + '.');
    if (!bare) {
      if (S.live) lines = lines.concat(status27(x, p));
      if (others && others.length) lines.push(dim('Others by that name: ' + others.slice(0, 3).map(function (o) { return ask(o.p.name); }).join(' ')));
      lines.push(ask('Career', p.name + ' career') + ' ' + ask('Match by match', p.name + ' match by match') + ' ' + ask('In the news', p.name + ' news'));
    }
    return lines.join('<br>');
  }

  function careerAnswer(x, p) {
    return hist().then(function (H) {
      var k = careerKey(H, p), r = k && H.P[k];
      if (!r) return '<b>' + esc(p.name) + '</b>: no IPL career record in our data (scorecards from 2008).';
      var yrs = r.seasons || [], lines = ['<b>' + esc(p.name) + '</b>, IPL career ' + (yrs.length ? yrs[0] + (yrs.length > 1 ? ' to ' + yrs[yrs.length - 1] : '') : '') + ': <b>' + plural(r.m, 'match', 'matches') + '</b> for ' + uniq(r.teams).map(tname).map(esc).join(', ') + '.'];
      if (r.bat && r.bat.runs) lines.push('Batting: <b>' + r.bat.runs + ' runs</b>, average ' + esc(r.bat.avg) + ', strike rate ' + esc(r.bat.sr) + ', best ' + esc(r.bat.hs) + ', ' + r.bat['100'] + ' hundreds, ' + r.bat['50'] + ' fifties, ' + r.bat['4s'] + ' fours, ' + r.bat['6s'] + ' sixes.');
      if (r.bowl && r.bowl.wkts) lines.push('Bowling: <b>' + plural(r.bowl.wkts, 'wicket') + '</b>, economy ' + esc(r.bowl.econ) + ', average ' + esc(r.bowl.avg) + ', best ' + esc(r.bowl.bb) + '.');
      if (r.pom) lines.push('Player of the Match: ' + plural(r.pom, 'award') + '.');
      return lines.join('<br>') + '<br>' + dim('From ball-by-ball scorecards, 2008 to ' + esc(CONFIG.season) + '.') + ' ' + ask('This season', p.name);
    });
  }

  function rowsOf(S, name, pick) {                        // every innings a player had in the season, optionally filtered by match
    var out = [];
    S.done.forEach(function (m) {
      if (pick && !pick(m)) return;
      var bat = null, bowl = null, mine = null;
      [m.inn1, m.inn2].forEach(function (inn) {
        if (!inn) return;
        (inn.batting || []).forEach(function (b) { if (b.n === name) { bat = b; mine = inn.team; } });
        (inn.bowling || []).forEach(function (b) { if (b.n === name) { bowl = b; if (!mine) mine = inn.team === m.t1 ? m.t2 : m.t1; } });
      });
      if (bat || bowl) out.push({ m: m, bat: bat, bowl: bowl, opp: mine === m.t1 ? m.t2 : m.t1 });
    });
    return out;
  }
  function howOut(d) {
    var m;
    if ((m = /^c & b (.+)$/.exec(d))) return { mode: 'caught', bowler: m[1], fielder: m[1] };
    if ((m = /^c (.+?) b (.+)$/.exec(d))) return { mode: 'caught', fielder: m[1], bowler: m[2] };
    if ((m = /^st (.+?) b (.+)$/.exec(d))) return { mode: 'stumped', keeper: m[1], bowler: m[2] };
    if ((m = /^lbw b (.+)$/.exec(d))) return { mode: 'lbw', bowler: m[1] };
    if ((m = /^hit wicket b (.+)$/.exec(d))) return { mode: 'hit wicket', bowler: m[1] };
    if ((m = /^b (.+)$/.exec(d))) return { mode: 'bowled', bowler: m[1] };
    if (/^run out/.test(d)) return { mode: 'run out' };
    return { mode: d || 'other' };
  }
  function fielding(S) {
    if (S._field) return S._field;
    var F = { catches: {}, stumpings: {}, ducks: {} }, inc = function (o, k) { if (k) o[k] = (o[k] || 0) + 1; };
    S.done.forEach(function (m) { [m.inn1, m.inn2].forEach(function (inn) { (inn && inn.batting || []).forEach(function (b) {
      if (notOut(b)) return; var h = howOut(b.d); inc(F.catches, h.fielder); inc(F.stumpings, h.keeper); if (b.r === 0) inc(F.ducks, b.n);
    }); }); });
    return S._field = F;
  }
  function dismissals(x, p) {
    var S = x.S, by = {}, modes = {}, victims = {}, n = 0, top = function (o) { return Object.keys(o).sort(function (a, b) { return o[b] - o[a]; }).slice(0, 5).map(function (k) { return ask(k) + ' ' + o[k]; }).join(', '); };
    S.done.forEach(function (m) { [m.inn1, m.inn2].forEach(function (inn) { (inn && inn.batting || []).forEach(function (b) {
      if (notOut(b)) return; var h = howOut(b.d);
      if (b.n === p.name) { n++; modes[h.mode] = (modes[h.mode] || 0) + 1; if (h.bowler) by[h.bowler] = (by[h.bowler] || 0) + 1; }
      else if (h.bowler === p.name) victims[b.n] = (victims[b.n] || 0) + 1;
    }); }); });
    var lines = ['<b>' + esc(p.name) + '</b>, ' + S.label];
    if (n) lines.push('Out <b>' + plural(n, 'time') + '</b>: ' + Object.keys(modes).sort(function (a, b) { return modes[b] - modes[a]; }).map(function (k) { return esc(k) + ' ' + modes[k]; }).join(', ') + '.', 'Bowlers who got him: ' + top(by) + '.');
    if (Object.keys(victims).length) lines.push('Batters he dismissed most: ' + top(victims) + '.');
    if (lines.length === 1) lines.push('No dismissals for or against him in our scorecards.');
    return lines.join('<br>');
  }
  function notOut(b) { return !b.d || /not out|retired hurt|absent/i.test(b.d); }
  function mlabel(m) { return m.stage && m.stage !== 'League' ? m.stage : 'Match ' + m.no; }
  function innText(r) { return (r.bat ? '<b>' + r.bat.r + (notOut(r.bat) ? '*' : '') + '</b> (' + r.bat.b + ')' : '') + (r.bat && r.bowl ? ', ' : '') + (r.bowl ? '<b>' + r.bowl.w + '/' + r.bowl.r + '</b> in ' + esc(r.bowl.o) + ' ov' : ''); }
  function playerRows(x, p, opp, title, none) {
    var S = x.S, rows = rowsOf(S, p.name, opp ? function (m) { return m.t1 === opp || m.t2 === opp; } : null);
    if (!rows.length) return '<b>' + esc(p.name) + '</b> ' + (none || (opp ? 'did not play against ' + esc(tname(opp)) : 'did not play') + ' in ' + S.label) + '.';
    var runs = 0, balls = 0, outs = 0, wk = 0, conc = 0;
    rows.forEach(function (r) { if (r.bat) { runs += r.bat.r; balls += r.bat.b; if (!notOut(r.bat)) outs++; } if (r.bowl) { wk += r.bowl.w; conc += r.bowl.r; } });
    var sum = [];
    if (balls) sum.push('<b>' + runs + ' runs</b> off ' + balls + ' balls (strike rate ' + (runs * 100 / balls).toFixed(1) + (outs ? ', average ' + (runs / outs).toFixed(1) : '') + ')');
    if (rows.some(function (r) { return r.bowl; })) sum.push('<b>' + plural(wk, 'wicket') + '</b> for ' + conc);
    var show = rows.length > 8 ? rows.slice(-8) : rows;
    return '<b>' + esc(p.name) + ' ' + title + ', ' + S.label + '</b><br>' + sum.join(', ') + ' in ' + plural(rows.length, 'match', 'matches') + '.' +
      list(show.map(function (r) { return esc(mlabel(r.m)) + ' v ' + esc(r.opp) + ': ' + innText(r); })) + (rows.length > 8 ? dim('Last 8 of ' + rows.length + ' shown.') : '');
  }

  function phaseAnswer(x, p, ph) {
    var name = { pp: 'the powerplay (overs 1 to 6)', mid: 'the middle overs (7 to 15)', death: 'the death overs (16 to 20)' }[ph];
    return J('./data/seasons/' + x.S.y + '/impact.json').then(function (d) {
      var r = d && d.players && d.players[p.name], lines = ['<b>' + esc(p.name) + '</b> in ' + name + ', ' + x.S.label];
      var b = r && r.bat && r.bat.phase && r.bat.phase[ph], w = r && r.bowl && r.bowl.phase && r.bowl.phase[ph];
      if (b && b[1]) lines.push('Batting: <b>' + b[0] + ' runs</b> off ' + b[1] + ' balls, strike rate ' + (b[0] * 100 / b[1]).toFixed(1) + '.');
      if (w && w[1]) lines.push('Bowling: ' + w[0] + ' runs off ' + w[1] + ' balls, economy <b>' + (w[0] * 6 / w[1]).toFixed(2) + '</b>' + (w[2] != null ? ', ' + plural(w[2], 'wicket') : '') + '.');
      if (lines.length === 1) lines.push('No balls faced or bowled in that phase.');
      return lines.join('<br>');
    });
  }
  function impactAnswer(x, p) {
    return J('./data/seasons/' + x.S.y + '/impact.json').then(function (d) {
      var r = d && d.players && d.players[p.name], i = r && r.impact;
      if (!i) return '<b>' + esc(p.name) + '</b>: no Runs Added figure for ' + x.S.label + '.';
      var t = typeof i === 'object' ? i.total : i, sign = function (v) { return (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(1); };
      return '<b>' + esc(p.name) + '</b>, ' + x.S.label + ': <b>' + sign(t) + ' Runs Added</b>' + (typeof i === 'object' && i.bat != null ? ' (batting ' + sign(i.bat) + ', bowling ' + sign(i.bowl || 0) + ')' : '') + ' in ' + plural(r.m, 'match', 'matches') + '.<br>' +
        dim('Runs Added: how far he moved his team\'s expected score, ball by ball, against an average player.');
    });
  }

  function pastPrices(x, p) {                             // what he cost at the auctions the app holds
    var ys = [+CONFIG.season, +CONFIG.season - 1], key = norm(p.name);
    return Promise.all(ys.map(function (y) { return J('./data/auction/' + y + '.json'); })).then(function (all) {
      var lines = [];
      all.forEach(function (a, i) {
        if (!a) return;
        Object.keys(a.teams).forEach(function (c) {
          var t = a.teams[c], b = (t.bought || []).filter(function (v) { return norm(v.name) === key; })[0], r = (t.retained || []).filter(function (v) { return norm(v.name) === key; })[0];
          if (b) lines.push('IPL ' + ys[i] + ' auction: <b>bought by ' + esc(tname(c)) + ' for ' + cr(b.price) + '</b>' + (b.base ? ' (reserve ' + cr(b.base) + ')' : '') + '.');
          else if (r && r.price != null) lines.push('IPL ' + ys[i] + ': retained by ' + esc(tname(c)) + ' at <b>' + cr(r.price) + '</b>.');
          (t.replacements || []).forEach(function (v) {
            if (norm(v['in']) === key) lines.push('IPL ' + ys[i] + ': <b>joined ' + esc(tname(c)) + ' as a replacement</b> for ' + esc(v.out) + (v.reason ? ' (' + esc(v.reason) + ')' : '') + (v.inPrice != null ? ', ' + cr(v.inPrice) : '') + '.');
            else if (norm(v.out) === key) lines.push('IPL ' + ys[i] + ': replaced at ' + esc(tname(c)) + ' by ' + esc(v['in']) + (v.reason ? ' (' + esc(v.reason) + ')' : '') + '.');
          });
        });
      });
      return lines;
    });
  }
  function playerMoney(x, hit) {
    var p = hit.p;
    return pastPrices(x, p).then(function (past) {
      var lines = ['<b>' + esc(p.name) + '</b>'].concat(status27(x, p)).concat(past);
      if (lines.length === 1) lines.push('No auction record for him in our data (' + (+CONFIG.season - 1) + ' to ' + (x.a27 ? x.a27.season : CONFIG.season) + ').');
      return lines.join('<br>') + '<br>' + ask('His season', p.name);
    });
  }

  function playerRoute(x, hit, others) {
    var c = x.c, p = hit.p, S = x.S, opp = x.teams.filter(function (t) { var own = S.by[p.name] ? S.by[p.name].team : p.team; return t !== own && TEAMS[t]; })[0];
    if (x.old) return oldSeasonPlayer(x, p);
    if (c.alltime) return careerAnswer(x, p);
    if (c.price || c.fairprice || c.baseprice || c.auction || c.retain || c.release || c.replace) return playerMoney(x, hit);
    if (c.powerplay || c.death || c.middle) return phaseAnswer(x, p, c.powerplay ? 'pp' : c.death ? 'death' : 'mid');
    if (c.impact) return impactAnswer(x, p);
    if (c.dismiss || /\b(got|get|gets|was|is) out\b/.test(x.raw)) return dismissals(x, p);
    var fk = ['catches', 'stumpings', 'ducks'].filter(function (k) { return c[k]; })[0];
    if (fk) return '<b>' + esc(p.name) + '</b>: <b>' + (fielding(S)[fk][p.name] || 0) + '</b> ' + fk + ' in ' + S.label + '. ' + ask('Most ' + fk);
    var m = findMatches(x)[0];
    if (m && (x.matchNo || x.stage)) return playerRows({ S: { done: [m], label: S.label, by: S.by } }, p, null, 'in ' + (m.stage ? 'the ' : '') + mlabel(m), 'did not play in ' + (m.stage ? 'the ' : '') + esc(mlabel(m)) + ' (' + esc(m.t1) + ' v ' + esc(m.t2) + '), ' + S.label);
    if (opp) return playerRows(x, p, opp, 'against ' + tname(opp));
    if (/\bmatch by match\b|\bevery match\b|\beach match\b|\binnings list\b|\ball innings\b|\bscores\b/.test(x.raw)) return playerRows(x, p, null, 'match by match');
    var card = playerCard(x, hit, others), row = S.by[p.name];
    if (row && (row.bat || row.bowl)) return card;
    return careerAnswer(x, p).then(function (car) { return /no IPL career record/.test(car) ? card : card + '<hr class="cb-hr">' + car; });
  }
  function oldSeasonPlayer(x, p) {
    return Promise.all([J('./data/history/seasons.json'), hist()]).then(function (d) {
      var s = (d[0] || []).filter(function (v) { return String(v.season) === x.old; })[0], k = careerKey(d[1], p), bits = [];
      if (s && k) {
        (s.topBat || []).forEach(function (b, i) { if (b.player === k) bits.push('<b>' + b.runs + ' runs</b> (' + ord(i + 1) + ' most' + (i === 0 ? ', Orange Cap' : '') + ')'); });
        (s.topBowl || []).forEach(function (b, i) { if (b.player === k) bits.push('<b>' + b.wkts + ' wickets</b> (' + ord(i + 1) + ' most' + (i === 0 ? ', Purple Cap' : '') + ')'); });
      }
      var head = bits.length ? '<b>' + esc(p.name) + '</b> in IPL ' + esc(x.old) + ': ' + bits.join(', ') + '.' : 'For IPL ' + esc(x.old) + ' we hold season figures only for the top five batters and bowlers, and ' + esc(p.name) + ' is not among them.';
      return careerAnswer(x, p).then(function (car) { return head + '<br><br>' + car; });
    });
  }
  function compare(x, a, b) { return [a, b].map(function (h) { return playerCard(x, h, null, true); }).join('<hr class="cb-hr">') + '<br>' + ask(a.p.name) + ' ' + ask(b.p.name); }

  // Matches
  function findMatches(x) {
    var S = x.S, t = x.teams, ms = S.matches;
    if (x.matchNo) return ms.filter(function (m) { return m.no === x.matchNo; });
    if (x.stage) ms = ms.filter(function (m) { return m.stage === x.stage; });
    if (t.length >= 2) ms = ms.filter(function (m) { return [m.t1, m.t2].indexOf(t[0]) >= 0 && [m.t1, m.t2].indexOf(t[1]) >= 0; });
    else if (t.length === 1 && x.stage) ms = ms.filter(function (m) { return m.t1 === t[0] || m.t2 === t[0]; });
    return x.stage || t.length >= 2 ? ms : [];
  }
  function bestOf(inn) {
    var b = (inn.batting || []).slice().sort(function (a, c) { return c.r - a.r; })[0], w = (inn.bowling || []).slice().sort(function (a, c) { return c.w - a.w || a.r - c.r; })[0];
    return { bat: b ? esc(b.n) + ' ' + b.r + (notOut(b) ? '*' : '') + ' (' + b.b + ')' : '', bowl: w ? esc(w.n) + ' ' + w.w + '/' + w.r : '' };
  }
  function matchLine(S, m) { return esc(mlabel(m)) + ', ' + esc(m.t1) + ' v ' + esc(m.t2) + ': ' + (m.status === 'completed' ? esc(m.result) : 'to be played, ' + esc(m.date)) + (m.playerOfMatch ? ' ' + dim('Player of the Match ' + esc(m.playerOfMatch)) : ''); }
  function matchCard(S, m) {
    if (m.status !== 'completed') return '<b>' + esc(mlabel(m)) + ', ' + S.label + '</b>: ' + esc(tname(m.t1)) + ' v ' + esc(tname(m.t2)) + ', ' + esc(m.date) + ', ' + esc(m.venue) + '. Not played yet.';
    var lines = ['<b>' + esc(mlabel(m)) + ', ' + S.label + '</b> ' + dim(esc(m.date) + ', ' + esc(m.venue)), esc(tname(m.t1)) + ' <b>' + esc(m.t1score) + '</b> (' + esc(m.t1ov) + ' ov), ' + esc(tname(m.t2)) + ' <b>' + esc(m.t2score) + '</b> (' + esc(m.t2ov) + ' ov)', '<b>' + esc(m.result) + '</b>' + (m.playerOfMatch ? '. Player of the Match: ' + ask(m.playerOfMatch) : '')];
    [m.inn1, m.inn2].forEach(function (inn) { if (!inn || !(inn.batting || []).length) return; var b = bestOf(inn); lines.push(esc(inn.team) + ' innings: top score ' + b.bat + (b.bowl ? '; best bowling ' + b.bowl : '') + '.'); });
    if (m.toss) lines.push(dim('Toss: ' + esc(m.toss) + '.'));
    return lines.join('<br>') + (S.live ? '<br>' + openMatch('Open the full scorecard', m.id) : '');
  }
  function matchRoute(x) {
    var ms = findMatches(x), S = x.S;
    if (!ms.length) return x.matchNo ? 'There is no match ' + x.matchNo + ' in ' + S.label + ' (' + S.matches.length + ' matches).' : null;
    if (ms.length === 1) return matchCard(S, ms[0]);
    return h2h(x, ms);
  }
  function h2h(x, ms) {
    var S = x.S, a = x.teams[0], b = x.teams[1], html = '<b>' + (a && b ? esc(tname(a)) + ' v ' + esc(tname(b)) : esc(x.stage || 'Matches')) + ', ' + S.label + '</b>' + list(ms.map(function (m) { return matchLine(S, m); }));
    if (!(a && b)) return html;
    return J('./data/history/h2h.json').then(function (h) {
      var r = h && h[a] && h[a][b];
      return html + (r ? 'All seasons: played ' + r.p + ', ' + esc(a) + ' won <b>' + r.w + '</b>, ' + esc(b) + ' won <b>' + r.l + '</b>' + (r.t ? ', tied ' + r.t : '') + (r.nr ? ', no result ' + r.nr : '') + '.' : '');
    });
  }

  // Leaderboards and records
  var BOARD = { runs: ['bat', 'runs', 'Most runs'], orangecap: ['bat', 'runs', 'Most runs'], sixes: ['bat', 'sixes', 'Most sixes'], fours: ['bat', 'fours', 'Most fours'], hundreds: ['bat', 'hundreds', 'Most hundreds'], fifties: ['bat', 'fifties', 'Most fifties'],
    highscore: ['bat', 'hs', 'Highest scores'], strikerate: ['bat', 'sr', 'Best strike rate', 'balls', 100], average: ['bat', 'avg', 'Best batting average', 'inn', 6], wickets: ['bowl', 'wkts', 'Most wickets'], purplecap: ['bowl', 'wkts', 'Most wickets'],
    economy: ['bowl', 'econ', 'Best economy', 'balls', 120, true], bestfig: ['bowl', 'best', 'Best bowling figures'] };
  var ALLTIME = { runs: ['mostRuns', 'runs'], orangecap: ['mostRuns', 'runs'], wickets: ['mostWickets', 'wkts'], purplecap: ['mostWickets', 'wkts'], sixes: ['mostSixes', '6s'], hundreds: ['mostHundreds', '100'], strikerate: ['bestStrikeRate', 'sr'], economy: ['bestEconomy', 'econ'], pom: ['mostPOM', 'pom'],
    highscore: ['highestScores'], bestfig: ['bestFigures'] };
  function boardKey(c) {
    var k = ['catches', 'stumpings', 'ducks', 'pom', 'impact', 'highscore', 'bestfig', 'strikerate', 'average', 'economy', 'sixes', 'fours', 'hundreds', 'fifties', 'orangecap', 'purplecap', 'runs', 'wickets'].filter(function (v) { return c[v]; })[0];
    return k || (c.most && c.bowling ? 'wickets' : c.most && c.batting ? 'runs' : null);
  }
  function board(x) {
    var c = x.c, S = x.S, key = boardKey(c), team = x.teams.filter(function (t) { return TEAMS[t]; })[0];
    if (!key) return null;
    if (c.powerplay || c.death || c.middle) return phaseBoard(x, c.powerplay ? 'pp' : c.death ? 'death' : 'mid', key);
    if (c.alltime && !x.years.length) return allTime(x, key);
    if (x.old) return oldBoard(x, key);
    var where = (team ? ' for ' + tname(team) : '') + ', ' + S.label, inTeam = function (r) { return !team || r.team === team; }, rows, title;
    if (key === 'catches' || key === 'stumpings' || key === 'ducks') { var F = fielding(S)[key], fr = Object.keys(F).map(function (n) { return { name: n, team: (S.by[n] || {}).team || '', v: F[n] }; }).filter(inTeam).sort(function (a, b) { return b.v - a.v; });
      return fr.length ? '<b>Most ' + key + esc(where) + '</b>' + list(fr.slice(0, 5).map(function (r) { return ask(r.name) + ' ' + esc(r.team) + ', <b>' + r.v + '</b>'; })) + dim('Counted from the dismissal lines in the scorecards.') : 'No ' + key + ' recorded in ' + S.label + '.'; }
    if (key === 'pom') return '<b>Most Player of the Match awards' + esc(where) + '</b>' + list(S.pom.filter(inTeam).slice(0, 5).map(function (p) { return ask(p.name) + ' ' + esc(p.team) + ', <b>' + p.awards + '</b>'; }));
    if (key === 'impact') return J('./data/seasons/' + S.y + '/impact.json').then(function (d) {
      var all = d ? Object.keys(d.players).map(function (n) { var v = d.players[n], i = v.impact; return { name: n, team: v.team, t: typeof i === 'object' ? i.total : i }; }).filter(inTeam) : [];
      all.sort(function (a, b) { return c.least ? a.t - b.t : b.t - a.t; });
      return '<b>' + (c.least ? 'Fewest' : 'Most') + ' Runs Added' + esc(where) + '</b>' + list(all.slice(0, 5).map(function (r) { return ask(r.name) + ' ' + esc(r.team) + ', <b>' + (r.t >= 0 ? '+' : '−') + Math.abs(r.t).toFixed(1) + '</b>'; })) + dim('Runs Added: how far a player moved his team\'s expected score against an average player.');
    });
    var B = BOARD[key]; rows = S[B[0]].filter(inTeam); title = B[2];
    if (B[3]) rows = rows.filter(function (r) { return +r[B[3]] >= (team ? B[4] / 2 : B[4]); });
    if (key === 'bestfig') rows = rows.slice().sort(function (a, b) { return b.best_w - a.best_w || a.best_r - b.best_r; });
    else { var asc = !!B[5] !== !!c.least; rows = rows.slice().sort(function (a, b) { return asc ? num(a[B[1]]) - num(b[B[1]]) : num(b[B[1]]) - num(a[B[1]]); }); if (c.least) title = title.replace('Most', 'Fewest').replace('Best', 'Lowest').replace('Highest', 'Lowest'); if (c.least && key === 'economy') title = 'Most expensive bowlers'; }
    if (!rows.length) return 'No figures for that in ' + S.label + '.';
    var extra = key === 'runs' || key === 'orangecap' ? function (r) { return ', strike rate ' + esc(r.sr); } : key === 'wickets' || key === 'purplecap' ? function (r) { return ', economy ' + esc(r.econ); } : key === 'strikerate' || key === 'average' ? function (r) { return ', ' + r.runs + ' runs'; } : key === 'economy' ? function (r) { return ', ' + plural(r.wkts, 'wicket'); } : function () { return ''; };
    return '<b>' + esc(title + where) + '</b>' + list(rows.slice(0, 5).map(function (r) { return ask(r.name) + ' ' + esc(r.team) + ', <b>' + esc(r[B[1]]) + (key === 'highscore' && r.hsNo ? '*' : '') + '</b>' + extra(r); })) +
      (B[3] ? dim('Minimum ' + (team ? B[4] / 2 : B[4]) + ' ' + (B[3] === 'inn' ? 'innings' : 'balls') + '.') + ' ' : '') + (S.live ? go('Open Stats', 'stats') : '');
  }
  function phaseBoard(x, ph, key) {
    var bowl = key === 'wickets' || key === 'economy' || key === 'purplecap' || x.c.bowling, name = { pp: 'the powerplay', mid: 'the middle overs', death: 'the death overs' }[ph];
    return J('./data/seasons/' + x.S.y + '/impact.json').then(function (d) {
      if (!d) return null;
      var rows = Object.keys(d.players).map(function (n) { var v = d.players[n], s = v[bowl ? 'bowl' : 'bat'], q = s && s.phase && s.phase[ph]; return q && q[1] ? { name: n, team: v.team, r: q[0], b: q[1], w: q[2] } : null; }).filter(Boolean);
      if (bowl) { rows = rows.filter(function (r) { return r.b >= 60; }).sort(function (a, b) { return key === 'wickets' || key === 'purplecap' ? (b.w || 0) - (a.w || 0) : a.r / a.b - b.r / b.b; }); }
      else rows.sort(function (a, b) { return key === 'strikerate' ? b.r / b.b - a.r / a.b : b.r - a.r; });
      if (!bowl && key === 'strikerate') rows = rows.filter(function (r) { return r.b >= 60; });
      return '<b>' + (bowl ? (key === 'wickets' || key === 'purplecap' ? 'Most wickets' : 'Best economy') : key === 'strikerate' ? 'Best strike rate' : 'Most runs') + ' in ' + name + ', ' + x.S.label + '</b>' + list(rows.slice(0, 5).map(function (r) {
        return ask(r.name) + ' ' + esc(r.team) + ', <b>' + (bowl ? (key === 'wickets' || key === 'purplecap' ? plural(r.w || 0, 'wicket') + '</b>, economy ' + (r.r * 6 / r.b).toFixed(2) : (r.r * 6 / r.b).toFixed(2) + '</b> economy' + (r.w != null ? ', ' + plural(r.w, 'wicket') : '')) : r.r + '</b> off ' + r.b + ' (strike rate ' + (r.r * 100 / r.b).toFixed(1) + ')');
      })) + (bowl || key === 'strikerate' ? dim('Minimum 60 balls.') : '');
    });
  }
  function allTime(x, key) {
    return J('./data/history/records.json').then(function (R) {
      var A = ALLTIME[key], rows = R && A && R[A[0]];
      if (!rows) return 'All-time lists we hold: ' + ['most runs', 'most wickets', 'most sixes', 'most hundreds', 'best strike rate', 'best economy', 'highest score', 'best bowling', 'highest total', 'lowest total'].map(function (q) { return ask(q, q + ' all time'); }).join(' ');
      var fmt = key === 'highscore' ? function (r) { return esc(r.player) + ' <b>' + r.runs + (r.notOut ? '*' : '') + '</b> (' + r.balls + '), ' + esc(r.team) + ' v ' + esc(r.vs) + ', ' + r.season; }
        : key === 'bestfig' ? function (r) { return esc(r.player) + ' <b>' + r.wkts + '/' + r.runs + '</b>, ' + esc(r.team) + ' v ' + esc(r.vs) + ', ' + r.season; }
        : function (r) { return esc(r.player) + ' <b>' + esc(r[A[1]]) + '</b>' + (r.teams ? ' ' + dim(esc(uniq(r.teams).join(', '))) : ''); };
      return '<b>' + esc((BOARD[key] ? BOARD[key][2] : 'Most Player of the Match awards')) + ', all IPL seasons</b>' + list(rows.slice(0, 5).map(fmt)) + dim('2008 to ' + esc(CONFIG.season) + ', from ball-by-ball scorecards.') + ' ' + go('Open History', 'history');
    });
  }
  function oldBoard(x, key) {
    return J('./data/history/seasons.json').then(function (all) {
      var s = (all || []).filter(function (v) { return String(v.season) === x.old; })[0];
      if (!s) return null;
      if (key === 'runs' || key === 'orangecap') return '<b>Most runs, IPL ' + s.season + '</b>' + list(s.topBat.map(function (b) { return esc(b.player) + ' ' + esc(b.team) + ', <b>' + b.runs + '</b>'; }));
      if (key === 'wickets' || key === 'purplecap') return '<b>Most wickets, IPL ' + s.season + '</b>' + list(s.topBowl.map(function (b) { return esc(b.player) + ' ' + esc(b.team) + ', <b>' + b.wkts + '</b>'; }));
      if (key === 'sixes' && s.mostSixes) return 'Most sixes in IPL ' + s.season + ': <b>' + esc(s.mostSixes.player) + '</b> (' + esc(s.mostSixes.team) + '), ' + s.mostSixes.sixes + '.';
      return 'For IPL ' + s.season + ' we hold the champion, the caps, most sixes and the top five for runs and wickets. ' + ask('Most runs ' + s.season) + ' ' + ask('Most wickets ' + s.season);
    });
  }
  function teamRecords(x) {
    var c = x.c, S = x.S, L = S.label;
    if (c.partnership) {
      var ps = []; S.done.forEach(function (m) { [m.inn1, m.inn2].forEach(function (inn) { (inn && inn.pships || []).forEach(function (p) { ps.push({ p: p, m: m, t: inn.team }); }); }); });
      ps.sort(function (a, b) { return b.p.r - a.p.r; });
      return ps.length ? '<b>Highest partnerships, ' + L + '</b>' + list(ps.slice(0, 5).map(function (v) { return '<b>' + v.p.r + '</b> (' + v.p.b + ' balls) ' + esc(v.p.p1) + ' and ' + esc(v.p.p2) + ', ' + esc(v.t) + ', ' + esc(mlabel(v.m)); })) : null;
    }
    if ((c.total && !boardKey(c)) || ((c.most || c.least) && c.score && /\bteam\b/.test(x.raw))) {
      if (c.alltime) return J('./data/history/records.json').then(function (R) { var rows = R && R[c.least ? 'lowestTotals' : 'highestTotals']; return rows ? '<b>' + (c.least ? 'Lowest' : 'Highest') + ' totals, all IPL seasons</b>' + list(rows.slice(0, 5).map(function (r) { return '<b>' + r.runs + '/' + r.wkts + '</b> ' + esc(r.team) + ' v ' + esc(r.vs) + ', ' + r.season; })) : null; });
      var tot = []; S.done.forEach(function (m) { [[m.t1, m.t1score, m.t2, m.t1ov], [m.t2, m.t2score, m.t1, m.t2ov]].forEach(function (v) { var n = parseInt(v[1], 10), whole = /won by/.test(m.result || '') && !/D\/L|DLS/i.test(m.result) && (/\/10$/.test(v[1]) || parseFloat(v[3]) >= 20); if (!isNaN(n) && (!c.least || whole)) tot.push({ t: v[0], s: v[1], n: n, o: v[2], m: m }); }); });
      tot.sort(function (a, b) { return c.least ? a.n - b.n : b.n - a.n; });
      return '<b>' + (c.least ? 'Lowest' : 'Highest') + ' totals, ' + L + '</b>' + list(tot.slice(0, 5).map(function (v) { return '<b>' + esc(v.s) + '</b> ' + esc(v.t) + ' v ' + esc(v.o) + ', ' + esc(mlabel(v.m)); })) + (c.least ? dim('All out or a full 20 overs, in matches that were not shortened.') : '');
    }
    if (c.margin || (c.most && c.won)) {
      var close = c.margin && !c.most, by = []; S.done.forEach(function (m) { var r = /won by (\d+) (run|wicket)/.exec(m.result || ''); if (r) by.push({ m: m, n: +r[1], k: r[2] }); });
      var runs = by.filter(function (v) { return v.k === 'run'; }).sort(function (a, b) { return close ? a.n - b.n : b.n - a.n; });
      return '<b>' + (close ? 'Closest finishes' : 'Biggest wins') + ' by runs, ' + L + '</b>' + list(runs.slice(0, 5).map(function (v) { return matchLine(S, v.m); }));
    }
    return null;
  }

  function aggregate(x) {                                // "how many sixes were hit", "total runs for CSK"
    var c = x.c, S = x.S, raw = x.raw, team = x.teams.filter(function (t) { return TEAMS[t]; })[0], k = ['sixes', 'fours', 'hundreds', 'fifties', 'wickets', 'runs'].filter(function (v) { return c[v]; })[0];
    if (!(/\bhow many\b|\bnumber of\b/.test(raw) || c.total) || c.most || c.least || x.old || c.alltime) return null;
    if (!k) return /\bmatch(es)?\b|\bgames?\b/.test(raw) && !team ? S.label + ': <b>' + S.done.length + ' matches</b> played of ' + S.matches.length + ' scheduled.' : null;
    var src = k === 'wickets' ? S.bowl : S.bat, f = k === 'wickets' ? 'wkts' : k, sum = 0;
    src.forEach(function (r) { if (!team || r.team === team) sum += +r[f] || 0; });
    return '<b>' + sum.toLocaleString('en-IN') + ' ' + k + '</b> ' + (k === 'wickets' ? 'taken by bowlers' : k === 'runs' ? 'scored off the bat' : k === 'sixes' || k === 'fours' ? 'hit' : 'scored') + (team ? ' by ' + esc(tname(team)) : '') + ' in ' + S.label + '. ' +
      (k === 'runs' ? dim('Extras are not included.') + ' ' : k === 'wickets' ? dim('Run-outs are not included.') + ' ' : '') + ask('Who has the most?', 'most ' + k + (team ? ' for ' + tname(team) : ''));
  }
  function table(x) {
    var S = x.S, team = x.teams.filter(function (t) { return TEAMS[t]; })[0];
    if (team && S.points.length) { var i = S.points.findIndex(function (p) { return p.team === team; }), p = S.points[i]; if (p) return '<b>' + esc(tname(team)) + '</b> finished <b>' + ord(i + 1) + '</b> in the ' + S.label + ' league: ' + p.w + ' wins, ' + p.l + ' losses, ' + p.pts + ' points, net run rate ' + esc(p.nrr) + '.' + (i < 4 ? ' Reached the playoffs.' : ' Missed the playoffs.') + ' ' + ask('Full table', 'points table ' + S.y); }
    return '<b>League table, ' + S.label + '</b>' + list(S.points.map(function (p) { return esc(tname(p.team)) + ' <b>' + p.pts + '</b> pts, ' + p.w + 'W ' + p.l + 'L, ' + esc(p.nrr); })) + dim('The top four reached the playoffs.');
  }
  function champion(S) {
    var f = S.matches.filter(function (m) { return m.stage === 'Final'; })[0];
    if (!f || f.status !== 'completed') return null;
    var w = f.result.split(' ')[0], r = f.t1 === w ? f.t2 : f.t1;
    return '<b>' + esc(tname(w)) + '</b> won ' + S.label + ', beating ' + esc(tname(r)) + ' in the Final: ' + esc(f.result) + '.' + (f.playerOfMatch ? ' Player of the Match: ' + ask(f.playerOfMatch) + '.' : '') + ' ' + ask('The Final', 'final scorecard ' + S.y);
  }
  function teamCard(x, code) {
    var S = x.S, a = x.a27, T0 = TEAMS[code] || {}, i = S.points.findIndex(function (p) { return p.team === code; }), pt = S.points[i], lines = ['<b>' + esc(tname(code)) + '</b>, ' + S.label];
    var f = S.matches.filter(function (m) { return m.stage === 'Final'; })[0], champ = f && f.result.split(' ')[0] === code, runner = f && !champ && (f.t1 === code || f.t2 === code);
    if (pt) lines.push('Finished <b>' + ord(i + 1) + '</b> in the league: ' + pt.w + ' wins, ' + pt.l + ' losses, ' + pt.pts + ' points, net run rate ' + esc(pt.nrr) + '.' + (champ ? ' <b>Champions.</b>' : runner ? ' Runners-up.' : i < 4 ? ' Reached the playoffs.' : ''));
    var bat = S.bat.filter(function (b) { return b.team === code; }).sort(function (p, q) { return q.runs - p.runs; })[0], bowl = S.bowl.filter(function (b) { return b.team === code; }).sort(function (p, q) { return q.wkts - p.wkts; })[0];
    if (bat) lines.push('Top scorer: ' + ask(bat.name) + ' ' + bat.runs + ' runs.' + (bowl ? ' Top wicket-taker: ' + ask(bowl.name) + ' ' + bowl.wkts + '.' : ''));
    if (S.live && T0.captain) lines.push('Captain: ' + ask(T0.captain) + (T0.coach ? '. Coach: ' + esc(T0.coach) : '') + '.');
    if (S.live && T0.titles != null) lines.push('Titles: <b>' + esc(T0.titles) + '</b>' + (T0.titleYears ? ' (' + esc(T0.titleYears) + ')' : '') + '.');
    var t = S.live && a && a.teams[code];
    if (t) lines.push('IPL ' + a.season + ' auction: <b>' + cr(t.purseLeft) + '</b> to spend on ' + t.slots + ' slots (' + t.overseasSlots + ' overseas), ' + (t.retained || []).length + ' retained, ' + (t.released || []).length + ' released.');
    return lines.join('<br>') + '<br>' + ask('Squad', tname(code) + ' squad') + ' ' + ask('Results', tname(code) + ' results') + ' ' + ask('Team news', tname(code) + ' news');
  }
  function teamResults(x, code) {
    var S = x.S, ms = S.done.filter(function (m) { return m.t1 === code || m.t2 === code; });
    return '<b>' + esc(tname(code)) + ' results, ' + S.label + '</b>' + list(ms.slice(-8).map(function (m) { return matchLine(S, m); })) + (ms.length > 8 ? dim('Last 8 of ' + ms.length + ' shown.') + ' ' : '') + (S.live ? go('All matches', 'matches') : '');
  }
  var VENUE_SKIP = {}; 'stadium cricket international association ground the and of sports city park'.split(' ').forEach(function (w) { VENUE_SKIP[w] = 1; });
  function venueRoute(x) {
    var S = x.S, words = x.raw.split(' ').filter(function (w) { return w.length >= 4 && !STOP[w] && !SYN[w] && !PLAIN_WORDS[w] && !VENUE_SKIP[w]; }), hit = null;
    if (!words.length) return null;
    S.matches.forEach(function (m) { if (hit) return; var v = norm(m.venue).split(' '); words.forEach(function (w) { if (!hit && v.some(function (t) { return !VENUE_SKIP[t] && (t === w || (w.length >= 6 && near(w, t))); })) hit = m.venue; }); });
    if (!hit) return null;
    var ms = S.done.filter(function (m) { return m.venue === hit; }), first = 0;
    ms.forEach(function (m) { var w = (m.result || '').split(' ')[0]; if (m.inn1 && m.inn1.team === w) first++; });
    return '<b>' + esc(hit) + ', ' + S.label + '</b>: ' + plural(ms.length, 'match', 'matches') + ', ' + first + ' won by the side batting first.' + list(ms.slice(-6).map(function (m) { return matchLine(S, m); })) + (ms.length > 6 ? dim('Last 6 shown.') : '');
  }

  function historyRoute(x) {
    var c = x.c;
    return Promise.all([J('./data/history/seasons.json'), J('./data/history/teams.json')]).then(function (d) {
      var all = d[0], HT = d[1] || {}, y = x.old || (x.years.length ? String(x.years[x.years.length - 1]) : null), s = y && all && all.filter(function (v) { return String(v.season) === y; })[0], t = x.teams[0];
      if (!all) return null;
      if (s) return '<b>IPL ' + s.season + '</b>: ' + esc(tname(s.champion)) + ' beat ' + esc(tname(s.runnerUp)) + ' in the final' + (s.final && s.final.result ? ' (' + esc(s.final.result) + (s.final.venue ? ', ' + esc(s.final.venue) : '') + ')' : '') + '.' + (s.final && s.final.pom ? ' Player of the Match: ' + esc(s.final.pom) + '.' : '') +
        (s.orangeCap ? '<br>Orange Cap: ' + esc(s.orangeCap.player) + ', ' + s.orangeCap.runs + ' runs.' : '') + (s.purpleCap ? ' Purple Cap: ' + esc(s.purpleCap.player) + ', ' + s.purpleCap.wkts + ' wickets.' : '') + (s.mostSixes ? ' Most sixes: ' + esc(s.mostSixes.player) + ', ' + s.mostSixes.sixes + '.' : '') + '<br>' + ask('Most runs ' + s.season) + ' ' + ask('Most wickets ' + s.season) + ' ' + go('Open History', 'history');
      if (y && x.a27 && y === String(x.a27.season)) return 'IPL ' + esc(y) + ' has not started and there is no fixture list yet. The auction comes first. ' + ask('When is the auction?') + ' ' + ask('Purse left');
      if (t && (c.champion || c.won || c.alltime || c.history || !TEAMS[t])) {
        var h = HT[t], yrs = all.filter(function (v) { return v.champion === t; }).map(function (v) { return v.season; });
        return '<b>' + esc(tname(t)) + '</b> have won <b>' + plural(yrs.length, 'title') + '</b>' + (yrs.length ? ': ' + yrs.join(', ') : '') + '.' + (h ? '<br>All seasons: played ' + h.p + ', won ' + h.w + ', lost ' + h.l + ' (' + h.winPct + '% won), ' + plural((h.finals || []).length, 'final') + '.' : '') + ' ' + go('Open History', 'history');
      }
      if (c.champion || c.history) return '<b>Champions since 2008</b><br>' + all.map(function (v) { return v.season + ' ' + esc(TEAMS[v.champion] ? v.champion : tname(v.champion)); }).join(' · ') + '<br>' + ask('Most runs all time') + ' ' + ask('Most wickets all time') + ' ' + go('Open History', 'history');
      return null;
    });
  }

  // Auction
  function grade(x, kind) {
    var y = x.S.y;
    return J('./data/auction/report-' + y + '.json').then(function (r) {
      if (!r) return 'Auction grades are not available for IPL ' + esc(y) + '.';
      if (kind === 'cost') {
        var buys = []; Object.keys(r.teams).forEach(function (c) { (r.teams[c].buys || []).forEach(function (b) { buys.push({ b: b, c: c }); }); });
        buys.sort(function (p, q) { return q.b.price - p.b.price; });
        return '<b>Costliest buys, IPL ' + esc(y) + ' auction</b>' + list(buys.slice(0, 5).map(function (v) { return ask(v.b.name) + ' ' + esc(tname(v.c)) + ', ' + cr(v.b.price) + (v.b.grade ? ', graded <b>' + esc(v.b.grade) + '</b>' : ''); })) + go('Open report cards', 'auction');
      }
      var rows = (kind === 'bust' ? r.busts : r.steals) || [];
      return '<b>' + (kind === 'bust' ? 'Buys that did not pay off' : 'Biggest bargains') + ', IPL ' + esc(y) + ' auction</b>' + list(rows.slice(0, 5).map(function (v) {
        return ask(v.name) + ' ' + esc(tname(v.team)) + ', ' + cr(v.price) + ', ' + (v.impact.total >= 0 ? '+' : '−') + Math.abs(Math.round(v.impact.total)) + ' runs added';
      })) + dim('Runs added: how far a player moved his team\'s expected score, set against the price.') + ' ' + go('Open report cards', 'auction');
    });
  }
  function poolList(x) {
    var c = x.c, fair = x.fair, raw = x.raw, L = (fair && fair.players || []).filter(function (p) { return p.inFinal !== false; }), tags = [];
    if (!L.length) return null;
    var f = function (label, fn) { tags.push(label); L = L.filter(fn); }, countries = {};
    L.forEach(function (p) { if (p.country) countries[norm(p.country)] = p.country; });
    Object.keys(countries).forEach(function (k) { if ((' ' + raw + ' ').indexOf(' ' + k + ' ') >= 0 || (k === 'india' && /\bindians?\b/.test(raw))) f(countries[k], function (p) { return p.country === countries[k]; }); });
    if (c.overseas) f('overseas', function (p) { return p.overseas; });
    if (c.uncapped) f('uncapped', function (p) { return /uncapped/i.test(p.status || ''); }); else if (c.capped) f('capped', function (p) { return /^capped/i.test(p.status || ''); });
    if (c.keeper) f('wicketkeepers', function (p) { return p.role === 'wk'; }); else if (c.allrounder) f('all-rounders', function (p) { return p.role === 'ar'; }); else if (c.bowling) f('bowlers', function (p) { return p.role === 'bowl'; }); else if (c.batting) f('batters', function (p) { return p.role === 'bat'; });
    var b = /(\d+(?:\.\d+)?) ?(crore|crores|cr|lakh|lakhs)\b/.exec(raw.replace(/(\d) (\d)/, '$1.$2'));
    if (b && c.baseprice) { var v = /lakh/.test(b[2]) ? +b[1] / 100 : +b[1]; f('reserve price ' + cr(v), function (p) { return Math.abs((p.base || 0) - v) < 0.001; }); }
    if (!tags.length && !(c.fairprice || c.baseprice || c.finallist || c.most || c.price)) return null;
    var byBase = c.baseprice && !c.fairprice;
    L.sort(function (p, q) { return byBase ? (q.base || 0) - (p.base || 0) || (q.fair || 0) - (p.fair || 0) : (q.fair == null ? -1 : q.fair) - (p.fair == null ? -1 : p.fair) || (q.base || 0) - (p.base || 0); });
    return '<b>IPL ' + esc(fair.season || (x.a27 && x.a27.season)) + ' auction' + (tags.length ? ', ' + esc(tags.join(', ')) : '') + ': ' + plural(L.length, 'player') + '</b>' + list(L.slice(0, 8).map(function (p) {
      return ask(p.name) + (p.country ? ' ' + dim(esc(p.country)) : '') + (p.base ? ', reserve ' + cr(p.base) : '') + (p.fair != null ? ', fair price <b>' + cr(p.fair) + '</b>' : '');
    })) + dim((L.length > 8 ? 'Top 8 by ' + (byBase ? 'reserve price' : 'our fair price') + '. ' : '') + 'Fair price is our estimate, not a forecast of the bid.') + ' ' + go('Open the Auction hub', 'auction');
  }
  function auctionRoute(x) {
    var c = x.c, a = x.a27, fair = x.fair, raw = x.raw;
    if (c.bargain) return grade(x, 'steal');
    if (c.bust) return grade(x, 'bust');
    if (c.costliest || (c.most && c.price)) return grade(x, 'cost');
    if (!a) return null;
    var code = x.teams.filter(function (k) { return a.teams[k]; })[0], t = code && a.teams[code];
    if (!(c.auction || c.purse || c.slots || c.retain || c.release || c.target || c.fairprice || c.baseprice || c.finallist || c.overseas || c.uncapped || (c.squad && t) || c.price)) return null;
    if (c.auction && !t && /\b(when|date|where|venue|time|start|starts|day)\b/.test(raw)) {
      var e = a.event || {}, d = new Date(e.date + 'T00:00:00');
      return 'The IPL ' + a.season + ' auction is on <b>' + esc(d.toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })) + '</b>' + (e.startIST ? ' at ' + esc(e.startIST) + ' IST' : '') + (e.venue ? ', ' + esc(e.venue) : '') + '. ' + go('Open the Auction hub', 'auction');
    }
    if (t && c.release) return '<b>' + esc(tname(code)) + ' released ' + t.released.length + '</b>: ' + t.released.map(function (p) { return esc(p.name || p); }).join(', ') + '.';
    if (t && (c.retain || c.squad)) return '<b>' + esc(tname(code)) + ' squad for IPL ' + a.season + ' so far (' + t.retained.length + ' retained)</b>: ' + t.retained.map(function (p) { return esc(p.name || p) + (p.traded ? ' (trade)' : ''); }).join(', ') + '. ' + dim(t.slots + ' slots to fill at the auction.');
    if (t && c.target && fair && fair.teams && fair.teams[code]) return '<b>Best-value targets for ' + esc(tname(code)) + '</b>' + list((fair.teams[code].targets || []).slice(0, 5).map(function (p) { return ask(p.name) + ', fair price ' + cr(p.fair) + (p.base ? ', reserve ' + cr(p.base) : ''); })) + go('Open the Auction hub', 'auction');
    if (t) return '<b>' + esc(tname(code)) + '</b> have <b>' + cr(t.purseLeft) + '</b> left for ' + t.slots + ' slots (' + t.overseasSlots + ' overseas). ' + ask('Their squad', tname(code) + ' squad') + ' ' + ask('Their targets', tname(code) + ' targets');
    var codes = Object.keys(a.teams);
    if (c.purse || c.slots) return '<b>Purse left, IPL ' + a.season + ' auction</b>' + list(codes.slice().sort(function (p, q) { return a.teams[q].purseLeft - a.teams[p].purseLeft; }).map(function (k) { return esc(tname(k)) + ' <b>' + cr(a.teams[k].purseLeft) + '</b>, ' + a.teams[k].slots + ' slots'; })) + go('Open the Auction hub', 'auction');
    if (c.retain || c.release) return '<b>' + (c.release ? 'Released' : 'Retained') + ' before the IPL ' + a.season + ' auction</b>' + list(codes.map(function (k) { return ask(tname(k), tname(k) + (c.release ? ' released' : ' squad')) + ' <b>' + (a.teams[k][c.release ? 'released' : 'retained'] || []).length + '</b>'; }));
    var pl = poolList(x); if (pl) return pl;
    var tot = a.totals || {}, fl = a.finalList;
    return 'IPL ' + a.season + ' ' + esc((a.type || 'auction').toLowerCase()) + ': ' + (fl ? '<b>' + fl.count + ' players</b> on the final list for ' : '') + tot.slots + ' slots; ' + tot.retained + ' players retained, ' + tot.released + ' released, ' + cr(tot.purseLeft) + ' in total to spend. ' +
      ask('When is the auction?') + ' ' + ask('Purse left') + ' ' + ask('Top fair prices', 'highest fair price in the auction') + ' ' + go('Open the Auction hub', 'auction');
  }

  // News: headline, publisher and label only; the links are on the News page.
  function newsAnswer(x, player) {
    var c = x.c, teams = x.teams;
    return J('./data/news.json').then(function (d) {
      if (!d || !d.stories) return 'The news feed could not be loaded just now. ' + go('Open News', 'news');
      var topic = c.trade ? ['Trades', /\btrad(e|es|ed|ing)\b|\bswap|\btransfer/i] : c.injury ? ['Injuries', /\binjur|\bruled out|\bfitness|\bsurgery/i] : c.captain ? ['Captaincy', /\bcaptain/i]
        : (c.retain || c.release) ? ['Retentions and releases', /\bretain|\breleas/i] : /\brumou?rs?\b|\bunconfirmed\b/.test(x.raw) ? ['Unconfirmed reports', null] : ['Latest', null];
      var week = Date.now() - 7 * 86400000, pn = player ? norm(player.name).split(' ').filter(function (w) { return w.length >= 4 && !PLAIN[w]; }) : [];
      var named = function (s) { var t = teamsIn(norm(s.title)).codes; return teams.some(function (k) { return t.indexOf(k) >= 0; }); };
      var pick = d.stories.filter(function (s) {
        if (Date.parse(s.lastUpdate) < week) return false;
        if (topic[0] === 'Unconfirmed reports') { if (s.status !== 'unconfirmed') return false; }
        else if (topic[1]) { if (!topic[1].test(s.title) && !(s.sources || []).some(function (v) { return topic[1].test(v.title); })) return false; }
        else if (s.status === 'analysis') return false;
        if (teams.length && !teams.some(function (k) { return (s.teams || []).indexOf(k) >= 0; })) return false;
        if (pn.length) { var nt = ' ' + norm(s.title) + ' '; if (!pn.some(function (w) { return nt.indexOf(' ' + w + ' ') >= 0; })) return false; }
        return true;
      });
      if (teams.length && pick.some(named)) pick = pick.filter(named);
      if (topic[1] && pick.some(function (s) { return topic[1].test(s.title); })) pick = pick.filter(function (s) { return topic[1].test(s.title); });
      pick = pick.sort(function (a, b) { return (b.publishers - a.publishers) || (Date.parse(b.lastUpdate) - Date.parse(a.lastUpdate)); }).slice(0, 5);
      var LABEL = { official: 'Official', 'widely-reported': 'Widely reported', reported: 'Reported', unconfirmed: 'Unconfirmed', analysis: 'Analysis' };
      var about = (teams.length ? ', ' + teams.map(tname).join(' and ') : '') + (player ? ', ' + player.name : '');
      if (!pick.length) return 'No ' + esc(topic[0].toLowerCase()) + ' stories' + esc(about) + ' in the last 7 days. ' + ask('Latest news') + ' ' + go('Open News', 'news');
      return '<b>' + esc(topic[0]) + esc(about) + ', last 7 days</b>' + list(pick.map(function (s) {
        return '<span class="cb-st cb-' + esc(s.status) + '">' + esc(LABEL[s.status] || 'Reported') + '</span> ' + esc(s.title) + ' ' + dim(esc(s.by || '') + (s.publishers > 1 ? ' and ' + (s.publishers - 1) + ' more' : '') + ', ' + esc(ago(s.lastUpdate)));
      })) + (pick.some(function (s) { return s.status === 'unconfirmed'; }) ? dim('Unconfirmed means nobody has announced it.') + ' ' : '') + go('Open News for the links', 'news');
    });
  }

  // Expert talk: who the expert and fan channels are discussing for each team (data/experts.json), beside our own price.
  function expertAnswer(x, player) {
    return J('./data/experts.json').then(function (d) {
      if (!d || !d.teams) return 'The expert talk could not be loaded just now. ' + ask('Latest news');
      var fair = {}; ((x.fair && x.fair.players) || []).forEach(function (p) { fair[p.name] = p; });
      var who = function (by) { var seen = {}; return by.filter(function (b) { return !seen[b.channel] && (seen[b.channel] = 1); }).map(function (b) {
        return esc(b.channel) + (b.kind === 'fan' ? ' (fan view)' : '') + (/^[A-Za-z0-9_-]{11}$/.test(b.id) ? ' <a class="cb-link" href="https://www.youtube.com/watch?v=' + b.id + '" target="_blank" rel="noopener">video</a>' : ''); }).join(', '); };
      var price = function (n) { var f = fair[n]; return f && f.fair != null ? '; our fair price <b>' + cr(f.fair) + '</b>' : f && f.base ? '; base ' + cr(f.base) + ', no fair price from us' : ''; };
      var foot = dim('Named in the titles of the channels credited: discussed, not recommended. Prices are our own estimate.');
      if (player) {
        var rows = []; Object.keys(d.teams).forEach(function (t) { d.teams[t].forEach(function (r) { if (r.player === player.name) rows.push(esc(tname(t)) + ': ' + who(r.by)); }); });
        return rows.length ? '<b>' + esc(player.name) + ', in the talk</b>' + price(player.name).replace('; ', ' (') + (price(player.name) ? ')' : '') + list(rows) + foot : 'No channel we follow has named ' + esc(player.name) + ' for a team in a video title in the last ' + (d.windowDays || 21) + ' days. ' + ask('His auction status', player.name + ' auction');
      }
      var code = x.teams.filter(function (t) { return TEAMS[t]; })[0], a = x.a27 && code && x.a27.teams[code];
      if (code) return (d.teams[code] ? '<b>In the talk for ' + esc(tname(code)) + '</b>' + list(d.teams[code].map(function (r) { return ask(r.player) + ', ' + who(r.by) + price(r.player); })) : 'No channel we follow has named a player for ' + esc(tname(code)) + ' in a video title in the last ' + (d.windowDays || 21) + ' days.<br>') +
        (a ? esc(tname(code)) + ' have ' + cr(a.purseLeft) + ' for ' + a.slots + ' places. ' : '') + foot + ' ' + ask('Best-value targets', tname(code) + ' targets');
      var codes = Object.keys(d.teams), latest = (d.items || []).filter(function (i) { return /^[A-Za-z0-9_-]{11}$/.test(i.id); }).slice(0, 5).map(function (i) {
        return esc(i.channel) + (i.short ? ' ' + dim('Short') : '') + ': ' + esc(i.title) + ' <a class="cb-link" href="https://www.youtube.com/watch?v=' + i.id + '" target="_blank" rel="noopener">watch</a> ' + dim(esc(ago(i.published))); });
      var tail = latest.length ? '<br><b>Latest from the channels we follow</b>' + list(latest) : '';
      return (codes.length ? '<b>In the talk before the auction</b>' + list(codes.map(function (t) { return ask(tname(t), 'expert talk ' + tname(t)) + ': ' + d.teams[t].map(function (r) { return esc(r.player); }).join(', '); })) + foot : 'Nothing in the talk yet: no channel we follow has named a player for a team in a video title in the last ' + (d.windowDays || 21) + ' days.') + tail;
    });
  }

  // ── 4. Search: every fact the app holds, ranked (BM25, with fuzzy and prefix matching for words it has not seen) ──
  function tok(s) { return norm(s).split(' ').filter(function (w) { return w && !STOP[w]; }).map(function (w) { return w.length > 4 && w.charAt(w.length - 1) === 's' ? w.slice(0, -1) : w; }); }
  var IX = null, IXfor = null;
  function index(x) {
    var S = x.S;
    if (IX && IXfor === S) return IX;
    IXfor = S;
    var y = +CONFIG.season;
    return IX = Promise.all([J('./data/history/seasons.json'), J('./data/history/records.json'), J('./data/auction/' + y + '.json'), J('./data/auction/' + (y - 1) + '.json'), J('./data/news.json'), hist()]).then(function (d) {
      var docs = [], add = function (text, html, boost) { docs.push({ t: tok(text), html: html, boost: boost || 1 }); };
      S.matches.forEach(function (m) { add(['match', m.no, mlabel(m), m.t1, m.t2, tname(m.t1), tname(m.t2), m.venue, m.date, m.result, m.playerOfMatch, m.toss, S.y].join(' '), matchLine(S, m) + (S.live && m.status === 'completed' ? ' ' + openMatch('Scorecard', m.id) : ''), 1.1); });
      S.players.forEach(function (p) { add([p.name, p.team, tname(p.team), 'player season', S.y].join(' '), ask(p.name) + ' ' + esc(p.team) + ', ' + S.label + ': ' + (p.bat ? p.bat.runs + ' runs' : '') + (p.bat && p.bowl && +p.bowl.wkts ? ', ' : '') + (p.bowl && +p.bowl.wkts ? plural(p.bowl.wkts, 'wicket') : ''), 1.2); });
      Object.keys(TEAMS).forEach(function (k) { var t = TEAMS[k]; add([k, t.name, t.city, t.captain, t.coach, 'team captain coach'].join(' '), ask(t.name) + (t.captain ? ': captain ' + esc(t.captain) : '') + (t.coach ? ', coach ' + esc(t.coach) : '')); });
      (d[0] || []).forEach(function (s) { add(['season', s.season, 'champion winner', s.champion, tname(s.champion), 'runner', s.runnerUp, tname(s.runnerUp), s.final && s.final.venue, s.final && s.final.pom, s.orangeCap && s.orangeCap.player, s.purpleCap && s.purpleCap.player].join(' '),
        ask('IPL ' + s.season) + ': ' + esc(tname(s.champion)) + ' beat ' + esc(tname(s.runnerUp)) + (s.orangeCap ? '; Orange Cap ' + esc(s.orangeCap.player) : '') + (s.purpleCap ? ', Purple Cap ' + esc(s.purpleCap.player) : '')); });
      var R = d[1] || {};
      (R.highestScores || []).slice(0, 12).forEach(function (r) { add([r.player, r.team, r.vs, r.season, 'highest score innings record'].join(' '), esc(r.player) + ' ' + r.runs + (r.notOut ? '*' : '') + ' (' + r.balls + '), ' + esc(r.team) + ' v ' + esc(r.vs) + ', ' + r.season + ' ' + dim('among the highest scores in the IPL'), 0.9); });
      (R.bestFigures || []).slice(0, 12).forEach(function (r) { add([r.player, r.team, r.vs, r.season, 'best bowling figures record'].join(' '), esc(r.player) + ' ' + r.wkts + '/' + r.runs + ', ' + esc(r.team) + ' v ' + esc(r.vs) + ', ' + r.season + ' ' + dim('among the best figures in the IPL'), 0.9); });
      (R.highestTotals || []).slice(0, 8).forEach(function (r) { add([r.team, tname(r.team), r.vs, r.season, 'highest team total record'].join(' '), esc(tname(r.team)) + ' ' + r.runs + '/' + r.wkts + ' v ' + esc(r.vs) + ', ' + r.season + ' ' + dim('among the highest totals'), 0.9); });
      [[d[2], y], [d[3], y - 1]].forEach(function (v) {
        var a = v[0]; if (!a) return;
        Object.keys(a.teams).forEach(function (k) {
          (a.teams[k].bought || []).forEach(function (b) { add([b.name, b.country, k, tname(k), 'auction bought sold price', v[1]].join(' '), ask(b.name) + ': bought by ' + esc(tname(k)) + ' for ' + cr(b.price) + ' at the IPL ' + v[1] + ' auction'); });
          (a.teams[k].replacements || []).forEach(function (r) { add([r['in'], r.out, k, tname(k), r.reason, 'replacement replaced', v[1]].join(' '), esc(r['in']) + ' replaced ' + esc(r.out) + ' at ' + esc(tname(k)) + ' in IPL ' + v[1] + (r.reason ? ' (' + esc(r.reason) + ')' : '')); });
        });
      });
      ((x.fair && x.fair.players) || []).forEach(function (p) { if (p.inFinal === false) return; add([p.name, p.alsoKnownAs, p.country, p.status, { bat: 'batter', bowl: 'bowler', ar: 'all rounder allrounder', wk: 'wicketkeeper keeper' }[p.role], p.overseas ? 'overseas' : 'indian', 'auction list pool'].join(' '),
        ask(p.name) + ': in the IPL ' + esc(x.fair.season || '') + ' auction' + (p.country ? ', ' + esc(p.country) : '') + (p.base ? ', reserve ' + cr(p.base) : '') + (p.fair != null ? ', fair price ' + cr(p.fair) : ''), 0.9); });
      ((d[4] && d[4].stories) || []).forEach(function (s) { add(s.title + ' ' + (s.teams || []).map(tname).join(' ') + ' news', '<span class="cb-st cb-' + esc(s.status) + '">' + esc(s.status === 'unconfirmed' ? 'Unconfirmed' : 'News') + '</span> ' + esc(s.title) + ' ' + dim(esc(s.by || '') + ', ' + esc(ago(s.lastUpdate))), 0.8); });
      var H = d[5]; Object.keys(H.P).forEach(function (k) { var r = H.P[k]; if (r.m < 5) return; add([k, (r.teams || []).join(' '), (r.teams || []).map(tname).join(' '), 'career'].join(' '), ask(k, k + ' career') + ': ' + plural(r.m, 'IPL match', 'IPL matches') + (r.bat && r.bat.runs ? ', ' + r.bat.runs + ' runs' : '') + (r.bowl && r.bowl.wkts ? ', ' + plural(r.bowl.wkts, 'wicket') : '') + ' ' + dim(esc(uniq(r.teams).join(', '))), 0.7); });
      var df = {}, tot = 0;
      docs.forEach(function (dc) { dc.tf = {}; dc.len = dc.t.length; tot += dc.len; dc.t.forEach(function (w) { dc.tf[w] = (dc.tf[w] || 0) + 1; }); Object.keys(dc.tf).forEach(function (w) { df[w] = (df[w] || 0) + 1; }); });
      return { docs: docs, df: df, n: docs.length, avg: tot / (docs.length || 1), vocab: Object.keys(df) };
    });
  }
  function search(x) {
    var terms = tok(x.raw), content = {};
    tok(norm(x.raw).split(' ').filter(function (w) { return !SYN[w] && !PLAIN_WORDS[w]; }).join(' ')).forEach(function (w) { content[w] = 1; });
    var need = Math.ceil(Object.keys(content).length / 2);
    if (!need) return Promise.resolve(null);
    return index(x).then(function (ix) {
      var exp = [];
      terms.forEach(function (w) {
        if (ix.df[w]) { exp.push({ w: w, wt: 1, src: w }); return; }
        if (w.length < 4) return;
        var max = w.length >= 7 ? 2 : 1, n = 0;
        for (var i = 0; i < ix.vocab.length && n < 5; i++) { var v = ix.vocab[i]; if (v.charAt(0) !== w.charAt(0)) continue; if ((v.length > w.length && v.indexOf(w) === 0) || slips(w, v, max) <= max) { exp.push({ w: v, wt: 0.7, src: w }); n++; } }
      });
      var res = [];
      ix.docs.forEach(function (dc) {
        var s = 0, hit = {};
        exp.forEach(function (e) { var f = dc.tf[e.w]; if (!f) return; var idf = Math.log(1 + (ix.n - ix.df[e.w] + 0.5) / (ix.df[e.w] + 0.5)); s += e.wt * idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * dc.len / ix.avg)); if (content[e.src]) hit[e.src] = 1; });
        if (s > 0) res.push({ d: dc, s: s * dc.boost, cover: Object.keys(hit).length });
      });
      if (!res.length) return null;
      res.sort(function (a, b) { return b.cover - a.cover || b.s - a.s; });
      var top = res[0];
      if (top.cover < need) return null;
      var show = res.filter(function (r) { return r.cover === top.cover && r.s >= top.s * 0.55; }).slice(0, 5);
      return '<b>Closest facts in our data</b>' + list(show.map(function (r) { return r.d.html; })) + dim('Ask about one of these for the full answer.');
    });
  }

  // ── 5. Putting it together ──
  function help(lead) {
    return (lead ? lead + '<br>' : '') + 'Ask about a player, a team, a match, the season, all-time records, the auction or the news. For example:<br>' +
      ask('Trades this week') + ' ' + ask('Purse left') + ' ' + ask('Kohli against GT', 'Virat Kohli against Gujarat Titans') + ' ' + ask('Most sixes') + ' ' + ask('Who won IPL 2016') + ' ' + ask('Top fair prices', 'highest fair price in the auction');
  }
  var ABOUT = 'I am the Overlytix analyst. I answer from the data in this app: ball-by-ball scorecards from Cricsheet (2008 to now), the official auction lists, our own fair-price and Runs Added models, and news headlines from publishers. ' +
    'I am not a chat model: I look things up and compute them on your device, so nothing you type is sent anywhere. Overlytix is not affiliated with the BCCI or the IPL.';
  function read(raw, S, a27, fair) {
    var q = raw; PHRASES.forEach(function (p) { q = q.replace(p[0], ' ' + p[1] + ' '); }); q = q.replace(/\s+/g, ' ').trim();
    var tm = teamsIn(q), toks = tm.rest.split(' ').filter(Boolean), pool = poolOf(S, a27, fair);
    var cands = playersIn(toks, tm.rest, pool, function (p) { return weight(S.by[p.name] || {}); }), keep = {}, c = {};
    cands.forEach(function (k) { if (k.score >= 1.5) k.p.parts.forEach(function (w) { keep[w] = 1; }); });
    toks.forEach(function (w) { var m = keep[w] ? w : mend(w); c[SYN[m] || m] = 1; });
    var years = (raw.match(/\b20[0-2]\d\b/g) || []).map(Number); if (c.lastseason) years.push(+CONFIG.season - 1);
    var unknown = toks.filter(function (w) { return w.length >= 4 && !keep[w] && !STOP[w] && !SYN[mend(w)] && !PLAIN_WORDS[w] && !/^\d+$/.test(w); });
    var mm = /\bmatch (?:no |number )?(\d{1,2})\b/.exec(q) || /\b(\d{1,2})(?:st|nd|rd|th) match\b/.exec(q);
    return { raw: raw, c: c, teams: tm.codes, toks: toks, cands: cands, years: years, matchNo: mm ? +mm[1] : (c.opening ? 1 : null), unknown: unknown, keep: keep, stage: c.final ? 'Final' : c.qualifier1 ? 'Qualifier 1' : c.qualifier2 ? 'Qualifier 2' : c.eliminator ? 'Eliminator' : null, S: S, a27: a27, fair: fair };
  }
  function route(x) {
    var c = x.c, S = x.S, raw = x.raw, top = x.cands[0], strong = top && top.score >= 2 ? top : null;
    if (strong && strong.score < 10 && !x.histChecked && nameWords(x, strong.p).filter(function (w) { return !x.keep[w]; }).length) {
      return hist().then(function (H) {                    // "AB de Villiers" should not land on another de Villiers
        x.histChecked = 1; var o = fromHistory(x, H).list[0];
        return o && o.score >= 10 && !S.by[o.p.name] && lastOf(o.p.n) === lastOf(strong.p.n) ? careerAnswer(x, o.p) : route(x);
      });
    }
    if (strong && strong.score < 3 && x.unknown.length) strong = null;      // a first name plus a word we do not know: not sure enough
    var known = Object.keys(c).some(function (k) { return SYN[k] === k; });
    var others = strong ? x.cands.filter(function (k) { return k !== strong && k.score >= strong.score - 0.5; }) : [];
    var rival = strong && x.cands.filter(function (k) { return k !== strong && k.score >= 2 && lastOf(k.p.n) !== lastOf(strong.p.n); })[0];
    var cur = x.teams.filter(function (t) { return TEAMS[t]; }), stats = boardKey(c) || c.table || c.total || c.partnership;

    if (/^(hi|hello|hey|hii|yo|namaste|help|menu|start)\b/.test(raw) && raw.split(' ').length <= 3) return help('Hello. I am the Overlytix analyst.');
    if (/^(thanks|thank you|thx|ok|okay|cool|great|nice|bye|good)\b/.test(raw) && raw.split(' ').length <= 3) return 'Any time. ' + ask('Latest news') + ' ' + ask('Purse left');
    if (/\b(who (made|built|are) you|what (can|are) you|about you|data source|your data|where .*data|are you (an? )?(ai|bot|human|llm|chatgpt)|official app|affiliated)\b/.test(raw) || raw === 'overlytix') return ABOUT;
    if (c.predict) return 'I do not predict next season yet: there is no squad to model until the auction is done. What I can show now is who has the money and who is worth it. ' + ask('Purse left') + ' ' + ask('Top fair prices', 'highest fair price in the auction');
    if (/\b(live score|score now|live match|current match|todays? match)\b/.test(raw)) return 'There is no match on: ' + S.label + ' is finished and the next season has not started. ' + ask('Latest news') + ' ' + ask('When is the auction?');

    var newsy = /\b(news|headlines?|rumou?rs?|buzz|unconfirmed)\b/.test(raw) || c.trade || c.injury || ((c.news || c.recent) && !stats && !x.matchNo && !x.stage);
    if (newsy) return newsAnswer(x, strong && strong.p);
    if (c.h2h && cur.length < 2) return 'Name two teams and I will list their meetings. ' + ask('RCB vs GT') + ' ' + ask('CSK vs MI');
    if (c.experts) return expertAnswer(x, strong && strong.p);
    if (strong && rival && (c.compare || rival.score >= 3) && !x.old) return compare(x, strong, rival);
    if (strong && !(cur.length && (c.squad || c.purse || c.slots || c.target))) return playerRoute(x, strong, others);

    var au = auctionRoute(x); if (au) return au;
    if (x.next || c.schedule) return x.a27 ? 'IPL ' + x.a27.season + ' has not started and there is no fixture list yet; the auction comes first. ' + S.label + ' is complete. ' + ask('When is the auction?') + ' ' + ask('Purse left') + ' ' + go('See every match', 'matches') : null;
    var ag = aggregate(x); if (ag) return ag;
    if (c.table || c.nrr || c.playoffs) return x.old ? historyRoute(x) : table(x);
    if (x.old && !boardKey(c)) return hist().then(function (H) { var o = fromHistory(x, H); return o.hit ? oldSeasonPlayer(x, o.hit.p) : historyRoute(x); });
    if (x.matchNo || (x.stage && !c.champion) || (cur.length >= 2 && !boardKey(c))) { var mr = matchRoute(x); if (mr) return mr; }
    var tr = teamRecords(x); if (tr) return tr;
    var bd = board(x); if (bd) return bd;
    if (c.alltime && !cur.length) return allTime(x, null);
    return Promise.resolve(c.champion || c.history || (cur.length && c.alltime) || x.teams.some(function (t) { return !TEAMS[t]; }) ? historyRoute(x) : null).then(function (h) {
      if (h) return h;
      if ((c.champion || c.won) && !cur.length) { var ch = champion(S); if (ch) return ch; }
      if (x.stage) { var m2 = matchRoute(x); if (m2) return m2; }
      if (!cur.length) { var vn = venueRoute(x); if (vn) return vn; }
      if (cur.length && (c.captain || c.coach) && S.live && TEAMS[cur[0]].captain) return (c.coach && !c.captain && TEAMS[cur[0]].coach ? '<b>' + esc(TEAMS[cur[0]].coach) + '</b> coached ' + esc(tname(cur[0])) + ' in ' + S.label + '; the captain was ' + esc(TEAMS[cur[0]].captain) : '<b>' + esc(TEAMS[cur[0]].captain) + '</b> captained ' + esc(tname(cur[0])) + ' in ' + S.label + (TEAMS[cur[0]].coach ? '; the coach was ' + esc(TEAMS[cur[0]].coach) : '')) + '. ' + ask(TEAMS[cur[0]].captain) + ' ' + ask('Captaincy news');
      if (cur.length) return /\bhow many\b/.test(raw) ? table(x) : c.score || c.won || /\b(results|matches|games)\b/.test(raw) ? teamResults(x, cur[0]) : (!known && x.unknown.length ? dim('Nothing in our data on “' + esc(x.unknown.slice(0, 3).join(' ')) + '”. Here is the team.') + '<br>' : '') + teamCard(x, cur[0]);
      if (top && top.score >= 1.5 && !(top.score < 3 && x.unknown.length)) return playerRoute(x, top, x.cands.slice(1).filter(function (k) { return k.score >= top.score - 0.5; }));
      return hist().then(function (H) {                    // a name from an earlier era?
        var fh = fromHistory(x, H), old = fh.list;
        if (fh.hit) return careerAnswer(x, old[0].p).then(function (a) { var more = old.slice(1, 4).filter(function (k) { return k.score >= old[0].score - 0.5; }); return a + (more.length ? '<br>' + dim('Others by that name: ' + more.map(function (k) { return ask(k.p.name, k.p.name + ' career'); }).join(' ')) : ''); });
        var maybe = x.cands.concat(old).filter(function (k) { return k.score >= 1.2; }).slice(0, 4);
        return search(x).then(function (found) {
          if (found) return found;
          if (maybe.length) return 'Which one do you mean? ' + maybe.map(function (k) { return ask(k.p.name); }).join(' ');
          return help(x.unknown.length ? 'I have no data on “' + esc(x.unknown.slice(0, 4).join(' ')) + '”.' : 'I could not find “' + esc(x.text.slice(0, 60)) + '” in our data.');
        });
      });
    });
  }
  function answer(text) {
    var raw = norm(text);
    if (!raw) return Promise.resolve(help());
    var A = CONFIG.auctionSeason || 2027;
    return Promise.all([J('./data/auction/' + A + '.json'), J('./data/auction/fair-' + A + '.json'), season()]).then(function (d) {
      var x = read(raw, d[2], d[0], d[1]), y = x.years.length ? String(x.years[x.years.length - 1]) : null;
      x.text = String(text);
      if (y === String(A)) { x.next = true; y = null; }
      if (!y || y === d[2].y) return route(x);
      return season(y).then(function (S2) {
        if (!S2) { x.old = y; return route(x); }           // a season we hold only the summary of
        var x2 = read(raw, S2, d[0], d[1]); x2.text = x.text;
        return route(x2);
      });
    }).then(function (html) { return html || help('I could not find “' + esc(String(text).slice(0, 60)) + '” in our data.'); })
      .catch(function (e) { if (window.console) console.warn('analyst', e); return help('Something went wrong answering that.'); });
  }

  window.Analyst = { answer: answer, escape: esc };
})();
