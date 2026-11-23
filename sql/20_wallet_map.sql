-- wallet_map: anonymous integer id per wallet (decision 18).
-- Ids run from 1,000,001 so every id has the same 7 digits; the order is by a hash
-- of the address, so an id says nothing about entry time or size.
-- wallet_address is kept here so we can always go back from id to address
-- (e.g. for on-chain checks); whether addresses are published is decided at the end.
CREATE OR REPLACE TABLE wallet_map AS
SELECT 1000000 + row_number() OVER (ORDER BY md5(proxyWallet)) AS wallet_id,
       unhex(substr(proxyWallet, 3)) AS wallet_bin,
       proxyWallet AS wallet_address
FROM raw_wallet_universe;
