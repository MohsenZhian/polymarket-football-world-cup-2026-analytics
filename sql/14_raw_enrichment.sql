-- Polymarket's own tags for every non-World-Cup event traded by these wallets
-- (scripts/fetch_event_tags.py; "found" is false for the few events Gamma no longer returns).
CREATE OR REPLACE VIEW raw_gamma_events AS
SELECT * FROM read_parquet('{ROOT}/data/gamma_events/event_tags.parquet');

-- Legs of every combo (parlay) market traded by these wallets (scripts/fetch_combo_legs.py):
-- one row per combo and leg, with the leg market's condition ID.
CREATE OR REPLACE VIEW raw_combo_legs AS
SELECT * FROM read_parquet('{ROOT}/data/combo_legs/combo_legs.parquet');
