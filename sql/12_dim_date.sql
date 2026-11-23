-- dim_date: one row per New York calendar date, from before the first activity
-- in the data (2020-10-29) to the last day of the post-final window (2026-10-17).
-- Entry periods (early / build-up / ...) are not labelled here yet (decision 5).
CREATE OR REPLACE TABLE dim_date AS
WITH d AS (
    SELECT CAST(range AS DATE) AS date_ny
    FROM range(DATE '2020-10-01', DATE '2026-10-18', INTERVAL 1 DAY)
), m AS (
    SELECT date_ny, count(*) AS n_matches, any_value(stage) AS match_stage
    FROM dim_fixture GROUP BY 1
)
SELECT d.date_ny,
       year(d.date_ny) AS year,
       month(d.date_ny) AS month,
       CAST(date_trunc('week', d.date_ny) AS DATE) AS week_start,
       dayname(d.date_ny) AS day_name,
       coalesce(m.n_matches, 0) AS n_matches,
       m.match_stage,
       d.date_ny BETWEEN DATE '2026-06-11' AND DATE '2026-07-19' AS is_tournament,
       d.date_ny BETWEEN DATE '2026-07-20' AND DATE '2026-10-17' AS is_post_final_window,
       d.date_ny - DATE '2026-06-11' AS days_from_opening,
       d.date_ny - DATE '2026-07-19' AS days_after_final
FROM d LEFT JOIN m USING (date_ny)
ORDER BY d.date_ny;
