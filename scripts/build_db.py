#!/usr/bin/env python3
"""Build the analysis database from the raw files (design: docs/analysis_design.md).

Steps:
1. load the market file (xlsx) and the seed CSVs in sql/seeds/ as tables;
2. run sql/NN_*.sql in order ({ROOT} and {ACTIVITY_FILES} are filled in). In a file
   with a "-- per batch:" line, the part after it runs once for every batch of
   BATCH_FILES activity files ({ACTIVITY_BATCH}). The shards are sorted by wallet, so
   a GROUP BY market over all 785M rows at once spills most of the data to disk;
   per batch it stays in memory;
3. run production tests in sql/tests/ plus common review checks (sample and
   bootstrap modes use separate invariant suites): each query returns broken rules,
   so a passing test returns nothing.

The build runs on a copy (world_cup.duckdb.building) and replaces the database only
when every test passes, so a failed build never leaves tables of two generations
in the database people use; a failed copy is kept as world_cup.duckdb.failed for
inspection and the exit code is 1. A full build (--from 0) starts from an empty file;
a partial build starts from a copy of the database (DuckDB does not give back the
space of replaced tables, so repeated partial builds grow the file: run a full build
now and then). --in-place skips the copy (quick development).

Usage (on the server, from the project root):
    .venv/bin/python scripts/build_db.py               # all steps
    .venv/bin/python scripts/build_db.py --bootstrap     # separate base DB for enrichment
    .venv/bin/python scripts/build_db.py --tests-only        # read-only, on the current database
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import time
from pathlib import Path

import duckdb

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
SQL = ROOT / "sql"
DB = ROOT / "data" / "analysis" / "world_cup.duckdb"
MARKET_FILE = ROOT / "market_universe" / "worldcup_market_candidates.orginal_cleaned.xlsx"
ACTIVITY_DIRS = ["data/wallet_history/shards", "data/wallet_history_topup/shards"]
BATCH_FILES = 20


def connect(path: Path = DB, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path), read_only=read_only)
    con.execute("SET TimeZone = 'UTC'")
    # 7 GB on the 16 GB server: DuckDB can use more than its limit outside the buffer
    # manager; one connection for the whole build grew to 15 GB and was OOM-killed in
    # 80_marts (2026-10-25), so every SQL file now gets a fresh connection (run_sql)
    con.execute(f"SET memory_limit = '{os.environ.get('DB_MEMORY_LIMIT', '7GB')}'")
    con.execute("SET preserve_insertion_order = false")
    con.execute(f"SET temp_directory = '{ROOT / 'data' / 'duckdb_tmp'}'")
    return con


def load_inputs(con: duckdb.DuckDBPyConnection) -> None:
    import pandas as pd
    df = pd.read_excel(MARKET_FILE, dtype={"condition_id": str, "event_slug": str, "market_slug": str})
    con.register("market_file_df", df)
    con.execute("CREATE OR REPLACE TABLE raw_market_universe AS SELECT * FROM market_file_df")
    con.unregister("market_file_df")
    print(f"raw_market_universe: {len(df):,} rows", flush=True)
    for f in sorted((SQL / "seeds").glob("*.csv")):
        con.execute(f"CREATE OR REPLACE TABLE seed_{f.stem} AS SELECT * FROM read_csv('{f}', header = true, all_varchar = true)")
        print(f"seed_{f.stem}: {con.execute(f'SELECT count(*) FROM seed_{f.stem}').fetchone()[0]:,} rows", flush=True)


def activity_files() -> str:
    globs = [f"'{ROOT / d}/*.parquet'" for d in ACTIVITY_DIRS if any((ROOT / d).glob("*.parquet"))]
    return "[" + ", ".join(globs) + "]"


def activity_batches() -> list[str]:
    files = [f for d in ACTIVITY_DIRS for f in sorted((ROOT / d).glob("*.parquet"))]
    return ["[" + ", ".join(f"'{f}'" for f in files[i:i + BATCH_FILES]) + "]"
            for i in range(0, len(files), BATCH_FILES)]


def run_sql(path: Path, first: int, last: int) -> None:
    for f in sorted(SQL.glob("[0-9][0-9]_*.sql")):
        n = int(f.name[:2])
        if not first <= n <= last:
            continue
        con = connect(path)   # fresh connection per file: memory is given back between steps
        text = f.read_text().replace("{ROOT}", str(ROOT)).replace("{ACTIVITY_FILES}", activity_files())
        t0 = time.perf_counter()
        head, _, per_batch = text.partition("\n-- per batch:")
        con.execute(head)
        for batch in activity_batches() if per_batch else []:
            con.execute(per_batch.replace("{ACTIVITY_BATCH}", batch))
        con.close()
        print(f"{f.name}: done in {time.perf_counter() - t0:.1f}s", flush=True)


def run_tests(con: duckdb.DuckDBPyConnection, profile: str = 'production') -> bool:
    ok = True
    test_dir = SQL / 'tests' if profile == 'production' else SQL / 'checks' / profile
    files = sorted(test_dir.glob('*.sql'))
    if profile != 'bootstrap':
        files += sorted((SQL / 'checks' / 'common').glob('*.sql'))
    if not files:
        raise RuntimeError(f'No tests found for {profile}')
    for f in files:
        for block in re.split(r"\n(?=-- test:)", f.read_text().strip()):
            name = re.match(r"-- test: (.+)", block)
            if not name:
                continue
            rows = con.execute(block).fetchall()
            status = "PASS" if not rows else f"FAIL ({len(rows)} rows, e.g. {rows[:3]})"
            ok &= not rows
            print(f"  [{f.stem}] {name.group(1)}: {status}", flush=True)
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="first", type=int, default=0)
    ap.add_argument("--to", dest="last", type=int, default=99)
    ap.add_argument("--tests-only", action="store_true")
    ap.add_argument("--in-place", action="store_true", help="build directly in the database (no copy)")
    ap.add_argument('--bootstrap', action='store_true', help='build a SEPARATE base database through step 13; no enrichment needed')
    ap.add_argument('--test-profile', choices=['production', 'sample'], default='production')
    a = ap.parse_args()
    if a.test_profile == 'sample' and not (ROOT / '.sample_fixture').is_file():
        ap.error('sample checks require an isolated root with .sample_fixture; production counts cannot be bypassed here')
    if a.bootstrap and (a.tests_only or a.in_place or a.first != 0 or a.last != 99):
        ap.error('--bootstrap is a standalone mode')
    if a.first > a.last or not 0 <= a.first <= a.last <= 99:
        ap.error('require 0 <= --from <= --to <= 99')
    if not a.tests_only and not a.bootstrap and a.last < 81:
        ap.error('partial output is not a final database; use --bootstrap for enrichment inputs, or build through step 81')
    output = DB.with_name('world_cup.bootstrap.duckdb') if a.bootstrap else DB
    profile = 'bootstrap' if a.bootstrap else a.test_profile
    if a.tests_only:
        con = connect(read_only=True)
        print("tests:", flush=True)
        try:
            return 0 if run_tests(con, profile) else 1
        finally:
            con.close()
    target = output if a.in_place else output.with_name(output.name + ".building")
    if not a.in_place:
        for leftover in (target, target.with_name(target.name + ".wal")):   # from a killed build
            leftover.unlink(missing_ok=True)
        if a.first > 0:
            if not output.exists():
                ap.error('partial build requires an existing final database; for fresh inputs run a full build')
            shutil.copy2(output, target)
    con = connect(target)
    load_inputs(con)
    con.close()
    run_sql(target, 0 if a.bootstrap else a.first, 13 if a.bootstrap else a.last)
    print("tests:", flush=True)
    con = connect(target)
    ok = run_tests(con, profile)
    con.close()
    if a.in_place:
        return 0 if ok else 1
    if ok:
        target.replace(output)
        print(f"all {profile} tests passed: {output.name} replaced", flush=True)
        return 0
    failed = output.with_name(output.name + ".failed")
    target.replace(failed)
    print(f"tests failed: {DB.name} left unchanged, the new build is in {failed.name}", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
