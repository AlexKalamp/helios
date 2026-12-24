/**
 * Keeps the page itself on the device, so it opens at once even while the free server
 * is asleep or there is no connection. Map tiles and answers from the API are never stored.
 *
 * vite.config.ts fills in the version and the file list. The page is only ever replaced as
 * a whole, by a new version of this file: storing it as it is fetched could save the
 * hosting company's "service is starting" page in place of ours.
 */
const CACHE = 'helios-__VERSION__';
const FILES = __FILES__;

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(FILES.map((file) => new Request(file, { cache: 'reload' }))))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) => names.filter((name) => name.startsWith('helios-') && name !== CACHE))
      .then((old) => Promise.all(old.map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const { origin, pathname } = new URL(request.url);
  if (request.method !== 'GET' || origin !== self.location.origin || !FILES.includes(pathname)) {
    return; // Left to the browser.
  }
  event.respondWith(
    caches
      .open(CACHE)
      .then((cache) => cache.match(pathname))
      .then((stored) => stored ?? fetch(request)),
  );
});
