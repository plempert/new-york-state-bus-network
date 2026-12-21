-- Which lines you can board at each stop.
-- One row per stop per line.
--
-- "Board" means at least one of the line's trips allows pickup at that stop.
-- (A line that only lets people off here isn't one you can take from here.)
--
-- This only finds lines using the *same* stop. Nearby stops (e.g. another
-- operator across town) come later. Either way, this is not a promise that
-- a connection works: timing and tickets aren't checked.
--
-- Parameter :date (YYYYMMDD) picks the schedule period, as in line_trips.sql.
--
-- Try it:
--   sqlite3 -header -column data/trailways.sqlite
--   .parameter set :date 20270115
--   .read queries/lines_at_stop.sql

SELECT st.stop_id        AS stop_id,
       r.route_long_name AS line_name
FROM stop_times st
JOIN trips t    USING (trip_id)
JOIN routes r   USING (route_id)
JOIN calendar c USING (service_id)
WHERE c.start_date <= :date
  AND c.end_date   >= :date
  AND COALESCE(st.pickup_type, 0) <> 1
GROUP BY st.stop_id, r.route_long_name
ORDER BY st.stop_id, r.route_long_name;
