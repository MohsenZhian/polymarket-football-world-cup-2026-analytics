#!/usr/bin/env python3
"""Write data/sample/metrics_registry.csv: every headline number with its population,
window, numerator, denominator and SQL source, computed read-only from the analysis
database. Slides, README and tests read this file, so there is one source for each number.

Run:  python scripts/export_metrics_registry.py [--db path/to/world_cup.duckdb]
"""
from __future__ import annotations
import argparse, csv, os
from datetime import datetime, timezone
from pathlib import Path
import duckdb

ROOT = Path(os.environ.get('WORLD_CUP_ROOT', Path(__file__).resolve().parent.parent))
HEAD = ("in_v2_population AND entry_period = 'tournament' AND tenure = 'new' AND wallet_type = 'normal'")
HEAD_POP = 'normal newcomers whose first World Cup trade was 2026-06-11 .. 2026-07-19 (New York dates)'
EXIST = ("in_v2_population AND entry_period = 'tournament' AND tenure = 'existing' AND wallet_type = 'normal'")
RET = 'at least one trade in an other market on a New York date 2026-08-19 .. 2026-10-17'
CONV = 'at least one trade in an other market within 168 h of the first World Cup trade'

CAL = ("(SELECT h.wallet_id, count(DISTINCT f.date_ny) AS n_days FROM v_wallet_v2 h JOIN fact_wallet_day f USING (wallet_id) "
       "WHERE h.in_v2_population AND h.entry_period = 'tournament' AND h.tenure = 'new' AND h.wallet_type = 'normal' "
       "AND f.date_ny BETWEEN h.first_wc_date_ny AND h.first_wc_date_ny + INTERVAL 6 DAY AND (f.trades_wc + f.trades_other) > 0 GROUP BY 1)")
FW = 'days with at least one trade in the first 7 calendar days (entry day = day 1, New York dates)'

