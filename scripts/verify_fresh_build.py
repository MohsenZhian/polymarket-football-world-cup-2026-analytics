#!/usr/bin/env python3
"""Exercise the real bootstrap -> cached enrichment -> final build in a clean root.

Uses a deterministic private sample of full wallet histories from the production
snapshot; no API calls. The sample contains public addresses and is NOT a release
artifact. Production is opened read-only and is never replaced by this test.
"""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
import duckdb

ROOT = Path(os.environ.get('WORLD_CUP_ROOT', Path(__file__).resolve().parent.parent))


def verify_relocation(sample_root):
    sample_root = sample_root.resolve()
    moved = sample_root / ('relocation_check_' + datetime.now(timezone.utc).strftime('%H%M%S'))
    moved.mkdir()
    (moved / '.sample_fixture').write_text('Private relocation test.\n')
    shutil.copytree(ROOT / 'sql', moved / 'sql')
    for part in ['wallet_history', 'wallet_universe', 'gamma_events', 'combo_legs']:
        shutil.copytree(sample_root / 'data' / part, moved / 'data' / part)
    (moved / 'data/analysis').mkdir()
    shutil.copy2(sample_root / 'data/analysis/world_cup.duckdb', moved / 'data/analysis/world_cup.duckdb')
    env = {**os.environ, 'WORLD_CUP_ROOT': str(moved)}
    subprocess.run([sys.executable, str(ROOT/'scripts/relocate_raw_views.py')],env=env,check=True)
    subprocess.run([sys.executable, str(ROOT/'scripts/build_db.py'),'--tests-only','--test-profile','sample'],env=env,check=True)
    con=duckdb.connect(str(moved/'data/analysis/world_cup.duckdb'),read_only=True)
    for (sql,) in con.execute("SELECT sql FROM duckdb_views() WHERE view_name IN ('raw_activity','raw_wallet_universe','raw_gamma_events','raw_combo_legs')").fetchall():
        assert str(moved) in sql, sql
    con.close()
    print('archive relocation: PASS',flush=True)


