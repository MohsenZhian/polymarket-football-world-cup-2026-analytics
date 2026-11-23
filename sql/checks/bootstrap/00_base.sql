-- test: base market keys are present and unique
SELECT condition_id FROM dim_market GROUP BY 1 HAVING condition_id IS NULL OR count(*) <> 1
-- test: base market coverage matches the spreadsheet
SELECT (SELECT count(*) FROM dim_market) AS markets
WHERE (SELECT count(*) FROM dim_market) <> (SELECT count(*) FROM raw_market_universe)
-- test: bootstrap has raw histories and wallet universe
SELECT 'missing histories' WHERE NOT EXISTS (SELECT 1 FROM raw_activity LIMIT 1)
UNION ALL SELECT 'missing wallets' WHERE NOT EXISTS (SELECT 1 FROM raw_wallet_universe LIMIT 1)
-- test: bootstrap does not create enrichment views or final wallet tables
SELECT table_name FROM information_schema.tables
WHERE table_name IN ('raw_gamma_events', 'raw_combo_legs', 'dim_wallet', 'v_wallet')
