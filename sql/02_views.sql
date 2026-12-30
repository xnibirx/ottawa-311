-- Days when far more requests were closed than usual: more than 10 times the median day.
-- Busy but normal days reach about 5 times. The nine days in May 2026 start at 10.5.
CREATE MATERIALIZED VIEW city.mass_closure_day AS
WITH per_day AS (
    SELECT closed_on, count(*) AS closed
    FROM city.request
    WHERE closed_on IS NOT NULL
    GROUP BY closed_on
), typical AS (
    SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY closed) AS median_closed FROM per_day
)
SELECT closed_on, closed, round((closed / median_closed)::numeric, 1) AS times_usual
FROM per_day CROSS JOIN typical
WHERE closed > 10 * median_closed;

CREATE UNIQUE INDEX ON city.mass_closure_day (closed_on);

-- One readable row per request. mass_closed marks closing dates that can't be trusted.
CREATE VIEW city.request_detail AS
SELECT r.id, d.name AS department, s.name_en AS service, r.ward_id, w.name_en AS ward,
       c.name AS channel, r.status, r.opened_on, r.closed_on,
       r.closed_on - r.opened_on AS days_open,
       m.closed_on IS NOT NULL   AS mass_closed
FROM city.request r
JOIN city.service s    ON s.id = r.service_id
JOIN city.department d ON d.id = s.department_id
JOIN city.channel c    ON c.id = r.channel_id
LEFT JOIN city.ward w  ON w.id = r.ward_id
LEFT JOIN city.mass_closure_day m ON m.closed_on = r.closed_on;

-- The website will use this login. It can look, but never change anything.
GRANT USAGE ON SCHEMA city TO ottawa311_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA city TO ottawa311_reader;
