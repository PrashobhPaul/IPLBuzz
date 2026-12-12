/* Overlytix Videos.
   Stat Shots: our YouTube Shorts as a rail on Home and a full-screen player that steps from one Short to the next.
   Featured: longer videos, if any. Data: data/videos.json (built hourly by scripts/build_videos.py from the channel's
   OverlytiX playlist, public videos only) and data/videos-coming.json (the next scheduled releases, shown as teasers
   with their release time; no YouTube id, so nothing unreleased can be watched early).
   Nothing loads from YouTube until someone taps a Short, and no link sends anyone out of the app (owner, 12 Dec 2026). */
(function () {
  'use strict';
  var EMBED = 'https://www.youtube-nocookie.com';
  var data = null, pending = null, coming = null, comingP = null;
  var reduce = !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function okId(id) { return /^[A-Za-z0-9_-]{6,20}$/.test(id || ''); }
  function okPoster(p) { return /^videos\/posters\/[\w-]+\.webp$/.test(p || ''); }
  function when(iso) {
    var t = Date.parse(iso); if (isNaN(t)) return '';
    var d = Math.floor((Date.now() - t) / 86400000);
    if (d < 1) return 'Today'; if (d === 1) return 'Yesterday'; if (d < 7) return d + ' days ago';
    return new Date(t).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
  }
  function dur(s) { s = +s; if (!(s > 0)) return ''; return Math.floor(s / 60) + ':' + ('0' + Math.round(s % 60)).slice(-2); }
  function istTime(t) { return new Date(t).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit' }).replace(/\s?(am|pm)$/i, function (m) { return ' ' + m.trim().toUpperCase(); }); }
  function istDay(t) { return new Date(t).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' }); }

  function load() {
    if (data) return Promise.resolve(data);
    if (pending) return pending;
    pending = fetch('./data/videos.json', { cache: 'no-cache' })
      .then(function (r) { if (!r.ok) throw new Error('videos ' + r.status); return r.json(); })
      .then(function (d) {
        d.items = (d.items || []).filter(function (v) { return okId(v.id) && v.title; })
          .sort(function (a, b) { return Date.parse(b.published) - Date.parse(a.published); });   // newest first, always
        data = d; pending = null; return d;
      }).catch(function (e) { pending = null; throw e; });
    return pending;
  }
  function loadComing() {
    if (coming) return Promise.resolve(coming);
    if (comingP) return comingP;
    comingP = fetch('./data/videos-coming.json', { cache: 'no-cache' })
      .then(function (r) { return r.ok ? r.json() : { items: [] }; })
      .catch(function () { return { items: [] }; })
      .then(function (d) {
        coming = (d.items || []).filter(function (c) { return c.title && !isNaN(Date.parse(c.at)); });
        comingP = null; return coming;
      });
    return comingP;
  }
  function shortsOf(d) { return d.items.filter(function (v) { return v.kind === 'short'; }); }
  function featuredOf(d) { return d.items.filter(function (v) { return v.kind !== 'short'; }); }

  // Teasers still to show: not yet listed as a real Short (one published within 45 minutes of its slot hides it),
  // and kept for 3 hours after the slot as "Just out", while the hourly job catches up. No link out of the app
  // (owner, 12 Dec 2026): everything is watched here.
  function upcoming(list, shots) {
    var now = Date.now();
    return list.filter(function (c) {
      var t = Date.parse(c.at);
      if (now > t + 3 * 3600000) return false;
      return !shots.some(function (v) { return Math.abs(Date.parse(v.published) - t) < 45 * 60000; });
    }).sort(function (a, b) { return Date.parse(a.at) - Date.parse(b.at); }).slice(0, 4);
  }
  function soonLabel(at) {
    var t = Date.parse(at), now = Date.now(), mins = Math.round((t - now) / 60000);
    if (mins <= 0) return 'Just out. Here shortly';
    if (mins < 60) return 'Out in ' + mins + ' min';
    var today = istDay(now), day = istDay(t), tomorrow = istDay(now + 86400000);
    if (day === today) return 'Out today ' + istTime(t);
    if (day === tomorrow) return 'Out tomorrow ' + istTime(t);
    return 'Out ' + new Date(t).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'short' }) + ' ' + istTime(t);
  }

  // ---------------------------------------------------------------------------------------------- cards
  function art(poster) { return okPoster(poster) ? '<img src="' + esc(poster) + '" alt="" loading="lazy" decoding="async">' : ''; }
  function shotCard(v, i) {
    var fresh = Date.now() - Date.parse(v.published) < 48 * 3600000;
    return '<button type="button" class="ss-card" data-i="' + i + '" aria-label="Play ' + esc(v.title) + '">' +
      '<span class="ss-box"><span class="ss-art">' + art(v.poster) + '</span>' +
      '<span class="ss-chips">' + (fresh ? '<span class="ss-new">New</span>' : '<span></span>') + (v.length ? '<span class="ss-len">' + dur(v.length) + '</span>' : '') + '</span>' +
      '<span class="ss-play" aria-hidden="true"></span></span>' +
      '<span class="ss-t">' + esc(v.title) + '</span></button>';
  }
  var CLOCK = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>';
  function soonCard(c) {
    var inner = '<span class="ss-box"><span class="ss-art">' + art(c.poster) + '</span>' +
      '<span class="ss-when" data-at="' + esc(c.at) + '">' + CLOCK + '<b>' + esc(soonLabel(c.at)) + '</b></span></span>' +
      '<span class="ss-t">' + esc(c.title) + '</span>';
    var out = Date.parse(c.at) <= Date.now() ? ' ss-out' : '';
    return '<div class="ss-card ss-soon' + out + '" role="note" aria-label="' + esc(c.title) + ', ' + esc(soonLabel(c.at)) + '">' + inner + '</div>';
  }
  function featCard(v) {
    return '<button type="button" class="vd-card vd-feat" data-id="' + esc(v.id) + '" data-title="' + esc(v.title) + '">' +
      '<span class="vd-art">' + (okPoster(v.poster) ? '<img src="' + esc(v.poster) + '" alt="" loading="lazy">' : '<span class="vd-noart" aria-hidden="true"></span>') +
      '<span class="vd-play" aria-hidden="true"></span>' + (v.length ? '<span class="vd-len">' + dur(v.length) + '</span>' : '') + '</span>' +
      '<span class="vd-t">' + esc(v.title) + '</span><span class="vd-w">' + esc(when(v.published)) + '</span></button>';
  }
  function tick(root) {   // keep "Out in 12 min" honest while the page is open
    if (root._ssTick) clearInterval(root._ssTick);
    root._ssTick = setInterval(function () {
      if (!document.body.contains(root)) { clearInterval(root._ssTick); return; }
      root.querySelectorAll('.ss-when').forEach(function (w) { var b = w.querySelector('b'); if (b) b.textContent = soonLabel(w.getAttribute('data-at')); });
    }, 30000);
  }

  // ---------------------------------------------------------------------------------- Stat Shots player
  // One Short at a time. Next and previous with the buttons, a swipe on the bars, the arrow keys or the
  // mouse wheel; the next Short starts by itself when one ends. Back (Android, browser) closes the player.
  var P = { list: [], i: 0, el: null, from: null, pushed: false, skipPop: false, wheelAt: 0 };

  function openPlayer(list, i, from) {
    if (!list.length) return;
    closeFeatured();
    P.list = list; P.from = from || null;
    if (!P.el) {
      var el = document.createElement('div');
      el.className = 'ss-player'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-modal', 'true'); el.setAttribute('aria-label', 'Stat Shots');
      el.innerHTML =
        '<div class="ss-top"><span class="ss-brand"><img src="logo-nav.webp" alt="">Stat Shots</span><span class="ss-count" aria-live="polite"></span>' +
        '<button type="button" class="ss-x" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button></div>' +
        '<div class="ss-stage"><div class="ss-frame"></div></div>' +
        '<div class="ss-bottom"><p class="ss-vt"></p><div class="ss-row">' +
        '<button type="button" class="ss-nav ss-prev" aria-label="Previous Short"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 15 6-6 6 6"/></svg></button>' +
        '<button type="button" class="ss-nav ss-next" aria-label="Next Short"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg></button>' +
        '<span class="ss-hint">Swipe here or use the arrows</span></div></div>';
      el.querySelector('.ss-x').addEventListener('click', function () { closePlayer(); });
      el.querySelector('.ss-prev').addEventListener('click', function () { step(-1); });
      el.querySelector('.ss-next').addEventListener('click', function () { step(1); });
      var y0 = null;
      el.addEventListener('touchstart', function (e) { y0 = e.touches[0].clientY; }, { passive: true });
      el.addEventListener('touchend', function (e) {
        if (y0 == null) return; var dy = e.changedTouches[0].clientY - y0; y0 = null;
        if (Math.abs(dy) > 48) step(dy < 0 ? 1 : -1);
      }, { passive: true });
      el.addEventListener('wheel', function (e) {
        var now = Date.now(); if (Math.abs(e.deltaY) < 30 || now - P.wheelAt < 700) return;
        P.wheelAt = now; step(e.deltaY > 0 ? 1 : -1);
      }, { passive: true });
      P.el = el;
    }
    document.body.appendChild(P.el); document.body.classList.add('vd-open');
    if (!P.pushed && history.pushState) { try { history.pushState(history.state, '', location.href); P.pushed = true; } catch (e) {} }
    show(i, 0);
    P.el.querySelector('.ss-x').focus();
  }
  function show(i, dir) {
    var n = P.list.length; if (!n) return;
    P.i = Math.max(0, Math.min(n - 1, i));
    var v = P.list[P.i], el = P.el, frame = el.querySelector('.ss-frame');
    frame.style.backgroundImage = okPoster(v.poster) ? 'url("' + v.poster + '")' : '';
    frame.innerHTML = '<iframe src="' + EMBED + '/embed/' + v.id + '?autoplay=1&playsinline=1&rel=0&enablejsapi=1&origin=' + encodeURIComponent(location.origin) + '" ' +
      'title="' + esc(v.title) + '" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>';
    var f = frame.querySelector('iframe');
    f.addEventListener('load', function () {   // ask the player to tell us when the Short ends
      try {
        f.contentWindow.postMessage(JSON.stringify({ event: 'listening', id: 'ss', channel: 'widget' }), EMBED);
        f.contentWindow.postMessage(JSON.stringify({ event: 'command', func: 'addEventListener', args: ['onStateChange'], id: 'ss', channel: 'widget' }), EMBED);
      } catch (e) {}
    });
    el.querySelector('.ss-count').textContent = (P.i + 1) + ' of ' + n;
    el.querySelector('.ss-vt').textContent = v.title;
    el.querySelector('.ss-prev').disabled = P.i === 0;
    el.querySelector('.ss-next').disabled = P.i === n - 1;
    if (dir && !reduce && frame.animate) {
      frame.animate([{ transform: 'translateY(' + (dir * 36) + 'px)', opacity: 0 }, { transform: 'none', opacity: 1 }],
        { duration: 260, easing: 'cubic-bezier(.22,.61,.36,1)' });
    }
  }
  function step(d) { if (P.el && P.el.parentNode) { var j = P.i + d; if (j >= 0 && j < P.list.length) show(j, d); } }
  function closePlayer(fromBack) {
    if (!P.el || !P.el.parentNode) return;
    P.el.querySelector('.ss-frame').innerHTML = '';   // stop the video
    P.el.remove(); document.body.classList.remove('vd-open');
    if (P.pushed) { P.pushed = false; if (!fromBack) { P.skipPop = true; try { history.back(); } catch (e) { P.skipPop = false; } } }
    if (P.from && P.from.focus) { try { P.from.focus({ preventScroll: true }); } catch (e) {} }
  }
  // Registered before the app's own Back handler (videos.js loads first), so Back closes the player and
  // goes no further.
  window.addEventListener('popstate', function (e) {
    if (P.skipPop) { P.skipPop = false; e.stopImmediatePropagation(); return; }
    if (P.el && P.el.parentNode) { closePlayer(true); e.stopImmediatePropagation(); }
  });
  window.addEventListener('message', function (e) {
    if (!P.el || !P.el.parentNode || (e.origin !== EMBED && e.origin !== 'https://www.youtube.com')) return;
    var m; try { m = typeof e.data === 'string' ? JSON.parse(e.data) : e.data; } catch (x) { return; }
    var ended = m && ((m.event === 'onStateChange' && m.info === 0) || (m.event === 'infoDelivery' && m.info && m.info.playerState === 0));
    if (ended && P.i < P.list.length - 1) setTimeout(function () { step(1); }, 450);
  });
  document.addEventListener('keydown', function (e) {
    if (P.el && P.el.parentNode) {
      if (e.key === 'Escape') { closePlayer(); e.preventDefault(); }
      else if (e.key === 'ArrowDown' || e.key === 'j') { step(1); e.preventDefault(); }
      else if (e.key === 'ArrowUp' || e.key === 'k') { step(-1); e.preventDefault(); }
    } else if (e.key === 'Escape') closeFeatured();
  });

  // Longer videos keep the simple player.
  function playFeatured(id, title) {
    if (!okId(id)) return;
    closeFeatured();
    var box = document.createElement('div');
    box.className = 'vd-player'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', title || 'Video');
    box.innerHTML = '<div class="vd-frame"><iframe src="' + EMBED + '/embed/' + id + '?autoplay=1&playsinline=1&rel=0" title="' + esc(title || 'Video') + '" ' +
      'allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>' +
      '<div class="vd-bar"><button type="button" class="vd-close">Close</button></div>';
    box.addEventListener('click', function (e) { if (e.target === box || e.target.classList.contains('vd-close')) closeFeatured(); });
    document.body.appendChild(box); document.body.classList.add('vd-open');
    box.querySelector('.vd-close').focus();
  }
  function closeFeatured() { var p = document.querySelector('.vd-player'); if (p) { p.remove(); if (!(P.el && P.el.parentNode)) document.body.classList.remove('vd-open'); } }

  function wire(root, shots) {
    root._ssShots = shots;
    if (root._vdWired) return; root._vdWired = true;
    root.addEventListener('click', function (e) {
      var s = e.target.closest('.ss-card[data-i]');
      if (s) { openPlayer(root._ssShots, +s.getAttribute('data-i'), s); return; }
      var b = e.target.closest('.vd-card'); if (b) playFeatured(b.getAttribute('data-id'), b.getAttribute('data-title'));
    });
  }

  // The Videos entries in the menus appear once there is a video to watch.
  function reveal(d) { document.documentElement.classList.toggle('has-videos', !!(d.items && d.items.length)); }

  // ------------------------------------------------------------------------------------------ Home
  function homeRail() {
    var home = document.getElementById('home-content');
    if (!home || home.querySelector('.ss-home')) return;
    var box = document.createElement('div'); box.className = 'hb ss-home'; box.hidden = true;
    var after = home.querySelector('.hb-home');   // right under the banner, above the news
    if (after && after.nextSibling) home.insertBefore(box, after.nextSibling); else if (after) home.appendChild(box); else home.insertBefore(box, home.firstChild);
    Promise.all([load().catch(function () { return { items: [] }; }), loadComing()]).then(function (r) {
      var d = r[0], shots = shortsOf(d), next = upcoming(r[1], shots), feat = featuredOf(d);
      reveal(d);
      if (!shots.length && !next.length && !feat.length) { box.remove(); return; }
      box.innerHTML = '<div class="nw-home-hd"><h3>Stat Shots</h3>' + (d.items.length ? '<button class="nw-all" type="button">See all</button>' : '') + '</div>' +
        '<p class="ss-sub">Quick data stories from Overlytix' + (shots.length ? '. Tap one to watch.' : ', on YouTube.') + '</p>' +
        (shots.length || next.length ? '<div class="ss-rail">' + shots.slice(0, 10).map(shotCard).join('') + next.map(soonCard).join('') + '</div>' : '') +
        (feat.length ? '<h3 class="vd-h">Featured videos</h3><div class="vd-rail vd-rail-feat">' + feat.slice(0, 6).map(featCard).join('') + '</div>' : '');
      box.hidden = false; wire(box, shots); tick(box);
      var all = box.querySelector('.nw-all'); if (all) all.addEventListener('click', function () { window.showView('videos'); });
    });
  }

  // ----------------------------------------------------------------------------------- Videos view
  function render() {
    var root = document.getElementById('videos-content'); if (!root) return;
    if (!data) root.innerHTML = window.Loader ? Loader.block('Loading videos…', 'list') : '';
    Promise.all([load(), loadComing()]).then(function (r) {
      var d = r[0], shots = shortsOf(d), next = upcoming(r[1], shots), feat = featuredOf(d);
      reveal(d);
      root.innerHTML = '<div class="hb"><h2>Videos</h2><div class="hb-sub">Analytics from Overlytix, newest first. Videos play from YouTube when you tap one.</div>' +
        (shots.length || next.length ? '<h3 class="vd-h">Stat Shots</h3><div class="ss-grid">' + shots.map(shotCard).join('') + next.map(soonCard).join('') + '</div>' : '') +
        (feat.length ? '<h3 class="vd-h">Featured videos</h3><div class="vd-rail vd-rail-feat">' + feat.map(featCard).join('') + '</div>' : '') +
        (!shots.length && !next.length && !feat.length ? '<div class="nw-empty"><img src="logo-nav.webp" alt="">No videos yet. The first ones are on their way.</div>' : '') + '</div>';
      wire(root, shots); tick(root);
    }).catch(function () {
      root.innerHTML = '<div class="hb"><h2>Videos</h2><div class="nw-empty"><img src="logo-nav.webp" alt="">Videos could not be loaded. Check your connection and open Videos again.</div></div>';
    });
  }
  // showView closes the players on its way to another view; it is not a Back, so the history is left alone.
  window.Videos = { homeRail: homeRail, render: render, close: function () { closePlayer(true); closeFeatured(); } };
  load().then(reveal).catch(function () {});
})();
