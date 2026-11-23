#!/usr/bin/env python3
"""Reconnect an archived database to Parquet files under WORLD_CUP_ROOT.

Run on the copied archive after transfer, not on the VPS. Updates only raw and
staging views inside one transaction; never rebuilds facts/marts or touches raw
files. The folder layout beneath the project root must be preserved.
"""
from __future__ import annotations
import os
from pathlib import Path
import duckdb
from build_db import activity_files

ROOT = Path(os.environ.get('WORLD_CUP_ROOT', Path(__file__).resolve().parent.parent))


def main():
    db = ROOT / 'data/analysis/world_cup.duckdb'
    if not db.is_file():
        raise FileNotFoundError(db)
    con = duckdb.connect(str(db))
    con.execute("SET TimeZone='UTC'")
    con.execute("SET memory_limit='1GB'")
    before = con.execute('SELECT count(*) FROM dim_wallet').fetchone()[0]
    # Source views may point to a disconnected /root/world_cup, so do not evaluate
    # them before refreshing; the materialised wallet population is portable.
    try:
        con.execute('BEGIN')
        for file in ['00_raw.sql','14_raw_enrichment.sql','21_stg_activity.sql']:
            sql=(ROOT/'sql'/file).read_text().replace('{ROOT}',str(ROOT)).replace('{ACTIVITY_FILES}',activity_files())
            con.execute(sql)
        after=con.execute('SELECT count(*) FROM raw_wallet_universe').fetchone()[0]
        assert before==after, (before,after)
        # Binding is insufficient: exercise all relocated external inputs.
        for table in ['raw_activity','raw_gamma_events','raw_combo_legs']:
            con.execute(f'SELECT * FROM {table} LIMIT 1').fetchall()
        con.execute('COMMIT')
    except Exception:
        con.execute('ROLLBACK')
        raise
    finally:
        con.close()
    print(f'Relocated raw/staging views for {before:,} wallets; facts and marts unchanged.')


if __name__=='__main__':
    main()
