#!/usr/bin/env python3
"""Compact the per-market trade files into one Parquet file with binary hashes.

Input:  data/market_trades/markets/<conditionId>.parquet (fetch_market_trades_v2.py)
Output: data/market_trades/market_trades.parquet
        - transactionHash and proxyWallet stored as BLOB (unhex of the 0x… text);
          read back as text with '0x' || lower(hex(col))
        - zstd level 3, 1M-row row groups
The per-market files are deleted only after the row count of every market in
the new file matches manifest.csv and the binary columns round-trip to the
original text (storage test, docs/PROJECT_STATE.md finding 13).
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import duckdb

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
DIR = ROOT / "data" / "market_trades"
SRC = DIR / "markets"
OUT = DIR / "market_trades.parquet"


def main() -> None:
    tmp = ROOT / "data" / "duckdb_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET memory_limit='2GB'")
    con.execute(f"SET temp_directory='{tmp}'")
    con.execute("SET threads=2")
    con.execute(f"CREATE VIEW src AS SELECT * FROM read_parquet('{SRC}/*.parquet')")
    part = OUT.with_suffix(".partial")
    con.execute(f"""
        COPY (SELECT * REPLACE (unhex(substr(transactionHash, 3)) AS transactionHash,
                                unhex(substr(proxyWallet, 3)) AS proxyWallet)
              FROM src)
        TO '{part}' (FORMAT parquet, COMPRESSION zstd, COMPRESSION_LEVEL 3, ROW_GROUP_SIZE 1000000)""")
    con.execute(f"CREATE VIEW new AS SELECT * FROM read_parquet('{part}')")
    con.execute(f"CREATE VIEW m AS SELECT * FROM read_csv_auto('{DIR}/manifest.csv')")
    bad_markets = con.sql("""
        WITH c AS (SELECT conditionId, count(*) AS n FROM new GROUP BY 1)
        SELECT count(*) FROM m LEFT JOIN c USING (conditionId)
        WHERE coalesce(c.n, 0) <> m."rows" """).fetchone()[0]
    bad_hex = con.sql("""
        SELECT count(*) FROM src
        WHERE ('0x' || lower(hex(unhex(substr(transactionHash, 3))))) IS DISTINCT FROM transactionHash
           OR ('0x' || lower(hex(unhex(substr(proxyWallet, 3))))) IS DISTINCT FROM proxyWallet""").fetchone()[0]
    total = con.sql("SELECT count(*) FROM new").fetchone()[0]
    print(f"rows={total:,} markets_with_wrong_count={bad_markets} hex_round_trip_errors={bad_hex}")
    if bad_markets or bad_hex:
        part.unlink()
        raise SystemExit("QC failed; per-market files kept")
    part.rename(OUT)
    before = sum(p.stat().st_size for p in SRC.glob("*.parquet"))
    shutil.rmtree(SRC)
    print(f"size: {before / 1e6:,.0f} MB in per-market files -> {OUT.stat().st_size / 1e6:,.0f} MB")


if __name__ == "__main__":
    main()
