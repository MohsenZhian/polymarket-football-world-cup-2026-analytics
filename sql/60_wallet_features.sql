-- wallet_features: behaviour measures per wallet over its whole history (up to the
-- cutoff), used to look for bots, market makers and farming wallets (decision 16).
-- No labels here: thresholds are chosen after looking at the distributions.
-- Notes:
--   * several rows in the same second are normal (one order filled by several
--     makers), so speed is measured in transactions, not rows;
--   * MAKER_REBATE / REWARD are paid by Polymarket for providing liquidity
--     (resting orders), the clearest market-maker signal in /activity;
--   * approx_* functions keep the 785M-row pass fast (error ~1-2%).
CREATE OR REPLACE TABLE wallet_features AS
WITH a AS (
    SELECT wallet_id,
           count(*) FILTER (WHERE type = 'TRADE' AND is_valid) AS trades,
           count(*) FILTER (WHERE type = 'TRADE' AND is_valid AND side = 'SELL') AS sells,
           approx_count_distinct(tx_hash) FILTER (WHERE type = 'TRADE' AND is_valid) AS trade_txs,
           approx_count_distinct(date_trunc('hour', ts_utc)) FILTER (WHERE type = 'TRADE' AND is_valid) AS trade_hours,
           approx_count_distinct(condition_id) FILTER (WHERE type = 'TRADE' AND is_valid) AS markets_traded,
           approx_quantile(usd, 0.5) FILTER (WHERE type = 'TRADE' AND is_valid) AS median_trade_usd,
           count(*) FILTER (WHERE type = 'MAKER_REBATE') AS maker_rebates,
           count(DISTINCT date_ny) FILTER (WHERE type = 'MAKER_REBATE') AS maker_rebate_days,
           coalesce(sum(usd) FILTER (WHERE type = 'MAKER_REBATE'), 0) AS maker_rebate_usd,
           count(*) FILTER (WHERE type = 'REWARD') AS rewards,
           count(DISTINCT date_ny) FILTER (WHERE type = 'REWARD') AS reward_days,
           -- a wallet can get several REWARD/MAKER_REBATE rows on one day, so "days" are counted distinct
           count(DISTINCT date_ny) FILTER (WHERE type IN ('REWARD', 'MAKER_REBATE')) AS paid_days,
           coalesce(sum(usd) FILTER (WHERE type = 'REWARD'), 0) AS reward_usd
    FROM stg_activity
    GROUP BY 1
), d AS (
    SELECT wallet_id,
           count(*) FILTER (WHERE trades_wc + trades_other + trades_combo_excluded > 0) AS active_trade_days,
           max(trades_wc + trades_other + trades_combo_excluded) AS max_trades_in_a_day
    FROM fact_wallet_day GROUP BY 1
), m AS (
    SELECT wallet_id, count(*) FILTER (WHERE buys > 0 AND sells > 0) AS wc_two_sided_markets
    FROM fact_wallet_market GROUP BY 1
)
SELECT w.wallet_id,
       a.trades, a.trade_txs, d.active_trade_days, a.markets_traded,
       a.trades / nullif(d.active_trade_days, 0) AS trades_per_active_day,
       a.trade_txs / nullif(d.active_trade_days, 0) AS txs_per_active_day,
       d.max_trades_in_a_day,
       a.trade_hours / nullif(d.active_trade_days, 0) AS active_hours_per_day,
       a.sells / nullif(a.trades, 0) AS sell_share,
       a.median_trade_usd,
       a.maker_rebates, a.maker_rebate_days, a.maker_rebate_usd, a.rewards, a.reward_days, a.reward_usd,
       a.paid_days, a.reward_usd + a.maker_rebate_usd AS paid_usd,
       coalesce(m.wc_two_sided_markets, 0) AS wc_two_sided_markets,
       w.markets_wc
FROM dim_wallet w
JOIN a USING (wallet_id)
LEFT JOIN d USING (wallet_id)
LEFT JOIN m USING (wallet_id);
