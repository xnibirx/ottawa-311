-- Which departments get the most requests, and how many of their closing dates can't be trusted?
SELECT department,
       count(*)                                                 AS requests,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1)       AS percent_of_all,
       count(*) FILTER (WHERE status = 'Active')                AS still_open,
       round(100.0 * count(*) FILTER (WHERE mass_closed)
             / nullif(count(closed_on), 0), 1)                  AS percent_mass_closed
FROM city.request_detail
GROUP BY department
ORDER BY requests DESC;
