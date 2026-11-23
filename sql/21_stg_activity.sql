-- Layer 2: stg_activity = raw activity with helper columns (a view, no copy).
--   ts_utc / date_ny : time in UTC and the New York calendar date (decision 2)
--   is_wc            : row belongs to a World Cup market
--   is_other         : row belongs to a market that counts as "other markets" for
--                      conversion and retention (dim_market.counts_as_other: every named
--                      non-World-Cup market and combos with a non-World-Cup leg)
--   is_valid         : FALSE for anomalous TRADE rows (no conditionId, price missing,
--                      not finite or outside [0, 1], size or USD missing, side not
--                      BUY/SELL), excluded from metrics (decision 17; 8 rows in the
--                      snapshot). Never NULL: every missing value counts as invalid.
CREATE OR REPLACE VIEW stg_activity AS
SELECT w.wallet_id,
       a."timestamp" AS ts,
       to_timestamp(a."timestamp") AS ts_utc,
       CAST(timezone('America/New_York', to_timestamp(a."timestamp")) AS DATE) AS date_ny,
       a.type,
       a.conditionId AS condition_id,
       a.asset, a.side, a.outcome, a.outcomeIndex AS outcome_index,
       a.size, a.usdcSize AS usd, a.price,
       a.transactionHash AS tx_hash,
       a.slug, a.eventSlug AS event_slug,
       a.conditionId IN (SELECT condition_id FROM dim_market WHERE is_world_cup) AS is_wc,
       a.conditionId IN (SELECT condition_id FROM dim_market WHERE counts_as_other) AS is_other,
       NOT coalesce(a.type = 'TRADE' AND (a.conditionId IS NULL OR a.price IS NULL OR NOT isfinite(a.price)
                                          OR a.price < 0 OR a.price > 1 OR a.size IS NULL OR a.usdcSize IS NULL
                                          OR a.side IS NULL OR a.side NOT IN ('BUY', 'SELL')), false) AS is_valid
FROM raw_activity a
JOIN wallet_map w ON w.wallet_bin = a.proxyWallet;
