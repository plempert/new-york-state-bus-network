-- Every stop each trip makes, in order, with times and boarding rules.
-- One row per trip per stop.
--
-- Parameter :date (YYYYMMDD) picks the schedule period, as in line_trips.sql.
--
-- Try it:
--   sqlite3 -header -column data/trailways.sqlite
--   .parameter set :date 20270115
--   .read queries/line_stop_times.sql

SELECT r.route_long_name  AS line_name,
       st.trip_id         AS trip_id,
       st.stop_sequence   AS stop_sequence,
       st.stop_id         AS stop_id,
       s.stop_name        AS stop_name,
       s.stop_lat         AS stop_lat,
       s.stop_lon         AS stop_lon,
       st.arrival_time    AS arrival_time,    -- HH:MM:SS, may be past 24:00:00
       st.departure_time  AS departure_time,
       -- GTFS: 1 means "not allowed here". Empty (NULL) means allowed.
       COALESCE(st.pickup_type, 0)   = 1 AS no_pickup,
       COALESCE(st.drop_off_type, 0) = 1 AS no_drop_off
FROM stop_times st
JOIN stops s    USING (stop_id)
JOIN trips t    USING (trip_id)
JOIN routes r   USING (route_id)
JOIN calendar c USING (service_id)
WHERE c.start_date <= :date
  AND c.end_date   >= :date
ORDER BY line_name, trip_id, stop_sequence;
