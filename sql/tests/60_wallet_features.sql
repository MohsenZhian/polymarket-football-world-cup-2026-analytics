-- test: one row per wallet
SELECT count(*), count(DISTINCT wallet_id) FROM wallet_features HAVING count(*) <> 526883 OR count(DISTINCT wallet_id) <> 526883
-- test: trade counts agree with dim_wallet
SELECT f.wallet_id FROM wallet_features f JOIN dim_wallet w USING (wallet_id) WHERE f.trades <> w.trades_total
