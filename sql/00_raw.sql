-- Layer 1: raw data as views (no copies). The Parquet files are never modified.
-- {ACTIVITY_FILES}: main wallet histories plus the 4-hour top-up (filled in by build_db.py).
CREATE OR REPLACE VIEW raw_activity AS
SELECT * FROM read_parquet({ACTIVITY_FILES});

-- The wallet universe: every wallet with at least one World Cup trade (526,883).
CREATE OR REPLACE VIEW raw_wallet_universe AS
SELECT * FROM read_parquet('{ROOT}/data/wallet_universe/wallet_universe.parquet');

