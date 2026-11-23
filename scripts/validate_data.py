#!/usr/bin/env python3
"""Independent validation of the downloaded data (run after the QC scripts).

Each check compares the data with something it was NOT built from, so a silent
API or pipeline error would show up as a mismatch.

Usage (on the server, from the project root):
    QC_MEMORY_LIMIT=10GB .venv/bin/python scripts/validate_data.py local
        V1  market trades vs Gamma volume in the market file
        V3  World Cup trades: /activity history vs /v2/trades, per wallet x market
        V7  every universe wallet has its World Cup trades in its history
        V8  value ranges and nulls
Remote checks (re-download samples) are separate sub-commands, see main().
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import duckdb

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
MT = ROOT / "data" / "market_trades" / "market_trades.parquet"
MT_MANIFEST = ROOT / "data" / "market_trades" / "manifest.csv"
WH = ROOT / "data" / "wallet_history"
UNIVERSE = ROOT / "data" / "wallet_universe" / "wallet_universe.parquet"
MARKETS = ROOT / "market_universe" / "worldcup_market_candidates.orginal_cleaned.xlsx"
CUTOFF = 1792281600


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    con.execute(f"SET memory_limit='{os.environ.get('QC_MEMORY_LIMIT', '2GB')}'")
    con.execute(f"SET temp_directory='{ROOT / 'data' / 'duckdb_tmp'}'")
    con.execute(f"CREATE VIEW mt AS SELECT * FROM read_parquet('{MT}')")
    con.execute(f"CREATE VIEW wh AS SELECT * FROM read_parquet('{WH}/shards/*.parquet')")
    con.execute(f"CREATE VIEW u AS SELECT * FROM read_parquet('{UNIVERSE}')")
    con.execute(f"CREATE VIEW mtm AS SELECT * FROM read_csv_auto('{MT_MANIFEST}')")
    return con


def show(con, title: str, sql: str) -> None:
    print(f"\n== {title}", flush=True)
    print(con.sql(sql), flush=True)


def local() -> None:
    import pandas as pd
    con = connect()
    mk = pd.read_excel(MARKETS, usecols=["condition_id", "market_slug", "volume", "sports_market_type_api"])
    con.register("mk_df", mk)
    con.execute("CREATE TABLE mk AS SELECT * FROM mk_df")

    # ---- V1: our volume per market vs Gamma volume ---------------------------
    # Gamma "volume" counts shares traded once per trade. The market trades hold
    # both sides of every fill (taker_only=false), so volume = sum(size) / 2 (the
    # same definition as sql/tests/30_external_volume.sql). Dollars are reported
    # separately with their own unit: usd_both_sides_half = sum(size * price) / 2.
    con.execute("""
        CREATE TABLE v1 AS
        SELECT mk.condition_id, mk.market_slug, mk.volume AS gamma_volume,
               coalesce(t.volume_shares, 0) AS our_volume_shares,
               coalesce(t.usd_half, 0) AS our_usd_both_sides_half,
               coalesce(t.n, 0) AS trade_rows
        FROM mk LEFT JOIN (
            SELECT conditionId, sum(size) / 2 AS volume_shares, sum(size * price) / 2 AS usd_half, count(*) AS n
            FROM mt GROUP BY 1) t ON t.conditionId = mk.condition_id""")
    show(con, "V1 total volume (shares) vs total Gamma volume, and dollars", """
        SELECT round(sum(our_volume_shares) / 1e9, 3) AS our_volume_bn_shares,
               round(sum(gamma_volume) FILTER (WHERE NOT isnan(gamma_volume)) / 1e9, 3) AS gamma_volume_bn_shares,
               round(sum(our_volume_shares) / sum(gamma_volume) FILTER (WHERE NOT isnan(gamma_volume)), 4) AS ratio,
               round(sum(our_usd_both_sides_half) / 1e9, 3) AS our_usd_bn
        FROM v1""")
    show(con, "V1 ratio our/Gamma volume per market, markets with Gamma volume >= 10k shares", """
        SELECT count(*) AS markets,
               round(quantile_cont(our_volume_shares / gamma_volume, 0.01), 4) AS p01,
               round(quantile_cont(our_volume_shares / gamma_volume, 0.10), 4) AS p10,
               round(median(our_volume_shares / gamma_volume), 4) AS median,
               round(quantile_cont(our_volume_shares / gamma_volume, 0.90), 4) AS p90,
               round(quantile_cont(our_volume_shares / gamma_volume, 0.99), 4) AS p99,
               sum((abs(our_volume_shares / gamma_volume - 1) > 0.01)::int) AS markets_off_by_more_than_1pct
        FROM v1 WHERE gamma_volume >= 10000 AND NOT isnan(gamma_volume)""")
    show(con, "V1 largest gaps, Gamma volume >= 10k shares", """
        SELECT market_slug, round(gamma_volume) AS gamma_volume, round(our_volume_shares) AS our_volume_shares,
               trade_rows, round(our_volume_shares / gamma_volume, 4) AS ratio
        FROM v1 WHERE gamma_volume >= 10000 AND NOT isnan(gamma_volume)
        ORDER BY abs(our_volume_shares / gamma_volume - 1) DESC LIMIT 15""")

    # ---- V3: same World Cup trades from two endpoints -----------------------
    con.execute("CREATE TABLE wc AS SELECT DISTINCT condition_id FROM mk")
    con.execute("""
        CREATE TABLE a AS
        SELECT proxyWallet, conditionId, count(*) AS n, sum(size) AS sz
        FROM mt GROUP BY 1, 2""")
    con.execute("""
        CREATE TABLE b AS
        SELECT proxyWallet, conditionId, count(*) AS n, sum(size) AS sz
        FROM wh WHERE type = 'TRADE' AND conditionId IN (SELECT condition_id FROM wc)
        GROUP BY 1, 2""")
    show(con, "V3 totals: /v2/trades (market side) vs /activity TRADE on World Cup markets", """
        SELECT (SELECT sum(n) FROM a) AS rows_market_side, (SELECT sum(n) FROM b) AS rows_wallet_side,
               (SELECT count(*) FROM a) AS pairs_market_side, (SELECT count(*) FROM b) AS pairs_wallet_side""")
    show(con, "V3 wallet x market pairs compared", """
        SELECT count(*) AS pairs,
               sum((a.n = b.n)::int) AS same_count,
               sum((a.n IS NULL)::int) AS only_in_wallet_history,
               sum((b.n IS NULL)::int) AS only_in_market_trades,
               sum((a.n IS NOT NULL AND b.n IS NOT NULL AND a.n <> b.n)::int) AS different_count,
               sum((abs(coalesce(a.sz, 0) - coalesce(b.sz, 0)) > 1e-6 * greatest(coalesce(a.sz, 0), 1))::int) AS different_size_sum
        FROM a FULL JOIN b USING (proxyWallet, conditionId)""")
    show(con, "V3 examples of differences", """
        SELECT '0x' || lower(hex(proxyWallet)) AS wallet, conditionId, a.n AS market_side, b.n AS wallet_side
        FROM a FULL JOIN b USING (proxyWallet, conditionId)
        WHERE a.n IS DISTINCT FROM b.n LIMIT 10""")

    # ---- V7: universe wallets and their World Cup trades --------------------
    show(con, "V7 universe wallets with no World Cup TRADE in their history (should be 0)", """
        SELECT count(*) AS wallets
        FROM u WHERE NOT EXISTS (
            SELECT 1 FROM b WHERE b.proxyWallet = unhex(substr(u.proxyWallet, 3)))""")

    # ---- V8: ranges and nulls ----------------------------------------------
    show(con, "V8 market trades: ranges and nulls", f"""
        SELECT count(*) FILTER (WHERE price < 0 OR price > 1) AS price_out_of_0_1,
               count(*) FILTER (WHERE size <= 0) AS size_not_positive,
               count(*) FILTER (WHERE "timestamp" >= {CUTOFF} OR "timestamp" < 1735689600) AS ts_out_of_range,
               count(*) FILTER (WHERE proxyWallet IS NULL OR octet_length(proxyWallet) <> 20) AS bad_wallet,
               count(*) FILTER (WHERE transactionHash IS NULL OR octet_length(transactionHash) <> 32) AS bad_tx_hash,
               count(*) FILTER (WHERE side NOT IN ('BUY', 'SELL') OR side IS NULL) AS bad_side,
               count(*) FILTER (WHERE outcomeIndex IS NULL) AS null_outcome_index
        FROM mt""")
    show(con, "V8 wallet history: ranges and nulls by type", f"""
        SELECT type, count(*) AS n,
               count(*) FILTER (WHERE price < 0 OR price > 1) AS price_out_of_0_1,
               count(*) FILTER (WHERE size < 0 OR usdcSize < 0) AS negative_amounts,
               count(*) FILTER (WHERE "timestamp" >= {CUTOFF} OR "timestamp" < 1577836800) AS ts_out_of_range,
               count(*) FILTER (WHERE transactionHash IS NULL) AS null_tx,
               count(*) FILTER (WHERE conditionId IS NULL) AS null_condition,
               to_timestamp(min("timestamp")) AS first_ts
        FROM wh GROUP BY 1 ORDER BY 2 DESC""")


def refetch_markets() -> None:
    """V2: download sampled markets again through the *legacy* /trades endpoint
    (offset pagination + time-window splitting, a different code path than
    /v2/trades) and compare rows and wallets. Sample: every market where V3 found
    trades missing from /v2/trades, plus 60 random markets with trades."""
    import csv
    import random
    from concurrent.futures import ThreadPoolExecutor
    import requests
    sys.path.insert(0, str(ROOT / "scripts"))
    import probe_market_trade_volume as pm

    out = ROOT / "data" / "validate" / "market_refetch_legacy"
    (out / "trades").mkdir(parents=True, exist_ok=True)
    (out / "wallets").mkdir(parents=True, exist_ok=True)
    con = connect()
    missing = [r[0] for r in con.execute(
        f"SELECT DISTINCT conditionId FROM read_csv('{ROOT}/data/validate/v3_missing_in_market_trades.csv', all_varchar=true)").fetchall()]
    with_rows = [r[0] for r in con.execute("SELECT conditionId FROM mtm WHERE \"rows\" > 0 ORDER BY conditionId").fetchall()]
    rnd = random.Random(2026).sample(sorted(set(with_rows) - set(missing)), 60)
    sample = [(c, "v3_missing") for c in missing] + [(c, "random") for c in rnd]
    done = {p.stem for p in (out / "wallets").glob("*.parquet")}

    def run(cid: str) -> None:
        s = requests.Session()
        s.headers["User-Agent"] = "world-cup-retention-research/0.2"
        m = {"tier": "", "event_id": "", "condition_id": cid, "market_slug": "", "volume": "0", "market_created_at": ""}
        pm.probe_market(s, m, out, CUTOFF - 1)

    todo = [c for c, _ in sample if c not in done]
    print(f"legacy re-fetch: {len(todo)} markets", flush=True)
    with ThreadPoolExecutor(4) as ex:
        for i, _ in enumerate(ex.map(run, todo), 1):
            if i % 20 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
    with open(out / "sample.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["conditionId", "why"])
        w.writerows(sample)

    con.execute(f"CREATE VIEW lg AS SELECT * FROM read_parquet('{out}/trades/*.parquet')")
    con.execute(f"CREATE VIEW smp AS SELECT * FROM read_csv_auto('{out}/sample.csv')")
    show(con, "V2 legacy /trades vs /v2/trades vs /activity, per sampled market", """
        WITH l AS (SELECT conditionId, count(*) AS n FROM lg GROUP BY 1),
             v AS (SELECT conditionId, count(*) AS n FROM mt WHERE conditionId IN (SELECT conditionId FROM smp) GROUP BY 1),
             h AS (SELECT conditionId, count(*) AS n FROM wh WHERE type = 'TRADE' AND conditionId IN (SELECT conditionId FROM smp) GROUP BY 1)
        SELECT smp.why, count(*) AS markets,
               sum(coalesce(l.n, 0)) AS legacy_rows, sum(coalesce(v.n, 0)) AS v2_rows, sum(coalesce(h.n, 0)) AS activity_rows,
               sum((coalesce(l.n, 0) = coalesce(h.n, 0))::int) AS markets_legacy_eq_activity,
               sum((coalesce(l.n, 0) = coalesce(v.n, 0))::int) AS markets_legacy_eq_v2
        FROM smp LEFT JOIN l USING (conditionId) LEFT JOIN v USING (conditionId) LEFT JOIN h USING (conditionId)
        GROUP BY 1""")
    show(con, "V2 wallets seen by legacy /trades but missing from the universe (should be 0)", """
        SELECT count(DISTINCT proxyWallet) AS wallets FROM lg
        WHERE proxyWallet NOT IN (SELECT proxyWallet FROM u)""")


def traded_endpoint() -> None:
    """V5: /traded?user= (a third endpoint: number of markets a wallet traded)
    vs distinct markets with a TRADE in our stored history, 1,000 random wallets."""
    import requests
    from concurrent.futures import ThreadPoolExecutor
    con = connect()
    wallets = [r[0] for r in con.execute(
        "SELECT proxyWallet FROM u USING SAMPLE 1000 ROWS (reservoir, 31)").fetchall()]

    def get(w: str):
        for attempt in range(6):
            r = requests.get("https://data-api.polymarket.com/traded", params={"user": w}, timeout=60)
            if r.status_code == 200:
                return w, r.json().get("traded")
            time.sleep(2 ** attempt)
        return w, None

    import time
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(get, wallets))
    import pandas as pd
    con.register("tr", pd.DataFrame(res, columns=["proxyWallet", "traded"]))
    show(con, "V5 /traded vs distinct markets traded in stored history", """
        WITH h AS (SELECT '0x' || lower(hex(proxyWallet)) AS proxyWallet,
                          count(DISTINCT conditionId) FILTER (WHERE type = 'TRADE') AS markets_traded
                   FROM wh WHERE proxyWallet IN (SELECT unhex(substr(proxyWallet, 3)) FROM tr)
                   GROUP BY 1)
        SELECT count(*) AS wallets, count(tr.traded) AS api_answered,
               sum((tr.traded = h.markets_traded)::int) AS equal,
               sum((tr.traded > h.markets_traded)::int) AS api_more,
               sum((tr.traded < h.markets_traded)::int) AS api_less
        FROM tr LEFT JOIN h USING (proxyWallet)""")
    show(con, "V5 examples of differences", """
        WITH h AS (SELECT '0x' || lower(hex(proxyWallet)) AS proxyWallet,
                          count(DISTINCT conditionId) FILTER (WHERE type = 'TRADE') AS markets_traded
                   FROM wh WHERE proxyWallet IN (SELECT unhex(substr(proxyWallet, 3)) FROM tr)
                   GROUP BY 1)
        SELECT tr.proxyWallet, tr.traded, h.markets_traded FROM tr LEFT JOIN h USING (proxyWallet)
        WHERE tr.traded IS DISTINCT FROM h.markets_traded LIMIT 10""")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "local"
    if cmd == "local":
        local()
    elif cmd == "refetch-markets":
        refetch_markets()
    elif cmd == "traded":
        traded_endpoint()
    else:
        raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()
