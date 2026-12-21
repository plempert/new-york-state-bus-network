// Service worker: makes the whole site work offline.
//
// A service worker is a script the browser keeps running in the background
// for a site. It sits between the pages and the network: every request the
// pages make (for HTML, CSS, icons) goes through the "fetch" handler below.
//
// Our plan is simple, because the site is small (a few hundred KB):
// 1. install:  download EVERY file of the site into a cache.
// 2. fetch:    answer every request from that cache. Only go to the network
//              for something that isn't cached.
// 3. activate: when a new version is installed, delete the old caches.
//
// build_site.py fills in the two placeholders below: VERSION (a fingerprint
// of all the files) and FILES (the list of every file). When any page or the
// CSS changes, VERSION changes, so this file changes, so the browser installs
// the new version. That's also what stops an old style.css from sticking
// around.
//
// One catch: pages come from the cache first, so after a new version is
// published, it shows up on the *next* visit, not the current one.

const VERSION = "__VERSION__";
const FILES = __FILES__;
const CACHE = "ny-buses-" + VERSION;

// 1. Install: download every file into a new cache named for this version.
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(FILES))
  );
  // Take over as soon as installed, instead of waiting for all tabs to close.
  self.skipWaiting();
});

// 3. Activate: delete caches from older versions, then control open pages.
//    Only OUR caches (named "ny-buses-..."): other apps hosted on the same
//    address (e.g. other projects on plempert.github.io) share the browser's
//    cache storage, and theirs must be left alone.
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(
        names
          .filter((name) => name.startsWith("ny-buses-") && name !== CACHE)
          .map((name) => caches.delete(name))
      ))
      .then(() => self.clients.claim())
  );
});

// 2. Fetch: answer from our cache; fall back to the network.
self.addEventListener("fetch", (event) => {
  event.respondWith(
    caches.open(CACHE)
      .then((cache) => cache.match(event.request, { ignoreSearch: true }))
      .then((cached) => cached || fetch(event.request))
  );
});
