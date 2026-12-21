# New York State Bus Network — Design

## Status (2026-12-20): finished, not developed further

The project reached what it set out to do and is stopped here on purpose.

**Done**
- The Trailways GTFS feed loads into SQLite; three SQL queries feed a Python
  generator (standard library only).
- 46 line pages (line strip plus timetable), 109 town pages, a line list and a
  searchable town list.
- An installable, offline PWA: every page is cached on first visit, and
  rebuilds are picked up automatically.
- Every page says which schedule period it shows (Jan 6 – Jul 1, 2027) and
  that times are out of date after that.
- **Added 2026-12-21** (ideas taken from an earlier iPhone app, see "Town
  pages"): each town page lists its departures for a chosen date in time
  order, and the town list opens with a map of town dots.
- **Network maps, same day:** the town list and every town page have a
  zoomable map of the network along the real roads, with states, Canadian
  provinces and lakes (see "Network maps").

**Known limitations**
- **One operator** (Trailways), so the network shown is a slice, not the
  whole picture.
- **Holiday exceptions are ignored**, and the feed itself has only one. A
  spot-check found a trip (A411, Fri/Sun) that the feed lists for Dec 25 but
  the booking sites don't sell; booking systems are the final word for a
  given date.
- **Line definition is heuristic** (see "How the first version decides
  things"): some "via" names pick small hamlets (e.g. Allaben), and a future
  feed could fool the "half the stops" rule.
- **Town names** come from a "drop the parentheses" rule with a few oddities
  ("Albany - Rensselaer (Amtrak)" is its own town).
- **Town pages** list same-time departures on different days separately.
- **Brand names** for the A, P and N route prefixes are an assumption.
- **The data hasn't been checked line by line** against Trailways'
  timetables; only spot-checked (Albany → Newburgh matched).
- **Not hosted.** Installing on a phone needs HTTPS hosting (e.g. GitHub
  Pages).

**Ideas not built** (from later discussion)
- **Who it's really for:** mostly people living along the lines without a
  car, and students, travelling to hubs and back. Visitors are better served
  by seasonal excursion buses (ski, museum, Niagara tours), which publish no
  GTFS and are out of scope.
- **Day trips back to a hub:** "from here, can I get to Albany and back
  today?"
- **Marking hubs** (computed) and **destinations** plus **what's at each
  stop** (a small hand-written table: downtown, park-and-ride, gas station).
- **A corridor view** for when there are several operators: every departure
  between two towns on one timetable.
- **Overrides table** for via names and town names; holiday exceptions; a
  PDF line book; more operators.

**If reopened, start here.** The current pages are good for exploring but
slow for the most common question, "can I get from X to Y, and when?"
In order:
1. **"Where can I go from here?"** on each town page: every town reachable
   without changing buses, with departure and arrival times and days, each
   linking to its line. Precomputed in Python, so still static and offline.
2. ~~**Time awareness**~~ Done 2026-12-21 for town pages ("Departures on
   [date]"). Line pages could do the same: dim the trip columns that don't
   run on the chosen date.
3. **Link each line to its return direction,** so the way home is one tap
   away.
4. **What's at the stop:** one hand-written note per stop (downtown,
   park-and-ride, near a car rental, nothing nearby).

**Comparison with Apple Maps** (checked 2026-12-20): Apple uses the same
Trailways feed (its route names carry the same `-D` period suffix) and draws
routes from `shapes.txt`. It knows the time ("Service resumes 9:00 AM") and
shows what's around each stop. But it lists buses by route number ("104-D
Bus") instead of destination, and gives Trailways no line strip, only rail
(Amtrak) gets one. The gap riders face is presentation, not data, which is
what this project's design targets.

To pick it up again, start with "How to rebuild the data" below.

## Goal

A phone-friendly guide to intercity bus service in New York State, built from
public GTFS schedule data.

The core view shows **one bus line at a time**, as a vertical strip of stops
with times, in the style of Tokyo station signage. From any town you can see
which lines serve it, where they go, and when.

It should work **offline**. Basic information shouldn't need an internet
connection.

## What this adds over existing maps

Existing maps, like the [BTS Intercity Bus Atlas](https://maps.dot.gov/BTS/IntercityBusAtlas/)
and UTEL @ UIUC's intercity bus map, are geographic and built for research
and planning. Lines follow real roads, so busy corridors and city streets turn
into tangles. They do show weekly trip counts when you click a route.

This project is for **riders**:

- **One clean line at a time.** The stops in order, with times. No road
  geometry.
- **When buses actually run.** Days of service, the next bus, and timetables,
  not just a trip count.
- **Is a day trip possible?** Intercity buses often don't let you go and come
  back the same day, and lodging is expensive. A later feature: from a town,
  where can I go and return the same day, and if not, how many nights would I
  need?
- **Offline and pocket-sized.** A web app that installs on the phone, plus a
  printable PDF line book.

## Guiding principles

- **Understandable code.** Every step should be small enough to read and
  understand completely. Prefer plain code we write ourselves over libraries
  that hide what's happening.
- **Use familiar tools.** The data work is in Python and SQL. JavaScript is
  introduced only for the web app, and kept minimal.
- **Offline first.** Outputs are static files (a web app and a PDF) that work
  without a connection.
- **Start small.** One operator first. Intercity buses only, no local city
  transit.
- **Honest over clever.** Show facts from the data. Don't promise things the
  data can't guarantee, especially about transfers.

## Scope

**In scope (for now)**
- Intercity bus service in New York State.
- A single operator to begin with.
- Lines, stops, days of service and times.
- Showing which other lines serve the same town, with clear caveats.

**Out of scope (for now)**
- Local city transit (CDTA, CENTRO, RTS, NFTA, MTA, etc.).
- Trip planning, and checking whether a transfer actually connects.
- Real-time data (delays, live bus locations).
- Ticket sales (we may link to the operator's site).
- A subway-style map. (A geographic network map was added later; see
  "Network maps".)

## Data source: GTFS

Bus schedules are published in **GTFS** (General Transit Feed Specification):
a zip file of CSV tables. The ones that matter to us are:

| File             | What it holds                                         |
|------------------|-------------------------------------------------------|
| `agency.txt`     | Each operator (brand)                                 |
| `stops.txt`      | Each stop: name, latitude, longitude                  |
| `routes.txt`     | Each route: name, operator                            |
| `trips.txt`      | Each individual bus run, linked to a route and a service calendar |
| `stop_times.txt` | Every stop each trip makes, with arrival/departure times |
| `calendar.txt` / `calendar_dates.txt` | Which days each trip runs      |

The line view doesn't need `shapes.txt` (exact road paths). It was loaded
later, for the network maps only.

Places to find feeds: Transitland, the Mobility Database, and operators' own
websites.

**First operator: Trailways of New York** (researched 2026-12-20).

- Trailways publishes one combined GTFS feed covering Adirondack Trailways,
  Pine Hill Trailways, New York Trailways and Burlington Trailways:
  `https://cmscdn.trailways.com/gtfs/trailways_gtfs.zip`
  ([Mobility Database entry](https://mobilitydatabase.org/feeds/gtfs/ntd-20177)).
- As of 2026-12-20, the feed was last modified 2026-12-16 and covers service
  from 2026-10-01 to 2027-07-02. The Mobility Database lists 152 routes and
  reports no validation errors.
- It serves many small upstate towns, and its several brands give us lines
  that meet in the same towns, so the "other lines here" feature has
  something to show from day one.
- Burlington Trailways is mostly outside New York; we can filter by
  `agency_id` if needed.
- **Downloaded 2026-12-20** to `data/raw/trailways/trailways_gtfs.zip`
  (feed version `20261216-0930`, SHA-256 `90bcc229…5c866e94`). Response
  headers are saved next to it in `headers.txt`. When we set up git, `data/raw/`
  should be ignored: the zip is too big to commit and can be re-downloaded.

### What's in the Trailways feed

- **Size:** 229 MB, but `shapes.txt` alone is 229 MB. The schedule itself
  (everything else) is under 200 KB. `shapes.txt` was skipped at first and
  loaded later for the maps (2.9 million points; the database grows from
  0.3 MB to 259 MB).
- **Small and manageable:** 122 stops, 152 routes, 154 trips, 1,791 stop
  times. Stops are mostly in New York (115), plus a few in New Jersey,
  Ontario and Quebec.
- **One agency:** `agency.txt` lists only Adirondack Trailways (`ADT`). The
  brands show up as route code prefixes instead: `A` (62 routes), `P` (60)
  and `N` (30), presumably Adirondack, Pine Hill and New York Trailways.
- **A "route" is one scheduled run, not a line.** Each route (e.g.
  `ADT_A104`, "New York (Port Authority Bus Terminal) -> Oneonta") has about
  one trip. So we really do have to build lines ourselves by grouping trips
  by their stop patterns.
- **Two schedule periods:** most service is defined as 2026-10-01 to
  2027-01-05 and then 2027-01-06 to 2027-07-01, with separate routes and
  trips for each (the older ones often have a `_D` suffix). We'll need to
  pick a period or handle the change. A few short holiday periods exist too.
- **Pickup and drop-off rules:** `stop_times.txt` has `pickup_type` and
  `drop_off_type` (e.g. a stop that's drop-off only). The strip should show
  this.
- **Extra non-standard files:** `ticketing_deep_links.txt` and
  `ticketing_identifiers.txt`, which might give us links to buy tickets for a
  trip.
- Rejected: a standalone New York Trailways feed on 511NY's S3 bucket, last
  updated in 2021 (stale).
- Backup option: a research dataset combining 72 US intercity operators into
  one GTFS feed (GitHub `UTEL-UIUC/intercity-bus-gtfs`). Check its license
  and freshness before using it.

## Core design: the line strip

![Line strip mockup](docs/mockups/line-strip.png)

*Mockup from 2026-12-20 ([source HTML](docs/mockups/line-strip.html)). The
stops are real; line codes, times and badges are placeholders. The badges
predate the "Transfers: honest, not promised" decision below; real ones will
read "Other lines in [town]" with stop distance and operator.*

Each line gets its own screen (and its own PDF page):

- **Header:** a short line code and color (e.g. `P2`), the endpoints, the
  operator, and trips per week.
- **Service:** which days it runs, and when the next bus is.
- **The strip:** a vertical colored bar with one dot per stop, in order,
  with times. Endpoints are larger dots.
- **Direction:** one direction at a time, with a way to flip it.
- **Partial service:** stops that only some trips serve get a marker, like
  "some trips only" or "Fri/Sun only".
- **Other lines here:** badges at a stop listing other lines that serve the
  same town. Tapping one opens that line, scrolled to the same town. See
  below for how these are worded.

Ways in:

- **Town index:** search a town, see every line through it.
- **Line list:** all lines, grouped by region or operator.

### Defining lines

GTFS routes aren't clean "lines". Operators name them by endpoints (for
example "New York → Toronto", "Binghamton → Rochester" and "New York →
Binghamton" share long stretches), and trips within a route can skip stops.
The approach:

1. Group trips by their exact sequence of stops (a **trip pattern**).
2. Map patterns to **lines** we name ourselves, with short codes and colors.
   This mapping lives in a small hand-edited table in SQLite.
3. A line's strip shows the union of its patterns' stops, with markers on
   stops that not every trip serves.

### How the first version decides things

From building Oneonta → Kingston (2026-12-20):

- **Line = `route_long_name`** (e.g. "Oneonta -> Kingston"). On 2027-01-15,
  76 trips had 60 distinct stop sequences, so grouping by exact sequence
  would give near-duplicate lines.
- **Stop order:** start from the trip with the most stops, then insert any
  stop another trip adds right after the stop before it.
- **Timetable:** one column per trip, sorted by departure, headed with the
  trip number and its days ("Mon–Sat"). "—" where a trip skips a stop.
  Departure times, except arrival time at the last stop.
- **Notes:** "Some trips only" when not every trip stops there; "Drop-off
  only" / "Pickup only" for stops in between where every trip has that rule.
- **"Also from here":** destinations of other lines you can board at the same
  stop, as town names (parentheses dropped, so "New York (Port Authority…)"
  and "New York (Hudson Yards…)" become "New York"), **leaving out every town
  this line itself serves**. Showing every other line was unreadable (19 at
  Kingston).
- **Shared road:** places that show up as "also" at more than half the stops
  are buses sharing this road. They're said once above the strip ("Buses to
  New York and Utica also stop at most stops along this road") instead of at
  every stop.
- **Different roads, same endpoints:** some route names cover trips that
  take different roads (New York → Oneonta via Windham or via Allaben;
  Syracuse → Albany local or express). Trips sharing less than half the
  shorter trip's stops become separate lines, named "via" the middle stop
  only that group makes. That picks small hamlets sometimes ("via Allaben"
  rather than "via Phoenicia"); a hand-edited override table could fix the
  names later. On 2027-01-15 this gives **46 lines** from 44 route names.
- **Wide timetables:** the strip and stop names stay in place (CSS
  `position: sticky`) while trip columns scroll sideways. Kingston → New York
  has 9 trips.

### Town pages

Built 2026-12-20. The town is the second way into the network, next to the
line list:

- **Town list** (`site/towns.html`; the home page `site/index.html` since
  2026-12-21): every town, alphabetically, with how
  many lines you can board there. A filter box hides towns that don't match
  what's typed. This is the site's first JavaScript: about ten lines,
  inline in the page.
- **Town page** (`site/towns/<town>.html`): for each stop in the town, every
  line you can board there (pickup allowed, not the end of the line), with
  its departure times from that stop and their days. Each line links to its
  page, scrolled to that stop and highlighted.
- **Several stops in one town** (e.g. New York: Port Authority and Hudson
  Yards; Albany: the Trailways terminal, SUNY and the airport) are listed
  separately, each with its straight-line distance to the others ("1.0 km
  from New York (Port Authority Bus Terminal)"). That's the honest version
  of transfer information: it doesn't promise a connection.
- **Line pages link back:** each stop name on a line page links to its town
  page.
- **Small rough edge:** two trips at the same time on different days show
  as two entries (e.g. "11:25a Fri" and "11:25a Mon–Thu, Sat, Sun"). They
  could be merged into one.
- **Browser caching:** browsers cache `style.css`, so after changing it an
  old copy could keep showing. The PWA's versioned cache (below) solves this.

Added 2026-12-21, after looking back at an earlier offline Amtrak iPhone
app (Swift, Jan 2023), whose best idea was "departures from this station
on this date":

- **"Departures on [date]"** at the top of each town page: every bus
  leaving the town that day, in time order, with a date picker that starts
  on today (or the nearest day the timetable covers, with a note saying
  so). Python writes every departure of the week with its trip's service
  days and dates as `data-*` attributes; `web/town.js` (about 100 lines,
  commented) shows only the ones running on the chosen date and sorts them.
  - **After midnight:** a GTFS time like `24:45` belongs to the trip's
    service day, so the bus actually leaves the *next* morning. The script
    checks the previous day's service for those, as the Amtrak app did.
    So on the first day of the timetable (Jan 6) the 12:45a bus is absent:
    its trip would have started Jan 5.
  - **Today:** buses that have already left are greyed out.
  - **Without JavaScript** the section stays hidden and the weekly list
    below ("Every week, by line") still works.
  - **Checked** against SQL: Kingston on Saturday Jan 16, 2027 has 23
    departures on the page and in a direct query.
- **Schedule period fixed:** the period shown is now from the latest trip
  start date to the earliest end date (Jan 6 – Jul 1, 2027). Before, it
  used the earliest start date, Jan 5, when only one trip started that day.
- **Town map:** first a dots-only map of towns; replaced the same day by
  the network maps below.

### Network maps

Added 2026-12-21. Code: `scripts/network_map.py` (drawing, in Python) and
`web/map.js` (zooming, in the browser).

- **Where:** the town list shows the whole network. Each town page shows
  "Where you can go without changing buses": the lines and towns reachable
  on one bus from there in green, the rest in grey.
- **Lines follow the roads.** Each line between two towns is the piece of
  one trip's shape between those two stops. `stop_times` says how far along
  the shape each stop is (`shape_dist_traveled`, km), so the piece is "the
  shape's points between those two distances": one SQL query. The points
  (one every ~17 m) are thinned with the Douglas-Peucker method.
  - **Thickness** grows with the square root of trips per week. Lines on
    the same road are drawn on top of each other, so it shows each line's
    own trips, not the total on the road.
- **Background:** Natural Earth (public domain) state/province and lake
  outlines, cut to the map's rectangle (Sutherland-Hodgman clipping). It's
  one shared file, `map-base.svg`, pulled into every map with `<use>`, so
  it's downloaded and cached once.
- **Zooming** (up to 8x): `map.js` changes the SVG's viewBox. Lines keep
  their thickness (`vector-effect: non-scaling-stroke`); dot sizes and font
  sizes are divided by the zoom so they stay the same on screen. Buttons,
  double-tap, two-finger pinch and trackpad pinch; drag to move when zoomed.
- **Names by zoom level:** Python decides in advance at which zoom (1x, 2x,
  4x or 8x) each name has room without overlapping another name or covering
  a dot; `map.js` only shows or hides them. At 1x only hand-picked cities
  (`CITIES` in `network_map.py`) are named. 12 hamlets never get a name
  (too close to a neighbor), but show it on hover.
- **Costs:** the site grew from 2.3 MB to 6.2 MB (each town page draws all
  109 towns), all cached for offline use. Not checked on iPhone Safari:
  `<use>` of an external file and the pinch handling should work there but
  are untested.

### The PWA (installable, offline)

Built 2026-12-20. Four pieces:

- **`web/manifest.webmanifest`:** the app's name ("NY Buses" on the home
  screen), icon, colors, and that it opens full-screen like an app.
- **Icons (`web/icons/`):** `icon.svg` is the source, a white line strip
  with three stops on green (our own, not an operator's brand). The PNGs
  (512, 192 and 180 for Apple) were made from it with macOS Quick Look and
  `sips`:
  `qlmanage -t -s 512 -o <tmp> web/icons/icon.svg`, then
  `sips -z 192 192 …` / `sips -z 180 180 …`.
- **`web/sw.js`, the service worker:** on install it downloads **every file
  of the site** into a cache (the whole site is under 1 MB: 164 files), then
  answers every request from that cache. So after one visit, the whole site
  works offline, not just pages you've already opened.
- **Versioning:** `build_site.py` fills in `sw.js` with the file list and a
  version: a SHA-256 fingerprint of every file. Any change means a new
  version, so the browser installs it and deletes the old cache. Rebuilding
  without changes gives the same version.
  - Catch: pages come from the cache first, so an update shows on the
    **second** visit after it's published.
- **Every page** shares one `<head>` (`page()` in `build_site.py`) with the
  manifest link, icons, theme color, and the few lines that register the
  service worker.

Tested in the browser: the service worker installed and cached all 164 files;
with the web server **stopped**, unvisited town and line pages still loaded
fully styled; after a rebuild, the old cache was replaced and the change
showed on the next load.

**To install on a phone, the site has to be served over HTTPS** (service
workers only run on HTTPS or on the computer itself, `localhost`). Opening it
from this Mac over the local network (`http://192.168…`) shows the pages but
won't install or work offline. The next step is hosting it, e.g. GitHub
Pages, which is HTTPS and free.

### Stops vs. towns

The strip shows stops as the operator names them. For "also from here" and
the town pages we group stops into **towns** by name: drop anything in
parentheses, so "Oneonta (SUNY)" belongs to Oneonta. It mostly works; a few
odd results ("Albany - Rensselaer (Amtrak)" becomes its own town, "Middletown
(Exit 122)" keeps the exit) could be fixed with a hand-made mapping later.

## Transfers: honest, not promised

Two buses serving the same town doesn't mean you can transfer between them:

- **The stops may be in different places.** Two operators can use stops
  across town from each other. There's rarely a "union station" for buses.
- **The timing may not work.** The other bus may have already left, or not
  run that day.
- **Tickets may be separate.** Different operators usually mean separate
  tickets.

So we **don't present them as transfers** and don't build connection logic.
Instead the strip shows "Other lines in [town]", with facts we can take
straight from the data:

- **Same stop, or a different stop and how far away.** Computed from the
  stops' latitude and longitude, e.g. "Same stop" or "Different stop, 1.2 km
  away".
- **The operator.** If it's a different operator, note that tickets are
  likely separate.
- A standing note: **connections aren't guaranteed; check times and where
  each bus stops.**

Checking whether a connection actually works (timing, days) is a possible
later feature, not part of the first versions.

## Architecture

```
GTFS feed ──► Python loads it into SQLite ──► SQL builds lines, stops, towns, timetables ──► export lines.json
                                                                                                   │
                                          ┌────────────────────────────────────────────────────────┤
                                          ▼                                                        ▼
                               Web app (HTML + CSS + minimal JS)                         PDF line book (Python)
```

| Step | Tool | Why |
|------|------|-----|
| Load GTFS | Python → SQLite | GTFS is already tables, so SQLite is a natural home. |
| Build lines, towns, timetables | SQL, plus a few hand-edited tables (line names/colors, stop→town) | Readable, testable queries; plays to existing skills. |
| Export | Python → JSON | One small file the web app loads. |
| Web app | Plain HTML + CSS + minimal JavaScript, as a static PWA | The line strip is mostly CSS. No map libraries. Works offline after the first visit and installs to the phone's home screen. Static hosting (e.g. GitHub Pages), no server. |
| PDF line book | Python (e.g. write HTML/SVG, convert to PDF) | One page per line, for printing or saving to the phone. |

## Milestones

1. ~~**Download the Trailways feed** and confirm what's in it.~~ Done
   2026-12-20.
2. **Load it into SQLite** and explore it with SQL. No app yet, just learning
   the data. *Loader done 2026-12-20; exploring in progress.*
3. **Find the trip patterns** and define the first lines (codes, colors).
4. **Generate one line's strip** as a static HTML page from the data. This is
   the first real result, matching the mockup. *Done 2026-12-20 for Oneonta →
   Kingston.*
5. **All lines, plus town index and line list.** *Done 2026-12-20: line
   list (`site/index.html`), town list (`site/towns.html`) and 109 town
   pages. On 2026-12-21 the town list (with the network map) became the
   home page, `index.html`; the line list moved to `lines.html`, and
   `towns.html` now just redirects home.*
6. **"Other lines here" badges,** with same-stop/distance and operator facts.
7. **Make it a PWA** (manifest, icon, service worker) and install it on a
   phone. *PWA done and tested offline 2026-12-20; installing on a phone
   needs HTTPS hosting first.*
8. **PDF line book.** *Not built.*
9. *(Later)* Day-trip feature; checking connections; more operators. *Not
   built; see Status.*

## How to rebuild the data

```bash
# 1. Download the feed (about 229 MB) into data/raw/trailways/
mkdir -p data/raw/trailways
curl -fL -o data/raw/trailways/trailways_gtfs.zip https://cmscdn.trailways.com/gtfs/trailways_gtfs.zip

# 2. Load it into SQLite (rebuilds data/trailways.sqlite from scratch)
python3 scripts/load_gtfs.py data/raw/trailways/trailways_gtfs.zip data/trailways.sqlite

# 3. Explore
sqlite3 -header -column data/trailways.sqlite < queries/explore.sql

# 4. Generate all line pages and the index into site/ (--date picks the
#    schedule period; add --line "Oneonta -> Kingston" to build just one)
python3 scripts/build_site.py data/trailways.sqlite --date 20270115

# 5. View them (http://127.0.0.1:8000/)
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

- `scripts/schema.sql`: one table per GTFS file, with comments on each column.
- `scripts/load_gtfs.py`: reads the CSVs straight from the zip and inserts
  them. Standard library only. Foreign keys are checked, so broken links
  between tables stop the load.
- `queries/`: SQL for exploring the data, plus the three queries the
  generator uses: `line_trips.sql`, `line_stop_times.sql` and
  `lines_at_stop.sql`. Each takes a `:date` parameter and can be run on its
  own in `sqlite3`.
- `scripts/build_site.py`: runs those queries, assembles each line in
  Python, and writes HTML with f-strings. Standard library only.
- `web/`: hand-written files copied into `site/`: `style.css`,
  `manifest.webmanifest`, `icons/`, and `sw.js` (filled in with the file
  list and version).
- `site/`: generated output (not committed).

## Working practices

- Use git from the start, with one small commit per concept, so the history
  shows what each change added.
- Each milestone ends with something we can look at and check (a query
  result, a JSON file, a page, a PDF).

## Open questions

- How are trip patterns grouped into lines, and how are lines named and
  colored?
- Do we need a hand-made stop → town mapping for the few names the
  parentheses rule gets wrong?
- How should partial service (stops only some trips serve) be shown?
- Do Trailways' brands share tickets? If so, the "separate tickets" note
  shouldn't appear between them.
- How often should the data be refreshed, and how do we notice when a feed
  changes?
