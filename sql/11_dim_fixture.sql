-- dim_fixture: one row per World Cup match (104).
-- fixture_id = Polymarket's main match event slug, e.g. fifwc-tur-par-2026-06-19.
-- The date in the slug is the New York date; kickoff = end_date of the match's
-- main (moneyline) markets, which matches the official schedule (opening match
-- 2026-06-11 19:00 UTC, final 2026-07-19 19:00 UTC).
-- Stage follows from the match date (stages do not overlap in 2026).
CREATE OR REPLACE TABLE dim_fixture AS
WITH base AS (
    SELECT event_slug,
           any_value(event_title) AS fixture_title,
           min(CAST(end_date AS TIMESTAMPTZ)) AS kickoff_utc
    FROM raw_market_universe
    WHERE regexp_matches(event_slug, '^fifwc-[a-z]{2,4}-[a-z]{2,4}-\d{4}-\d{2}-\d{2}$')
    GROUP BY 1
), f AS (
    SELECT event_slug AS fixture_id,
           regexp_extract(event_slug, '^fifwc-([a-z]{2,4})-', 1) AS home_code,
           regexp_extract(event_slug, '^fifwc-[a-z]{2,4}-([a-z]{2,4})-', 1) AS away_code,
           fixture_title,
           CAST(regexp_extract(event_slug, '(\d{4}-\d{2}-\d{2})$', 1) AS DATE) AS date_ny,
           kickoff_utc,
           timezone('America/New_York', kickoff_utc) AS kickoff_ny
    FROM base
)
SELECT f.*,
       CASE WHEN date_ny <= DATE '2026-06-27' THEN 'group'
            WHEN date_ny <= DATE '2026-07-03' THEN 'round_of_32'
            WHEN date_ny <= DATE '2026-07-07' THEN 'round_of_16'
            WHEN date_ny <= DATE '2026-07-11' THEN 'quarter_final'
            WHEN date_ny <= DATE '2026-07-15' THEN 'semi_final'
            WHEN date_ny =  DATE '2026-07-18' THEN 'third_place'
            WHEN date_ny =  DATE '2026-07-19' THEN 'final' END AS stage,
       CASE WHEN date_ny <= DATE '2026-06-27' THEN 1
            WHEN date_ny <= DATE '2026-07-03' THEN 2
            WHEN date_ny <= DATE '2026-07-07' THEN 3
            WHEN date_ny <= DATE '2026-07-11' THEN 4
            WHEN date_ny <= DATE '2026-07-15' THEN 5
            WHEN date_ny =  DATE '2026-07-18' THEN 6
            WHEN date_ny =  DATE '2026-07-19' THEN 7 END AS stage_order
FROM f
ORDER BY kickoff_utc;
