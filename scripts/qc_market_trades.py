#!/usr/bin/env python3
"""QC of the market-trade download and the wallet universe built from it.

Reads data/market_trades/ (output of fetch_market_trades_v2.py), prints checks,
and, only if every pass condition holds, writes:
    data/wallet_universe/wallet_universe.parquet
        one row per proxyWallet: first and last World Cup trade, first market,
        number of trades / markets, notional (size * price)
    data/wallet_universe/qc_summary.json

Pass conditions (otherwise exit 1, "QC FAILED", nothing written): no rows of a wrong
market, no trade without a wallet, rows per market in the files = manifest for every
market, and the 20 probe markets of 2026-09-29 match in rows and unique wallets.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import duckdb

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
TRADES = ROOT / "data" / "market_trades"
OUT = ROOT / "data" / "wallet_universe"
PROBE = ROOT / "probe" / "market_trade_probe_20260929" / "probe_metrics.csv"


def show(con, title: str, sql: str) -> dict:
    rel = con.sql(sql)
    print(f"\n== {title}")
    print(rel)
    row = rel.fetchone()
    return dict(zip(rel.columns, [int(v) if isinstance(v, (int,)) else str(v) for v in row])) if row else {}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = ROOT / "data" / "duckdb_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    con.execute("SET memory_limit='2GB'")
    con.execute(f"SET temp_directory='{tmp}'")
    con.execute("SET threads=2")
    compact = TRADES / "market_trades.parquet"
    if compact.exists():  # after compact_market_trades.py: binary columns back to 0x… text
        con.execute(f"""CREATE VIEW t AS SELECT * REPLACE (
            '0x' || lower(hex(transactionHash)) AS transactionHash,
            '0x' || lower(hex(proxyWallet)) AS proxyWallet) FROM read_parquet('{compact}')""")
    else:
        con.execute(f"CREATE VIEW t AS SELECT * FROM read_parquet('{TRADES}/markets/*.parquet')")
    con.execute(f"CREATE VIEW m AS SELECT * FROM read_csv_auto('{TRADES}/manifest.csv')")
    con.execute(f"CREATE VIEW p AS SELECT * FROM read_csv_auto('{PROBE}')")

    qc = {}
    qc["manifest"] = show(con, "manifest totals", """
        SELECT count(*) AS markets, sum("rows") AS trade_rows,
               sum(rows_after_cutoff_dropped) AS dropped_after_cutoff,
               sum(wrong_condition_rows) AS wrong_condition,
               sum(("rows" = 0)::int) AS zero_row_markets,
               sum(("rows" = 0 AND volume > 0)::int) AS zero_rows_but_volume,
               sum(requests) AS requests, sum(http_429) AS http_429
        FROM m""")
    qc["files"] = show(con, "parquet files", """
        SELECT count(*) AS trade_rows, count(DISTINCT proxyWallet) AS wallets,
               count(*) FILTER (WHERE proxyWallet IS NULL) AS null_wallet,
               count(DISTINCT conditionId) AS markets_with_rows,
               to_timestamp(min("timestamp")) AS first_trade,
               to_timestamp(max("timestamp")) AS last_trade
        FROM t""")
    qc["files_vs_manifest"] = show(con, "rows per market: files vs manifest", """
        WITH c AS (SELECT conditionId, count(*) AS n FROM t GROUP BY 1)
        SELECT count(*) AS markets_compared, sum((c.n = m."rows")::int) AS matching
        FROM c JOIN m USING (conditionId)""")
    qc["known_answers"] = show(con, "20 probe markets (2026-09-29) vs this run", """
        SELECT count(*) AS markets, sum((p."rows" = m."rows")::int) AS rows_match,
               sum((p.unique_wallets = m.unique_wallets)::int) AS wallets_match
        FROM p JOIN m ON p.condition_id = m.conditionId""")
    show(con, "zero-row markets with volume > 0 (top 10 by volume)", """
        SELECT market_slug, volume FROM m WHERE "rows" = 0 AND volume > 0
        ORDER BY volume DESC LIMIT 10""")

    checks = {
        "no_wrong_condition_rows": int(qc["manifest"]["wrong_condition"]) == 0,
        "no_trade_without_wallet": int(qc["files"]["null_wallet"]) == 0,
        "rows_per_market_match_manifest": qc["files_vs_manifest"]["markets_compared"] == qc["files_vs_manifest"]["matching"],
        "probe_markets_match": qc["known_answers"]["markets"] == qc["known_answers"]["rows_match"] == qc["known_answers"]["wallets_match"],
    }
    qc["checks"] = checks
    failed = [k for k, ok in checks.items() if not ok]
    if failed:
        print("QC FAILED: " + ", ".join(failed) + "; wallet universe not written", flush=True)
        (OUT / "qc_summary.json").write_text(json.dumps(qc, indent=2))
        return 1

    con.execute(f"""
        COPY (
            SELECT proxyWallet,
                   min("timestamp") AS first_wc_trade_ts,
                   -- ties in the first second (479 wallets) broken by market id, so reruns agree
                   first(conditionId ORDER BY "timestamp", conditionId) AS first_wc_condition_id,
                   max("timestamp") AS last_wc_trade_ts,
                   count(*) AS wc_trade_rows,
                   count(DISTINCT conditionId) AS wc_markets,
                   sum(size * price) AS wc_notional_usd
            FROM t WHERE proxyWallet IS NOT NULL
            GROUP BY proxyWallet
        ) TO '{OUT}/wallet_universe.parquet' (FORMAT parquet, COMPRESSION zstd)""")
    qc["universe"] = show(con, "wallet universe", f"""
        SELECT count(*) AS wallets, median(wc_trade_rows) AS median_trades,
               max(wc_trade_rows) AS max_trades, median(wc_markets) AS median_markets
        FROM read_parquet('{OUT}/wallet_universe.parquet')""")
    show(con, "first World Cup trade by month (UTC)", f"""
        SELECT strftime(to_timestamp(first_wc_trade_ts), '%Y-%m') AS month, count(*) AS wallets
        FROM read_parquet('{OUT}/wallet_universe.parquet') GROUP BY 1 ORDER BY 1""")
    (OUT / "qc_summary.json").write_text(json.dumps(qc, indent=2))
    print("QC PASSED", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
