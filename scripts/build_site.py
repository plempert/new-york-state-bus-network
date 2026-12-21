"""Generate line-strip pages (HTML) from the SQLite database.

Usage:
    python3 scripts/build_site.py data/trailways.sqlite --date 20270115 --line "Oneonta -> Kingston"

    --date  picks the schedule period (YYYYMMDD): trips whose calendar covers
            that date are used.
    --line  which line to build (a route_long_name). Can be given more than once.
    --out   output folder (default: site)

Output:
    site/style.css                         copied from web/style.css
    site/index.html                        all lines, grouped by brand
    site/lines/oneonta-to-kingston.html    one page per line
    site/towns.html                        all towns, with a filter box
    site/towns/margaretville.html          one page per town: buses you can board there
    site/manifest.webmanifest, site/icons/ copied from web/ (makes it installable)
    site/sw.js                             service worker, from web/sw.js plus the
                                           list of every file (makes it work offline)

How it works:
1. Run three small queries from queries/ (each one is readable on its own).
2. For each line, assemble a "line" dict in Python: the ordered stops, the
   trips with their times, notes, and other destinations from each stop.
3. Turn that dict into HTML with f-strings. Every piece of text from the
   data goes through html.escape().

Only the Python standard library is used.
"""

import argparse
import hashlib
import html
import json
import math
import re
import shutil
import sqlite3
from datetime import date
from pathlib import Path

PROJECT = Path(__file__).parent.parent
QUERIES = PROJECT / "queries"
WEB = PROJECT / "web"              # hand-written files: CSS, manifest, icons, sw.js
CSS_FILE = WEB / "style.css"

# Trailways brands, from the letter in route_short_name ('Trailways ADT P775' -> 'P').
# The feed lists only one agency, so this mapping is our assumption, based on
# the brand names Trailways uses. Check it against trailways.com.
BRANDS = {
    "A": "Adirondack Trailways",
    "P": "Pine Hill Trailways",
    "N": "New York Trailways",
}

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAY_COLUMNS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


# ---------------------------------------------------------------- queries

def run_query(db, filename, params):
    """Run a .sql file from queries/ and return its rows as dicts."""
    sql = (QUERIES / filename).read_text()
    return [dict(row) for row in db.execute(sql, params)]


# ---------------------------------------------------------------- formatting helpers

def format_days(flags):
    """[1,1,1,1,1,1,0] -> 'Mon–Sat'.  [1,0,0,1,1,1,1] -> 'Mon, Thu–Sun'.

    Consecutive days are joined into a range; separate runs are listed
    with commas.
    """
    if all(flags):
        return "Daily"
    parts = []
    i = 0
    while i < 7:
        if not flags[i]:
            i += 1
            continue
        start = i
        while i + 1 < 7 and flags[i + 1]:
            i += 1
        if i - start >= 2:
            parts.append(f"{DAY_NAMES[start]}–{DAY_NAMES[i]}")
        elif i - start == 1:
            parts.append(f"{DAY_NAMES[start]}, {DAY_NAMES[i]}")
        else:
            parts.append(DAY_NAMES[start])
        i += 1
    return ", ".join(parts)


def format_time(gtfs_time):
    """'14:05:00' -> ('2:05p', False).  '25:30:00' -> ('1:30a', True).

    GTFS times can go past 24:00 for trips that run after midnight; the
    second value says whether the time is on the next day.
    """
    hours, minutes, _ = (int(part) for part in gtfs_time.split(":"))
    next_day = hours >= 24
    hours = hours % 24
    suffix = "a" if hours < 12 else "p"
    hours12 = hours % 12 or 12
    return f"{hours12}:{minutes:02d}{suffix}", next_day


def plural(n, word):
    """plural(1, 'trip') -> '1 trip'.  plural(3, 'trip') -> '3 trips'."""
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def format_date(yyyymmdd):
    """'20270106' -> 'Jan 6, 2027'."""
    d = date(int(yyyymmdd[:4]), int(yyyymmdd[4:6]), int(yyyymmdd[6:]))
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def town_name(stop_name):
    """'New York (Port Authority Bus Terminal)' -> 'New York'.

    Drops anything in parentheses. Good enough to group variants like
    'Oneonta' and 'Oneonta (SUNY)' for the "also from here" list.
    """
    return re.sub(r"\s*\(.*?\)", "", stop_name).strip()


