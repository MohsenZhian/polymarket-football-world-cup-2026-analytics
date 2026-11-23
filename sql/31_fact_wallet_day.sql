-- fact_wallet_day: one row per wallet and New York date with any activity.
-- Trades are split into World Cup and other markets; combo trades that count as
-- neither (World Cup legs only, or legs unknown) are kept apart. Money movements
-- are kept for separate analysis (decision 7: only TRADE counts as being active).
CREATE OR REPLACE TABLE fact_wallet_day AS
SELECT wallet_id, date_ny,
       count(*) FILTER (WHERE type = 'TRADE' AND is_valid AND is_wc)     AS trades_wc,
       count(*) FILTER (WHERE type = 'TRADE' AND is_valid AND is_other) AS trades_other,
       coalesce(sum(usd) FILTER (WHERE type = 'TRADE' AND is_valid AND is_wc), 0)     AS usd_wc,
       coalesce(sum(usd) FILTER (WHERE type = 'TRADE' AND is_valid AND is_other), 0) AS usd_other,
       count(DISTINCT condition_id) FILTER (WHERE type = 'TRADE' AND is_valid AND is_wc)     AS markets_wc,
       count(DISTINCT condition_id) FILTER (WHERE type = 'TRADE' AND is_valid AND is_other) AS markets_other,
       count(*) FILTER (WHERE type = 'TRADE' AND is_valid AND NOT is_wc AND NOT is_other) AS trades_combo_excluded,
       coalesce(sum(usd) FILTER (WHERE type = 'TRADE' AND is_valid AND NOT is_wc AND NOT is_other), 0) AS usd_combo_excluded,
       count(*) FILTER (WHERE type = 'DEPOSIT')    AS deposits,
       coalesce(sum(usd) FILTER (WHERE type = 'DEPOSIT'), 0)    AS usd_deposited,
       count(*) FILTER (WHERE type = 'WITHDRAWAL') AS withdrawals,
       coalesce(sum(usd) FILTER (WHERE type = 'WITHDRAWAL'), 0) AS usd_withdrawn,
       count(*) FILTER (WHERE type = 'REDEEM')     AS redeems,
       coalesce(sum(usd) FILTER (WHERE type = 'REDEEM'), 0)     AS usd_redeemed,
       count(*) FILTER (WHERE type NOT IN ('TRADE', 'DEPOSIT', 'WITHDRAWAL', 'REDEEM')) AS other_actions,
       count(*) FILTER (WHERE NOT is_valid) AS invalid_rows
FROM stg_activity
GROUP BY wallet_id, date_ny;
