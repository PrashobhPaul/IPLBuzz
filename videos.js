/* Overlytix Videos: our own YouTube Shorts and longer "Featured" videos, newest first.
   Data: data/videos.json, built by scripts/build_videos.py from the channel's public feed (no API key)
   plus data/videos-manual.json. Nothing loads from YouTube until someone taps a video. */
(function () {
  'use strict';
  var data = null, pending = null;
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function okId(id) { return /^[A-Za-z0-9_-]{6,20}$/.test(id || ''); }
  function when(iso) {
    var t = Date.parse(iso); if (isNaN(t)) return '';
    var d = Math.floor((Date.now() - t) / 86400000);
    if (d < 1) return 'Today'; if (d === 1) return 'Yesterday'; if (d < 7) return d + ' days ago';
    return new Date(t).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
  }
  function load() {
    if (data) return Promise.resolve(data);
    if (pending) return pending;
    pending = fetch('./data/videos.json', { cache: 'no-cache' })
      .then(function (r) { if (!r.ok) throw new Error('videos ' + r.status); return r.json(); })
      .then(function (d) {
        d.items = (d.items || []).filter(function (v) { return okId(v.id); })
          .sort(function (a, b) { return Date.parse(b.published) - Date.parse(a.published); });   // newest first, always
        data = d; pending = null; return d;
      }).catch(function (e) { pending = null; throw e; });
    return pending;
  }
  function card(v) {
    var short = v.kind === 'short';
    // Our own poster when the video was made here; otherwise nothing from YouTube until the tap.
    var art = v.poster ? '<img src="' + esc(v.poster) + '" alt="" loading="lazy">' : '<span class="vd-noart" aria-hidden="true"></span>';
    return '<button type="button" class="vd-card ' + (short ? 'vd-short' : 'vd-feat') + '" data-id="' + esc(v.id) + '" data-short="' + (short ? 1 : 0) + '" data-title="' + esc(v.title) + '">' +
      '<span class="vd-art">' + art + '<span class="vd-play" aria-hidden="true"></span>' + (v.length ? '<span class="vd-len">' + esc(v.length) + '</span>' : '') + '</span>' +
      '<span class="vd-t">' + esc(v.title) + '</span><span class="vd-w">' + esc(when(v.published)) + '</span></button>';
  }
  function rails(d, limit) {
    var shorts = d.items.filter(function (v) { return v.kind === 'short'; }), feat = d.items.filter(function (v) { return v.kind !== 'short'; });
    if (limit) { shorts = shorts.slice(0, limit); feat = feat.slice(0, limit); }
    return (shorts.length ? '<h3 class="vd-h">Shorts</h3><div class="vd-rail">' + shorts.map(card).join('') + '</div>' : '') +
      (feat.length ? '<h3 class="vd-h">Featured videos</h3><div class="vd-rail vd-rail-feat">' + feat.map(card).join('') + '</div>' : '');
  }
  function play(id, short, title) {
    if (!okId(id)) return;
    close();
    var box = document.createElement('div');
    box.className = 'vd-player' + (short ? ' vd-player-short' : ''); box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', title || 'Video');
    box.innerHTML = '<div class="vd-frame"><iframe src="https://www.youtube-nocookie.com/embed/' + id + '?autoplay=1&playsinline=1&rel=0" title="' + esc(title || 'Video') + '" ' +
      'allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>' +
      '<div class="vd-bar"><a href="https://www.youtube.com/' + (short ? 'shorts/' : 'watch?v=') + id + '" target="_blank" rel="noopener">Watch on YouTube</a>' +
      '<button type="button" class="vd-close">Close</button></div>';
    box.addEventListener('click', function (e) { if (e.target === box || e.target.classList.contains('vd-close')) close(); });
    document.body.appendChild(box); document.body.classList.add('vd-open');
    box.querySelector('.vd-close').focus();
  }
  function close() { var p = document.querySelector('.vd-player'); if (p) p.remove(); document.body.classList.remove('vd-open'); }
  function wire(root) {
    if (root._vdWired) return; root._vdWired = true;
    root.addEventListener('click', function (e) {
      var b = e.target.closest('.vd-card'); if (!b) return;
      play(b.getAttribute('data-id'), b.getAttribute('data-short') === '1', b.getAttribute('data-title'));
    });
  }
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });

  // Entry points to Videos stay hidden until there is at least one video.
  function reveal(d) { document.documentElement.classList.toggle('has-videos', !!(d.items && d.items.length)); }

  function homeRail() {
    var home = document.getElementById('home-content');
    if (!home || home.querySelector('.vd-home')) return;
    var box = document.createElement('div'); box.className = 'hb vd-home'; box.hidden = true;
    var after = home.querySelector('.nw-home') || home.querySelector('.hb-home');
    if (after && after.nextSibling) home.insertBefore(box, after.nextSibling); else home.appendChild(box);
    load().then(function (d) {
      reveal(d);
      if (!d.items.length) { box.remove(); return; }
      box.innerHTML = '<div class="nw-home-hd"><h3>Videos</h3><button class="nw-all" type="button">All videos</button></div>' + rails(d, 8);
      box.hidden = false; wire(box);
      box.querySelector('.nw-all').addEventListener('click', function () { window.showView('videos'); });
    }).catch(function () { box.remove(); });
  }
  function render() {
    var root = document.getElementById('videos-content'); if (!root) return;
    wire(root);
    if (!data) root.innerHTML = window.Loader ? Loader.block('Loading videos…', 'list') : '';
    load().then(function (d) {
      reveal(d);
      root.innerHTML = '<div class="hb"><h2>Videos</h2><div class="hb-sub">Analytics from Overlytix, newest first. Videos play from YouTube when you tap one.</div>' +
        (d.items.length ? rails(d) : '<div class="nw-empty"><img src="logo-nav.webp" alt="">No videos yet. The first ones are on their way.</div>') + '</div>';
    }).catch(function () {
      root.innerHTML = '<div class="hb"><h2>Videos</h2><div class="nw-empty"><img src="logo-nav.webp" alt="">Videos could not be loaded. Check your connection and open Videos again.</div></div>';
    });
  }
  window.Videos = { homeRail: homeRail, render: render, close: close };
  load().then(reveal).catch(function () {});
})();
