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

const VERSION = "0d82cb5bc1be";
const FILES = [
  "./",
  "./icons/apple-touch-icon.png",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/icon.svg",
  "./index.html",
  "./lines/albany-airport-to-queens-village.html",
  "./lines/albany-rensselaer-amtrak-to-new-york-port-authority-bus-terminal.html",
  "./lines/albany-suny-to-new-york-port-authority-bus-terminal.html",
  "./lines/albany-trailways-bus-terminal-to-binghamton.html",
  "./lines/albany-trailways-bus-terminal-to-new-york-port-authority-bus-terminal.html",
  "./lines/albany-trailways-bus-terminal-to-syracuse-university.html",
  "./lines/albany-trailways-bus-terminal-to-syracuse.html",
  "./lines/allaben-to-kingston.html",
  "./lines/binghamton-to-albany-trailways-bus-terminal.html",
  "./lines/binghamton-to-rochester.html",
  "./lines/buffalo-to-new-york-port-authority-bus-terminal.html",
  "./lines/buffalo-to-rochester.html",
  "./lines/kingston-to-new-york-hudson-yards-trailways.html",
  "./lines/kingston-to-new-york-port-authority-bus-terminal.html",
  "./lines/massena-to-syracuse.html",
  "./lines/montreal-to-new-york-hudson-yards-trailways.html",
  "./lines/montreal-to-new-york-port-authority-bus-terminal.html",
  "./lines/new-york-hudson-yards-trailways-to-albany-suny.html",
  "./lines/new-york-hudson-yards-trailways-to-albany-trailways-bus-terminal.html",
  "./lines/new-york-hudson-yards-trailways-to-montreal.html",
  "./lines/new-york-port-authority-bus-terminal-to-albany-suny.html",
  "./lines/new-york-port-authority-bus-terminal-to-albany-trailways-bus-terminal.html",
  "./lines/new-york-port-authority-bus-terminal-to-allaben.html",
  "./lines/new-york-port-authority-bus-terminal-to-buffalo.html",
  "./lines/new-york-port-authority-bus-terminal-to-kingston.html",
  "./lines/new-york-port-authority-bus-terminal-to-montreal.html",
  "./lines/new-york-port-authority-bus-terminal-to-oneonta-suny.html",
  "./lines/new-york-port-authority-bus-terminal-to-oneonta-via-allaben.html",
  "./lines/new-york-port-authority-bus-terminal-to-oneonta-via-windham.html",
  "./lines/new-york-port-authority-bus-terminal-to-phoenicia.html",
  "./lines/new-york-port-authority-bus-terminal-to-syracuse.html",
  "./lines/new-york-port-authority-bus-terminal-to-toronto.html",
  "./lines/new-york-port-authority-bus-terminal-to-utica.html",
  "./lines/oneonta-suny-to-new-york-port-authority-bus-terminal.html",
  "./lines/oneonta-to-kingston.html",
  "./lines/oneonta-to-new-york-port-authority-bus-terminal.html",
  "./lines/queens-village-to-albany-trailways-bus-terminal.html",
  "./lines/rochester-to-binghamton.html",
  "./lines/rochester-to-new-york-port-authority-bus-terminal.html",
  "./lines/syracuse-to-albany-trailways-bus-terminal-via-amsterdam.html",
  "./lines/syracuse-to-albany-trailways-bus-terminal-via-ray-brook.html",
  "./lines/syracuse-to-massena.html",
  "./lines/syracuse-to-new-york-port-authority-bus-terminal.html",
  "./lines/syracuse-to-rochester.html",
  "./lines/toronto-to-new-york-port-authority-bus-terminal.html",
  "./lines/utica-to-new-york-port-authority-bus-terminal.html",
  "./lines.html",
  "./manifest.webmanifest",
  "./map-base.svg",
  "./map.js",
  "./style.css",
  "./town.js",
  "./towns/albany-rensselaer.html",
  "./towns/albany.html",
  "./towns/allaben.html",
  "./towns/amsterdam.html",
  "./towns/andes.html",
  "./towns/arkville.html",
  "./towns/ashland.html",
  "./towns/avon.html",
  "./towns/batavia.html",
  "./towns/bath.html",
  "./towns/bearsville.html",
  "./towns/big-indian.html",
  "./towns/binghamton.html",
  "./towns/bloomington.html",
  "./towns/buffalo.html",
  "./towns/canton.html",
  "./towns/catskill.html",
  "./towns/chestertown.html",
  "./towns/clarkson-university.html",
  "./towns/cobleskill.html",
  "./towns/cooperstown.html",
  "./towns/corning.html",
  "./towns/cortland.html",
  "./towns/dansville.html",
  "./towns/davenport-center.html",
  "./towns/davenport.html",
  "./towns/de-kalb-junction.html",
  "./towns/delhi.html",
  "./towns/elmira.html",
  "./towns/evans-mills.html",
  "./towns/fleischmanns.html",
  "./towns/fort-plain.html",
  "./towns/geneseo.html",
  "./towns/geneva.html",
  "./towns/glens-falls.html",
  "./towns/gouverneur.html",
  "./towns/grand-gorge.html",
  "./towns/haines-falls.html",
  "./towns/harpersfield.html",
  "./towns/hartwick-seminary.html",
  "./towns/hensonville.html",
  "./towns/herkimer.html",
  "./towns/highmount.html",
  "./towns/hornell.html",
  "./towns/hunter.html",
  "./towns/ithaca.html",
  "./towns/keene-valley.html",
  "./towns/keene.html",
  "./towns/kingston.html",
  "./towns/lake-george.html",
  "./towns/lake-hill.html",
  "./towns/lake-placid.html",
  "./towns/longueuil.html",
  "./towns/malone.html",
  "./towns/margaretville.html",
  "./towns/massena.html",
  "./towns/maverick-road.html",
  "./towns/meridale.html",
  "./towns/middletown-exit-122.html",
  "./towns/mississauga.html",
  "./towns/mohawk.html",
  "./towns/montreal.html",
  "./towns/mount-morris.html",
  "./towns/mount-tremper.html",
  "./towns/nanuet.html",
  "./towns/new-paltz.html",
  "./towns/new-york.html",
  "./towns/newark.html",
  "./towns/newburgh.html",
  "./towns/niagara-falls.html",
  "./towns/north-lawrence.html",
  "./towns/oneonta.html",
  "./towns/palenville.html",
  "./towns/paul-smiths.html",
  "./towns/philadelphia.html",
  "./towns/phoenicia.html",
  "./towns/plattsburgh.html",
  "./towns/potsdam.html",
  "./towns/pottersville.html",
  "./towns/prattsville.html",
  "./towns/pulaski.html",
  "./towns/quarryville.html",
  "./towns/queens-village.html",
  "./towns/ray-brook.html",
  "./towns/richfield-springs.html",
  "./towns/ridgewood.html",
  "./towns/rochester.html",
  "./towns/rosendale.html",
  "./towns/saranac-lake.html",
  "./towns/saratoga-springs.html",
  "./towns/saugerties.html",
  "./towns/schenectady.html",
  "./towns/schroon-lake.html",
  "./towns/shady.html",
  "./towns/shandaken.html",
  "./towns/sonyea.html",
  "./towns/stamford.html",
  "./towns/syracuse.html",
  "./towns/tannersville.html",
  "./towns/tillson.html",
  "./towns/toronto.html",
  "./towns/utica.html",
  "./towns/warrensburg.html",
  "./towns/watertown.html",
  "./towns/west-hurley.html",
  "./towns/white-plains.html",
  "./towns/willow.html",
  "./towns/windham.html",
  "./towns/woodstock.html",
  "./towns.html"
];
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
