-- Layer 4: marts, one small table per question (design section 5). Built from the
-- core tables only. Wallet groups everywhere: entry_period, tenure (new / existing)
-- and wallet_type (market_maker / high_frequency / normal), so every result can be
-- read with and without market makers and bots.
--
-- Money conventions (findings_log F11):
--   volume_shares  Polymarket "volume": shares traded, both sides in our rows -> sum(size) / 2
--   usd_traded     dollars that changed hands in a market -> sum(usd) / 2
--   usd_<group>    dollars traded by the wallets of one group (their own side) -> sum(usd)

-- helper: activity in other markets per month of the post-final window
-- (month 1 = 2026-07-20 .. 08-18, month 2 = 08-19 .. 09-17, month 3 = 09-18 .. 10-17)
CREATE OR REPLACE TABLE stg_wallet_post_final AS
SELECT wallet_id,
       bool_or(date_ny BETWEEN DATE '2026-07-20' AND DATE '2026-08-18') AS active_m1,
       bool_or(date_ny BETWEEN DATE '2026-08-19' AND DATE '2026-09-17') AS active_m2,
       bool_or(date_ny BETWEEN DATE '2026-09-18' AND DATE '2026-10-17') AS active_m3
FROM fact_wallet_day
WHERE trades_other > 0 AND date_ny BETWEEN DATE '2026-07-20' AND DATE '2026-10-17'
GROUP BY 1;

-- mart_wallet_segments: wallets by group and entry market, with acquisition,
-- conversion and retention counts (acquisition by gateway, conversion and
-- retention by group all read from here)
CREATE OR REPLACE TABLE mart_wallet_segments AS
SELECT v.entry_period, v.entry_period_order, v.tenure, v.wallet_type,
       v.first_wc_family AS entry_family,
       coalesce(v.first_wc_stage, v.first_wc_family) AS entry_stage,
       v.first_wc_event_group AS entry_event_group,
       v.first_wc_market_type AS entry_market_type,
       count(*) AS wallets,
       sum(v.in_conversion_population::int) AS conv_population,
       sum((v.in_conversion_population AND v.converted_3d)::int) AS converted_3d,
       sum((v.in_conversion_population AND v.converted_7d)::int) AS converted_7d,
       sum((v.in_conversion_population AND v.converted_30d)::int) AS converted_30d,
       sum(v.retained_90d::int) AS retained_90d,
       sum(coalesce(p.active_m1, false)::int) AS active_m1,
       sum(coalesce(p.active_m2, false)::int) AS active_m2,
       sum(coalesce(p.active_m3, false)::int) AS active_m3,
       sum(coalesce(p.active_m1 AND p.active_m2 AND p.active_m3, false)::int) AS active_all_3_months,
       sum(v.post_final_active_days) AS post_final_active_days,
       sum(v.post_final_trades_other) AS post_final_trades_other,
       sum(v.post_final_usd_other) AS post_final_usd_other,
       sum(v.trades_wc) AS trades_wc,
       sum(v.usd_wc) AS usd_wc
FROM v_wallet v
LEFT JOIN stg_wallet_post_final p USING (wallet_id)
GROUP BY ALL;

-- mart_acq_daily: World Cup entries per New York day
CREATE OR REPLACE TABLE mart_acq_daily AS
SELECT d.date_ny, d.n_matches, d.match_stage, d.is_tournament,
       count(v.wallet_id) AS entrants,
       count(v.wallet_id) FILTER (WHERE v.is_new) AS new_wallets,
       count(v.wallet_id) FILTER (WHERE NOT v.is_new) AS existing_wallets,
       count(v.wallet_id) FILTER (WHERE v.is_new AND v.wallet_type = 'normal') AS new_normal,
       count(v.wallet_id) FILTER (WHERE NOT v.is_new AND v.wallet_type = 'normal') AS existing_normal
FROM dim_date d
LEFT JOIN v_wallet v ON v.first_wc_date_ny = d.date_ny
WHERE d.date_ny BETWEEN DATE '2025-07-02' AND DATE '2026-10-17'
GROUP BY ALL;

