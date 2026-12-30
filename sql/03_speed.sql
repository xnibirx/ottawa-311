-- Makes the questions a website asks fast. Measured by src/speed.py.

-- A ward's newest open requests. Only the 3% that are still open are in this index, already in order,
-- so PostgreSQL reads the first 20 and stops.
CREATE INDEX request_open_by_ward_idx ON city.request (ward_id, opened_on DESC, id DESC)
    WHERE status = 'Active';

-- One service over time. Both columns are in the index, so the table itself isn't read.
-- It also does everything the old service_id index did, so that one goes.
CREATE INDEX request_service_opened_idx ON city.request (service_id, opened_on);
DROP INDEX city.request_service_idx;

-- What came in lately, across the city.
CREATE INDEX request_opened_idx ON city.request (opened_on);

-- No index helps here: this report has to read every request. The answer only changes when new data
-- is loaded, so it is worked out once per load and stored.
CREATE MATERIALIZED VIEW city.department_time_to_close AS
WITH closed AS (
    SELECT department,
           round(avg(days_open), 1) AS simple_average,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY days_open) FILTER (WHERE NOT mass_closed) AS median_days,
           percentile_cont(0.9) WITHIN GROUP (ORDER BY days_open) FILTER (WHERE NOT mass_closed) AS nine_in_ten_within,
           100.0 * count(*) FILTER (WHERE mass_closed) / count(*) AS percent_mass_closed
    FROM city.request_detail
    WHERE status = 'Resolved'
    GROUP BY department
)
SELECT department, simple_average,
       CASE WHEN percent_mass_closed <= 10 THEN median_days END        AS median_days,
       CASE WHEN percent_mass_closed <= 10 THEN nine_in_ten_within END AS nine_in_ten_within,
       round(percent_mass_closed, 1)                                   AS percent_mass_closed
FROM closed;

CREATE UNIQUE INDEX ON city.department_time_to_close (department);
GRANT SELECT ON city.department_time_to_close TO ottawa311_reader;
