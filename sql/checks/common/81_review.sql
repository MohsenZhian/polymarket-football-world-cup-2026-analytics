-- test: wallet keys are unique
SELECT wallet_id FROM v_wallet GROUP BY 1 HAVING count(*) <> 1
-- test: no fact market or wallet can be lost in joins
SELECT DISTINCT t.condition_id FROM fact_wc_trade t ANTI JOIN dim_market m USING(condition_id)
UNION ALL SELECT CAST(t.wallet_id AS VARCHAR) FROM fact_wc_trade t ANTI JOIN dim_wallet w USING(wallet_id)
-- test: segments and first-direction tables reconcile to the wallet population
SELECT 'segments' WHERE (SELECT sum(wallets) FROM mart_wallet_segments) <> (SELECT count(*) FROM v_wallet)
UNION ALL SELECT 'direction' WHERE (SELECT sum(wallets) FROM mart_first_bet) <> (SELECT count(*) FROM v_wallet WHERE is_new)
-- test: descriptive quality partitions every converter once
SELECT 'quality total' WHERE (SELECT coalesce(sum(wallets),0) FROM mart_conv_quality) <>
 (SELECT count(*) FROM v_wallet WHERE in_conversion_population AND converted_30d)
-- test: mature converter subset excludes every overlapping feature window
SELECT 'mature total' WHERE (SELECT coalesce(sum(wallets),0) FROM mart_conv_quality_mature) <>
 (SELECT count(*) FROM v_wallet WHERE in_conversion_population AND converted_30d AND features_30d_before_post_final)
UNION ALL SELECT 'overlap' WHERE EXISTS (SELECT 1 FROM mart_conv_quality_mature WHERE NOT features_end_before_post_final)
-- test: first-week subset has exact temporal separation
SELECT 'first week total' WHERE (SELECT coalesce(sum(wallets),0) FROM mart_first_week) <>
 (SELECT count(*) FROM v_wallet WHERE in_conversion_population AND features_7d_before_post_final)
-- test: no row duplicated across time-separated conversion strata
SELECT n.feature_days FROM (VALUES (7), (30)) n(feature_days)
WHERE (SELECT coalesce(sum(wallets),0) FROM mart_conversion_return_separated m WHERE m.feature_days=n.feature_days) <>
 (SELECT count(*) FROM v_wallet WHERE in_conversion_population AND
 CASE WHEN n.feature_days=7 THEN features_7d_before_post_final ELSE features_30d_before_post_final END)
-- test: segmented conversion curve agrees with headline and is monotonic
SELECT s.entry_period, s.day FROM
 (SELECT entry_period, day, sum(converted) AS converted FROM mart_conv_curve_segmented GROUP BY entry_period, day) s
 FULL OUTER JOIN mart_conv_curve c USING(entry_period,day)
WHERE s.converted IS DISTINCT FROM c.converted
UNION ALL SELECT entry_period, day FROM (
 SELECT *, lag(converted) OVER(PARTITION BY entry_period,wallet_type ORDER BY day) AS prev
 FROM mart_conv_curve_segmented) WHERE converted < prev OR converted > population
-- test: calibration keeps all eligible markets without outcome-based exclusions
SELECT 'calibration total' WHERE (SELECT coalesce(sum(markets),0) FROM mart_calibration) <> (SELECT count(*) FROM stg_calibration_market)
-- test: conversion follow-up denominators reconcile and all 30-day entrants are eligible
SELECT 'eligibility' FROM mart_conv_curve
WHERE eligible_population > population OR converted_eligible > eligible_population
 OR (day=30 AND (eligible_population<>population OR converted_eligible<>converted))
UNION ALL
SELECT 'segmented eligibility' FROM mart_conv_curve_segmented
WHERE eligible_population > population OR converted_eligible > eligible_population
 OR (day=30 AND (eligible_population<>population OR converted_eligible<>converted))
-- test: pnl coverage and after-final sensitivity exhaust population
SELECT 'pnl' WHERE (SELECT sum(wallets) FROM mart_pnl_coverage) <> (SELECT count(*) FROM v_wallet)
UNION ALL SELECT 'after final' WHERE (SELECT sum(wallets) FROM mart_after_final_sensitivity) <> (SELECT count(*) FROM v_wallet)
