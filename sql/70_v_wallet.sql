-- v_wallet: dim_wallet plus labels derived from stored facts (labels live in a
-- view, so a boundary can change without rebuilding the tables).
-- entry_period (decision 5, owner 2026-10-24), by New York date of the first World Cup trade:
--   early       2025-07-02 .. 2026-05-15
--   build_up    2026-05-16 .. 2026-06-10  (daily newcomers doubled from 16 May)
--   tournament  2026-06-11 onward         (incl. the 368 wallets that entered after the final)
CREATE OR REPLACE VIEW v_wallet AS
SELECT w.*,
       w.first_wc_trade_ts + 7 * 86400 <= epoch(TIMESTAMPTZ '2026-07-20 04:00:00+00') AS features_7d_before_post_final,
       w.first_wc_trade_ts + 30 * 86400 <= epoch(TIMESTAMPTZ '2026-07-20 04:00:00+00') AS features_30d_before_post_final,
       CASE WHEN w.first_wc_date_ny < DATE '2026-05-16' THEN 'early'
            WHEN w.first_wc_date_ny < DATE '2026-06-11' THEN 'build_up'
            ELSE 'tournament' END AS entry_period,
       CASE WHEN w.first_wc_date_ny < DATE '2026-05-16' THEN 1
            WHEN w.first_wc_date_ny < DATE '2026-06-11' THEN 2
            ELSE 3 END AS entry_period_order,
       CASE WHEN w.is_new THEN 'new' ELSE 'existing' END AS tenure,
       -- conversion (decision 12, owner 2026-10-24): at least one non-World-Cup trade within
       -- N days of the wallet's OWN entry (same opportunity for every wallet). Headline = 30 days,
       -- also 3 and 7 days; 30 days is the maximum window. Population = new wallets of the
       -- build-up and tournament periods (early newcomers are a different kind of user, F20).
       w.is_new AND w.first_wc_date_ny >= DATE '2026-05-16' AS in_conversion_population,
       (w.first_other_trade_ts - w.first_wc_trade_ts) / 86400.0 AS days_to_other_market,
       coalesce(w.first_other_trade_ts < w.first_wc_trade_ts + 3 * 86400, false)  AS converted_3d,
       coalesce(w.first_other_trade_ts < w.first_wc_trade_ts + 7 * 86400, false)  AS converted_7d,
       coalesce(w.first_other_trade_ts < w.first_wc_trade_ts + 30 * 86400, false) AS converted_30d,
       -- conversion quality facts (other_trades_30d, other_usd_30d, other_days_30d, ...) come with w.*
       -- retention (decision 11, owner 2026-10-25): at least one trade in an other market
       -- (is_other) in the fixed 90-day window after the final, 2026-07-20 .. 2026-10-17
       -- (New York dates), the same calendar window for every wallet. Population = all
       -- wallets; the 368 post-final entrants stay in the tournament period. Breakdowns
       -- (by month or week, by group, by activity level) are analyses on top of this.
       w.first_post_final_other_trade_date IS NOT NULL AS retained_90d,
       -- wallet_type (decision 16, owner 2026-10-24); wallets are labelled, never removed.
       -- paid = liquidity REWARD + MAKER_REBATE in USD; both are paid per day (rewards
       -- also for resting orders that are never filled, rebates only for filled ones).
       --   market_maker   paid on >= 30 distinct days AND paid >= $200   (regular and meaningful)
       --                  OR paid >= $1,000 on any number of days (large, even if short,
       --                  e.g. market makers who started for the World Cup)
       --   high_frequency >= 500 trades per active trading day, not a market maker
       --   normal         everyone else (coordinated groups were checked and not labelled, see docs/findings_log.md M3)
       CASE WHEN (f.paid_days >= 30 AND f.paid_usd >= 200) OR f.paid_usd >= 1000 THEN 'market_maker'
            WHEN f.trades_per_active_day >= 500 THEN 'high_frequency'
            ELSE 'normal' END AS wallet_type
FROM dim_wallet w
JOIN wallet_features f USING (wallet_id);
