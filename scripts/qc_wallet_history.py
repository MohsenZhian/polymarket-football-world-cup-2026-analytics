#!/usr/bin/env python3
"""QC of a wallet-history download (output of fetch_wallet_history.py).

Usage: .venv/bin/python scripts/qc_wallet_history.py [data/wallet_history] [--partial-window]

Checks: shard rows and wallets vs manifest, rows of other wallets or outside the
window, unknown API keys, activity types, and whether each wallet's first-ever
TRADE equals its first World Cup trade from the market trades (new vs existing).

Pass conditions (exit 1 and "QC FAILED" if any is broken, so a pipeline stops):
every integrity count is 0, no rows of other wallets or outside the window, shard
rows = manifest rows, and (full-history downloads only) no wallet whose first trade
is later than its first World Cup trade. --partial-window skips the last check, for
the 4-hour top-up, whose window starts in the middle of the history.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import duckdb

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))


def main() -> int:
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    partial_window = "--partial-window" in sys.argv
    d = Path(args[0]) if args else ROOT / "data" / "wallet_history"
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    con.execute(f"SET memory_limit='{os.environ.get('QC_MEMORY_LIMIT', '2GB')}'")  # 2 GB fits Lightsail; Hetzner has 16 GB
    con.execute(f"SET temp_directory='{ROOT / 'data' / 'duckdb_tmp'}'")
    con.execute(f"""CREATE VIEW m AS SELECT * FROM read_csv('{d}/manifest*.csv', header=true, union_by_name=true,
                    auto_detect=true, types={{'unknown_keys': 'VARCHAR'}})""")
    con.execute(f"CREATE VIEW h AS SELECT * FROM read_parquet('{d}/shards/*.parquet', filename=true)")
    con.execute(f"CREATE VIEW u AS SELECT * FROM read_parquet('{ROOT}/data/wallet_universe/wallet_universe.parquet')")

    print("== manifest")
    print(con.sql("""
        SELECT count(*) AS wallets, sum("rows") AS total_rows, median("rows") AS median_rows,
               round(avg("rows")) AS mean_rows, max("rows") AS max_rows, sum(heavy::int) AS heavy,
               sum(deposit_rows) AS deposits, sum(withdrawal_rows) AS withdrawals,
               sum(other_wallet_rows + out_of_window_rows) AS bad_rows,
               string_agg(DISTINCT nullif(unknown_keys, ''), ',') AS unknown_keys,
               sum(requests) AS requests, sum(http_429) AS http_429
        FROM m"""))
    print("== shards vs manifest")
    print(con.sql("""
        SELECT (SELECT count(*) FROM h) AS shard_rows, (SELECT sum("rows") FROM m) AS manifest_rows,
               (SELECT count(DISTINCT proxyWallet) FROM h) AS shard_wallets,
               (SELECT count(*) FROM m WHERE "rows" > 0) AS manifest_wallets_with_rows"""))
    checks = {}
    totals = con.sql("""SELECT (SELECT count(*) FROM h) AS shard_rows, (SELECT sum("rows") FROM m) AS manifest_rows,
                               (SELECT sum(other_wallet_rows + out_of_window_rows) FROM m) AS bad_rows""").fetchone()
    checks["shard_rows_equal_manifest_rows"] = totals[0] == totals[1]
    checks["no_rows_of_other_wallets_or_outside_window"] = (totals[2] or 0) == 0
    print("== integrity (stop/restart safety): must all be 0")
    integrity = con.sql("""
        WITH sh AS (
            SELECT '0x' || lower(hex(proxyWallet)) AS proxyWallet,
                   regexp_extract(filename, '[^/]+$') AS shard, count(*) AS n
            FROM h GROUP BY 1, 2),
        mf AS (SELECT proxyWallet, shard, "rows" FROM m)
        SELECT
          (SELECT count(*) FROM (SELECT proxyWallet FROM m GROUP BY 1 HAVING count(*) > 1)) AS wallets_in_manifest_twice,
          (SELECT count(*) FROM (SELECT proxyWallet FROM sh GROUP BY 1 HAVING count(*) > 1)) AS wallets_in_two_shards,
          (SELECT count(*) FROM sh LEFT JOIN mf USING (proxyWallet, shard) WHERE mf.proxyWallet IS NULL) AS orphan_wallet_shard_pairs,
          (SELECT count(*) FROM mf JOIN sh USING (proxyWallet, shard) WHERE sh.n <> mf."rows") AS wallets_with_wrong_row_count,
          (SELECT count(*) FROM mf LEFT JOIN sh USING (proxyWallet, shard) WHERE sh.proxyWallet IS NULL AND mf."rows" > 0) AS manifest_wallets_missing_rows
    """)
    print(integrity)
    for name, value in zip(integrity.columns, integrity.fetchone()):
        checks[f"integrity_{name}_is_0"] = value == 0
    print("== activity types")
    print(con.sql("SELECT type, count(*) AS n, round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct FROM h GROUP BY 1 ORDER BY 2 DESC"))
    print("== first-ever TRADE vs first World Cup trade")
    entry = con.sql("""
        SELECT count(*) AS wallets,
               sum((m.first_trade_ts = u.first_wc_trade_ts)::int) AS new_to_polymarket,
               sum((m.first_trade_ts < u.first_wc_trade_ts)::int) AS existing,
               sum((m.first_trade_ts > u.first_wc_trade_ts OR m.first_trade_ts IS NULL)::int) AS inconsistent
        FROM m JOIN u USING (proxyWallet)""")
    print(entry)
    if not partial_window:
        checks["no_wallet_first_trade_after_first_world_cup_trade"] = entry.fetchone()[3] == 0

    failed = [k for k, ok in checks.items() if not ok]
    print(json.dumps({"qc": "wallet_history", "dir": str(d), "checks": checks, "passed": not failed}))
    if failed:
        print("QC FAILED: " + ", ".join(failed), flush=True)
        return 1
    print("QC PASSED", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
