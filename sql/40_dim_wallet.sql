-- dim_wallet: one row per wallet (526,883), facts only (decision: store facts, not labels).
-- Entry = first World Cup TRADE (decision 3); ties at the same second are broken by
-- the larger trade, then by market id. New = no TRADE in any market before entry (decision 4).
CREATE OR REPLACE TABLE dim_wallet AS
WITH e AS (
    SELECT wallet_id,
           min(ts) AS first_wc_trade_ts,
           first(condition_id ORDER BY ts, usd DESC, condition_id) AS first_wc_condition_id,
           first(usd ORDER BY ts, usd DESC, condition_id) AS first_wc_trade_usd,
           first(side ORDER BY ts, usd DESC, condition_id) AS first_wc_side,
           first(outcome_index ORDER BY ts, usd DESC, condition_id) AS first_wc_outcome_index,
           first(price ORDER BY ts, usd DESC, condition_id) AS first_wc_price,
           count(*) AS trades_wc,
           sum(usd) AS usd_wc,
           count(DISTINCT condition_id) AS markets_wc
    FROM fact_wc_trade GROUP BY 1
), a AS (
    SELECT s.wallet_id,
           min(s.ts) AS first_activity_ts,
           min(s.ts) FILTER (WHERE s.type = 'TRADE' AND s.is_valid) AS first_trade_ts,
           min(s.ts) FILTER (WHERE s.type = 'DEPOSIT') AS first_deposit_ts,
           max(s.ts) AS last_activity_ts,
           max(s.ts) FILTER (WHERE s.type = 'TRADE' AND s.is_valid) AS last_trade_ts,
           count(*) FILTER (WHERE s.type = 'TRADE' AND s.is_valid) AS trades_total,
           coalesce(sum(s.usd) FILTER (WHERE s.type = 'TRADE' AND s.is_valid), 0) AS usd_total,
           count(*) FILTER (WHERE s.ts < e.first_wc_trade_ts) AS activity_before_entry,
           count(*) FILTER (WHERE s.ts < e.first_wc_trade_ts AND s.type = 'TRADE' AND s.is_valid) AS trades_before_entry,
           coalesce(sum(s.usd) FILTER (WHERE s.ts < e.first_wc_trade_ts AND s.type = 'TRADE' AND s.is_valid), 0) AS usd_before_entry,
           -- conversion facts (decision 12): first trade in an "other" market (is_other: named
           -- non-World-Cup markets and combos with a non-World-Cup leg) at or after entry, and such trades in the 30 days after entry (window from the wallet's own entry)
           min(s.ts) FILTER (WHERE s.type = 'TRADE' AND s.is_valid AND s.is_other AND s.ts >= e.first_wc_trade_ts) AS first_other_trade_ts,
           count(*) FILTER (WHERE s.type = 'TRADE' AND s.is_valid AND s.is_other
                              AND s.ts >= e.first_wc_trade_ts AND s.ts < e.first_wc_trade_ts + 30 * 86400) AS other_trades_30d,
           arg_min(s.condition_id, s.ts) FILTER (WHERE s.type = 'TRADE' AND s.is_valid AND s.is_other AND s.ts >= e.first_wc_trade_ts) AS first_other_condition_id,
           -- conversion quality: activity in other markets in the 30 days after entry
           coalesce(sum(s.usd) FILTER (WHERE s.type = 'TRADE' AND s.is_valid AND s.is_other
                              AND s.ts >= e.first_wc_trade_ts AND s.ts < e.first_wc_trade_ts + 30 * 86400), 0) AS other_usd_30d,
           count(DISTINCT s.date_ny) FILTER (WHERE s.type = 'TRADE' AND s.is_valid AND s.is_other
                              AND s.ts >= e.first_wc_trade_ts AND s.ts < e.first_wc_trade_ts + 30 * 86400) AS other_days_30d,
           count(DISTINCT s.condition_id) FILTER (WHERE s.type = 'TRADE' AND s.is_valid AND s.is_other
                              AND s.ts >= e.first_wc_trade_ts AND s.ts < e.first_wc_trade_ts + 30 * 86400) AS other_markets_30d,
           -- first week after entry (all markets), for "first-week behaviour vs retention"
           count(*) FILTER (WHERE s.type = 'TRADE' AND s.is_valid
                              AND s.ts >= e.first_wc_trade_ts AND s.ts < e.first_wc_trade_ts + 7 * 86400) AS trades_7d,
           coalesce(sum(s.usd) FILTER (WHERE s.type = 'TRADE' AND s.is_valid
                              AND s.ts >= e.first_wc_trade_ts AND s.ts < e.first_wc_trade_ts + 7 * 86400), 0) AS usd_7d,
           count(DISTINCT s.date_ny) FILTER (WHERE s.type = 'TRADE' AND s.is_valid
                              AND s.ts >= e.first_wc_trade_ts AND s.ts < e.first_wc_trade_ts + 7 * 86400) AS active_days_7d,
           count(DISTINCT s.condition_id) FILTER (WHERE s.type = 'TRADE' AND s.is_valid
                              AND s.ts >= e.first_wc_trade_ts AND s.ts < e.first_wc_trade_ts + 7 * 86400) AS markets_7d
    FROM stg_activity s JOIN e USING (wallet_id)
    GROUP BY 1
), p AS (
    -- post-final window: 2026-07-20 .. 2026-10-17 (New York dates), trades in "other" markets only (decision 11)
    SELECT wallet_id,
           min(date_ny) FILTER (WHERE trades_other > 0) AS first_post_final_other_trade_date,
           count(*) FILTER (WHERE trades_other > 0) AS post_final_active_days,
           sum(trades_other) AS post_final_trades_other,
           sum(usd_other) AS post_final_usd_other
    FROM fact_wallet_day
    WHERE date_ny BETWEEN DATE '2026-07-20' AND DATE '2026-10-17'
    GROUP BY 1
)
SELECT w.wallet_id,
       a.first_activity_ts, a.first_trade_ts, a.first_deposit_ts,
       e.first_wc_trade_ts,
       CAST(timezone('America/New_York', to_timestamp(e.first_wc_trade_ts)) AS DATE) AS first_wc_date_ny,
       e.first_wc_condition_id,
       e.first_wc_trade_usd, e.first_wc_side, e.first_wc_outcome_index, e.first_wc_price,
       -- result of the first World Cup trade, from the market's final payout: a BUY won if the
       -- bought outcome paid 1, a SELL won if the sold outcome paid 0; 'split' = settled 50/50
       CASE WHEN m.payout_first IS NULL THEN NULL
            WHEN m.payout_first = 0.5 THEN 'split'
            WHEN (CASE WHEN e.first_wc_outcome_index = 0 THEN m.payout_first ELSE 1 - m.payout_first END = 1)
                 = (e.first_wc_side = 'BUY') THEN 'won'
            ELSE 'lost' END AS first_wc_bet_result,
       fm.pnl_at_resolution AS first_wc_market_pnl,   -- the whole position in the entry market, valued at payout
       m.family AS first_wc_family,
       m.event_group AS first_wc_event_group,
       m.market_type AS first_wc_market_type,
       m.fixture_id AS first_wc_fixture_id,
       f.stage AS first_wc_stage,
       a.trades_before_entry = 0 AS is_new,
       a.activity_before_entry > 0 AS had_activity_before_entry,
       a.trades_before_entry, a.usd_before_entry,
       a.first_other_trade_ts, a.first_other_condition_id,
       a.other_trades_30d, a.other_usd_30d, a.other_days_30d, a.other_markets_30d,
       a.trades_7d, a.usd_7d, a.active_days_7d, a.markets_7d,
       e.trades_wc, e.usd_wc, e.markets_wc,
       a.trades_total, a.usd_total,
       a.last_activity_ts, a.last_trade_ts,
       CAST(timezone('America/New_York', to_timestamp(e.first_wc_trade_ts)) AS DATE) > DATE '2026-07-19' AS entered_after_final,
       p.first_post_final_other_trade_date,
       coalesce(p.post_final_active_days, 0) AS post_final_active_days,
       coalesce(p.post_final_trades_other, 0) AS post_final_trades_other,
       coalesce(p.post_final_usd_other, 0) AS post_final_usd_other,
       CAST(NULL AS VARCHAR) AS bot_flag   -- decision 16, filled after looking at the distributions
FROM wallet_map w
JOIN e USING (wallet_id)
JOIN a USING (wallet_id)
LEFT JOIN p USING (wallet_id)
LEFT JOIN dim_market m ON m.condition_id = e.first_wc_condition_id
LEFT JOIN fact_wallet_market fm ON fm.wallet_id = w.wallet_id AND fm.condition_id = e.first_wc_condition_id
LEFT JOIN dim_fixture f ON f.fixture_id = m.fixture_id;
