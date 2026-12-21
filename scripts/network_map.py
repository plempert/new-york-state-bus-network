"""Maps of the bus network, drawn as SVG by plain Python (no map service).

Used by build_site.py. Two pieces:

- map-base.svg, one shared file: land, water, state and province borders
  (from Natural Earth, public domain) and the whole network in grey. Every
  map pulls it in with <use>, so it's downloaded and cached once.
- A map per page, drawn on top of the base with the same coordinates:
  - the town list: the whole network in color, every town a link;
  - a town page: the lines and towns you can reach from that town without
    changing buses, in color; the other towns in grey.

Line thickness shows trips per week (both directions added up). Each line
between two towns follows the real road: the piece of one trip's shape
(shapes.txt) between those two stops, with its points thinned to what can
be seen.

The maps can be zoomed (web/map.js) up to 8x. Python decides in advance at
which zoom each town's name has room to appear (1x, 2x, 4x or 8x), so the
script only has to show or hide names; it never works out positions itself.
"""

import html
import json
import math

TEAL = "#0F6E56"

ZOOMS = (1, 2, 4, 8)          # zoom levels at which names can appear

# Names shown first, so the map can be read at a glance. Hand-picked: the
# biggest cities on the map, plus a few towns that help find your way in
# empty areas. All of them have Trailways stops.
CITIES = [
    "New York", "Albany", "Buffalo", "Rochester", "Syracuse", "Toronto", "Montreal",
    "Binghamton", "Utica", "Plattsburgh", "Kingston", "Ithaca", "Watertown",
    "Lake Placid", "Niagara Falls", "Elmira", "Saratoga Springs", "Oneonta", "Glens Falls",
]

# Map colors.
WATER = "#d5e3ea"
LAND = "#f1f2f0"
NEW_YORK = "#e2ebe5"


# ---------------------------------------------------------------- background

def load_background(admin_path, lakes_path):
    """Read state/province and lake outlines from Natural Earth GeoJSON.

    Only features near New York are kept (a rough latitude/longitude box),
    since the files cover the whole world. Returns (regions, lakes):
    regions is a list of (name, rings), lakes a list of rings, and each ring
    a list of (lat, lon).
    """
    def rings_of(geometry):
        # GeoJSON points are [lon, lat]. A Polygon is a list of rings (the
        # first is the outline, the rest are holes); a MultiPolygon is a list
        # of Polygons. Holes are skipped: lakes are drawn on top instead.
        polygons = ([geometry["coordinates"]] if geometry["type"] == "Polygon"
                    else geometry["coordinates"])
        return [[(lat, lon) for lon, lat in polygon[0]] for polygon in polygons]

    def nearby(rings):
        return any(38 < lat < 48 and -83 < lon < -68 for ring in rings for lat, lon in ring)

    regions = []
    for f in json.loads(admin_path.read_text())["features"]:
        rings = rings_of(f["geometry"])
        if nearby(rings):
            regions.append((f["properties"]["name"], rings))
    lakes = []
    for f in json.loads(lakes_path.read_text())["features"]:
        rings = rings_of(f["geometry"])
        if nearby(rings):
            lakes += rings
    return regions, lakes


def clip(ring, left, top, right, bottom):
    """Cut a closed ring of (x, y) points down to a rectangle.

    The Sutherland-Hodgman method: clip against one edge at a time. For each
    edge, walk around the ring; keep points on the inside, and where the ring
    crosses the edge, add the crossing point. Shapes far outside the map
    (most of Ontario and Quebec) end up empty or as a small piece.
    """
    edges = [
        (lambda p: p[0] >= left,   lambda a, b: cross_x(a, b, left)),
        (lambda p: p[0] <= right,  lambda a, b: cross_x(a, b, right)),
        (lambda p: p[1] >= top,    lambda a, b: cross_y(a, b, top)),
        (lambda p: p[1] <= bottom, lambda a, b: cross_y(a, b, bottom)),
    ]
    for inside, crossing in edges:
        points, ring = ring, []
        for i, current in enumerate(points):
            previous = points[i - 1]
            if inside(current):
                if not inside(previous):
                    ring.append(crossing(previous, current))
                ring.append(current)
            elif inside(previous):
                ring.append(crossing(previous, current))
        if not ring:
            break
    return ring