# id, metric, population, window/definition, numerator SQL, denominator SQL, unit, source
ROWS = [
 ('M01', 'wallets in the universe', 'all wallets with >= 1 World Cup trade', 'snapshot to 2026-10-18 04:00 UTC', 'SELECT count(*) FROM v_wallet', None, 'wallets', 'sql/40_dim_wallet.sql'),
 ('M02', 'newcomers (no earlier recorded trade)', 'all wallets', 'first recorded TRADE is the first World Cup trade', 'SELECT count(*) FROM v_wallet WHERE is_new', None, 'wallets', 'sql/40_dim_wallet.sql'),
 ('M03', 'newcomers who entered during the tournament', 'all newcomers', 'first World Cup trade 2026-06-11 .. 2026-07-19 NY', "SELECT count(*) FROM v_wallet WHERE is_new AND entry_period = 'tournament' AND first_wc_date_ny <= DATE '2026-07-19'", 'SELECT count(*) FROM v_wallet WHERE is_new', 'share', 'sql/70_v_wallet.sql'),
 ('M04', 'headline population', HEAD_POP, 'see population', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', None, 'wallets', 'sql/82_definitions_v2.sql'),
 ('M05', '7-day conversion (activation)', HEAD_POP, CONV, f'SELECT sum(converted_7d::int) FROM v_wallet_v2 WHERE {HEAD}', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/70_v_wallet.sql converted_7d'),
 ('M06', 'return (months 2-3 after the final)', HEAD_POP, RET, f'SELECT sum(returned::int) FROM v_wallet_v2 WHERE {HEAD}', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql returned'),
 ('M07', 'strict return: 3+ active dates', HEAD_POP, RET + ', on at least 3 distinct dates', f'SELECT sum(returned_3_dates::int) FROM v_wallet_v2 WHERE {HEAD}', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql'),
 ('M08', 'strict return: active in both months', HEAD_POP, 'other-market trade in both 08-19..09-17 and 09-18..10-17', f'SELECT sum(returned_both_months::int) FROM v_wallet_v2 WHERE {HEAD}', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql'),
 ('M09', 'converted and returned', HEAD_POP, '2x2 cell', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND converted_7d AND returned', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql'),
 ('M10', 'converted only', HEAD_POP, '2x2 cell', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND converted_7d AND NOT returned', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql'),
 ('M11', 'returned only', HEAD_POP, '2x2 cell', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND NOT converted_7d AND returned', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql'),
 ('M12', 'neither', HEAD_POP, '2x2 cell', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND NOT converted_7d AND NOT returned', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql'),
 ('M13', 'active in month 1 after the final', HEAD_POP, 'other-market trade 2026-07-20 .. 2026-08-18 NY', f'SELECT sum(active_m1::int) FROM v_wallet_v2 WHERE {HEAD}', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql'),
 ('M14', 'active in month 2', HEAD_POP, '2026-08-19 .. 2026-09-17 NY', f'SELECT sum(active_m2::int) FROM v_wallet_v2 WHERE {HEAD}', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql'),
 ('M15', 'active in month 3', HEAD_POP, '2026-09-18 .. 2026-10-17 NY', f'SELECT sum(active_m3::int) FROM v_wallet_v2 WHERE {HEAD}', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql'),
 ('M16', 'no other-market trade by the cutoff', HEAD_POP, 'first_other_trade_ts IS NULL, observed to 2026-10-18 04:00 UTC', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND first_other_trade_ts IS NULL', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/40_dim_wallet.sql'),
 ('M18', 'exactly one World Cup trade', HEAD_POP, 'trades_wc = 1', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND trades_wc = 1', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/40_dim_wallet.sql'),
 ('M19', 'first week: 1 active day, returned', HEAD_POP + ', 1 active day in the first 7 calendar days', RET + '; ' + FW, f'SELECT sum(h.returned::int) FROM v_wallet_v2 h JOIN {CAL} d USING (wallet_id) WHERE {HEAD} AND d.n_days = 1'.replace('{CAL}', CAL).replace('{HEAD}', HEAD), f'SELECT count(*) FROM v_wallet_v2 h JOIN {CAL} d USING (wallet_id) WHERE {HEAD} AND d.n_days = 1'.replace('{CAL}', CAL).replace('{HEAD}', HEAD), 'share', 'fact_wallet_day; sql/31_fact_wallet_day.sql'),
 ('M20', 'first week: 2-3 active days, returned', HEAD_POP + ', 2-3 active days in the first 7 calendar days', RET + '; ' + FW, f'SELECT sum(h.returned::int) FROM v_wallet_v2 h JOIN {CAL} d USING (wallet_id) WHERE {HEAD} AND d.n_days BETWEEN 2 AND 3'.replace('{CAL}', CAL).replace('{HEAD}', HEAD), f'SELECT count(*) FROM v_wallet_v2 h JOIN {CAL} d USING (wallet_id) WHERE {HEAD} AND d.n_days BETWEEN 2 AND 3'.replace('{CAL}', CAL).replace('{HEAD}', HEAD), 'share', 'fact_wallet_day; sql/31_fact_wallet_day.sql'),
 ('M21', 'first week: 4+ active days, returned (raw, not standardised)', HEAD_POP + ', 4+ active days in the first 7 calendar days', RET + '; ' + FW, f'SELECT sum(h.returned::int) FROM v_wallet_v2 h JOIN {CAL} d USING (wallet_id) WHERE {HEAD} AND d.n_days >= 4'.replace('{CAL}', CAL).replace('{HEAD}', HEAD), f'SELECT count(*) FROM v_wallet_v2 h JOIN {CAL} d USING (wallet_id) WHERE {HEAD} AND d.n_days >= 4'.replace('{CAL}', CAL).replace('{HEAD}', HEAD), 'share', 'fact_wallet_day; sql/31_fact_wallet_day.sql'),
 ('M22', 'final-match entrants', HEAD_POP + ", first_wc_stage = 'final'", 'entered through a market of the final', f"SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND first_wc_stage = 'final'", None, 'wallets', 'sql/40_dim_wallet.sql first_wc_stage'),
 ('M23', 'final-match entrants: 7-day conversion', HEAD_POP + ", first_wc_stage = 'final'", CONV, f"SELECT sum(converted_7d::int) FROM v_wallet_v2 WHERE {HEAD} AND first_wc_stage = 'final'", f"SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND first_wc_stage = 'final'", 'share', 'sql/70_v_wallet.sql'),
 ('M24', 'final-match entrants: return', HEAD_POP + ", first_wc_stage = 'final'", RET, f"SELECT sum(returned::int) FROM v_wallet_v2 WHERE {HEAD} AND first_wc_stage = 'final'", f"SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND first_wc_stage = 'final'", 'share', 'sql/82_definitions_v2.sql'),
 ('M25', 'existing normal wallets of the same period', 'normal wallets with an earlier recorded trade, first World Cup trade 2026-06-11 .. 2026-07-19 NY', 'comparison group (survivorship bias: they already stayed once)', f'SELECT count(*) FROM v_wallet_v2 WHERE {EXIST}', None, 'wallets', 'sql/82_definitions_v2.sql'),
 ('M26', 'existing normal: 7-day conversion', 'see M25', CONV, f'SELECT sum(converted_7d::int) FROM v_wallet_v2 WHERE {EXIST}', f'SELECT count(*) FROM v_wallet_v2 WHERE {EXIST}', 'share', 'sql/70_v_wallet.sql'),
 ('M27', 'existing normal: return', 'see M25', RET, f'SELECT sum(returned::int) FROM v_wallet_v2 WHERE {EXIST}', f'SELECT count(*) FROM v_wallet_v2 WHERE {EXIST}', 'share', 'sql/82_definitions_v2.sql'),
 ('M28', 'market makers', 'all wallets', 'paid liquidity rewards + maker rebates on >= 30 days and >= $200, or >= $1,000 in total', "SELECT count(*) FROM v_wallet WHERE wallet_type = 'market_maker'", 'SELECT count(*) FROM v_wallet', 'share', 'sql/70_v_wallet.sql wallet_type'),
 ('M29', 'high-frequency wallets', 'all wallets', 'on average >= 500 trades per active trading day, not a market maker', "SELECT count(*) FROM v_wallet WHERE wallet_type = 'high_frequency'", 'SELECT count(*) FROM v_wallet', 'share', 'sql/70_v_wallet.sql wallet_type'),
 ('M30', 'World Cup trade rows', 'fact_wc_trade', 'wallet-side fill rows (both sides of a fill may appear)', 'SELECT count(*) FROM fact_wc_trade', None, 'rows', 'sql/30_fact_wc_trade.sql'),
 # depth of return (slide 5, README figure F2): nested, M06 >= M31 >= M07 >= M32 >= M33
 ('M31', 'return on 2+ dates', HEAD_POP, RET + ', on at least 2 distinct dates', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND return_dates >= 2', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql return_dates'),
 ('M32', 'return on 5+ dates', HEAD_POP, RET + ', on at least 5 distinct dates', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND return_dates >= 5', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql return_dates'),
 ('M33', 'return on 10+ dates', HEAD_POP, RET + ', on at least 10 distinct dates', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND return_dates >= 10', f'SELECT count(*) FROM v_wallet_v2 WHERE {HEAD}', 'share', 'sql/82_definitions_v2.sql return_dates'),
 # the final day counted by day (slide 3: 6,647) and by entry market (slide 4: 5,369 = M22)
 ('M34', 'newcomers on the final day', 'all newcomers, all wallet types', 'first World Cup trade on 2026-07-19 NY (counted by day)', "SELECT count(*) FROM v_wallet WHERE is_new AND first_wc_date_ny = DATE '2026-07-19'", None, 'wallets', 'sql/40_dim_wallet.sql'),
 ('M35', 'final-day newcomers who entered through a final-match market', HEAD_POP + ', first World Cup trade on 2026-07-19 NY', "first_wc_stage = 'final'; the rest entered through whole-tournament and other markets", f"SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND first_wc_date_ny = DATE '2026-07-19' AND first_wc_stage = 'final'", f"SELECT count(*) FROM v_wallet_v2 WHERE {HEAD} AND first_wc_date_ny = DATE '2026-07-19'", 'share', 'sql/40_dim_wallet.sql first_wc_stage'),
]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--db', default=str(ROOT / 'data/analysis/world_cup.duckdb'))
    ap.add_argument('--out', default=str(ROOT / 'data/sample/metrics_registry.csv')); a = ap.parse_args()
    con = duckdb.connect(a.db, read_only=True); con.execute("SET TimeZone='UTC'")
    out = []
    for mid, metric, pop, window, num_sql, den_sql, unit, src in ROWS:
        num = con.execute(num_sql).fetchone()[0]; den = con.execute(den_sql).fetchone()[0] if den_sql else None
        value = (num / den) if den else num
        out.append(dict(metric_id=mid, metric=metric, population=pop, definition_or_window=window, numerator=int(num),
                        denominator=int(den) if den is not None else '', value=round(value, 6) if den else int(num), unit=unit,
                        timezone='UTC storage, America/New_York dates', sql_source=src, numerator_sql=num_sql, denominator_sql=den_sql or ''))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    print(f'{len(out)} metrics -> {a.out} ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC)')

if __name__ == '__main__':
    main()
