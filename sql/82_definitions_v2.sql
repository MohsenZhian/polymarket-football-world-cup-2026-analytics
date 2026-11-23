-- Headline definitions v2 (owner, 2026-11-08; docs/analysis_design.md, top section).
--   conversion = at least one TRADE in an other market (is_other) within 7 days (168 h)
--                of the wallet's own first World Cup trade: v_wallet.converted_7d
--   return     = at least one TRADE in an other market on a New York date from
--                2026-08-19 to 2026-10-17 (months 2 and 3 after the final). Month 1
--                (2026-07-20 .. 08-18) is kept for the monthly curve but is not "return":
--                it carries post-event spill-over and overlaps late entrants' conversion.
-- Strict variants: >= 3 active return dates, or active in both months 2 and 3.
-- Population for v2 headline rates: first World Cup trade on or before 2026-07-19
-- (in_v2_population); the 368 after-final entrants are excluded because their 7-day
-- window falls inside the post-final period.
-- The v1 columns (converted_30d, retained_90d) and marts stay unchanged as sensitivity.

CREATE OR REPLACE TABLE stg_wallet_return_v2 AS
SELECT wallet_id,
       bool_or(date_ny BETWEEN DATE '2026-07-20' AND DATE '2026-08-18') AS active_m1,
       bool_or(date_ny BETWEEN DATE '2026-08-19' AND DATE '2026-09-17') AS active_m2,
       bool_or(date_ny BETWEEN DATE '2026-09-18' AND DATE '2026-10-17') AS active_m3,
       count(DISTINCT date_ny) FILTER (WHERE date_ny BETWEEN DATE '2026-08-19' AND DATE '2026-10-17') AS return_dates,
       coalesce(sum(usd_other) FILTER (WHERE date_ny BETWEEN DATE '2026-08-19' AND DATE '2026-10-17'), 0) AS return_usd_other
FROM fact_wallet_day
WHERE trades_other > 0 AND date_ny BETWEEN DATE '2026-07-20' AND DATE '2026-10-17'
GROUP BY 1;

CREATE OR REPLACE VIEW v_wallet_v2 AS
SELECT v.*,
       v.first_wc_date_ny <= DATE '2026-07-19' AS in_v2_population,
       coalesce(r.active_m1, false) AS active_m1,
       coalesce(r.active_m2, false) AS active_m2,
       coalesce(r.active_m3, false) AS active_m3,
       coalesce(r.return_dates, 0) AS return_dates,
       coalesce(r.return_usd_other, 0) AS return_usd_other,
       coalesce(r.return_dates, 0) > 0 AS returned,
       coalesce(r.return_dates, 0) >= 3 AS returned_3_dates,
       coalesce(r.active_m2 AND r.active_m3, false) AS returned_both_months
FROM v_wallet v
LEFT JOIN stg_wallet_return_v2 r USING (wallet_id);

-- headline table: entry period x tenure x wallet type
CREATE OR REPLACE TABLE mart_v2_headline AS
SELECT entry_period, tenure, wallet_type,
       count(*) AS wallets,
       sum(converted_7d::int) AS converted_7d,
       sum(returned::int) AS returned,
       sum(returned_3_dates::int) AS returned_3_dates,
       sum(returned_both_months::int) AS returned_both_months,
       sum(active_m1::int) AS active_m1, sum(active_m2::int) AS active_m2, sum(active_m3::int) AS active_m3,
       sum(return_usd_other) AS return_usd_other
FROM v_wallet_v2 WHERE in_v2_population GROUP BY ALL;

-- by entry week and by entry stage (newcomers), for cohort checks
CREATE OR REPLACE TABLE mart_v2_cohorts AS
SELECT tenure, wallet_type,
       CAST(date_trunc('week', first_wc_date_ny) AS DATE) AS entry_week,
       coalesce(first_wc_stage, first_wc_family) AS entry_stage,
       count(*) AS wallets, sum(converted_7d::int) AS converted_7d, sum(returned::int) AS returned,
       sum(returned_3_dates::int) AS returned_3_dates
FROM v_wallet_v2 WHERE in_v2_population AND entry_period = 'tournament' GROUP BY ALL;
