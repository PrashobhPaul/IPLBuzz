const VERSION = 'overlytix-v15';
const STATIC_CACHE = `${VERSION}-static`;
const DATA_CACHE = `${VERSION}-data`;

const APP_SHELL = [
  './',
  './index.html',
  './manifest.json',
  './logo.png',
  './logo-192.png',
  './logo-maskable.png',
  './apple-touch-icon.png',
  './favicon-32.png',
  './bg.jpg',
  './stats-engine.js',
  './badges.js',
  './logos/csk.webp',
  './logos/mi.webp',
  './logos/rcb.webp',
  './logos/kkr.webp',
  './logos/srh.webp',
  './logos/dc.webp',
  './logos/pbks.webp',
  './logos/rr.webp',
  './logos/gt.webp',
  './logos/lsg.webp',
  './hub.js',
  './hub.css',
  './news.js',
  './news.css',
  './logo-splash.webp',
  './data/auction/2027.json',
  './data/auction/report-2025.json',
  './data/auction/report-2026.json',
  './data/seasons/index.json',
  './data/history/meta.json'
];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(STATIC_CACHE).then((cache) => cache.addAll(APP_SHELL)));
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys
        .filter((key) => ![STATIC_CACHE, DATA_CACHE].includes(key))
        .map((key) => caches.delete(key))
    ))
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  // The Android download is large and must never be cached or served stale.
  if (/\.apk$/i.test(url.pathname)) return;
  // Live auction file: always from the network (the page polls it with a cache-busting query).
  if (/\/data\/auction\/live-\d+\.json$/.test(url.pathname)) return;
  // News: newest first. The last copy is kept only for reading offline.
  if (/\/data\/news\.json$/.test(url.pathname)) {
    event.respondWith(networkFirstData(request, DATA_CACHE));
    return;
  }
  const isData = /\.(csv|json)$/i.test(url.pathname);

  if (isData) {
    event.respondWith(staleWhileRevalidate(request, DATA_CACHE));
    return;
  }

  event.respondWith(networkFirstShell(request));
});

async function staleWhileRevalidate(request, cacheName) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  const networkPromise = fetch(request)
    .then((response) => {
      if (response && response.ok) cache.put(request, response.clone());
      return response;
    })
    .catch(() => null);

  return cached || (await networkPromise) || new Response('Offline', { status: 503 });
}

async function networkFirstShell(request) {
  const cache = await caches.open(STATIC_CACHE);
  try {
    const response = await fetch(request);
    if (response && response.ok && request.url.startsWith(self.location.origin)) {
      cache.put(request, response.clone());
    }
    return response;
  } catch (e) {
    return (await cache.match(request)) || (await cache.match('./index.html'));
  }
}

async function networkFirstData(request, cacheName) {
  const cache = await caches.open(cacheName);
  try {
    const response = await fetch(request);
    if (response && response.ok) cache.put(request, response.clone());
    return response;
  } catch (e) {
    return (await cache.match(request)) || new Response('Offline', { status: 503 });
  }
}
