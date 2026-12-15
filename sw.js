/* Incrementar VERSION al publicar cambios. */
"use strict";

const VERSION = "v3";
const CACHE_PREFIX = `vocalab:${self.registration.scope}:`;
const CACHE_NAME = `${CACHE_PREFIX}${VERSION}`;
const APP_FILES = [
  "./", "./index.html", "./css/styles.css", "./js/app.js", "./manifest.webmanifest",
  "./icons/icon.svg", "./icons/icon-192.png", "./icons/icon-512.png",
  "./icons/icon-maskable-512.png", "./icons/apple-touch-icon.png",
  "./data/en.json", "./data/es.json", "./data/de.json",
  "./data/ATTRIBUTION.md",
];
const APP_URLS = new Set(APP_FILES.map((path) => new URL(path, self.location.href).href));
const INDEX_URL = new URL("./index.html", self.location.href).href;
const HOME_PATHS = new Set([
  new URL("./", self.location.href).pathname,
  new URL(INDEX_URL).pathname,
]);

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    // Instalación atómica: no declarar offline listo si falta algún mazo.
    await cache.addAll([...APP_URLS].map((url) => new Request(url, { cache: "reload" })));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter((name) => name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME)
      .map((name) => caches.delete(name)));
    await self.clients.claim();
  })());
});

// Responde desde caché al instante y refresca en segundo plano: los cambios
// publicados se ven en la siguiente apertura, sin esperar a una red lenta.
async function cacheFirst(event, cacheURL) {
  const cache = await caches.open(CACHE_NAME);
  const refresh = fetch(cacheURL, { cache: "no-cache" }).then(async (response) => {
    if (response.ok) await cache.put(cacheURL, response.clone()).catch(() => {});
    return response;
  });
  const cached = await cache.match(cacheURL);
  if (!cached) return refresh;
  event.waitUntil(refresh.catch(() => {}));
  return cached;
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.mode === "navigate" && HOME_PATHS.has(url.pathname)) {
    event.respondWith(cacheFirst(event, INDEX_URL));
    return;
  }
  url.search = "";
  url.hash = "";
  if (APP_URLS.has(url.href)) event.respondWith(cacheFirst(event, url.href));
});
