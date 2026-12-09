/* Overlytix service worker.

   Goal: after the first visit the app opens from the phone's own storage, at once, whatever the
   network is doing. The network is only ever used in the background to fetch something newer.

   Page code (index.html, scripts, styles)  ->  stored copy first, refreshed in the background;
                                                 the page is told when a newer version is ready.
   Pictures and fonts                        ->  stored copy, never re-checked (bump ASSETS to replace them).
   Data (CSV, JSON, news)                    ->  stored copy first, refreshed in the background;
                                                 the page is told when a file it may be showing has changed.
   Live auction file, the Android download   ->  never stored, always the network.

   Cache names are stable on purpose: an update must not throw away what the phone already has. */
const SHELL = 'overlytix-shell';
const DATA = 'overlytix-data';
const ASSETS = 'overlytix-assets-1';
const KEEP = [SHELL, DATA, ASSETS];

// Fetched at install so the very next launch works offline. Everything else is stored as it is used.
const CORE = [
  './', './manifest.json', './badges.js', './hub.js', './hub.css', './news.js', './news.css', './videos.js', './analyst.js',
  './logo-nav.webp', './logo-splash.webp',
  './fonts/teko-var-latin.woff2', './fonts/dm-sans-var-latin.woff2',
  './fonts/barlow-condensed-400-latin.woff2', './fonts/barlow-condensed-600-latin.woff2', './fonts/barlow-condensed-700-latin.woff2',
  './data/seasons/index.json'
];

const isAsset = (p) => /\.(?:png|jpe?g|webp|svg|ico|woff2?)$/i.test(p);
const isData = (p) => /\.(?:csv|json)$/i.test(p) && !/\/manifest\.json$/.test(p);
const cacheFor = (p) => (isAsset(p) ? ASSETS : isData(p) ? DATA : SHELL);

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    // One file failing must not stop the rest, so each is stored on its own.
    await Promise.all(CORE.map((u) => store(new Request(u)).catch(() => null)));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter((n) => n.startsWith('overlytix-') && !KEEP.includes(n)).map((n) => caches.delete(n)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  const path = url.pathname;
  if (/\.apk$/i.test(path)) return;
  if (/\/data\/auction\/live-\d+\.json$/.test(path)) return;
  if (/\/sw\.js$/.test(path)) return;

  if (request.mode === 'navigate') {
    event.respondWith(storedFirst(request, SHELL, { page: true }, event));
    return;
  }
  if (isAsset(path)) {
    event.respondWith(storedOnly(request));
    return;
  }
  event.respondWith(storedFirst(request, cacheFor(path), {}, event));
});

// The page lists what it loaded before this worker took control, so those files are stored too.
self.addEventListener('message', (event) => {
  const msg = event.data || {};
  if (msg.type === 'sync') { event.waitUntil(syncAll(event.source)); return; }
  if (msg.type !== 'warm' || !Array.isArray(msg.urls)) return;
  event.waitUntil(Promise.all(msg.urls.slice(0, 120).map(async (u) => {
    try {
      const url = new URL(u, self.location.href);
      if (url.origin !== self.location.origin || /\.apk$|\/sw\.js$|\/live-\d+\.json$/.test(url.pathname)) return;
      const req = new Request(url.pathname === new URL('./', self.location.href).pathname ? './' : url.href);
      const cache = await caches.open(cacheFor(url.pathname));
      if (!(await cache.match(req))) await store(req);
    } catch (e) { /* skip this one */ }
  })));
});

/** The Refresh button: ask the central copy whether each stored page and data file has changed, a few at a time.
    An unchanged file answers in a few hundred bytes, so a refresh stays cheap for the server however many people tap it. */
async function syncAll(client) {
  let checked = 0, changed = 0, failed = 0;
  for (const name of [SHELL, DATA]) {
    const cache = await caches.open(name);
    const keys = await cache.keys();
    for (let i = 0; i < keys.length; i += 6) {
      await Promise.all(keys.slice(i, i + 6).map(async (req) => {
        try {
          const hit = await cache.match(req);
          const fresh = await fetch(req.url, { cache: 'no-cache', credentials: 'same-origin' });
          if (!fresh || !fresh.ok) { failed++; return; }
          checked++;
          if (hit && differs(hit, fresh)) changed++;
          await cache.put(req, fresh.clone());
        } catch (e) { failed++; }
      }));
    }
  }
  if (client) client.postMessage({ type: 'synced', checked, changed, failed });
}

/** Fetch from the network and keep the copy. Uses the browser's own cache, so a file just loaded costs nothing. */
async function store(request) {
  const url = new URL(request.url);
  const response = await fetch(request);
  if (response && response.ok) {
    const cache = await caches.open(request.mode === 'navigate' ? SHELL : cacheFor(url.pathname));
    await cache.put(request.mode === 'navigate' ? './' : request, response.clone());
  }
  return response;
}

/** Pictures and fonts: the stored copy, or the network once. */
async function storedOnly(request) {
  const cache = await caches.open(ASSETS);
  const hit = await cache.match(request);
  if (hit) return hit;
  try {
    const response = await fetch(request);
    if (response && response.ok) cache.put(request, response.clone());
    return response;
  } catch (e) {
    return new Response('', { status: 504 });
  }
}

/** Stored copy at once; a background check replaces it if the server has something newer. */
async function storedFirst(request, cacheName, opts, event) {
  const cache = await caches.open(cacheName);
  const key = opts.page ? './' : request;
  const hit = await cache.match(key);

  const refresh = (async () => {
    try {
      // 'no-cache' asks the server "has this changed?" and costs a few hundred bytes when it has not.
      const fresh = await fetch(opts.page ? './' : request.url, { cache: 'no-cache', credentials: 'same-origin' });
      if (!fresh || !fresh.ok) return null;
      const changed = hit ? differs(hit, fresh) : false;
      await cache.put(key, fresh.clone());
      if (changed) await tell({ type: cacheName === DATA ? 'data-updated' : 'app-updated', url: new URL(request.url).pathname });
      return fresh;
    } catch (e) {
      return null;
    }
  })();

  if (hit) {
    if (event) event.waitUntil(refresh);
    return hit;
  }
  const fresh = await refresh;
  if (fresh) return fresh;
  if (opts.page) return new Response('<!doctype html><meta charset="utf-8"><title>Overlytix</title><body style="background:#010c2c;color:#e9eefb;font:16px system-ui;display:grid;place-items:center;height:100vh;margin:0"><p>You are offline. Open Overlytix once with a connection and it will work offline after that.</p>', { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
  return new Response('Offline', { status: 503 });
}

function differs(a, b) {
  for (const h of ['etag', 'last-modified', 'content-length']) {
    const x = a.headers.get(h), y = b.headers.get(h);
    if (x && y) return x !== y;
  }
  return false;
}

async function tell(message) {
  const all = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
  all.forEach((c) => c.postMessage(message));
}
