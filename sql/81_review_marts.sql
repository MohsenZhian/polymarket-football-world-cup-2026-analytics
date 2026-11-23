-- Review corrections 2026-10-31. Exact epoch boundaries, half-open windows.
-- Original quality table stays descriptive; only this subset separates features
-- from the fixed post-final outcome. A different entry mix is NOT a leakage effect.
CREATE OR REPLACE TABLE mart_conv_quality_mature AS
SELECT * FROM mart_conv_quality WHERE features_end_before_post_final;

CREATE OR REPLACE TABLE mart_overlap_audit AS
SELECT entry_period, wallet_type,
       count(*) AS converters_30d,
       count(*) FILTER (WHERE NOT features_30d_before_post_final) AS overlapping_windows,
       count(*) FILTER (WHERE first_other_trade_ts >= epoch(TIMESTAMPTZ '2026-07-20 04:00:00+00')) AS first_conversion_in_outcome_window
FROM v_wallet WHERE in_conversion_population AND converted_30d GROUP BY ALL;

-- Conversion curve with the adopted combo-leg classification, with/without
-- retrospective wallet-type labels. Do not interpret these labels as entry-time features.
CREATE OR REPLACE TABLE mart_conv_curve_segmented AS
SELECT entry_period, wallet_type, d.day, count(*) AS population,
       count(*) FILTER (WHERE first_other_trade_ts < first_wc_trade_ts + d.day * 86400) AS converted,
       count(*) FILTER (WHERE first_wc_trade_ts + d.day * 86400 <= epoch(TIMESTAMPTZ '2026-10-18 04:00:00+00')) AS eligible_population,
       count(*) FILTER (WHERE first_wc_trade_ts + d.day * 86400 <= epoch(TIMESTAMPTZ '2026-10-18 04:00:00+00')
                         AND first_other_trade_ts < first_wc_trade_ts + d.day * 86400) AS converted_eligible
FROM v_wallet, range(1, 91) d(day) WHERE in_conversion_population GROUP BY ALL;

CREATE OR REPLACE TABLE mart_conversion_return_separated AS
SELECT v.entry_period, v.wallet_type,
       CAST(date_trunc('week', v.first_wc_date_ny) AS DATE) AS entry_week,
       v.first_wc_family AS entry_family, n.feature_days,
       coalesce(v.first_other_trade_ts < v.first_wc_trade_ts + n.feature_days * 86400, false) AS converted_in_feature_window,
       count(*) AS wallets, sum(v.retained_90d::int) AS post_final_participants
FROM v_wallet v, (VALUES (7), (30)) n(feature_days)
WHERE v.in_conversion_population
  AND CASE WHEN n.feature_days = 7 THEN v.features_7d_before_post_final ELSE v.features_30d_before_post_final END
GROUP BY ALL;

-- Closing timestamp is ONLY a proxy, not verified knowledge/resolution time.
CREATE OR REPLACE TABLE mart_first_direction_timing AS
SELECT v.entry_period, v.wallet_type,
       v.first_wc_bet_result AS first_direction_settlement_outcome,
       CASE WHEN NOT v.converted_30d THEN 'not converted within 30d'
            WHEN m.closed_at IS NULL THEN 'close time unknown'
            WHEN to_timestamp(v.first_other_trade_ts) < m.closed_at THEN 'conversion before recorded close'
            ELSE 'conversion at or after recorded close' END AS conversion_timing_vs_close,
       count(*) AS wallets,
       sum((v.in_conversion_population AND v.converted_30d)::int) AS converters_30d,
       sum(v.retained_90d::int) AS post_final_participants,
       count(*) FILTER (WHERE v.first_wc_market_pnl IS NULL) AS pnl_unknown,
       count(*) FILTER (WHERE v.first_wc_bet_result = 'lost' AND v.first_wc_market_pnl > 0) AS losing_direction_positive_market_pnl
FROM v_wallet v JOIN dim_market m ON m.condition_id = v.first_wc_condition_id
WHERE v.is_new GROUP BY ALL;

CREATE OR REPLACE TABLE mart_after_final_sensitivity AS
SELECT entry_period, tenure, wallet_type, entered_after_final,
       count(*) AS wallets,
       sum(in_conversion_population::int) AS conversion_population,
       sum((in_conversion_population AND converted_30d)::int) AS converted_30d,
       sum(retained_90d::int) AS post_final_participants
FROM v_wallet GROUP BY ALL;

CREATE OR REPLACE TABLE mart_pnl_coverage AS
WITH p AS (
    SELECT wallet_id, count(*) AS markets,
           count(*) FILTER (WHERE pnl_at_resolution IS NULL) AS unknown_markets,
           sum(pnl_at_resolution) AS known_market_pnl
    FROM fact_wallet_market GROUP BY 1
)
SELECT v.entry_period, v.tenure, v.wallet_type, count(*) AS wallets,
       sum(p.markets) AS wallet_markets, sum(p.unknown_markets) AS unknown_wallet_markets,
       count(*) FILTER (WHERE p.unknown_markets > 0) AS incomplete_wallets,
       count(*) FILTER (WHERE p.unknown_markets = 0 AND p.known_market_pnl > 0) AS profitable_complete_wallets,
       sum(p.known_market_pnl) AS known_market_pnl
FROM v_wallet v JOIN p USING (wallet_id) GROUP BY ALL;