def cross_x(a, b, x):
    """Where the line from a to b crosses the vertical line at x."""
    t = (x - a[0]) / (b[0] - a[0])
    return (x, a[1] + t * (b[1] - a[1]))


def cross_y(a, b, y):
    """Where the line from a to b crosses the horizontal line at y."""
    t = (y - a[1]) / (b[1] - a[1])
    return (a[0] + t * (b[0] - a[0]), y)


def simplify(points, tolerance):
    """Drop points that don't change the line's shape by more than tolerance.

    The Douglas-Peucker method: keep the first and last point; find the point
    farthest from the straight line between them; if it's within tolerance,
    everything in between can go; otherwise keep it, and repeat on the two
    halves. A list of pending ranges is used instead of recursion, because a
    shape can have 50,000 points.
    """
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    pending = [(0, len(points) - 1)]
    while pending:
        first, last = pending.pop()
        (x1, y1), (x2, y2) = points[first], points[last]
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        farthest, far_i = 0.0, None
        for i in range(first + 1, last):
            x, y = points[i]
            if length == 0:
                d = math.hypot(x - x1, y - y1)
            else:   # distance from the point to the line through first and last
                d = abs(dy * (x - x1) - dx * (y - y1)) / length
            if d > farthest:
                farthest, far_i = d, i
        if far_i is not None and farthest > tolerance:
            keep[far_i] = True
            pending += [(first, far_i), (far_i, last)]
    return [p for p, k in zip(points, keep) if k]


def points_text(points):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


class Projection:
    """Turns (lat, lon) into (x, y) on a map `width` units wide.

    Longitude becomes x, latitude becomes y (flipped: north is up). A degree
    of longitude is shorter than a degree of latitude this far north, so
    longitude is shrunk by cos(latitude) to keep shapes from stretching.
    """

    def __init__(self, points, width=340, pad=18):
        lats = [p[0] for p in points]
        lons = [p[1] for p in points]
        self.top, self.left = max(lats), min(lons)
        self.shrink = math.cos(math.radians((min(lats) + max(lats)) / 2))
        self.scale = (width - 2 * pad) / ((max(lons) - min(lons)) * self.shrink)
        self.pad = pad
        self.width = width
        self.height = round((max(lats) - min(lats)) * self.scale + 2 * pad)

    def xy(self, lat, lon):
        return (self.pad + (lon - self.left) * self.shrink * self.scale,
                self.pad + (self.top - lat) * self.scale)


# ---------------------------------------------------------------- the map

