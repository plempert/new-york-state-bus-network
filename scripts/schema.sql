-- SQLite schema for the GTFS files we use.
--
-- One table per GTFS file, with the same column names as the CSV headers.
-- Reference: https://gtfs.org/documentation/schedule/reference/
--
-- Notes on types:
-- * Dates are TEXT in GTFS's YYYYMMDD form (e.g. '20270106'). They sort
--   correctly as text, so comparisons like start_date <= '20270110' work.
-- * Times are TEXT in HH:MM:SS form. GTFS allows hours past 24
--   (e.g. '25:30:00' = 1:30am the next day), so they aren't real clock times.
-- * Columns the feed leaves empty are stored as NULL.
--
-- Not loaded: Trailways' non-standard ticketing_*.txt files.

-- agency.txt: the bus companies.
CREATE TABLE agency (
    agency_id              TEXT PRIMARY KEY,
    agency_name            TEXT NOT NULL,
    agency_url             TEXT,
    agency_timezone        TEXT,
    agency_lang            TEXT,
    agency_fare_url        TEXT,
    ticketing_deep_link_id TEXT      -- Trailways extension
);

-- feed_info.txt: who published the feed, and its version.
CREATE TABLE feed_info (
    feed_publisher_name TEXT,
    feed_publisher_url  TEXT,
    feed_lang           TEXT,
    feed_version        TEXT,
    feed_contact_email  TEXT
);

-- routes.txt: in this feed, one route is roughly one scheduled run
-- (e.g. 'Trailways ADT A104'), not a "line" in our sense.
CREATE TABLE routes (
    route_id         TEXT PRIMARY KEY,
    agency_id        TEXT REFERENCES agency (agency_id),
    route_short_name TEXT,
    route_long_name  TEXT,
    route_type       INTEGER,        -- 3 = bus
    route_color      TEXT,           -- hex color without '#'
    route_text_color TEXT
);

-- stops.txt: places where buses stop.
CREATE TABLE stops (
    stop_id             TEXT PRIMARY KEY,
    stop_name           TEXT NOT NULL,
    stop_desc           TEXT,
    stop_lat            REAL,
    stop_lon            REAL,
    zone_id             TEXT,
    stop_url            TEXT,
    location_type       INTEGER,     -- 0 or NULL = a stop, 1 = a station
    parent_station      TEXT,
    stop_timezone       TEXT,
    wheelchair_boarding INTEGER      -- 0 = unknown, 1 = yes, 2 = no
);

-- calendar.txt: which weekdays a service runs, between two dates.
CREATE TABLE calendar (
    service_id TEXT PRIMARY KEY,
    monday     INTEGER NOT NULL,     -- 1 = runs that day, 0 = doesn't
    tuesday    INTEGER NOT NULL,
    wednesday  INTEGER NOT NULL,
    thursday   INTEGER NOT NULL,
    friday     INTEGER NOT NULL,
    saturday   INTEGER NOT NULL,
    sunday     INTEGER NOT NULL,
    start_date TEXT NOT NULL,        -- YYYYMMDD
    end_date   TEXT NOT NULL         -- YYYYMMDD
);

-- calendar_dates.txt: exceptions to calendar.txt (holidays, extra days).
CREATE TABLE calendar_dates (
    service_id     TEXT NOT NULL,
    date           TEXT NOT NULL,    -- YYYYMMDD
    exception_type INTEGER NOT NULL, -- 1 = service added, 2 = service removed
    PRIMARY KEY (service_id, date)
);

-- trips.txt: one bus run along a route, on the days its service_id says.
CREATE TABLE trips (
    trip_id           TEXT PRIMARY KEY,
    route_id          TEXT NOT NULL REFERENCES routes (route_id),
    service_id        TEXT NOT NULL, -- in calendar and/or calendar_dates
    shape_id          TEXT,
    ticketing_trip_id TEXT,          -- Trailways extension
    ticketing_type    INTEGER        -- Trailways extension
);

-- stop_times.txt: each stop a trip makes, in order, with times.
CREATE TABLE stop_times (
    trip_id             TEXT NOT NULL REFERENCES trips (trip_id),
    stop_sequence       INTEGER NOT NULL, -- order of stops within the trip
    stop_id             TEXT NOT NULL REFERENCES stops (stop_id),
    arrival_time        TEXT,             -- HH:MM:SS, may be past 24:00:00
    departure_time      TEXT,
    pickup_type         INTEGER,          -- 0/NULL = normal, 1 = no pickup
    drop_off_type       INTEGER,          -- 0/NULL = normal, 1 = no drop-off
    shape_dist_traveled REAL,
    PRIMARY KEY (trip_id, stop_sequence)
);

-- Speeds up "which trips stop at this stop?" queries.
CREATE INDEX stop_times_by_stop ON stop_times (stop_id);

-- shapes.txt: the road path of each trip, as a series of points (about one
-- every 17 m; 2.9 million rows). Used only to draw the maps. shape_dist_traveled
-- is kilometers from the start of the shape, in the same units as
-- stop_times.shape_dist_traveled, so the piece of road between two stops is
-- "the points whose distance lies between those two stops' distances".
-- WITHOUT ROWID stores the rows in primary-key order, so all of one shape's
-- points sit together and come back in order quickly.
CREATE TABLE shapes (
    shape_id            TEXT NOT NULL,
    shape_pt_sequence   INTEGER NOT NULL,
    shape_pt_lat        REAL NOT NULL,
    shape_pt_lon        REAL NOT NULL,
    shape_dist_traveled REAL,
    PRIMARY KEY (shape_id, shape_pt_sequence)
) WITHOUT ROWID;