def destination_of(line_name):
    """'Oneonta -> Kingston' -> 'Kingston'."""
    return town_name(line_name.split(" -> ")[-1])


def slugify(text):
    """'Oneonta -> Kingston' -> 'oneonta-to-kingston' (used for file names)."""
    text = text.lower().replace("->", " to ")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


# ---------------------------------------------------------------- assembling a line

def merge_stop_orders(sequences):
    """Merge several trips' stop lists into one ordered list.

    Trips on a line mostly share stops, but some skip a stop or add one
    (e.g. one trip also stops at 'Delhi (SUNY)'). We start from the longest
    trip, then insert any stop it's missing right after the stop that came
    before it in the trip that has it.
    """
    sequences = sorted(sequences, key=len, reverse=True)
    merged = list(sequences[0])
    for seq in sequences[1:]:
        for i, stop_id in enumerate(seq):
            if stop_id in merged:
                continue
            if i == 0:
                merged.insert(0, stop_id)
            else:
                merged.insert(merged.index(seq[i - 1]) + 1, stop_id)
    return merged


def split_by_road(trip_rows, stop_rows):
    """Split one route_long_name's trips into groups that follow the same road.

    Some routes have trips with the same endpoints but different roads, e.g.
    New York -> Oneonta via Hunter or via Margaretville. Two trips belong
    together if they share at least half the stops of the shorter one.

    Returns a list of (trip_rows, via) pairs. 'via' is None when there's only
    one group; otherwise it's a town only that group passes through, to tell
    the groups apart.
    """
    stops_of = {
        t["trip_id"]: [r["stop_id"] for r in stop_rows if r["trip_id"] == t["trip_id"]]
        for t in trip_rows
    }
    # Longest trips first, so each group starts from its fullest trip.
    ordered = sorted(trip_rows, key=lambda t: len(stops_of[t["trip_id"]]), reverse=True)

    groups = []   # each: {"trips": [...], "stops": set of stop_ids}
    for t in ordered:
        mine = set(stops_of[t["trip_id"]])
        for group in groups:
            if len(mine & group["stops"]) >= len(mine) / 2:
                group["trips"].append(t)
                group["stops"] |= mine
                break
        else:
            groups.append({"trips": [t], "stops": mine})

    if len(groups) == 1:
        return [(groups[0]["trips"], None)]

    names = {r["stop_id"]: r["stop_name"] for r in stop_rows}
    result = []
    for group in groups:
        others = set().union(*(g["stops"] for g in groups if g is not group))
        # Stops only this group makes, in order along its longest trip.
        unique = [s for s in stops_of[group["trips"][0]["trip_id"]] if s not in others]
        via = town_name(names[unique[len(unique) // 2]]) if unique else None
        result.append((group["trips"], via))
    return result


def build_line(line_name, trip_rows, stop_rows, lines_at_stop, via=None):
    """Collect everything one line page needs into a plain dict."""

    # --- trips, sorted by departure time from their first stop
    trips = []
    for t in trip_rows:
        rows = [r for r in stop_rows if r["trip_id"] == t["trip_id"]]
        flags = [t[day] for day in DAY_COLUMNS]
        trips.append({
            "trip_id": t["trip_id"],
            "number": t["route_short_name"].split()[-1],   # 'Trailways ADT P775' -> 'P775'
            "days": format_days(flags),
            "trips_per_week": sum(flags),
            # The raw service days and dates, for pages that pick a date:
            # "1111110" is Mon..Sun, so this trip runs every day but Sunday.
            "day_flags": "".join(str(f) for f in flags),
            "start_date": t["start_date"],
            "end_date": t["end_date"],
            "stops": {r["stop_id"]: r for r in rows},
            "order": [r["stop_id"] for r in rows],
            "first_departure": rows[0]["departure_time"],
        })
    trips.sort(key=lambda trip: trip["first_departure"])

    # --- the line's stops, in order
    stop_ids = merge_stop_orders([trip["order"] for trip in trips])

    # Every town this line serves. "Also from here" only lists places
    # outside this set: places this line doesn't take you.
    line_towns = {
        town_name(r["stop_name"]) for trip in trips for r in trip["stops"].values()
    }

    stops = []
    for position, stop_id in enumerate(stop_ids):
        is_first = position == 0
        is_last = position == len(stop_ids) - 1
        serving = [trip["stops"][stop_id] for trip in trips if stop_id in trip["stops"]]

        notes = []
        if len(serving) < len(trips):
            notes.append("Some trips only")
        # Boarding rules are normal at the ends (you board at the start,
        # get off at the end), so only mention them for stops in between.
        if not is_first and not is_last:
            if all(r["no_pickup"] for r in serving):
                notes.append("Drop-off only")
            elif all(r["no_drop_off"] for r in serving):
                notes.append("Pickup only")

        # Times: one per trip (None if that trip skips this stop).
        # Show the departure time, except at the last stop: the arrival time.
        times = []
        for trip in trips:
            r = trip["stops"].get(stop_id)
            if r is None:
                times.append(None)
            else:
                times.append(format_time(r["arrival_time"] if is_last else r["departure_time"]))

        # Other places you can ride to directly from this stop, that this
        # line doesn't go to itself.
        also = {
            destination_of(other)
            for other in lines_at_stop.get(stop_id, [])
            if other != line_name
        } - line_towns

        # Trips you can board here, for the town pages: the trip stops here,
        # allows pickup, and this isn't the end of the line.
        boardings = []
        if not is_last:
            for trip in trips:
                r = trip["stops"].get(stop_id)
                if r is not None and not r["no_pickup"]:
                    boardings.append({"trip": trip, "departure_time": r["departure_time"]})

        stops.append({
            "stop_id": stop_id,
            "name": serving[0]["stop_name"],
            "town": town_name(serving[0]["stop_name"]),
            "lat": serving[0]["stop_lat"],
            "lon": serving[0]["stop_lon"],
            "notes": notes,
            "times": times,
            "also": also,
            "boardings": boardings,
        })

    # Places that other buses go to from most of this line's stops: these
    # buses share the road with this line. Say that once, above the strip,
    # instead of repeating it at every stop.
    counts = {}
    for stop in stops:
        for place in stop["also"]:
            counts[place] = counts.get(place, 0) + 1
    shared_road = sorted(place for place, n in counts.items() if n > len(stops) / 2)
    for stop in stops:
        stop["also"] = sorted(stop["also"] - set(shared_road))

    first = trip_rows[0]
    brand_letter = trips[0]["number"][0]
    origin, destination = line_name.split(" -> ")
    return {
        "name": line_name,
        "origin": origin,
        "destination": destination,
        "via": via,
        "slug": slugify(line_name + (f" via {via}" if via else "")),
        "brand_letter": brand_letter,
        "brand": BRANDS.get(brand_letter, "Trailways"),
        "color": "#" + (first["route_color"] or "555555"),
        "text_color": "#" + (first["route_text_color"] or "FFFFFF"),
        "trips_per_week": sum(trip["trips_per_week"] for trip in trips),
        "valid_from": min(t["start_date"] for t in trip_rows),
        "valid_to": max(t["end_date"] for t in trip_rows),
        "trips": trips,
        "stops": stops,
        "shared_road": shared_road,
    }


def distance_km(lat1, lon1, lat2, lon2):
    """Straight-line distance between two points on Earth, in km.

    The haversine formula: https://en.wikipedia.org/wiki/Haversine_formula
    """
    r = 6371  # Earth's radius in km
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def build_towns(lines):
    """Regroup the lines by town, for the town pages.

    Returns {town name: {"name", "slug", "stops": {stop_id: stop}}}, where each
    stop has its name, position, and "departures": one entry per trip you
    can board there, with the line it belongs to.
    """
    towns = {}
    for line in lines:
        for stop in line["stops"]:
            town = towns.setdefault(stop["town"], {
                "name": stop["town"],
                "slug": slugify(stop["town"]),
                "stops": {},
            })
            s = town["stops"].setdefault(stop["stop_id"], {
                "stop_id": stop["stop_id"],
                "name": stop["name"],
                "lat": stop["lat"],
                "lon": stop["lon"],
                "departures": [],
            })
            for b in stop["boardings"]:
                s["departures"].append({
                    "line": line,
                    "trip": b["trip"],
                    "departure_time": b["departure_time"],
                })

    for town in towns.values():
        lines_here = {d["line"]["slug"] for s in town["stops"].values() for d in s["departures"]}
        town["line_count"] = len(lines_here)
    return towns


# ---------------------------------------------------------------- HTML

def validity(feed):
    """'Schedule valid Jan 6, 2027 – Jul 1, 2027' for the period the pages show."""
    return f"Schedule valid {format_date(feed['valid_from'])} – {format_date(feed['valid_to'])}"


def data_note(feed):
    """The footer line every page ends with: where the data is from, and until when it holds.

    The project is no longer developed, so an old copy must say plainly that it's old.
    """
    e = html.escape
    return (f"{e(validity(feed))}; after that, these times are out of date. "
            f"Holiday changes aren't shown: check with Trailways before you travel.<br>"
            f"Data: Trailways GTFS feed, version {e(feed['version'])}. "
            f"An unofficial guide, not affiliated with Trailways.")


def page(title, body, root, card_style=""):
    """Wrap a page body in the HTML every page shares.

    root is the path from this page back to the site's top folder:
    "" for site/index.html, "../" for site/lines/... and site/towns/...

    Besides the usual <head>, this is where the PWA pieces go:
    - the manifest (app name, icon, colors) so the site can be installed;
    - icons and theme color for phones (Apple devices read their own tags);
    - a few lines of JavaScript that register the service worker (sw.js),
      which keeps a copy of the whole site for offline use.
    """
    style = f' style="{html.escape(card_style)}"' if card_style else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<link rel="stylesheet" href="{root}style.css">
<link rel="manifest" href="{root}manifest.webmanifest">
<link rel="icon" href="{root}icons/icon-192.png">
<link rel="apple-touch-icon" href="{root}icons/apple-touch-icon.png">
<meta name="theme-color" content="#0F6E56">
<meta name="apple-mobile-web-app-title" content="NY Buses">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
</head>
<body>
<div class="line-page"{style}>
{body}
</div>
<script>
  // Register the service worker, if this browser supports them.
  if ("serviceWorker" in navigator) {{
    navigator.serviceWorker.register("{root}sw.js");
  }}
</script>
</body>
</html>
"""


def render_line(line, feed):
    """Turn a line dict into a complete HTML page."""
    e = html.escape
    title = f'{line["origin"]} → {line["destination"]}'
    via = f' via {line["via"]}' if line["via"] else ""

    # Header row of the table: one column per trip.
    trip_headers = "".join(
        f'<th>{e(trip["number"])}<br>{e(trip["days"])}</th>' for trip in line["trips"]
    )

    shared = ""
    if line["shared_road"]:
        places = line["shared_road"]
        listed = places[0] if len(places) == 1 else ", ".join(places[:-1]) + " and " + places[-1]
        shared = (f'<div class="shared-road">Buses to {e(listed)} also stop at most '
                  f"stops along this road.</div>")

    rows = []
    last_index = len(line["stops"]) - 1
    for i, stop in enumerate(line["stops"]):
        row_class = "first" if i == 0 else "last" if i == last_index else ""

        notes = "".join(f'<span class="note">{e(n)}</span>' for n in stop["notes"])
        also = ""
        if stop["also"]:
            also = ('<div class="also"><span class="also-label">Also from here: </span>'
                    + e(" · ".join(stop["also"])) + "</div>")

        cells = []
        for t in stop["times"]:
            if t is None:
                cells.append('<td class="time none">—</td>')
            else:
                text, next_day = t
                mark = '<span class="next-day">+1</span>' if next_day else ""
                cells.append(f'<td class="time">{e(text)}{mark}</td>')

        # The row's id lets town pages link straight to this stop on the line.
        # The stop name links to its town page: every line you can take from there.
        town_link = f'../towns/{slugify(stop["town"])}.html'
        rows.append(
            f'<tr class="{row_class}" id="stop-{e(stop["stop_id"])}">'
            f'<td class="bar"><span class="dot"></span></td>'
            f'<td class="stop"><a class="stop-name" href="{e(town_link)}">{e(stop["name"])}</a>{notes}{also}</td>'
            f'{"".join(cells)}'
            f"</tr>"
        )

    body = f"""
  <a class="back" href="../index.html">← All lines</a>

  <div class="header">
    <div class="brand-badge" style="background: {e(line["color"])}; color: {e(line["text_color"])}">{e(line["brand_letter"])}</div>
    <div>
      <div class="title">{e(title)}</div>
      {f'<div class="via">{e(via.strip())}</div>' if via else ""}
      <div class="subtitle">{e(line["brand"])} · {plural(line["trips_per_week"], "trip")} a week</div>
    </div>
  </div>

  <div class="chips">
    <span class="chip">Schedule {e(format_date(line["valid_from"]))} – {e(format_date(line["valid_to"]))}</span>
  </div>

  {shared}

  <div class="timetable-scroll">
    <table class="strip">
      <thead><tr><th></th><th></th>{trip_headers}</tr></thead>
      <tbody>
        {"".join(rows)}
      </tbody>
    </table>
  </div>

  <div class="footer">
    "Also from here" lists places other Trailways lines go from the same stop.
    Connections aren't guaranteed: check times, and buy tickets for each bus.<br>
    {data_note(feed)}
  </div>"""
    return page(title + via, body, "../", card_style=f'--line-color: {line["color"]}')


def minutes_of(gtfs_time):
    """'14:05:00' -> 845, minutes since the start of the service day.

    Past-midnight times stay above 1440 ('25:30:00' -> 1530), so the page's
    JavaScript can tell that the bus leaves the day after its trip started.
    """
    hours, minutes, _ = (int(part) for part in gtfs_time.split(":"))
    return hours * 60 + minutes


def render_day_departures(town, stops, feed):
    """The "Departures on [date]" list at the top of a town page.

    Python writes every departure of the week, in any order. Each item
    carries its trip's service days and dates as data-* attributes,
    and town.js shows only those running on the chosen date, in time order.
    The section starts hidden, so without JavaScript the page shows only the
    weekly list below it.
    """
    e = html.escape
    several_stops = len(stops) > 1
    items = []
    for stop in stops:
        for d in stop["departures"]:
            line, trip = d["line"], d["trip"]
            via = f' via {line["via"]}' if line["via"] else ""
            where = f' · from {e(stop["name"])}' if several_stops else ""
            items.append(
                f'<li data-days="{e(trip["day_flags"])}" data-from="{e(trip["start_date"])}" '
                f'data-to="{e(trip["end_date"])}" data-min="{minutes_of(d["departure_time"])}">'
                f'<a href="../lines/{e(line["slug"])}.html#stop-{e(stop["stop_id"])}">'
                f'<span class="day-time">{e(format_time(d["departure_time"])[0])}</span>'
                f'<span class="day-what"><span class="line-name">→ {e(line["destination"])}{e(via)}</span>'
                f'<span class="line-meta">{e(trip["number"])} · {e(line["brand"])}{where}</span></span>'
                f"</a></li>"
            )
    if not items:
        return ""
    return f"""
  <section id="day-departures" hidden
           data-from="{e(feed['valid_from'])}" data-to="{e(feed['valid_to'])}"
           data-range="{e(format_date(feed['valid_from']))} – {e(format_date(feed['valid_to']))}">
    <h2 class="day-heading">Departures on <input id="day" type="date"></h2>
    <p id="day-note" class="day-note" hidden></p>
    <ol id="day-list" class="line-list">{"".join(items)}</ol>
  </section>"""


def render_town(town, feed):
    """One town: each of its stops, and the lines and times you can take from there."""
    e = html.escape
    stops = sorted(town["stops"].values(), key=lambda s: s["name"])

    sections = []
    for stop in stops:
        # With several stops in one town, say how far apart they are:
        # you can't assume you can walk from one bus to another.
        distances = ""
        others = [o for o in stops if o is not stop]
        if others:
            parts = [
                f'{distance_km(stop["lat"], stop["lon"], o["lat"], o["lon"]):.1f} km from {e(o["name"])}'
                for o in others
            ]
            distances = f'<div class="distance">{" · ".join(parts)}</div>'

        # Group this stop's departures by line.
        by_line = {}
        for d in stop["departures"]:
            by_line.setdefault(d["line"]["slug"], []).append(d)

        items = []
        for deps in sorted(by_line.values(),
                           key=lambda ds: (ds[0]["line"]["destination"], ds[0]["line"]["slug"])):
            line = deps[0]["line"]
            via = f' via {line["via"]}' if line["via"] else ""
            deps.sort(key=lambda d: d["departure_time"])
            times = "".join(
                f'<span class="dep">{e(format_time(d["departure_time"])[0])} '
                f'<span class="dep-days">{e(d["trip"]["days"])}</span></span>'
                for d in deps
            )
            items.append(
                f'<li><a href="../lines/{e(line["slug"])}.html#stop-{e(stop["stop_id"])}">'
                f'<span class="line-name">→ {e(line["destination"])}{e(via)}</span>'
                f'<span class="line-meta">{e(line["brand"])} · from {e(line["origin"])}</span>'
                f"</a>"
                f'<div class="deps">{times}</div></li>'
            )

        if items:
            content = f'<ul class="line-list">{"".join(items)}</ul>'
        else:
            content = '<p class="intro">No buses leave from this stop (drop-off only).</p>'
        sections.append(f"<h2>{e(stop['name'])}</h2>{distances}{content}")

    body = f"""
  <a class="back" href="../towns.html">← All towns</a>
  <h1>{e(town["name"])}</h1>
  <p class="intro">Buses you can board here, and when they leave.</p>
  <div class="chips"><span class="chip">{e(validity(feed))}</span></div>
  {render_day_departures(town, stops, feed)}
  <h2 class="week-heading">Every week, by line</h2>
  {"".join(sections)}
  <div class="footer">
    Times are the regular weekly schedule.
    Different lines don't guarantee a connection: check times, where each bus
    stops, and buy tickets for each bus.<br>
    {data_note(feed)}
  </div>
  <script src="../town.js"></script>"""
    return page(town["name"], body, "../")


def render_town_map(towns, width=340, pad=16, labels=12):
    """A small SVG map: one dot per town, placed by latitude and longitude.

    No base map (coastlines, roads), so it needs no map service and works
    offline; the dots alone show where the network reaches. Each dot links
    to its town page. The towns with the most lines get a name label, unless
    it would overlap one already placed.
    """
    e = html.escape

    # A town's position: the average of its stops' positions.
    points = []
    for t in towns.values():
        stops = list(t["stops"].values())
        lat = sum(s["lat"] for s in stops) / len(stops)
        lon = sum(s["lon"] for s in stops) / len(stops)
        points.append((t, lat, lon))

    # Projection: longitude -> x, latitude -> y, with longitude shrunk by
    # cos(latitude) so shapes aren't stretched sideways (a degree of longitude
    # is shorter than a degree of latitude this far north).
    lats = [p[1] for p in points]
    lons = [p[2] for p in points]
    shrink = math.cos(math.radians((min(lats) + max(lats)) / 2))
    scale = (width - 2 * pad) / ((max(lons) - min(lons)) * shrink)
    height = round((max(lats) - min(lats)) * scale + 2 * pad)

    def xy(lat, lon):
        return (pad + (lon - min(lons)) * shrink * scale,
                pad + (max(lats) - lat) * scale)

    # Each town gets two links: a bigger transparent circle that makes it easy
    # to tap, and the visible dot. All the tap circles are drawn first and all
    # the dots on top, so where towns crowd together, tapping a dot always
    # opens that town, not a neighbor whose tap circle reaches over it.
    hits, dots, placed, label_svg = [], [], [], []
    for t, lat, lon in points:
        x, y = xy(lat, lon)
        link = (f'<a href="towns/{e(t["slug"])}.html" data-name="{e(t["name"].lower())}">'
                f'<title>{e(t["name"])}</title>')
        hits.append(f'{link}<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="9"/></a>')
        dots.append(f'{link}<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="3.5"/></a>')

    # Labels, for the busiest towns only (the hubs). Each label goes to the
    # right or the left of its dot, whichever covers fewer other dots, and
    # is skipped if both sides would overlap a label already placed.
    all_xy = [xy(lat, lon) for _, lat, lon in points]

    def overlaps(a, b):
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

    def dots_covered(box):
        return sum(box[0] - 2 < px < box[2] + 2 and box[1] - 2 < py < box[3] + 2
                   for px, py in all_xy)

    hubs = sorted(points, key=lambda p: -p[0]["line_count"])[:labels]
    for t, lat, lon in hubs:
        x, y = xy(lat, lon)
        w = 6 * len(t["name"])                  # rough width of 11px text
        sides = []
        for anchor, left in (("start", x + 6), ("end", x - 6 - w)):
            box = (left, y - 9, left + w, y + 4)
            fits = 0 <= box[0] and box[2] <= width
            if fits and not any(overlaps(box, b) for b in placed):
                sides.append((dots_covered(box), anchor, box))
        if not sides:
            continue
        _, anchor, box = min(sides)
        placed.append(box)
        tx = x + 6 if anchor == "start" else x - 6
        label_svg.append(f'<text x="{tx:.1f}" y="{y + 3.5:.1f}" text-anchor="{anchor}">{e(t["name"])}</text>')

    return (f'<svg id="town-map" class="town-map" viewBox="0 0 {width} {height}" '
            f'aria-label="Map of the {len(points)} towns">'
            f'{"".join(hits)}{"".join(dots)}{"".join(label_svg)}</svg>')


def render_town_list(towns, feed):
    """All towns: a map of them, then an alphabetical list with a filter box."""
    e = html.escape
    items = "".join(
        f'<li data-name="{e(t["name"].lower())}"><a href="towns/{e(t["slug"])}.html">'
        f'<span class="line-name">{e(t["name"])}</span>'
        f'<span class="line-meta">{plural(t["line_count"], "line")}</span></a></li>'
        for t in sorted(towns.values(), key=lambda t: t["name"])
    )
    body = f"""
  <a class="back" href="index.html">← All lines</a>
  <h1>Towns</h1>
  <p class="intro">{len(towns)} towns with Trailways stops. Tap a dot, or find one by name (where towns crowd together, the name is easier).</p>
  {render_town_map(towns)}
  <input id="filter" class="filter" type="search" placeholder="Type a town name" autocomplete="off">
  <ul id="towns" class="line-list">{items}</ul>

  <script>
    // Hide towns whose name doesn't contain what's typed in the box,
    // and fade their dots on the map.
    const input = document.getElementById("filter");
    input.addEventListener("input", () => {{
      const typed = input.value.trim().toLowerCase();
      for (const item of document.querySelectorAll("#towns li")) {{
        item.hidden = !item.dataset.name.includes(typed);
      }}
      for (const dot of document.querySelectorAll("#town-map a")) {{
        dot.classList.toggle("faded", !dot.dataset.name.includes(typed));
      }}
    }});
  </script>
  <div class="footer">{data_note(feed)}</div>"""
    return page("Towns", body, "")


def render_index(lines, feed):
    """The front page: every line, grouped by brand, linking to its page."""
    e = html.escape

    # Group lines by brand, keeping the brands in the order of BRANDS.
    groups = []
    for letter, brand in BRANDS.items():
        brand_lines = [line for line in lines if line["brand_letter"] == letter]
        if brand_lines:
            groups.append((brand, brand_lines))
    others = [line for line in lines if line["brand_letter"] not in BRANDS]
    if others:
        groups.append(("Other", others))

    sections = []
    for brand, brand_lines in groups:
        items = []
        for line in brand_lines:
            via = f' <span class="via">via {e(line["via"])}</span>' if line["via"] else ""
            items.append(
                f'<li><a href="lines/{e(line["slug"])}.html">'
                f'<span class="line-name">{e(line["origin"])} → {e(line["destination"])}{via}</span>'
                f'<span class="line-meta">{plural(line["trips_per_week"], "trip")} a week · '
                f'{plural(len(line["stops"]), "stop")}</span>'
                f"</a></li>"
            )
        sections.append(f"<h2>{e(brand)}</h2><ul class=\"line-list\">{''.join(items)}</ul>")

    body = f"""
  <h1>New York State bus lines</h1>
  <p class="intro">{len(lines)} Trailways lines. Pick one to see its stops and times,
    or <a href="towns.html">find a town</a> to see every bus that leaves from it.</p>
  <div class="chips"><span class="chip">{e(validity(feed))}</span></div>
  {"".join(sections)}
  <div class="footer">Works offline once it has loaded.<br>
    {data_note(feed)}</div>"""
    return page("New York State bus lines", body, "")


# ---------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description="Generate line-strip pages.")
    parser.add_argument("database")
    parser.add_argument("--date", required=True, help="YYYYMMDD; picks the schedule period")
    parser.add_argument("--line", action="append",
                        help="a route_long_name; repeatable. Default: every line")
    parser.add_argument("--out", default="site")
    args = parser.parse_args()

    db = sqlite3.connect(args.database)
    db.row_factory = sqlite3.Row   # rows can be read by column name
    params = {"date": args.date}

    trip_rows = run_query(db, "line_trips.sql", params)
    stop_rows = run_query(db, "line_stop_times.sql", params)

    # stop_id -> list of line names you can board there
    lines_at_stop = {}
    for r in run_query(db, "lines_at_stop.sql", params):
        lines_at_stop.setdefault(r["stop_id"], []).append(r["line_name"])

    # Which feed, and which schedule period the pages show (every page says so).
    # The period is the dates on which ALL the trips shown apply: from the
    # latest start date to the earliest end date. (Using the earliest start
    # instead claimed Jan 5, when only one trip started that day.)
    feed = {
        "version": db.execute("SELECT feed_version FROM feed_info").fetchone()[0],
        "valid_from": max(t["start_date"] for t in trip_rows),
        "valid_to": min(t["end_date"] for t in trip_rows),
    }

    out = Path(args.out)
    # Start lines/ and towns/ fresh, so pages for lines that no longer exist
    # don't linger (and don't get cached for offline use).
    for folder in ("lines", "towns"):
        if (out / folder).exists():
            shutil.rmtree(out / folder)
    (out / "lines").mkdir(parents=True)

    # Hand-written files: styles, app manifest, icons.
    shutil.copy(CSS_FILE, out / "style.css")
    shutil.copy(WEB / "manifest.webmanifest", out / "manifest.webmanifest")
    shutil.copy(WEB / "town.js", out / "town.js")
    shutil.copytree(WEB / "icons", out / "icons", dirs_exist_ok=True)

    line_names = args.line or sorted({t["line_name"] for t in trip_rows})

    lines = []
    for line_name in line_names:
        line_trips = [t for t in trip_rows if t["line_name"] == line_name]
        if not line_trips:
            print(f"No trips for line {line_name!r} on {args.date}; skipped")
            continue
        line_stops = [s for s in stop_rows if s["line_name"] == line_name]

        # Usually one group; more when trips take different roads.
        for group_trips, via in split_by_road(line_trips, line_stops):
            group_ids = {t["trip_id"] for t in group_trips}
            group_stops = [s for s in line_stops if s["trip_id"] in group_ids]

            line = build_line(line_name, group_trips, group_stops, lines_at_stop, via)
            path = out / "lines" / f"{line['slug']}.html"
            path.write_text(render_line(line, feed))
            print(f"Wrote {path}  ({len(line['stops'])} stops, {len(line['trips'])} trips)")
            lines.append(line)

    index_path = out / "index.html"
    index_path.write_text(render_index(lines, feed))
    print(f"Wrote {index_path}  ({len(lines)} lines)")

    towns = build_towns(lines)
    (out / "towns").mkdir(exist_ok=True)
    for town in towns.values():
        (out / "towns" / f"{town['slug']}.html").write_text(render_town(town, feed))
    (out / "towns.html").write_text(render_town_list(towns, feed))
    print(f"Wrote {out / 'towns.html'} and {len(towns)} town pages")

    # Last, the service worker: it needs the list of every file above.
    files, version = write_service_worker(out)
    print(f"Wrote {out / 'sw.js'}  (version {version}, {files} files cached for offline use)")


def write_service_worker(out):
    """Fill in web/sw.js with the site's file list and a version, into site/sw.js.

    The version is a fingerprint (SHA-256) of every file's name and contents.
    If anything changes, the version changes, and phones pick up the new site.
    Returns (number of files, version).
    """
    paths = sorted(
        p for p in out.rglob("*")
        if p.is_file() and p.name != "sw.js" and p.name != ".DS_Store"
    )

    fingerprint = hashlib.sha256()
    for p in paths:
        fingerprint.update(str(p.relative_to(out)).encode())
        fingerprint.update(p.read_bytes())
    version = fingerprint.hexdigest()[:12]

    # "./" is the site's front door (e.g. https://example.com/ny-buses/),
    # which the server answers with index.html.
    urls = ["./"] + ["./" + p.relative_to(out).as_posix() for p in paths]

    template = (WEB / "sw.js").read_text()
    sw = (template
          .replace("__VERSION__", version)
          .replace("__FILES__", json.dumps(urls, indent=2)))
    (out / "sw.js").write_text(sw)
    return len(urls), version


if __name__ == "__main__":
    main()
