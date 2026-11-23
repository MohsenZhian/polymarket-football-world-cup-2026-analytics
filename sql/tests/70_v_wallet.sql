-- test: entry periods match the counts agreed on 2026-10-24
SELECT entry_period, count(*), sum(is_new::int) FROM v_wallet GROUP BY 1
HAVING (entry_period = 'early' AND (count(*) <> 153647 OR sum(is_new::int) <> 12273))
    OR (entry_period = 'build_up' AND (count(*) <> 51485 OR sum(is_new::int) <> 8306))
    OR (entry_period = 'tournament' AND (count(*) <> 321751 OR sum(is_new::int) <> 126076))
-- test: every wallet has an entry period and a tenure
SELECT wallet_id FROM v_wallet WHERE entry_period IS NULL OR tenure IS NULL
-- test: wallet types match the counts agreed on 2026-10-24
SELECT wallet_type, count(*) FROM v_wallet GROUP BY 1
HAVING (wallet_type = 'market_maker' AND count(*) <> 7969)
-- test: every wallet has a type
SELECT wallet_id FROM v_wallet WHERE wallet_type IS NULL
-- test: conversion counts for new wallets, combos counted by their legs (2026-10-25); the
-- 30-day counts match an independent per-batch query (39.2% and 30.3%)
SELECT entry_period, sum(converted_7d::int), sum(converted_30d::int) FROM v_wallet WHERE is_new GROUP BY 1
HAVING (entry_period = 'build_up'   AND (sum(converted_7d::int) <> 2790  OR sum(converted_30d::int) <> 3254))
    OR (entry_period = 'tournament' AND (sum(converted_7d::int) <> 29596 OR sum(converted_30d::int) <> 38191))
-- test: conversion population = new wallets of build-up and tournament (8,306 + 126,076)
SELECT count(*) FROM v_wallet WHERE in_conversion_population HAVING count(*) <> 8306 + 126076
-- test: retention known answer: 184,396 wallets traded an other market in the 90 days after the final
SELECT sum(retained_90d::int) FROM v_wallet HAVING sum(retained_90d::int) <> 184396
-- test: retained wallets traded other markets only inside the post-final window
SELECT wallet_id FROM v_wallet
WHERE retained_90d AND (first_post_final_other_trade_date < DATE '2026-07-20' OR first_post_final_other_trade_date > DATE '2026-10-17' OR post_final_trades_other = 0)