-- mart_fixture: one row per match: money, traders, timing, and the wallets it brought in
CREATE OR REPLACE TABLE mart_fixture AS
WITH t AS (
    SELECT t.fixture_id,
           count(*) AS trades,
           sum(t.size) / 2 AS volume_shares,
           sum(t.usd) / 2 AS usd_traded,
           sum(t.usd) FILTER (WHERE v.wallet_type = 'normal') AS usd_normal,
           sum(t.usd) FILTER (WHERE t.minutes_from_kickoff >= 0) / 2 AS usd_traded_after_kickoff,
           count(DISTINCT t.wallet_id) AS wallets,
           count(DISTINCT t.wallet_id) FILTER (WHERE v.wallet_type = 'normal') AS normal_wallets
    FROM fact_wc_trade t JOIN v_wallet v USING (wallet_id)
    WHERE t.fixture_id IS NOT NULL
    GROUP BY 1
), e AS (
    SELECT first_wc_fixture_id AS fixture_id,
           count(*) AS entrants,
           count(*) FILTER (WHERE is_new) AS new_entrants,
           count(*) FILTER (WHERE is_new AND wallet_type = 'normal') AS new_normal_entrants,
           sum((in_conversion_population AND converted_30d)::int) AS new_converted_30d,
           sum((is_new AND retained_90d)::int) AS new_retained_90d
    FROM v_wallet
    WHERE first_wc_fixture_id IS NOT NULL
    GROUP BY 1
)
SELECT f.fixture_id, f.fixture_title, f.home_code, f.away_code, f.date_ny, f.kickoff_utc, f.stage, f.stage_order,
       t.trades, t.volume_shares, t.usd_traded, t.usd_normal, t.usd_traded_after_kickoff, t.wallets, t.normal_wallets,
       coalesce(e.entrants, 0) AS entrants, coalesce(e.new_entrants, 0) AS new_entrants,
       coalesce(e.new_normal_entrants, 0) AS new_normal_entrants,
       coalesce(e.new_converted_30d, 0) AS new_converted_30d, coalesce(e.new_retained_90d, 0) AS new_retained_90d
FROM dim_fixture f
LEFT JOIN t USING (fixture_id)
LEFT JOIN e USING (fixture_id);

-- mart_stage: money and traders by tournament stage (match markets) or market family (the rest)
CREATE OR REPLACE TABLE mart_stage AS
SELECT coalesce(f.stage, m.family) AS stage_or_family,
       min(f.stage_order) AS stage_order,
       count(DISTINCT t.condition_id) AS markets,
       count(*) AS trades,
       sum(t.size) / 2 AS volume_shares,
       sum(t.usd) / 2 AS usd_traded,
       sum(t.usd) FILTER (WHERE v.wallet_type = 'normal') AS usd_normal,
       count(DISTINCT t.wallet_id) AS wallets,
       count(DISTINCT t.wallet_id) FILTER (WHERE v.wallet_type = 'normal') AS normal_wallets
FROM fact_wc_trade t
JOIN dim_market m USING (condition_id)
JOIN v_wallet v USING (wallet_id)
LEFT JOIN dim_fixture f ON f.fixture_id = m.fixture_id
GROUP BY 1;

