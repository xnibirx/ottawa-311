-- What changed most from 2025 to 2026? Each month next to the same month a year before.
WITH monthly AS (
    SELECT department, date_trunc('month', opened_on)::date AS month, count(*) AS requests
    FROM city.request_detail
    WHERE opened_on < (SELECT date_trunc('month', max(opened_on)) FROM city.request)  -- whole months only
    GROUP BY department, month
), compared AS (
    SELECT department, month, requests,
           lag(requests) OVER (PARTITION BY department, extract(month FROM month) ORDER BY month) AS year_before
    FROM monthly
)
SELECT department, to_char(month, 'Mon YYYY') AS month, year_before, requests,
       requests - year_before                                    AS change,
       round(100.0 * (requests - year_before) / year_before)     AS percent
FROM compared
WHERE year_before IS NOT NULL
ORDER BY abs(requests - year_before) DESC
LIMIT 10;
