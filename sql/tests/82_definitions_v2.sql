-- test: v2 known answer (2026-11-08): tournament newcomers, normal, entry up to Jul 19
SELECT sum(wallets), sum(converted_7d), sum(returned), sum(returned_3_dates), sum(returned_both_months)
FROM mart_v2_headline WHERE entry_period = 'tournament' AND tenure = 'new' AND wallet_type = 'normal'
HAVING sum(wallets) <> 125551 OR sum(converted_7d) <> 29338 OR sum(returned) <> 13008
    OR sum(returned_3_dates) <> 7511 OR sum(returned_both_months) <> 5293
-- test: v2 population = all wallets except the 368 that entered after the final
SELECT count(*) FROM v_wallet_v2 WHERE in_v2_population HAVING count(*) <> 526883 - 368
-- test: returned means active in month 2 or 3, and the strict variants imply returned
SELECT wallet_id FROM v_wallet_v2
WHERE returned <> (active_m2 OR active_m3) OR (returned_3_dates AND NOT returned) OR (returned_both_months AND NOT returned)
-- test: a v2 return is always inside the v1 post-final window
SELECT wallet_id FROM v_wallet_v2 WHERE returned AND NOT retained_90d
-- test: every wallet with post-final other-market trading has one staging row
SELECT count(*) FROM stg_wallet_return_v2 HAVING count(*) <> (SELECT sum(retained_90d::int) FROM v_wallet)
-- test: the headline mart adds up to the view
SELECT 1 FROM (SELECT sum(wallets) w, sum(returned) r FROM mart_v2_headline) m,
              (SELECT count(*) w, sum(returned::int) r FROM v_wallet_v2 WHERE in_v2_population) v
WHERE m.w <> v.w OR m.r <> v.r
