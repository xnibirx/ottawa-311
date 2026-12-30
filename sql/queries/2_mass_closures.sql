-- What happened on the days when far too many requests were closed at once?
WITH per_day AS (
    SELECT closed_on,
           count(*)                                                    AS closed,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY days_open)::int AS median_days_open,
           max(days_open)                                              AS oldest
    FROM city.request_detail
    WHERE closed_on IS NOT NULL
    GROUP BY closed_on
), typical AS (
    SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY closed) AS closed FROM per_day
)
SELECT closed_on, to_char(closed_on, 'Dy') AS weekday, p.closed,
       round((p.closed / t.closed)::numeric, 1) AS times_a_typical_day,
       median_days_open, oldest
FROM per_day p CROSS JOIN typical t
WHERE closed_on BETWEEN '2026-05-11' AND '2026-05-25'
ORDER BY closed_on;
