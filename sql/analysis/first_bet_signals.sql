-- Single signal AUC for return: what is known at the first bet against the first 7 days.
-- Behind slide 8, README Finding 2 and figure F12; output: data/sample/v2/auc_first_bet.csv.
-- Not part of the build (build_db.py runs only sql/NN_*.sql). Run it on the built database:
--   duckdb world_cup.duckdb < sql/analysis/first_bet_signals.sql
-- The volume signal reads stg_activity (all markets), so the raw activity shards must be
-- reachable; the other five signals need only v_wallet_v2 and fact_wallet_day.
--
-- Population: the headline 125,551 regular new wallets (entry 2026-06-11 .. 2026-07-19, New
-- York dates); y = returned (a trade outside World Cup markets 2026-08-19 .. 2026-10-17).
-- First 7 days = the entry date and the 6 calendar days after it (New York dates).
-- AUC = Mann-Whitney U / (positives x negatives), ties get their average rank; 0.5 = no signal.
-- "Where it entered" is scored by the in-sample return rate of each entry stage, so its AUC
-- is an upper bound for that signal.
WITH p AS (
    SELECT wallet_id, returned::int AS y, first_wc_date_ny AS d0,
           coalesce(first_wc_trade_usd, 0) AS first_bet_usd,
           coalesce(first_wc_price, 0) AS first_bet_price,
           (lower(coalesce(first_wc_bet_result, '')) LIKE 'won%')::int AS first_bet_won,
           coalesce(first_wc_stage, first_wc_family) AS entry_stage
    FROM v_wallet_v2
    WHERE in_v2_population AND entry_period = 'tournament' AND tenure = 'new' AND wallet_type = 'normal'
), days AS (
    SELECT p.wallet_id, count(DISTINCT f.date_ny) AS active_days_week1
    FROM p JOIN fact_wallet_day f USING (wallet_id)
    WHERE f.date_ny BETWEEN p.d0 AND p.d0 + INTERVAL 6 DAY AND (f.trades_wc + f.trades_other) > 0
    GROUP BY 1
), vol AS (  -- official volume: shares traded, each share pays $1 at resolution
    SELECT p.wallet_id, sum(a.size) AS volume_week1
    FROM p JOIN stg_activity a USING (wallet_id)
    WHERE a.type = 'TRADE' AND a.date_ny BETWEEN p.d0 AND p.d0 + INTERVAL 6 DAY
    GROUP BY 1
), s AS (
    SELECT p.y, p.first_bet_usd, p.first_bet_price, p.first_bet_won,
           avg(p.y) OVER (PARTITION BY p.entry_stage) AS entry_stage,
           coalesce(v.volume_week1, 0) AS volume_week1,
           coalesce(d.active_days_week1, 0) AS active_days_week1
    FROM p LEFT JOIN vol v USING (wallet_id) LEFT JOIN days d USING (wallet_id)
), long AS (
    UNPIVOT s ON first_bet_usd, first_bet_price, first_bet_won, entry_stage, volume_week1, active_days_week1
    INTO NAME f VALUE score
), ranked AS (
    SELECT f, y,
           rank() OVER (PARTITION BY f ORDER BY score) + (count(*) OVER (PARTITION BY f, score) - 1) / 2.0 AS r
    FROM long
)
SELECT f,
       (sum(r) FILTER (WHERE y = 1) - sum(y) * (sum(y) + 1) / 2.0) / (sum(y) * (count(*) - sum(y))) AS auc,
       count(*) AS n, sum(y) AS pos
FROM ranked
GROUP BY f
ORDER BY list_position(['first_bet_usd', 'first_bet_price', 'first_bet_won', 'entry_stage', 'volume_week1', 'active_days_week1'], f);
