#!/usr/bin/env python3
"""Export aggregate chart inputs and review diagnostics, without wallet addresses.

Read-only database. No figures or causal claims; CSVs are inputs for the final
report and can be used on a Mac without the raw histories or VPS.
"""
from __future__ import annotations
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

ROOT = Path(os.environ.get('WORLD_CUP_ROOT', Path(__file__).resolve().parent.parent))
OUT = ROOT / 'outputs' / 'server_finish_20261031'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ROOT / 'data/analysis/world_cup.duckdb'), read_only=True)
    con.execute("SET TimeZone='UTC'")
    manifest = {'generated_utc': datetime.now(timezone.utc).isoformat(),
                'data_cutoff_exclusive_utc': '2026-10-18T04:00:00Z',
                'post_final_start_utc': '2026-07-20T04:00:00Z',
                'definition_version': 'review-corrections-2026-10-31',
                'files': {}, 'schemas': {}}

    def save(name, df):
        forbidden = {'wallet_id', 'wallet_bin', 'proxyWallet', 'wallet_address'} & set(df.columns)
        if forbidden:
            raise RuntimeError(f'Private columns in {name}: {forbidden}')
        path = OUT / f'{name}.csv'
        df.to_csv(path, index=False)
        manifest['files'][path.name] = {'rows': len(df), 'bytes': path.stat().st_size,
                                      'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

    tables = [r[0] for r in con.execute("SELECT table_name FROM information_schema.tables WHERE table_name LIKE 'mart\\_%' ESCAPE '\\' ORDER BY 1").fetchall()]
    for table in tables:
        manifest['schemas'][table] = [list(r[:2]) for r in con.execute(f'DESCRIBE {table}').fetchall()]
        # ORDER BY ALL makes every export reproducible.
        save(table, con.execute(f'SELECT * FROM {table} ORDER BY ALL').df())
    save('calibration_market_inputs', con.execute('SELECT * FROM stg_calibration_market ORDER BY condition_id').df())
    save('quality_overlap_comparison', con.execute('''
      SELECT entry_period,wallet_type,features_end_before_post_final,days_tier,
             sum(wallets) AS wallets,sum(retained_90d) AS post_final_participants,
             sum(retained_90d)::DOUBLE / sum(wallets) AS participation_rate
      FROM mart_conv_quality GROUP BY ALL ORDER BY ALL''').df())
    save('separated_conversion_comparison', con.execute('''
      SELECT feature_days,entry_period,wallet_type,converted_in_feature_window,
             sum(wallets) AS wallets,sum(post_final_participants) AS post_final_participants,
             sum(post_final_participants)::DOUBLE/sum(wallets) AS participation_rate
      FROM mart_conversion_return_separated GROUP BY ALL ORDER BY ALL''').df())

    # Direct standardisation on the SAME entry-week x gateway-family distribution
    # for all three activity tiers. Restrict to common-support strata >=20/tier;
    # report coverage, do not extrapolate to excluded strata or call this causal.
    first = con.execute('''SELECT entry_period,entry_week,entry_family,active_days_tier,
        sum(wallets) AS n,sum(retained_90d) AS y FROM mart_first_week
        WHERE wallet_type='normal' GROUP BY ALL''').df()
    adjusted = []
    for period, group in first.groupby('entry_period'):
        counts = group.pivot(index=['entry_week','entry_family'], columns='active_days_tier', values='n').fillna(0)
        tiers = ['1 day','2-3 days','4+ days']
        counts = counts.reindex(columns=tiers, fill_value=0)
        common = counts.index[(counts >= 20).all(axis=1)]
        eligible = group.set_index(['entry_week','entry_family']).loc[common].reset_index() if len(common) else group.iloc[:0]
        weights = eligible.groupby(['entry_week','entry_family'])['n'].sum()
        weights = weights / weights.sum()
        for tier in tiers:
            all_t = group[group.active_days_tier == tier]
            e = eligible[eligible.active_days_tier == tier].set_index(['entry_week','entry_family'])
            adjusted.append({'entry_period':period,'active_days_tier':tier,
                'all_wallets':int(all_t.n.sum()),'all_participants':int(all_t.y.sum()),
                'crude_rate':all_t.y.sum()/all_t.n.sum() if all_t.n.sum() else None,
                'common_support_wallets':int(e.n.sum()),'common_support_strata':len(common),
                'common_support_crude_rate':e.y.sum()/e.n.sum() if e.n.sum() else None,
                'standardised_rate':float(((e.y/e.n)*weights).sum()) if len(e) else None})
    save('first_week_standardised', pd.DataFrame(adjusted))

    # Cluster bootstrap by fixture; markets in a fixture are dependent. All
    # outcomes remain included; no player-absence inference or outcome filtering.
    c = con.execute('SELECT * FROM stg_calibration_market ORDER BY condition_id').df()
    rng = np.random.default_rng(20261031)
    cis, summaries = [], []
    for event, group in c.groupby('event_group'):
        ids = sorted(group.fixture_id.unique())
        bins = sorted(group.bin_from.unique())
        shape = (len(ids),len(bins))
        n, pred, won = np.zeros(shape),np.zeros(shape),np.zeros(shape)
        ididx, bidx = {v:i for i,v in enumerate(ids)},{v:i for i,v in enumerate(bins)}
        for row in group.itertuples():
            i,j=ididx[row.fixture_id],bidx[row.bin_from]
            n[i,j]+=1;pred[i,j]+=row.p_first;won[i,j]+=int(row.first_won)
        denom=n.sum(axis=0)
        meanp=pred.sum(axis=0)/denom; meanw=won.sum(axis=0)/denom
        reps=[]; errors=[]
        for _ in range(1000):
            draw=rng.integers(0,len(ids),len(ids)); nn=n[draw].sum(axis=0)
            pp=np.divide(pred[draw].sum(axis=0),nn,out=np.full(len(bins),np.nan),where=nn>0)
            ww=np.divide(won[draw].sum(axis=0),nn,out=np.full(len(bins),np.nan),where=nn>0)
            reps.append(ww)
            errors.append(np.nansum(abs(ww-pp)*nn)/nn.sum())
        reps=np.array(reps)
        for j,b in enumerate(bins):
            finite=reps[:,j][np.isfinite(reps[:,j])]
            lo,hi=np.quantile(finite,[.025,.975])
            cis.append({'event_group':event,'bin_from':b,'markets':int(denom[j]),
                        'fixtures_in_bin':int((n[:,j]>0).sum()),'avg_price':meanp[j],'share_won':meanw[j],
                        'share_won_ci_lower':lo,'share_won_ci_upper':hi,'valid_bootstrap_replicates':len(finite)})
        lo,hi=np.quantile(errors,[.025,.975])
        summaries.append({'event_group':event,'markets':int(denom.sum()),'fixtures':len(ids),
            'signed_bias':float(np.average(meanw-meanp,weights=denom)),
            'mean_absolute_bin_gap':float(np.average(abs(meanw-meanp),weights=denom)),
            'absolute_gap_ci_lower':lo,'absolute_gap_ci_upper':hi,'bootstrap_replicates':1000})
    save('calibration_fixture_bootstrap',pd.DataFrame(cis))
    save('calibration_error_summary',pd.DataFrame(summaries))
    for name, query in {
        'snapshot_counts': '''SELECT (SELECT count(*) FROM raw_activity) AS activity_records,
          (SELECT count(*) FROM dim_market WHERE is_world_cup) AS wc_markets,
          (SELECT count(*) FROM v_wallet) AS wallets,
          (SELECT count(*) FROM fact_wc_trade) AS wc_trade_rows''',
        'first_direction_close_diagnostic': '''SELECT count(*) AS normal_converters,
          count(*) FILTER(WHERE to_timestamp(v.first_other_trade_ts)<m.closed_at) AS converted_before_recorded_close
          FROM v_wallet v JOIN dim_market m ON m.condition_id=v.first_wc_condition_id
          WHERE v.in_conversion_population AND v.converted_30d AND v.wallet_type='normal' '''
    }.items():
        save(name,con.execute(query).df())
    market_file=ROOT/'market_universe/worldcup_market_candidates.orginal_cleaned.xlsx'
    manifest['market_universe_sha256']=hashlib.sha256(market_file.read_bytes()).hexdigest()
    # Version the mapping without exporting wallet addresses or wallet-level rows.
    h=hashlib.sha256()
    for wallet_id,wallet_bin in con.execute('SELECT wallet_id,wallet_bin FROM wallet_map ORDER BY wallet_id').fetchall():
        h.update(int(wallet_id).to_bytes(8,'big'));h.update(wallet_bin)
    manifest['wallet_map_sha256_id8be_then_address_bytes']=h.hexdigest()
    manifest['code_sha256']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
        for folder,pattern in [('sql','*.sql'),('scripts','*.py')]
        for p in sorted((ROOT/folder).rglob(pattern))}
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    con.close()
    print(f'Exported {len(manifest["files"])} aggregate/input files to {OUT}',flush=True)


if __name__=='__main__':
    main()