-- mart_team: money in markets about one team (decision 14: match winner "Will Brazil win
-- on ...?" and tournament markets such as "Brazil to win the World Cup"), wallets that
-- entered through them, and the team's matches (each match counted for both teams)
CREATE OR REPLACE TABLE mart_team AS
WITH s AS (
    SELECT m.subject_team_code AS team_code,
           sum(t.usd) / 2 AS usd_team_markets,
           sum(t.usd) FILTER (WHERE m.family = 'match') / 2 AS usd_team_match_markets,
           sum(t.usd) FILTER (WHERE m.family <> 'match') / 2 AS usd_team_tournament_markets,
           sum(t.usd) FILTER (WHERE v.wallet_type = 'normal') AS usd_normal_team_markets,
           sum(t.size) / 2 AS volume_shares_team_markets,
           count(DISTINCT t.wallet_id) AS wallets_team_markets
    FROM fact_wc_trade t
    JOIN dim_market m USING (condition_id)
    JOIN v_wallet v USING (wallet_id)
    WHERE m.subject_team_code IS NOT NULL
    GROUP BY 1
), se AS (
    SELECT m.subject_team_code AS team_code,
           count(*) AS entrants_team_markets,
           count(*) FILTER (WHERE v.is_new) AS new_entrants_team_markets
    FROM v_wallet v JOIN dim_market m ON m.condition_id = v.first_wc_condition_id
    WHERE m.subject_team_code IS NOT NULL
    GROUP BY 1
), mt AS (
    SELECT team_code, count(*) AS matches, sum(usd_traded) AS usd_matches, sum(new_entrants) AS new_entrants_matches
    FROM (SELECT home_code AS team_code, usd_traded, new_entrants FROM mart_fixture
          UNION ALL
          SELECT away_code, usd_traded, new_entrants FROM mart_fixture)
    GROUP BY 1
)
SELECT d.team_code, d.team_name, d.group_letter,
       mt.matches, mt.usd_matches, mt.new_entrants_matches,
       s.usd_team_markets, s.usd_team_match_markets, s.usd_team_tournament_markets, s.usd_normal_team_markets,
       s.volume_shares_team_markets, s.wallets_team_markets,
       coalesce(se.entrants_team_markets, 0) AS entrants_team_markets,
       coalesce(se.new_entrants_team_markets, 0) AS new_entrants_team_markets
FROM dim_team d
LEFT JOIN mt USING (team_code)
LEFT JOIN s USING (team_code)
LEFT JOIN se USING (team_code);

-- mart_subject: people and players (decision 19); name variants joined by seed_subject_aliases,
-- placeholders ("player 12", "a player representing France", brands) left out
CREATE OR REPLACE TABLE mart_subject AS
WITH k AS (
    SELECT m.condition_id, m.subject_type, m.subject_name, m.family,
           coalesce(a.canonical_key, m.subject_key) AS subject_key
    FROM dim_market m
    LEFT JOIN seed_subject_aliases a ON a.subject_key = m.subject_key
    WHERE m.is_world_cup AND m.subject_type IN ('player', 'person')
)
SELECT k.subject_key,
       mode(k.subject_name) AS subject_name,
       mode(k.subject_type) AS subject_type,
       count(DISTINCT k.condition_id) AS markets,
       count(*) AS trades,
       sum(t.size) / 2 AS volume_shares,
       sum(t.usd) / 2 AS usd_traded,
       sum(t.usd) FILTER (WHERE v.wallet_type = 'normal') AS usd_normal,
       count(DISTINCT t.wallet_id) AS wallets,
       count(DISTINCT t.wallet_id) FILTER (WHERE v.wallet_type = 'normal') AS normal_wallets
FROM k
JOIN fact_wc_trade t USING (condition_id)
JOIN v_wallet v USING (wallet_id)
WHERE k.subject_key <> '-'
  AND NOT regexp_matches(k.subject_key, '^(player [a-z0-9]{1,2}|a player representing .+)$')
GROUP BY 1;

-- mart_conv_curve: share of the conversion population that traded an other market
-- within d days of entry (d = 1 .. 90). The after-final entrants can have less
-- than 90 days: eligible_population/converted_eligible supply the valid rate.
CREATE OR REPLACE TABLE mart_conv_curve AS
SELECT v.entry_period, d.day,
       count(*) AS population,
       sum(coalesce(v.days_to_other_market < d.day, false)::int) AS converted,
       count(*) FILTER (WHERE v.first_wc_trade_ts + d.day * 86400 <= epoch(TIMESTAMPTZ '2026-10-18 04:00:00+00')) AS eligible_population,
       count(*) FILTER (WHERE v.first_wc_trade_ts + d.day * 86400 <= epoch(TIMESTAMPTZ '2026-10-18 04:00:00+00')
                         AND v.days_to_other_market < d.day) AS converted_eligible
FROM v_wallet v, range(1, 91) d(day)
WHERE v.in_conversion_population
GROUP BY ALL;

-- mart_conv_quality: converted wallets (30 days) by how much they traded other markets
-- in those 30 days, where they went first, and whether they stayed after the final
CREATE OR REPLACE TABLE mart_conv_quality AS
SELECT v.entry_period, v.wallet_type, v.first_wc_family AS entry_family,
       CAST(date_trunc('week', v.first_wc_date_ny) AS DATE) AS entry_week,
       v.features_30d_before_post_final AS features_end_before_post_final,
       m.category AS first_destination, m.sport AS first_destination_sport,
       CASE WHEN v.other_days_30d = 1 THEN '1 day' WHEN v.other_days_30d <= 3 THEN '2-3 days'
            WHEN v.other_days_30d <= 9 THEN '4-9 days' ELSE '10+ days' END AS days_tier,
       CASE WHEN v.other_usd_30d < 10 THEN 'under $10' WHEN v.other_usd_30d < 100 THEN '$10-100'
            WHEN v.other_usd_30d < 1000 THEN '$100-1k' ELSE '$1k+' END AS usd_tier,
       count(*) AS wallets,
       sum(v.other_trades_30d) AS other_trades_30d,
       sum(v.other_usd_30d) AS other_usd_30d,
       sum(v.other_markets_30d) AS other_markets_30d,
       sum(v.usd_wc) AS usd_wc,
       sum(v.retained_90d::int) AS retained_90d
FROM v_wallet v
LEFT JOIN dim_market m ON m.condition_id = v.first_other_condition_id
WHERE v.in_conversion_population AND v.converted_30d
GROUP BY ALL;

-- mart_ret_weekly: wallets trading other markets in each week after the final
-- (week 1 = 2026-07-20 .. 07-26; week 13 has 6 days)
CREATE OR REPLACE TABLE mart_ret_weekly AS
WITH w AS (
    SELECT DISTINCT wallet_id, (date_ny - DATE '2026-07-20') // 7 + 1 AS week
    FROM fact_wallet_day
    WHERE trades_other > 0 AND date_ny BETWEEN DATE '2026-07-20' AND DATE '2026-10-17'
)
SELECT v.entry_period, v.entry_period_order, v.tenure, v.wallet_type, w.week, count(*) AS active_wallets
FROM w JOIN v_wallet v USING (wallet_id)
GROUP BY ALL;

-- mart_ret_by_entry_week: who stayed, by the week the wallet entered
CREATE OR REPLACE TABLE mart_ret_by_entry_week AS
SELECT CAST(date_trunc('week', first_wc_date_ny) AS DATE) AS entry_week, tenure, wallet_type,
       count(*) AS wallets,
       sum(retained_90d::int) AS retained_90d,
       sum(in_conversion_population::int) AS conv_population,
       sum((in_conversion_population AND converted_30d)::int) AS converted_30d
FROM v_wallet
GROUP BY ALL;

-- mart_first_week: first-week behaviour of new wallets vs staying after the final.
-- Only wallets that entered from 16 May to 12 July, so the first week ends before the
-- post-final window starts.
CREATE OR REPLACE TABLE mart_first_week AS
SELECT v.entry_period, v.wallet_type,
       CAST(date_trunc('week', v.first_wc_date_ny) AS DATE) AS entry_week,
       v.first_wc_family AS entry_family,
       CASE WHEN v.active_days_7d = 1 THEN '1 day' WHEN v.active_days_7d <= 3 THEN '2-3 days' ELSE '4+ days' END AS active_days_tier,
       CASE WHEN v.trades_7d <= 1 THEN '1 trade' WHEN v.trades_7d <= 5 THEN '2-5' WHEN v.trades_7d <= 20 THEN '6-20' ELSE '21+' END AS trades_tier,
       CASE WHEN v.markets_7d = 1 THEN '1 market' WHEN v.markets_7d <= 3 THEN '2-3' WHEN v.markets_7d <= 10 THEN '4-10' ELSE '11+' END AS markets_tier,
       CASE WHEN v.first_wc_trade_usd < 10 THEN 'under $10' WHEN v.first_wc_trade_usd < 100 THEN '$10-100' ELSE '$100+' END AS first_trade_tier,
       v.converted_7d,
       count(*) AS wallets,
       sum(v.retained_90d::int) AS retained_90d
FROM v_wallet v
WHERE v.in_conversion_population
  AND v.features_7d_before_post_final
GROUP BY ALL;

-- mart_inplay: match-market trading by time relative to kickoff
CREATE OR REPLACE TABLE mart_inplay AS
SELECT CASE WHEN t.minutes_from_kickoff < -1440 THEN '1 more than a day before'
            WHEN t.minutes_from_kickoff < -60 THEN '2 1 hour to 1 day before'
            WHEN t.minutes_from_kickoff < 0 THEN '3 last hour before kickoff'
            WHEN t.minutes_from_kickoff < 150 THEN '4 during the match (0-150 min)'
            ELSE '5 after the match' END AS timing,
       v.tenure, v.wallet_type,
       count(*) AS trades,
       sum(t.usd) AS usd_wallet_side,
       count(DISTINCT t.wallet_id) AS wallets
FROM fact_wc_trade t
JOIN dim_market m USING (condition_id)
JOIN v_wallet v USING (wallet_id)
WHERE m.family = 'match' AND t.minutes_from_kickoff IS NOT NULL
GROUP BY ALL;

-- mart_calibration: were match prices right? For every resolved match market: the
-- size-weighted average price of the first outcome in the last hour before kickoff
-- (markets with at least 5 trades in that hour) against what happened. The last trade
-- alone is a poor estimate (a stray small trade), see findings_log F29.
-- Keep every eligible resolved market. All-No is an outcome pattern only,
-- NEVER evidence of absence or a reason for exclusion. Appendix analysis only.
CREATE OR REPLACE TABLE stg_calibration_market AS
WITH t AS (
    SELECT condition_id, size, CASE WHEN outcome_index = 0 THEN price ELSE 1 - price END AS p_first
    FROM fact_wc_trade
    WHERE minutes_from_kickoff >= -60 AND minutes_from_kickoff < 0
), p AS (
    SELECT m.condition_id, m.event_group, m.fixture_id, m.subject_key,
           sum(t.p_first * t.size) / sum(t.size) AS p_first,
           count(*) AS trades_last_hour,
           any_value(m.winning_outcome = split_part(m.outcomes, ' | ', 1)) AS first_won
    FROM t JOIN dim_market m USING (condition_id)
    WHERE m.family = 'match' AND m.resolution_status = 'resolved'
    GROUP BY ALL
    HAVING count(*) >= 5
)
SELECT condition_id, event_group, fixture_id, subject_key, p_first, trades_last_hour,
       first_won, least(floor(p_first * 10), 9) / 10 AS bin_from
FROM p;

CREATE OR REPLACE TABLE mart_calibration AS
SELECT event_group, bin_from, count(*) AS markets, count(DISTINCT fixture_id) AS fixtures,
       avg(p_first) AS avg_price, avg(first_won::int) AS share_won,
       avg(first_won::int) - avg(p_first) AS signed_gap,
       abs(avg(first_won::int) - avg(p_first)) AS absolute_bin_gap
FROM stg_calibration_market
GROUP BY ALL;

-- mart_first_bet: retrospective association only. Settlement outcome of the
-- FIRST DIRECTION is not realised first-trade profit. First-market P&L covers the
-- whole position, and can include trades AFTER conversion. Neither is a causal exposure.
CREATE OR REPLACE TABLE mart_first_bet AS
SELECT entry_period, wallet_type, first_wc_bet_result AS first_direction_settlement_outcome,
       CASE WHEN first_wc_market_pnl IS NULL THEN 'unknown'
            WHEN first_wc_market_pnl < -100 THEN 'lost > $100' WHEN first_wc_market_pnl < -10 THEN 'lost $10-100'
            WHEN first_wc_market_pnl < 0 THEN 'lost < $10' WHEN first_wc_market_pnl = 0 THEN 'even'
            WHEN first_wc_market_pnl <= 10 THEN 'won <= $10' WHEN first_wc_market_pnl <= 100 THEN 'won $10-100'
            ELSE 'won > $100' END AS first_market_pnl_tier,
       count(*) AS wallets,
       sum(in_conversion_population::int) AS conv_population,
       sum((in_conversion_population AND converted_30d)::int) AS converted_30d,
       sum(retained_90d::int) AS retained_90d,
       sum(first_wc_market_pnl) AS first_market_pnl
FROM v_wallet
WHERE is_new
GROUP BY ALL;

-- mart_combo_weekly: combo (parlay) use per week, by combo kind and wallet group.
-- Combo rows are picked first (semi-join on the 679,503 combo markets), then joined,
-- to keep memory low on the 785M-row scan.
CREATE OR REPLACE TABLE mart_combo_weekly AS
WITH c AS (
    SELECT wallet_id, CAST(date_trunc('week', date_ny) AS DATE) AS week, condition_id, usd
    FROM stg_activity
    WHERE type = 'TRADE' AND is_valid
      AND condition_id IN (SELECT condition_id FROM dim_market WHERE category = 'combo')
)
SELECT c.week, m.combo_kind, v.tenure, v.wallet_type,
       count(*) AS trades,
       sum(c.usd) AS usd_wallet_side,
       count(DISTINCT c.wallet_id) AS wallets,
       count(DISTINCT c.condition_id) AS combos
FROM c
JOIN dim_market m USING (condition_id)
JOIN v_wallet v USING (wallet_id)
GROUP BY ALL;