class NetworkMap:
    """Everything needed to draw the maps, worked out once from the towns."""

    def __init__(self, towns, background, db):
        self.towns = list(towns.values())
        self.background = background
        self.db = db
        self.paths = {}          # (town a, town b) -> drawn road, computed once

        missing = [c for c in CITIES if c not in towns]
        assert not missing, f"CITIES names with no town: {missing}"

        # How far along its shape each trip reaches each stop (kilometers).
        self.stop_km = {
            (trip_id, stop_id): km
            for trip_id, stop_id, km in db.execute(
                "SELECT trip_id, stop_id, shape_dist_traveled FROM stop_times")
        }

        # A town's position: the average of its stops' positions.
        latlon = {}
        for t in self.towns:
            stops = list(t["stops"].values())
            latlon[t["name"]] = (sum(s["lat"] for s in stops) / len(stops),
                                 sum(s["lon"] for s in stops) / len(stops))
        self.proj = Projection(list(latlon.values()))
        self.xy = {name: self.proj.xy(*ll) for name, ll in latlon.items()}

        # stop_id -> town name, to follow trips stop by stop.
        self.town_of_stop = {stop_id: t["name"] for t in self.towns for stop_id in t["stops"]}

        # Every trip, once (each departure entry points to its trip).
        trips = {}
        for t in self.towns:
            for stop in t["stops"].values():
                for d in stop["departures"]:
                    trips[d["trip"]["trip_id"]] = d["trip"]
        self.all_segments = {}
        for trip in trips.values():
            self._add_segments(self.all_segments, trip, trip["order"])

    # ------------------------------------------------------------ data

    def _add_segments(self, segments, trip, stop_ids):
        """Add trip's weekly trips to each pair of consecutive towns.

        A segment's road is taken from the first trip seen to drive it:
        segments[key] = [trips per week, (trip, from stop, to stop)].
        """
        calls = [(s, self.town_of_stop[s]) for s in stop_ids if s in self.town_of_stop]
        for (stop_a, a), (stop_b, b) in zip(calls, calls[1:]):
            if a != b:
                key = (min(a, b), max(a, b))
                if key not in segments:
                    segments[key] = [0, (trip, stop_a, stop_b)]
                segments[key][0] += trip["trips_per_week"]

    def reachable(self, town):
        """Segments and town names you can reach from town without changing buses.

        For every bus you can board here: the rest of its trip, and every
        later stop where you're allowed to get off.
        """
        # Each trip once, from the first stop in this town where you can board
        # it (a trip can call at two stops in one town, e.g. Albany).
        boarding = {}   # trip_id -> (trip, position in its stop order)
        for stop in town["stops"].values():
            for d in stop["departures"]:
                trip = d["trip"]
                i = trip["order"].index(stop["stop_id"])
                if trip["trip_id"] not in boarding or i < boarding[trip["trip_id"]][1]:
                    boarding[trip["trip_id"]] = (trip, i)

        segments, names = {}, set()
        for trip, i in boarding.values():
            after = trip["order"][i:]
            self._add_segments(segments, trip, after)
            for stop_id in after[1:]:
                if not trip["stops"][stop_id]["no_drop_off"]:
                    names.add(self.town_of_stop[stop_id])
        names.discard(town["name"])
        return segments, names

    # ------------------------------------------------------------ lines

    @staticmethod
    def _width(trips_per_week):
        """Line thickness in screen pixels: grows with the square root, so
        100 trips a week is noticeably thicker than 4 but doesn't swamp the map."""
        return 0.7 + 0.4 * math.sqrt(trips_per_week)

    def _road(self, key, source):
        """The drawn road between two towns, as "x,y x,y ..." text.

        Cuts the piece between the two stops out of the trip's shape, using
        how far along the shape each stop is, then thins the points (finely
        enough to still look smooth at 8x zoom). The piece starts and ends at
        the town dots, which can be a little way from the stops (a dot is the
        average of a town's stops).
        """
        if key in self.paths:
            return self.paths[key]
        trip, stop_a, stop_b = source
        km_a = self.stop_km[(trip["trip_id"], stop_a)]
        km_b = self.stop_km[(trip["trip_id"], stop_b)]
        rows = self.db.execute(
            "SELECT shape_pt_lat, shape_pt_lon FROM shapes "
            "WHERE shape_id = (SELECT shape_id FROM trips WHERE trip_id = ?) "
            "AND shape_dist_traveled BETWEEN ? AND ? ORDER BY shape_pt_sequence",
            (trip["trip_id"], km_a, km_b)).fetchall()
        points = ([self.xy[self.town_of_stop[stop_a]]]
                  + [self.proj.xy(lat, lon) for lat, lon in rows]
                  + [self.xy[self.town_of_stop[stop_b]]])
        self.paths[key] = points_text(simplify(points, 0.1))
        return self.paths[key]

    def _segments_svg(self, segments, color, opacity=1.0):
        # vector-effect="non-scaling-stroke" keeps lines the same thickness
        # on screen at any zoom. Thin lines first, so thick ones end up on top.
        return "".join(
            f'<polyline points="{self._road(key, source)}" fill="none" stroke="{color}" '
            f'stroke-opacity="{opacity}" stroke-width="{self._width(n):.1f}" '
            f'stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
            for key, (n, source) in sorted(segments.items(), key=lambda kv: kv[1][0])
        )

    # ------------------------------------------------------------ base file

    def base_svg(self):
        """The shared background file: water, land, borders, the grey network."""
        p = self.proj
        box = (-4, -4, p.width + 4, p.height + 4)    # a little past the edges

        def shape(ring_latlon):
            ring = clip([p.xy(lat, lon) for lat, lon in ring_latlon], *box)
            ring = simplify(ring, 0.1) if len(ring) > 3 else ring
            return f"M{points_text(ring)}Z" if len(ring) >= 3 else ""

        regions, lakes = self.background
        land = []
        for name, rings in regions:
            d = "".join(shape(r) for r in rings)
            if d:
                fill = NEW_YORK if name == "New York" else LAND
                land.append(f'<path d="{d}" fill="{fill}" stroke="#ffffff" stroke-width="1" '
                            f'vector-effect="non-scaling-stroke"/>')
        water = "".join(shape(r) for r in lakes)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {p.width} {p.height}">'
                f'<g id="base"><rect x="-4" y="-4" width="{p.width + 8}" height="{p.height + 8}" fill="{WATER}"/>'
                f'{"".join(land)}<path d="{water}" fill="{WATER}"/>'
                f'{self._segments_svg(self.all_segments, "#c3cbc7")}</g></svg>')

    # ------------------------------------------------------------ dots and names

    def _dots(self, names, root, cls):
        """Dots linking to town pages. Hand-picked cities get bigger dots.

        data-r is the radius on screen at 1x; map.js divides it by the zoom
        so dots stay the same size on screen. The bigger transparent circles
        make dots easy to tap; they're drawn first, under all the dots, so
        tapping a dot opens that town and not a neighbor.
        """
        e = html.escape
        hits, dots = [], []
        for name in names:
            t = next(t for t in self.towns if t["name"] == name)
            x, y = self.xy[name]
            r = 3.4 if name in CITIES else 2.3
            link = (f'<a href="{root}towns/{e(t["slug"])}.html" data-name="{e(name.lower())}">'
                    f"<title>{e(name)}</title>")
            hits.append(f'{link}<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="9" data-r="9"/></a>')
            dots.append(f'{link}<circle class="dot {cls}" cx="{x:.1f}" cy="{y:.1f}" '
                        f'r="{r}" data-r="{r}"/></a>')
        return hits, dots

    def _names(self, wanted, first):
        """Name labels, each with the lowest zoom level at which it fits.

        wanted: (town name, css class, char width) in order of priority.
        At 1x only the names in `first` are placed (the hand-picked cities,
        and on a town page the town itself), so the whole-map view stays
        readable. They may cover small towns' dots.
        From 2x up, every other name gets a chance: try it to the right of
        its dot, then to the left; accept the first spot that overlaps no
        name already placed and covers no other town's dot.
        Labels keep their size on screen, so in map units they shrink as the
        zoom grows (everything is divided by k), and more of them fit.
        """
        e = html.escape
        all_xy = list(self.xy.values())
        placed = {}   # name -> (side, zoom)

        def label_box(name, side, k, char_w):
            x, y = self.xy[name]
            w = char_w * len(name)
            left = x + 6 if side == "start" else x - 6 - w
            # The box in screen pixels around the dot, divided by the zoom.
            return (x + (left - x) / k, y - 9 / k, x + (left + w - x) / k, y + 4 / k)

        def overlaps(a, b):
            return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

        def covers_dot(box, name):
            mx, my = self.xy[name]
            return any(box[0] < x < box[2] and box[1] < y < box[3]
                       for x, y in all_xy if (x, y) != (mx, my))

        for k in ZOOMS:
            boxes = [label_box(n, side, k, cw) for n, (side, z, cw) in placed.items()]
            for name, cls, char_w in wanted:
                if name in placed or (k == 1 and name not in first):
                    continue
                for side in ("start", "end"):
                    b = label_box(name, side, k, char_w)
                    if k == 1 and not (0 <= b[0] and b[2] <= self.proj.width):
                        continue            # at 1x, names must stay on the map
                    if any(overlaps(b, other) for other in boxes):
                        continue
                    if name not in first and covers_dot(b, name):
                        continue
                    placed[name] = (side, k, char_w)
                    boxes.append(b)
                    break

        # dx/dy are in em, so the gap to the dot shrinks with the font size
        # as you zoom in, and stays the same on screen.
        out = []
        for name, cls, _ in wanted:
            if name in placed:
                side, z, _ = placed[name]
                x, y = self.xy[name]
                dx = "0.55em" if side == "start" else "-0.55em"
                out.append(f'<text class="{cls}" x="{x:.1f}" y="{y:.1f}" dx="{dx}" dy="0.35em" '
                           f'text-anchor="{side}" data-z="{z}">{e(name)}</text>')
        return "".join(out)

    def _figure(self, layers, root, label):
        p = self.proj
        return (f'<div class="net-map">'
                f'<svg id="town-map" viewBox="0 0 {p.width} {p.height}" aria-label="{html.escape(label)}">'
                f'<use href="{root}map-base.svg#base"/>{layers}</svg>'
                f'<div class="map-zoom"><button type="button" data-zoom="2" aria-label="Zoom in">+</button>'
                f'<button type="button" data-zoom="0.5" aria-label="Zoom out">−</button></div>'
                f'</div><script src="{root}map.js"></script>')

    def overview_html(self, root):
        """For the town list: the whole network, every town a link."""
        by_size = sorted(self.towns, key=lambda t: (-t["line_count"], t["name"]))
        names = [t["name"] for t in by_size]
        hits, dots = self._dots(names, root, "")
        wanted = ([(c, "", 6) for c in CITIES]
                  + [(n, "", 6) for n in names if n not in CITIES])
        layers = (self._segments_svg(self.all_segments, TEAL, 0.85)
                  + "".join(hits) + "".join(dots) + self._names(wanted, first=set(CITIES)))
        return self._figure(layers, root, f"Map of the bus network: {len(self.towns)} towns")

    def town_html(self, town, root):
        """For a town page: what you can reach from here without changing buses."""
        segments, reach = self.reachable(town)
        here = town["name"]
        by_size = [t["name"] for t in sorted(self.towns, key=lambda t: (-t["line_count"], t["name"]))]
        others = [n for n in by_size if n not in reach and n != here]
        other_hits, other_dots = self._dots(others, root, "other")
        reach_hits, reach_dots = self._dots([n for n in by_size if n in reach], root, "")

        x, y = self.xy[here]
        marker = (f'<circle class="here" cx="{x:.1f}" cy="{y:.1f}" r="6.5" data-r="6.5" '
                  f'vector-effect="non-scaling-stroke"/>')
        # Names: this town first, then the cities (grey if you can't get
        # there from here), then the other towns you can reach.
        wanted = ([(here, "here", 7)]
                  + [(c, "" if c in reach else "other", 6) for c in CITIES if c != here]
                  + [(n, "", 6) for n in by_size if n in reach and n not in CITIES])
        layers = (self._segments_svg(segments, TEAL, 0.9)
                  + "".join(other_hits + reach_hits) + "".join(other_dots + reach_dots)
                  + marker + self._names(wanted, first=set(CITIES) | {here}))
        return self._figure(layers, root, f"Places you can reach from {here} without changing buses")
