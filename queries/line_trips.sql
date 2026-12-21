-- Which trips belong to each line, and which days they run.
-- One row per trip.
--
-- For now a "line" is a route_long_name, e.g. 'Oneonta -> Kingston':
-- one pair of endpoints, in one direction.
--
-- Parameter :date (YYYYMMDD) picks the schedule period: we keep trips whose
-- calendar range includes that date. (The feed has one period ending
-- 2027-01-05 and another starting 2027-01-06.)
--
-- Not handled yet: one-off exceptions in calendar_dates (e.g. no service on
-- Christmas). This query describes the regular weekly timetable.
--
-- Try it:
--   sqlite3 -header -column data/trailways.sqlite
--   .parameter set :date 20270115
--   .read queries/line_trips.sql

SELECT r.route_long_name  AS line_name,
       r.route_short_name AS route_short_name,  -- e.g. 'Trailways ADT P775'
       r.route_color      AS route_color,
       r.route_text_color AS route_text_color,
       t.trip_id          AS trip_id,
       c.monday, c.tuesday, c.wednesday, c.thursday, c.friday, c.saturday, c.sunday,
       c.start_date       AS start_date,
       c.end_date         AS end_date
FROM trips t
JOIN routes r   USING (route_id)
JOIN calendar c USING (service_id)
WHERE c.start_date <= :date
  AND c.end_date   >= :date
ORDER BY line_name, trip_id;
