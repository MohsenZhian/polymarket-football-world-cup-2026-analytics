#!/usr/bin/env python3
"""Compare the blockchain results of validate_onchain.py with our stored rows.

Usage: .venv/bin/python scripts/validate_onchain_compare.py
Reads data/validate/onchain_keys.csv and data/validate/onchain_result.csv.
"""

import os

import duckdb

con = duckdb.connect()
con.execute(f"SET memory_limit='{os.environ.get('QC_MEMORY_LIMIT', '6GB')}'")
con.execute("SET temp_directory='data/duckdb_tmp'")
con.execute("CREATE TABLE r AS SELECT * FROM read_csv('data/validate/onchain_result.csv', header=true, all_varchar=true)")
con.execute("CREATE TABLE k AS SELECT * FROM read_csv('data/validate/onchain_keys.csv', header=true, all_varchar=true)")
con.execute("CREATE TABLE r2 AS SELECT DISTINCT r.*, k.sample FROM r JOIN k USING (tx, wallet, asset)")
con.execute("CREATE TABLE q AS SELECT DISTINCT unhex(substr(tx, 3)) AS t, unhex(substr(wallet, 3)) AS w, asset AS a FROM r2")
for name, src, filt in [
    ("ourh", "read_parquet('data/wallet_history/shards/*.parquet')", "AND h.type = 'TRADE'"),
    ("ourm", "read_parquet('data/market_trades/market_trades.parquet')", ""),
]:
    con.execute(f"""
        CREATE TABLE {name} AS
        SELECT '0x' || lower(hex(q.t)) AS tx, '0x' || lower(hex(q.w)) AS wallet, q.a AS asset,
               count(*) AS n, min(h."timestamp") AS ts,
               string_agg(printf('%.6f', h.size), '|' ORDER BY h.size) AS sizes
        FROM {src} h JOIN q ON h.transactionHash = q.t AND h.proxyWallet = q.w AND h.asset = q.a
        WHERE true {filt}
        GROUP BY 1, 2, 3""")
print(con.sql("""
    SELECT sample, count(*) AS keys, sum((status = '1')::int) AS tx_success,
           sum((CAST(chain_fills AS INT) = coalesce(h.n, 0))::int) AS activity_count_eq_chain,
           sum((CAST(block_ts AS BIGINT) = h.ts)::int) AS activity_time_eq_chain,
           sum((chain_shares = h.sizes)::int) AS activity_sizes_eq_chain,
           sum((m.n IS NOT NULL)::int) AS in_market_trades,
           sum((CAST(chain_fills AS INT) = m.n)::int) AS market_count_eq_chain,
           sum((chain_shares = m.sizes)::int) AS market_sizes_eq_chain
    FROM r2 LEFT JOIN ourh h USING (tx, wallet, asset) LEFT JOIN ourm m USING (tx, wallet, asset)
    GROUP BY 1 ORDER BY 1""").df().T.to_string())
print(con.sql("""
    SELECT sample, chain_fills, h.n AS act_n, m.n AS mkt_n, chain_shares, h.sizes AS act_sizes, m.sizes AS mkt_sizes
    FROM r2 LEFT JOIN ourh h USING (tx, wallet, asset) LEFT JOIN ourm m USING (tx, wallet, asset)
    WHERE CAST(chain_fills AS INT) <> coalesce(h.n, 0) OR chain_shares IS DISTINCT FROM h.sizes
    LIMIT 10"""))
