-- test: segments cover every wallet once, and agree with v_wallet on conversion and retention
SELECT sum(wallets), sum(converted_30d), sum(retained_90d) FROM mart_wallet_segments
HAVING sum(wallets) <> 526883 OR sum(converted_30d) <> 3254 + 38191 OR sum(retained_90d) <> 184396
-- test: monthly activity never exceeds retained wallets, and retained = active in at least one month
SELECT entry_period, tenure, wallet_type FROM mart_wallet_segments
GROUP BY ALL
HAVING sum(active_m1) > sum(retained_90d) OR sum(active_m3) > sum(retained_90d) OR sum(active_all_3_months) > sum(active_m2)
UNION ALL
SELECT 'retained without a month', NULL, NULL
FROM (SELECT count(*) n FROM v_wallet v LEFT JOIN stg_wallet_post_final p USING (wallet_id)
      WHERE v.retained_90d AND NOT coalesce(p.active_m1 OR p.active_m2 OR p.active_m3, false)) WHERE n > 0
-- test: daily entries add up to all wallets
SELECT sum(entrants), sum(new_wallets) FROM mart_acq_daily HAVING sum(entrants) <> 526883 OR sum(new_wallets) <> 146655
-- test: 104 fixtures, every one with trades
SELECT count(*), count(trades) FROM mart_fixture HAVING count(*) <> 104 OR count(trades) <> 104
-- test: stage totals add up to the whole World Cup (dollars and volume)
SELECT s.u, t.u FROM (SELECT sum(usd_traded) u, sum(volume_shares) v FROM mart_stage) s,
     (SELECT sum(usd) / 2 u, sum(size) / 2 v FROM fact_wc_trade) t
WHERE abs(s.u - t.u) > 1 OR abs(s.v - t.v) > 1
-- test: every team has its matches (48 teams, 3 to 8 matches)
SELECT team_code, matches FROM mart_team WHERE matches IS NULL OR matches NOT BETWEEN 3 AND 8
-- test: no placeholder or alias key is left in mart_subject
SELECT subject_key FROM mart_subject
WHERE subject_key IN (SELECT subject_key FROM seed_subject_aliases) OR subject_key LIKE 'player %' OR subject_key LIKE 'a player representing%'
-- test: conversion curve reaches the 30-day headline on day 30
SELECT c.entry_period, c.converted FROM mart_conv_curve c
WHERE c.day = 30 AND c.converted <> CASE c.entry_period WHEN 'build_up' THEN 3254 ELSE 38191 END
-- test: conversion quality covers every 30-day converter
SELECT sum(wallets) FROM mart_conv_quality HAVING sum(wallets) <> 3254 + 38191
-- test: calibration bins are inside [0, 1) and prices in the bin
SELECT event_group, bin_from FROM mart_calibration WHERE bin_from < 0 OR bin_from > 0.9 OR avg_price < bin_from - 1e-9 OR avg_price > bin_from + 0.1 + 1e-9
-- test: first-bet mart covers every new wallet, and every first bet has a result
SELECT sum(wallets), sum(wallets) FILTER (WHERE first_direction_settlement_outcome IS NULL) FROM mart_first_bet
HAVING sum(wallets) <> 146655 OR sum(wallets) FILTER (WHERE first_direction_settlement_outcome IS NULL) > 0
