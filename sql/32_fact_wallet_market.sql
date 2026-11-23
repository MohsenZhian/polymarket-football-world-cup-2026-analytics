-- fact_wallet_market: one row per wallet and World Cup market it traded.
--
-- net_cash_flow_to_cutoff = usd_sold + usd_redeemed + usd_merged - usd_bought - usd_split:
--   the cash that went in and out until the data cutoff. This is NOT profit: shares
--   still held (or won but not redeemed) are worth something (review 2026-10-23,
--   finding A; the column was called realised_pnl before 2026-10-25).
--
-- pnl_at_resolution: profit or loss if every position is valued at the market's final
--   payout (dim_market.payout_first: 1/0 for a resolved market, 0.5/0.5 for a market
--   settled 50/50), whether or not the wallet redeemed:
--     usd_sold - usd_bought - usd_split + usd_merged
--       + net_shares_0 * payout(outcome 0) + net_shares_1 * payout(outcome 1)
--   net shares per outcome = bought - sold (trades of that outcome) + split - merged
--   (a split of $x gives x shares of each outcome; a merge returns them for $x).
--   REDEEM is not added: it only turns held shares into their payout, which is
--   already counted. NULL (has_incomplete_position) when a wallet ends with fewer
--   than -0.01 shares of an outcome, i.e. it got shares outside trades, splits and
--   merges (e.g. a transfer), so its cost is unknown. There are no CONVERSION rows
--   in World Cup markets.
CREATE OR REPLACE TABLE fact_wallet_market AS
WITH t AS (
    SELECT wallet_id, condition_id,
           min(ts) AS first_trade_ts, max(ts) AS last_trade_ts,
           count(*) AS trades,
           count(*) FILTER (WHERE side = 'BUY')  AS buys,
           count(*) FILTER (WHERE side = 'SELL') AS sells,
           coalesce(sum(usd)  FILTER (WHERE side = 'BUY'), 0)  AS usd_bought,
           coalesce(sum(usd)  FILTER (WHERE side = 'SELL'), 0) AS usd_sold,
           coalesce(sum(size) FILTER (WHERE side = 'BUY'), 0)  AS shares_bought,
           coalesce(sum(size) FILTER (WHERE side = 'SELL'), 0) AS shares_sold,
           coalesce(sum(CASE WHEN side = 'BUY' THEN size ELSE -size END) FILTER (WHERE outcome_index = 0), 0) AS trade_shares_0,
           coalesce(sum(CASE WHEN side = 'BUY' THEN size ELSE -size END) FILTER (WHERE outcome_index = 1), 0) AS trade_shares_1
    FROM fact_wc_trade GROUP BY 1, 2
), o AS (
    SELECT wallet_id, condition_id,
           coalesce(sum(usd) FILTER (WHERE type = 'REDEEM'), 0) AS usd_redeemed,
           coalesce(sum(usd) FILTER (WHERE type = 'MERGE'), 0)  AS usd_merged,
           coalesce(sum(usd) FILTER (WHERE type = 'SPLIT'), 0)  AS usd_split
    FROM stg_activity
    WHERE is_wc AND type IN ('REDEEM', 'MERGE', 'SPLIT')
    GROUP BY 1, 2
), p AS (
    SELECT t.*,
           coalesce(o.usd_redeemed, 0) AS usd_redeemed,
           coalesce(o.usd_merged, 0) AS usd_merged,
           coalesce(o.usd_split, 0) AS usd_split,
           t.trade_shares_0 + coalesce(o.usd_split, 0) - coalesce(o.usd_merged, 0) AS net_shares_0,
           t.trade_shares_1 + coalesce(o.usd_split, 0) - coalesce(o.usd_merged, 0) AS net_shares_1,
           m.payout_first
    FROM t
    LEFT JOIN o USING (wallet_id, condition_id)
    JOIN dim_market m USING (condition_id)
)
SELECT wallet_id, condition_id, first_trade_ts, last_trade_ts, trades, buys, sells,
       usd_bought, usd_sold, shares_bought, shares_sold, usd_redeemed, usd_merged, usd_split,
       net_shares_0, net_shares_1,
       usd_sold + usd_redeemed + usd_merged - usd_bought - usd_split AS net_cash_flow_to_cutoff,
       least(net_shares_0, net_shares_1) < -0.01 AS has_incomplete_position,
       CASE WHEN least(net_shares_0, net_shares_1) >= -0.01 AND payout_first IS NOT NULL
            THEN usd_sold - usd_bought - usd_split + usd_merged
                 + greatest(net_shares_0, 0) * payout_first + greatest(net_shares_1, 0) * (1 - payout_first)
       END AS pnl_at_resolution
FROM p;
