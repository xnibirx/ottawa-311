-- Which wards wait longest for garbage and recycling?
-- Some services are slower than others, so each request is compared with the same service across the city.
-- "Slow" means slower than 9 in 10 of them. Requests still open count with the days they have waited so far.
WITH latest AS (
    SELECT max(opened_on) AS day FROM city.request
), waits AS (
    SELECT service, ward, coalesce(closed_on, day) - opened_on AS days
    FROM city.request_detail CROSS JOIN latest
    WHERE department = 'Garbage and Recycling'
      AND ward IS NOT NULL
      AND status <> 'Cancelled'
      AND NOT mass_closed
      AND opened_on <= day - 30            -- give every request a month to be closed
), city_wide AS (
    SELECT service, percentile_cont(0.9) WITHIN GROUP (ORDER BY days) AS slow_after
    FROM waits
    GROUP BY service
    HAVING count(*) >= 1000
)
SELECT rank() OVER (ORDER BY avg((days > slow_after)::int) DESC) AS place,
       ward,
       count(*)                                                 AS requests,
       round(100 * avg((days > slow_after)::int), 1)            AS percent_slow
FROM waits JOIN city_wide USING (service)
GROUP BY ward
ORDER BY place;