def main():
    target = ROOT / 'data' / ('fresh_build_check_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S'))
    if target.exists():
        raise RuntimeError(f'Clean check directory already exists: {target}')
    target.mkdir(parents=True)
    (target / '.sample_fixture').write_text('Private isolated fixture; never a production snapshot.\n')
    for part in ['sql', 'scripts', 'market_universe']:
        shutil.copytree(ROOT / part, target / part, ignore=shutil.ignore_patterns('__pycache__'))
    con = duckdb.connect(str(ROOT / 'data/analysis/world_cup.duckdb'), read_only=True)
    con.execute("SET TimeZone='UTC'")
    con.execute("SET memory_limit='3GB'")
    # Small wallets from distinct entry periods, plus known combo users, so the
    # enrichment path is actually exercised (not merely empty placeholder files).
    con.execute('''CREATE TEMP TABLE selected AS
      SELECT wallet_id FROM (
        SELECT wallet_id, row_number() OVER(PARTITION BY entry_period, tenure ORDER BY wallet_id) AS rn
        FROM v_wallet WHERE trades_total BETWEEN 20 AND 500)
      WHERE rn <= 2
      UNION SELECT wallet_id FROM (
        SELECT v.wallet_id FROM v_wallet v
        JOIN fact_wallet_day d USING(wallet_id)
        WHERE v.trades_total BETWEEN 20 AND 1000 AND d.trades_combo_excluded > 0
        ORDER BY v.wallet_id LIMIT 3)''')
    con.execute('CREATE TEMP TABLE selected_bins AS SELECT wallet_bin FROM wallet_map JOIN selected USING(wallet_id)')
    def copy(sql, relative):
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        con.execute(f"COPY ({sql}) TO '{dest}' (FORMAT parquet, COMPRESSION zstd)")
    copy('SELECT a.* FROM raw_activity a SEMI JOIN selected_bins s ON a.proxyWallet=s.wallet_bin',
         'data/wallet_history/shards/sample.parquet')
    copy('SELECT a.* FROM raw_wallet_universe a SEMI JOIN selected_bins s ON unhex(substr(a.proxyWallet,3))=s.wallet_bin',
         'data/wallet_universe/wallet_universe.parquet')
    # Read small histories in their new location for the enrichment subsets.
    sample = target / 'data/wallet_history/shards/sample.parquet'
    con.execute(f"CREATE TEMP VIEW sampled AS SELECT * FROM read_parquet('{sample}')")
    # Hold the outputs outside data until bootstrap has succeeded without them.
    copy('SELECT * FROM raw_gamma_events WHERE event_slug IN (SELECT eventSlug FROM sampled)',
         'enrichment_cache/event_tags.parquet')
    copy('SELECT * FROM raw_combo_legs WHERE combo_condition_id IN (SELECT conditionId FROM sampled WHERE isCombo)',
         'enrichment_cache/combo_legs.parquet')
    size = con.execute('SELECT count(*) FROM selected').fetchone()[0]
    con.close()
    env = {**os.environ, 'WORLD_CUP_ROOT': str(target), 'DB_MEMORY_LIMIT': '2GB'}
    cmd = [sys.executable, str(target / 'scripts/build_db.py')]
    subprocess.run(cmd + ['--bootstrap'], env=env, check=True)
    assert not (target / 'data/analysis/world_cup.duckdb').exists()
    for folder, name in [('gamma_events', 'event_tags'), ('combo_legs', 'combo_legs')]:
        dest = target / 'data' / folder
        dest.mkdir(parents=True)
        shutil.copy2(target / 'enrichment_cache' / f'{name}.parquet', dest / f'{name}.parquet')
    subprocess.run(cmd + ['--test-profile', 'sample'], env=env, check=True)
    # Actual production label SQL on controlled timestamps, rather than a second
    # hand-written copy of its CASE expressions.
    db = duckdb.connect(str(target / 'data/analysis/world_cup.duckdb'), read_only=True)
    c = duckdb.connect()
    schema = db.execute('DESCRIBE dim_wallet').fetchall()
    c.execute('CREATE TABLE dim_wallet (' + ','.join('"'+r[0]+'" '+r[1] for r in schema) + ')')
    c.execute('CREATE TABLE wallet_features(wallet_id BIGINT, paid_days BIGINT, paid_usd DOUBLE, trades_per_active_day DOUBLE)')
    cases = [
        # date, conversion offset seconds, expected period, converted7, mature7, mature30
        ('2026-05-15 23:59:59-04', 7*86400-1, 'early', True, True, True),
        ('2026-05-16 00:00:00-04', 7*86400, 'build_up', False, True, True),
        ('2026-06-10 23:59:59-04', None, 'build_up', False, True, True),
        ('2026-06-11 00:00:00-04', 30*86400, 'tournament', False, True, True),
        ('2026-06-20 00:00:00-04', 1, 'tournament', True, True, True),
        ('2026-06-20 00:00:01-04', 1, 'tournament', True, True, False),
        ('2026-07-13 00:00:00-04', 1, 'tournament', True, True, False),
        ('2026-07-13 00:00:01-04', 1, 'tournament', True, False, False),
        ('2026-07-20 00:00:00-04', 1, 'tournament', True, False, False),
    ]
    for i, (ts, delay, *_) in enumerate(cases):
        t, day = c.execute("SELECT epoch(?::TIMESTAMPTZ)::BIGINT, timezone('America/New_York', ?::TIMESTAMPTZ)::DATE", [ts, ts]).fetchone()
        c.execute('INSERT INTO dim_wallet(wallet_id, first_wc_trade_ts, first_wc_date_ny, is_new, first_other_trade_ts) VALUES (?,?,?,?,?)',
                  [i, t, day, True, None if delay is None else t+delay])
        c.execute('INSERT INTO wallet_features VALUES (?,0,0,0)', [i])
    c.execute((ROOT / 'sql/70_v_wallet.sql').read_text())
    actual = c.execute('SELECT entry_period,converted_7d,features_7d_before_post_final,features_30d_before_post_final FROM v_wallet ORDER BY wallet_id').fetchall()
    expected = [tuple(r[2:]) for r in cases]
    assert actual == expected, (actual, expected)
    # Exact 30-day upper bound is excluded, and NULL is false.
    assert c.execute('SELECT converted_30d FROM v_wallet WHERE wallet_id=3').fetchone()[0] is False
    accounting = duckdb.connect()
    accounting.execute('CREATE TABLE fact_wc_trade(wallet_id BIGINT,condition_id VARCHAR,ts BIGINT,usd DOUBLE,size DOUBLE,side VARCHAR,outcome_index INT)')
    accounting.execute('CREATE TABLE stg_activity(wallet_id BIGINT,condition_id VARCHAR,type VARCHAR,usd DOUBLE,is_wc BOOLEAN)')
    accounting.execute('CREATE TABLE dim_market(condition_id VARCHAR,payout_first DOUBLE)')
    for i, payout in enumerate([1,1,1,1,.5,1]):
        accounting.execute('INSERT INTO dim_market VALUES (?,?)',[str(i),payout])
    accounting.execute('''INSERT INTO fact_wc_trade VALUES
      (0,'0',1,4,10,'BUY',0),
      (1,'1',1,4.1,10,'BUY',0),
      (2,'2',1,4,10,'BUY',0),(2,'2',2,3,4,'SELL',0),
      (3,'3',1,1,2,'BUY',0),
      (4,'4',1,4,10,'BUY',0),
      (5,'5',1,7,10,'SELL',0)''')
    accounting.execute("INSERT INTO stg_activity VALUES (3,'3','SPLIT',5,true),(3,'3','MERGE',2,true),(3,'3','REDEEM',5,true)")
    accounting.execute((ROOT/'sql/32_fact_wallet_market.sql').read_text())
    pnls=accounting.execute('SELECT pnl_at_resolution FROM fact_wallet_market ORDER BY wallet_id').fetchall()
    for actual_pnl, expected_pnl in zip(pnls,[6,5.9,5,1,1,None]):
        assert (actual_pnl[0] is None if expected_pnl is None else abs(actual_pnl[0]-expected_pnl)<1e-9), (pnls, expected_pnl)
    accounting.close()
    print(json.dumps({'sample_root':str(target),'wallets': size, 'boundary_cases': len(cases), 'accounting_cases':6,
                      'bootstrap_without_enrichment': 'PASS', 'final_sample_build': 'PASS'}), flush=True)
    db.close()
    c.close()
    verify_relocation(target)


if __name__ == '__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--relocation-only':
        verify_relocation(Path(sys.argv[2]))
    else:
        main()
