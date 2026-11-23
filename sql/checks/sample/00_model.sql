-- test: sample is nonempty and covers every universe wallet
SELECT 'wallet coverage' WHERE (SELECT count(*) FROM dim_wallet) = 0
 OR (SELECT count(*) FROM dim_wallet) <> (SELECT count(*) FROM raw_wallet_universe)
-- test: world cup trade count reconciles to valid raw rows
SELECT 'trade coverage' WHERE (SELECT count(*) FROM fact_wc_trade) <>
 (SELECT count(*) FROM stg_activity WHERE type = 'TRADE' AND is_valid AND is_wc)
-- test: daily aggregates reconcile to all valid trades
SELECT 'daily trades' WHERE
 (SELECT sum(trades_wc + trades_other + trades_combo_excluded) FROM fact_wallet_day) <>
 (SELECT count(*) FROM stg_activity WHERE type = 'TRADE' AND is_valid)
-- test: sample exercises other markets and combos
SELECT 'no other trade' WHERE NOT EXISTS (SELECT 1 FROM stg_activity WHERE type = 'TRADE' AND is_other)
UNION ALL SELECT 'no combo' WHERE NOT EXISTS (SELECT 1 FROM raw_activity WHERE isCombo)
