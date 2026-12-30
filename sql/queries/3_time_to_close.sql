-- How long does a request take? The simple average next to an honest answer.
-- When over 10% of a department's closing dates are mass closures, the honest answer is "unknown".
WITH closed AS (
    SELECT department,
           round(avg(days_open), 1)                             AS simple_average,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY days_open)
               FILTER (WHERE NOT mass_closed)                   AS median_days,
           percentile_cont(0.9) WITHIN GROUP (ORDER BY days_open)
               FILTER (WHERE NOT mass_closed)                   AS nine_in_ten_within,
           100.0 * count(*) FILTER (WHERE mass_closed) / count(*) AS percent_mass_closed
    FROM city.request_detail
    WHERE status = 'Resolved'
    GROUP BY department
)
SELECT department, simple_average,
       CASE WHEN percent_mass_closed <= 10 THEN median_days END        AS median_days,
       CASE WHEN percent_mass_closed <= 10 THEN nine_in_ten_within END AS nine_in_ten_within,
       round(percent_mass_closed, 1)                                   AS percent_mass_closed,
       CASE WHEN percent_mass_closed <= 10 THEN 'usable' ELSE 'unknown' END AS verdict
FROM closed
ORDER BY percent_mass_closed, department;
