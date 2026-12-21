# New York State bus lines

A small offline web app that shows Trailways of New York's intercity bus lines
one line at a time: the stops along the way, the times, and which other places
you can reach from each stop. It also has a page per town listing every bus
that leaves from it. It's built from Trailways' published GTFS timetable feed
and can be installed on a phone's home screen (a PWA).

![Mockup of the line strip](docs/mockups/line-strip.png)

**Live:** https://plempert.github.io/new-york-state-bus-network/ (open it on a
phone and use "Add to Home Screen" to install it).

**Status: finished, not developed further.** The pages show the Trailways
schedule valid **Jan 6 – Jul 1, 2027**. After that, rebuild with a fresh
feed (below) or treat the times as out of date. See the Status section of
[DESIGN.md](DESIGN.md) for what's done, the known limitations and ideas that
weren't built.

## How it works

```
Trailways GTFS zip ──► SQLite ──► three SQL queries ──► Python ──► static HTML site
                 load_gtfs.py           queries/       build_site.py     site/
```

Everything uses the Python standard library; there are no packages to install.

## Rebuild it

```bash
# 1. Download the feed (about 229 MB) into data/raw/trailways/
mkdir -p data/raw/trailways
curl -fL -o data/raw/trailways/trailways_gtfs.zip https://cmscdn.trailways.com/gtfs/trailways_gtfs.zip

#    and the map background: US state, Canadian province and lake outlines
#    (Natural Earth, public domain, about 46 MB).
mkdir -p data/raw/naturalearth
curl -fL -o data/raw/naturalearth/ne_10m_admin_1_states_provinces.geojson https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_1_states_provinces.geojson
curl -fL -o data/raw/naturalearth/ne_10m_lakes.geojson https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_lakes.geojson

# 2. Load it into SQLite (rebuilds data/trailways.sqlite from scratch)
python3 scripts/load_gtfs.py data/raw/trailways/trailways_gtfs.zip data/trailways.sqlite

# 3. Generate the site into site/. --date picks which schedule period to show:
#    use a date inside the period you want.
python3 scripts/build_site.py data/trailways.sqlite --date 20270115

# 4. View it at http://127.0.0.1:8000/
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

`data/raw/`, the SQLite file and `site/` aren't committed: they're all rebuilt
by the commands above.

## Publish it

GitHub Pages serves the `gh-pages` branch, which holds only the built
`site/` folder (plus an empty `.nojekyll` file, so Pages serves the files
as they are). To publish a rebuild, copy `site/` into a fresh folder and
force-push it as that branch:

```bash
rm -rf /tmp/ghpages && cp -R site /tmp/ghpages && touch /tmp/ghpages/.nojekyll
cd /tmp/ghpages && git init -b gh-pages && git add -A && git commit -m "Built site"
git push -f https://github.com/plempert/new-york-state-bus-network.git gh-pages
```

The branch is replaced each time, since its history is just old builds.

## What's where

| Path | What it is |
|---|---|
| `DESIGN.md` | The design: goals, decisions, how lines and towns are defined, status |
| `scripts/schema.sql` | SQLite tables for the GTFS files, with comments |
| `scripts/load_gtfs.py` | Loads the GTFS zip into SQLite |
| `queries/` | SQL for exploring, plus the three queries the generator uses |
| `scripts/build_site.py` | Builds line pages, town pages and the index |
| `web/` | Hand-written CSS, app manifest, icons, service worker and the town-page script (`town.js`) |
| `docs/mockups/` | The original line-strip mockup |

## Limits worth knowing

- **Trailways only** (Adirondack, Pine Hill and New York Trailways).
- **Regular weekly schedule only.** Holiday changes aren't shown, and the
  booking site can differ from the published feed (we found a Friday trip on
  Christmas that the feed lists but booking doesn't).
- **No transfer promises.** Pages say which other places you can reach from a
  stop, not whether a connection works or uses the same ticket.

Schedule data: Trailways' public GTFS feed.
