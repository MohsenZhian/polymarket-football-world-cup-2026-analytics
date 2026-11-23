-- fact_wc_trade: one row per World Cup trade (fill) of a universe wallet.
-- Source: /activity (decision 1). Identical rows are real separate fills and are kept.
-- minutes_from_kickoff: for markets linked to a match; negative = before kickoff.
CREATE OR REPLACE TABLE fact_wc_trade AS
SELECT s.wallet_id, s.condition_id, s.ts, s.ts_utc, s.date_ny,
       s.side, s.outcome, s.outcome_index, s.price, s.size, s.usd, s.tx_hash,
       m.fixture_id,
       CASE WHEN f.kickoff_utc IS NOT NULL
            THEN (s.ts - epoch(f.kickoff_utc)) / 60.0 END AS minutes_from_kickoff
FROM stg_activity s
JOIN dim_market m USING (condition_id)
LEFT JOIN dim_fixture f ON f.fixture_id = m.fixture_id
WHERE s.type = 'TRADE' AND s.is_wc AND s.is_valid;
