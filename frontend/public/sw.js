// Vokabelbuch service worker: makes the app installable and keeps the app
// shell (HTML, JS, CSS, fonts, icons) on the phone so it opens instantly.
//
// It NEVER touches /api: cards, progress, login and the session cookie always
// go straight to the server, so nobody ever sees stale or someone else's data.
//
// Bump VERSION to throw away every old cache (rarely needed: built files in
// /assets/ have a hash in their name, so a new deploy gets new URLs anyway).
const VERSION = "v1";
const SHELL = `vokabelbuch-shell-${VERSION}`;
const ASSETS = `vokabelbuch-assets-${VERSION}`;
const PRECACHE = ["/", "/manifest.webmanifest", "/favicon.svg", "/icon-192.png", "/apple-touch-icon.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== SHELL && k !== ASSETS).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);

  // Leave alone: other sites, anything that isn't a GET, and the whole API
  // (including login, logout and the Google sign-in redirect).
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname === "/api" || url.pathname.startsWith("/api/")) return;
  if (url.pathname === "/sw.js") return;

  // Pages: always try the network first so a new deploy shows up right away;
  // offline, fall back to the cached app shell.
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok && url.pathname === "/") {
            const copy = res.clone();
            caches.open(SHELL).then((c) => c.put("/", copy));
          }
          return res;
        })
        .catch(() => caches.match("/", { cacheName: SHELL }))
    );
    return;
  }

  // Built files (/assets/*) never change once built: cache first.
  if (url.pathname.startsWith("/assets/")) {
    event.respondWith(
      caches.match(req, { cacheName: ASSETS }).then((hit) =>
        hit ||
        fetch(req).then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(ASSETS).then((c) => c.put(req, copy));
          }
          return res;
        })
      )
    );
    return;
  }

  // Icons, manifest, favicon: serve from cache, refresh in the background.
  if (PRECACHE.includes(url.pathname) || /\.(png|svg|webmanifest|woff2?)$/.test(url.pathname)) {
    event.respondWith(
      caches.open(SHELL).then((cache) =>
        cache.match(req).then((hit) => {
          const fresh = fetch(req)
            .then((res) => {
              if (res.ok) cache.put(req, res.clone());
              return res;
            })
            .catch(() => hit);
          return hit || fresh;
        })
      )
    );
  }
});
