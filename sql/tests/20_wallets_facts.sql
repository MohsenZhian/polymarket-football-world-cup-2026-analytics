-- test: wallet_map has 526,883 unique wallets and unique ids
SELECT count(*), count(DISTINCT wallet_id), count(DISTINCT wallet_address) FROM wallet_map
HAVING count(*) <> 526883 OR count(DISTINCT wallet_id) <> 526883 OR count(DISTINCT wallet_address) <> 526883
-- test: every wallet_id has exactly 7 digits
SELECT wallet_id FROM wallet_map WHERE length(CAST(wallet_id AS VARCHAR)) <> 7
-- test: id -> address -> id round trip
SELECT w.wallet_id FROM wallet_map w JOIN raw_wallet_universe u ON u.proxyWallet = w.wallet_address
WHERE '0x' || lower(hex(w.wallet_bin)) <> u.proxyWallet
-- test: World Cup trades on the original 41,589 markets = the validated /activity count (45,520,871)
SELECT count(*) FROM fact_wc_trade t JOIN dim_market m USING (condition_id)
WHERE m.event_id <> 584456 HAVING count(*) <> 45520871
-- test: fact_wallet_day has one row per wallet and date
SELECT wallet_id, date_ny FROM fact_wallet_day GROUP BY 1, 2 HAVING count(*) > 1 LIMIT 5
-- test: fact_wallet_day accounts for every raw row (784,766,294)
SELECT sum(trades_wc + trades_other + trades_combo_excluded + deposits + withdrawals + redeems + other_actions + invalid_rows)
FROM fact_wallet_day HAVING sum(trades_wc + trades_other + trades_combo_excluded + deposits + withdrawals + redeems + other_actions + invalid_rows) <> 784766294
-- test: 8 invalid rows (decision 17)
SELECT sum(invalid_rows) FROM fact_wallet_day HAVING sum(invalid_rows) <> 8
-- test: World Cup trades per day add up to fact_wc_trade
SELECT (SELECT sum(trades_wc) FROM fact_wallet_day), (SELECT count(*) FROM fact_wc_trade)
WHERE (SELECT sum(trades_wc) FROM fact_wallet_day) <> (SELECT count(*) FROM fact_wc_trade)
-- test: fact_wallet_market has one row per wallet and market, trades add up
SELECT count(*) FROM (SELECT wallet_id, condition_id FROM fact_wallet_market GROUP BY 1, 2 HAVING count(*) > 1)
HAVING count(*) > 0
UNION ALL
SELECT (SELECT sum(trades) FROM fact_wallet_market) WHERE (SELECT sum(trades) FROM fact_wallet_market) <> (SELECT count(*) FROM fact_wc_trade)
-- test: dim_wallet has one row per universe wallet
SELECT count(*), count(DISTINCT wallet_id) FROM dim_wallet HAVING count(*) <> 526883 OR count(DISTINCT wallet_id) <> 526883
-- test: entry from /activity is never later than the entry seen by /v2/trades
SELECT d.wallet_id FROM dim_wallet d JOIN wallet_map w USING (wallet_id)
JOIN raw_wallet_universe u ON u.proxyWallet = w.wallet_address
WHERE d.first_wc_trade_ts > u.first_wc_trade_ts
-- test: every entry market is a known World Cup market
SELECT wallet_id FROM dim_wallet WHERE first_wc_family IS NULL
-- test: known answers from the validation step: 146,655 new wallets, 368 entered after the final
SELECT sum(is_new::int), sum(entered_after_final::int) FROM dim_wallet
HAVING sum(is_new::int) <> 146655 OR sum(entered_after_final::int) <> 368
-- test: is_valid is never NULL, and every valid TRADE row has a market, a finite price in [0, 1], size, USD and a side
SELECT type, price, size, usd, side FROM stg_activity
WHERE is_valid IS NULL
   OR (type = 'TRADE' AND is_valid AND (condition_id IS NULL OR price IS NULL OR NOT isfinite(price) OR price NOT BETWEEN 0 AND 1
                                         OR size IS NULL OR usd IS NULL OR side NOT IN ('BUY', 'SELL')))
LIMIT 5
-- test: P&L at resolution is known for at least 98% of wallet-market rows
SELECT count(*), count(*) FILTER (WHERE has_incomplete_position) FROM fact_wallet_market
HAVING count(*) FILTER (WHERE has_incomplete_position) > 0.02 * count(*)
-- test: P&L is nearly zero-sum over all wallets (the universe holds every trader of these markets;
-- the gap is fees: -0.66% of dollars bought on 2026-10-25)
SELECT sum(pnl_at_resolution), sum(usd_bought) FILTER (WHERE pnl_at_resolution IS NOT NULL) FROM fact_wallet_market
HAVING abs(sum(pnl_at_resolution)) > 0.02 * sum(usd_bought) FILTER (WHERE pnl_at_resolution IS NOT NULL)
