/* Overlytix News: IPL headlines grouped by story, with a label saying how firm each one is.
   Data: data/news.json, built every 30 minutes by scripts/build_news.py (News feed Action).
   The app shows the publisher's headline and links to the publisher. It never copies article text or images. */
(function () {
  'use strict';
  var URL_NEWS = './data/news.json';
  var FRESH_MS = 5 * 60 * 1000;
  var TEAM_ORDER = ['CSK', 'MI', 'RCB', 'KKR', 'SRH', 'DC', 'PBKS', 'RR', 'GT', 'LSG'];
  var LABEL = {
    'official':        ['Official', 'Announced by the BCCI, the league or a team.'],
    'widely-reported': ['Widely reported', 'Carried by three or more publishers.'],
    'reported':        ['Reported', 'Carried by one or two publishers.'],
    'unconfirmed':     ['Unconfirmed', 'Reported as likely or rumoured. Nobody has announced it.'],
    'analysis':        ['Analysis', 'Opinion, previews and lists. Not news of something that happened.']
  };
  var TABS = [['latest', 'Latest'], ['official', 'Official'], ['unconfirmed', 'Unconfirmed'], ['analysis', 'Analysis']];
  var data = null, loadedAt = 0, pending = null, tab = 'latest', team = '', seq = 0;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; });
  }
  function safeUrl(u) { return /^https?:\/\//i.test(u || '') ? u : '#'; }
  function ago(iso) {
    var t = Date.parse(iso); if (isNaN(t)) return '';
    var m = Math.max(0, Math.round((Date.now() - t) / 60000));
    if (m < 1) return 'Just now';
    if (m < 60) return m + ' min ago';
    var h = Math.round(m / 60);
    if (h < 24) return h + (h === 1 ? ' hour ago' : ' hours ago');
    var d = Math.round(h / 24);
    return d + (d === 1 ? ' day ago' : ' days ago');
  }
  function exact(iso) { return window.fmtIST ? window.fmtIST(iso) : iso; }
  function teamName(c) { return (typeof TEAMS !== 'undefined' && TEAMS[c] && TEAMS[c].name) || c; }
  function emblem(c) { return '<img src="' + esc(window.Badges ? Badges.team(c) : '') + '" alt="' + esc(teamName(c)) + '" title="' + esc(teamName(c)) + '" loading="lazy">'; }

  function load(force) {
    if (!force && data && Date.now() - loadedAt < FRESH_MS) return Promise.resolve(data);
    if (pending) return pending;
    pending = fetch(URL_NEWS, { cache: 'no-cache' })
      .then(function (r) { if (!r.ok) throw new Error('news ' + r.status); return r.json(); })
      .then(function (d) { data = d; loadedAt = Date.now(); pending = null; return d; })
      .catch(function (e) { pending = null; if (data) return data; throw e; });
    return pending;
  }

  // The headline shown is one publisher's own; link to that publisher's page.
  function leadSource(s) {
    var src = s.sources || [];
    for (var i = 0; i < src.length; i++) if (src[i].title === s.title) return src[i];
    for (i = 0; i < src.length; i++) if (src[i].name === s.by) return src[i];
    return src[0] || { name: s.by || '', url: '#' };
  }
  function inTab(s) {
    if (tab === 'latest') return s.status !== 'analysis';
    return s.status === tab;
  }
  function inTeam(s) { return !team || (s.teams || []).indexOf(team) >= 0; }

  function item(s, lead) {
    var L = LABEL[s.status] || LABEL.reported, src = leadSource(s);
    var others = (s.sources || []).filter(function (x) { return x !== src; });
    var id = 'nw-src-' + (++seq);
    var teams = (s.teams || []).filter(function (c) { return TEAM_ORDER.indexOf(c) >= 0; });
    return '<article class="' + (lead ? 'nw-lead' : 'nw-item') + ' nw-' + esc(s.status) + '" data-id="' + esc(s.id) + '">' +
      '<div class="nw-top"><span class="nw-st" title="' + esc(L[1]) + '">' + esc(L[0]) + '</span>' +
      '<time class="nw-when" datetime="' + esc(s.lastUpdate) + '" title="' + esc(exact(s.lastUpdate)) + '">' + esc(ago(s.lastUpdate)) + '</time></div>' +
      '<h3 class="nw-h"><a href="' + esc(safeUrl(src.url)) + '" target="_blank" rel="noopener noreferrer nofollow">' + esc(s.title) + '</a></h3>' +
      '<div class="nw-meta"><span class="nw-by">From <b>' + esc(src.name || s.by) + '</b></span>' +
      (teams.length ? '<span class="nw-tm">' + teams.map(emblem).join('') + '</span>' : '') +
      (others.length ? '<button class="nw-more" type="button" aria-expanded="false" aria-controls="' + id + '">' +
        others.length + (others.length === 1 ? ' more publisher' : ' more publishers') + '</button>' : '') + '</div>' +
      (others.length ? '<ul class="nw-src" id="' + id + '" hidden>' + others.map(function (x) {
        return '<li><a href="' + esc(safeUrl(x.url)) + '" target="_blank" rel="noopener noreferrer nofollow"><b>' + esc(x.name) + '</b>: ' + esc(x.title) + '</a> <span>' + esc(ago(x.time)) + '</span></li>';
      }).join('') + '</ul>' : '') +
      '</article>';
  }

  function listHTML(stories) {
    if (!stories.length) {
      var what = tab === 'official' ? 'No official announcements in the last ' + (data.windowDays || 5) + ' days'
        : tab === 'unconfirmed' ? 'No unconfirmed reports right now'
        : tab === 'analysis' ? 'No analysis pieces right now' : 'No stories right now';
      return '<div class="nw-empty"><img src="logo-nav.webp" alt="">' + what + (team ? ' for ' + esc(teamName(team)) : '') + '.' +
        (team ? ' Choose All teams to see everything.' : '') + '</div>';
    }
    // Lead: the freshest story that several publishers are carrying. Shown only on the unfiltered Latest tab.
    var lead = null;
    if (tab === 'latest' && !team) {
      var day = Date.now() - 36 * 3600 * 1000;
      stories.forEach(function (s) {
        if (s.publishers >= 3 && Date.parse(s.lastUpdate) >= day && (!lead || s.publishers > lead.publishers)) lead = s;
      });
    }
    var rest = stories.filter(function (s) { return s !== lead; });
    return (lead ? item(lead, true) : '') + (rest.length ? '<div class="nw-list">' + rest.map(function (s) { return item(s, false); }).join('') + '</div>' : '');
  }

  function counts() {
    var c = { latest: 0, official: 0, unconfirmed: 0, analysis: 0 };
    (data.stories || []).filter(inTeam).forEach(function (s) {
      if (s.status !== 'analysis') c.latest++;
      if (c[s.status] != null) c[s.status]++;
    });
    return c;
  }

  function paint(root) {
    var all = data.stories || [], c = counts();
    var pubs = {}; all.forEach(function (s) { (s.sources || []).forEach(function (x) { pubs[x.name] = 1; }); });
    var n = Object.keys(pubs).length;
    root.innerHTML = '<div class="hb nw">' +
      '<h2>News</h2><div class="hb-sub">IPL headlines from ' + n + ' publisher' + (n === 1 ? '' : 's') + ', grouped by story. Each headline opens on the publisher\'s own site.</div>' +
      '<div class="nw-tabs" role="tablist">' + TABS.filter(function (t) { return t[0] === 'latest' || t[0] === tab || c[t[0]] > 0; }).map(function (t) {
        return '<button class="nw-tab' + (t[0] === tab ? ' on' : '') + '" type="button" role="tab" aria-selected="' + (t[0] === tab) + '" data-tab="' + t[0] + '">' + t[1] + '<i>' + c[t[0]] + '</i></button>';
      }).join('') + '</div>' +
      '<div class="nw-teams' + (team ? ' picked' : '') + '" aria-label="Filter by team">' +
      '<button class="nw-team all' + (team ? '' : ' on') + '" type="button" data-team="" aria-pressed="' + !team + '">All teams</button>' +
      TEAM_ORDER.map(function (t) {
        return '<button class="nw-team' + (t === team ? ' on' : '') + '" type="button" data-team="' + t + '" aria-pressed="' + (t === team) + '" aria-label="' + esc(teamName(t)) + '">' + emblem(t) + '</button>';
      }).join('') + '</div>' +
      '<div id="nw-body">' + listHTML(all.filter(inTab).filter(inTeam)) + '</div>' +
      '<div class="nw-key"><dl>' + Object.keys(LABEL).map(function (k) {
        return '<dt class="nw-' + k + '">' + LABEL[k][0] + '</dt><dd>' + LABEL[k][1] + '</dd>';
      }).join('') + '</dl>' +
      '<p>Labels are set by rule from the headlines and the number of publishers, so read Unconfirmed as "not announced", never as "true". A report that proves wrong is taken down.</p>' +
      '<p>Overlytix shows each publisher\'s headline and links to their page. It does not copy their articles or pictures. Stories stay for ' + (data.windowDays || 5) + ' days.</p></div>' +
      '</div>';
  }

  function wire(root) {
    if (root._nwWired) return; root._nwWired = true;
    root.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b || !root.contains(b)) return;
      if (b.classList.contains('nw-tab')) { tab = b.getAttribute('data-tab'); paint(root); }
      else if (b.classList.contains('nw-team')) { team = b.getAttribute('data-team') || ''; paint(root); }
      else if (b.classList.contains('nw-more')) {
        var art = b.closest('article'), ul = art && art.querySelector('.nw-src'); if (!ul) return;
        var open = b.getAttribute('aria-expanded') === 'true';
        b.setAttribute('aria-expanded', String(!open)); ul.hidden = open;
      }
    });
  }

  function render() {
    var root = document.getElementById('news-content'); if (!root) return;
    wire(root);
    if (data) paint(root);
    else root.innerHTML = window.Loader ? Loader.block('Loading the latest news…', 'list') : '<div class="hb-loading">Loading the latest news…</div>';
    load().then(function () {
      paint(root);
      stamp();
    }).catch(function () {
      root.innerHTML = '<div class="hb"><h2>News</h2><div class="nw-empty"><img src="logo-nav.webp" alt="">The news feed could not be loaded. Check your connection and open News again.</div></div>';
    });
  }

  // Home: the four stories worth knowing now. Several publishers first, then the newest.
  // The time stamp under the top bar reads the news time on Home and News, so set it again once the feed is in.
  function stamp() {
    var on = document.querySelector('.view.on');
    if (window.updateDataStamp && on && (on.id === 'view-news' || on.id === 'view-home')) updateDataStamp(on.id.slice(5));
  }

  function homeStrip() {
    var home = document.getElementById('home-content');
    if (!home || home.querySelector('.nw-home')) return;
    var box = document.createElement('div');
    box.className = 'hb nw-home'; box.hidden = true;
    var after = home.querySelector('.hb-home');
    if (after && after.nextSibling) home.insertBefore(box, after.nextSibling); else if (after) home.appendChild(box); else home.insertBefore(box, home.firstChild);
    load().then(function (d) {
      stamp();
      var two = Date.now() - 48 * 3600 * 1000;
      var pick = (d.stories || []).filter(function (s) { return s.status !== 'analysis' && Date.parse(s.lastUpdate) >= two; })
        .sort(function (a, b) { return ((b.publishers >= 3) - (a.publishers >= 3)) || (Date.parse(b.lastUpdate) - Date.parse(a.lastUpdate)); })
        .slice(0, 4);
      if (!pick.length) { box.remove(); return; }
      box.innerHTML = '<div class="nw-home-hd"><h3>Latest news</h3><button class="nw-all" type="button">All news</button></div>' +
        '<div class="nw-list">' + pick.map(function (s) { return item(s, false); }).join('') + '</div>';
      box.hidden = false;
      wire(box);
      box.querySelector('.nw-all').addEventListener('click', function () { tab = 'latest'; team = ''; window.showView('news'); });
    }).catch(function () { box.remove(); });
  }

  // A newer news file has arrived in the background: show it, without disturbing a list someone has opened.
  function refresh() {
    load(true).then(function () {
      var root = document.getElementById('news-content');
      if (root && root.querySelector('.nw') && !root.querySelector('.nw-more[aria-expanded=true]')) paint(root);
      var strip = document.querySelector('#home-content .nw-home');
      if (strip && !strip.querySelector('.nw-more[aria-expanded=true]')) { strip.remove(); homeStrip(); }
      stamp();
    }).catch(function () {});
  }

  window.News = {
    render: render, homeStrip: homeStrip, refresh: refresh,
    builtAt: function () { return data ? data.generatedAt : null; }
  };
})();
