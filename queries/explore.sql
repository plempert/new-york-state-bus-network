-- First exploration queries for the Trailways feed.
--
-- Run all of them:
--   sqlite3 -header -column data/trailways.sqlite < queries/explore.sql
-- Or open the database and paste one at a time:
--   sqlite3 -header -column data/trailways.sqlite


-- One trip, stop by stop. Trip ADT_A104 (Jan–Jul 2027 schedule) runs from
-- New York's Port Authority to Oneonta through the Catskills.
-- pickup_type 1 = you can't board here; drop_off_type 1 = you can't get off here.
SELECT st.stop_sequence AS seq,
       s.stop_name,
       st.arrival_time,
       st.departure_time,
       st.pickup_type   AS no_pickup,
       st.drop_off_type AS no_dropoff
FROM stop_times st
JOIN stops s USING (stop_id)
WHERE st.trip_id = 'ADT_A104_20270701'
ORDER BY st.stop_sequence;


-- Trips per brand, in each schedule period.
-- The brand is the letter after 'Trailways ADT ' in route_short_name
-- (e.g. 'Trailways ADT A104' -> 'A').
SELECT substr(r.route_short_name, 15, 1)  AS brand,
       SUM(c.end_date   <= '20270105')    AS until_jan5,
       SUM(c.start_date >= '20270105')    AS from_jan5
FROM trips t
JOIN routes r   USING (route_id)
JOIN calendar c USING (service_id)
GROUP BY brand;


-- Busiest stops in the Jan–Jul 2027 schedule: how many trips stop there.
SELECT s.stop_name,
       COUNT(*) AS trips
FROM stop_times st
JOIN stops s    USING (stop_id)
JOIN trips t    USING (trip_id)
JOIN calendar c USING (service_id)
WHERE c.start_date >= '20270105'
GROUP BY s.stop_id
ORDER BY trips DESC
LIMIT 10;


-- How many stop times are past midnight (GTFS writes 1:30am the next day
-- as '25:30:00'). We'll need to handle these when showing times.
SELECT COUNT(*) AS after_midnight
FROM stop_times
WHERE arrival_time >= '24:00:00';
