"""Checks that run without the raw data: the metrics registry is internally consistent and
agrees with the aggregate tables the slides are built from. Run: pytest -q"""
from pathlib import Path
import csv
import pytest

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / 'data' / 'sample'


def rows(path):
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope='module')
def reg():
    return {r['metric_id']: r for r in rows(S / 'metrics_registry.csv')}


def test_registry_has_every_field(reg):
    assert len(reg) >= 29
    for r in reg.values():
        for k in ('metric', 'population', 'definition_or_window', 'numerator', 'sql_source', 'numerator_sql'):
            assert r[k].strip(), (r['metric_id'], k)


def test_registry_values_are_numerator_over_denominator(reg):
    for r in reg.values():
        if r['denominator']:
            assert abs(float(r['value']) - int(r['numerator']) / int(r['denominator'])) < 1e-6, r['metric_id']
        else:
            assert int(r['value']) == int(r['numerator']), r['metric_id']


def test_headline_population_and_rates(reg):
    pop = int(reg['M04']['numerator'])
    assert pop == 125_551
    assert reg['M05']['denominator'] == reg['M06']['denominator'] == str(pop)
    assert 0.23 < float(reg['M05']['value']) < 0.24      # 7-day conversion
    assert 0.10 < float(reg['M06']['value']) < 0.11      # return, months 2-3


def test_two_by_two_adds_up(reg):
    cells = [int(reg[m]['numerator']) for m in ('M09', 'M10', 'M11', 'M12')]
    assert sum(cells) == int(reg['M04']['numerator'])
    assert cells[0] + cells[1] == int(reg['M05']['numerator'])   # converted = both + converted only
    assert cells[0] + cells[2] == int(reg['M06']['numerator'])   # returned = both + returned only
    t = {(r['c7'], r['R']): int(r['n']) for r in rows(S / 'v2' / 'two_by_two.csv')}
    assert t[('True', '1')] == cells[0] and t[('True', '0')] == cells[1]
    assert t[('False', '1')] == cells[2] and t[('False', '0')] == cells[3]


def test_strict_return_is_nested(reg):
    assert int(reg['M08']['numerator']) <= int(reg['M07']['numerator']) <= int(reg['M06']['numerator'])
    assert int(reg['M06']['numerator']) <= int(reg['M14']['numerator']) + int(reg['M15']['numerator'])


def test_headline_csv_matches_registry(reg):
    h = {(r['entry_period'], r['tenure']): r for r in rows(S / 'v2' / 'headline.csv')}
    r = h[('tournament', 'new')]
    assert int(r['n']) == int(reg['M04']['numerator'])
    assert abs(float(r['c7']) - float(reg['M05']['value'])) < 1e-6
    assert abs(float(r['R']) - float(reg['M06']['value'])) < 1e-6


def test_first_week_tiers_match_registry(reg):
    fw = {int(r['active_days_cal7']): r for r in rows(S / 'v2' / 'fw_days_cal.csv')}
    assert sum(int(r['n']) for r in fw.values()) == int(reg['M04']['numerator'])
    one = fw[1]
    assert int(one['n']) == int(reg['M19']['denominator'])
    assert abs(float(one['R']) - float(reg['M19']['value'])) < 1e-3
    n4 = sum(int(fw[d]['n']) for d in fw if d >= 4)
    assert n4 == int(reg['M21']['denominator'])
    assert float(reg['M21']['value']) > 3 * float(reg['M19']['value'])   # the raw gap is large even before standardising


def test_stage_table_matches_registry(reg):
    st = {r['stage']: r for r in rows(S / 'v2' / 'stage.csv')}
    assert sum(int(r['n']) for r in st.values()) == int(reg['M04']['numerator'])
    assert int(st['final']['n']) == int(reg['M22']['numerator'])
    assert abs(float(st['final']['R']) - float(reg['M24']['value'])) < 1e-6


def test_sensitivity_is_flat(reg):
    rs = [float(r['r_new']) for r in rows(S / 'v2' / 'sensitivity.csv')]
    assert len(rs) >= 9 and max(rs) - min(rs) < 0.002   # nine wallet-type thresholds, return moves < 0.2 points


def test_no_wallet_level_columns():
    bad = ('wallet_id', 'proxywallet', 'address', 'wallet_address')
    for p in list(S.rglob('*.csv')) + list((ROOT / 'data' / 'google_trends').glob('*.csv')):
        with open(p, encoding='utf-8') as f:
            header = f.readline().lower()
        assert not any(b in header for b in bad), p


def test_return_depth_is_nested_and_matches_staircase(reg):
    n = [int(reg[m]['numerator']) for m in ('M06', 'M31', 'M07', 'M32', 'M33')]
    assert n == sorted(n, reverse=True)                     # 1+, 2+, 3+, 5+, 10+ return dates
    st = {r['step']: float(r['share']) for r in rows(S / 'v2' / 'staircase.csv')}
    for step, m in [('return_any', 'M06'), ('return_2days', 'M31'), ('return_3days', 'M07'), ('return_5days', 'M32'), ('return_10days', 'M33')]:
        assert abs(st[step] - float(reg[m]['value'])) < 1e-6, step


def test_first_bet_signals(reg):
    a = {r['f']: r for r in rows(S / 'v2' / 'auc_first_bet.csv')}
    c = {r['f']: r for r in rows(S / 'v2' / 'auc_calendar.csv')}
    for r in a.values():
        assert int(r['n']) == int(reg['M04']['numerator']) and int(r['pos']) == int(reg['M06']['numerator'])
    for f in ('first_bet_usd', 'first_bet_price', 'active_days_week1'):
        assert abs(float(a[f]['auc']) - float(c[f]['auc'])) < 1e-9, f   # same signal, same number in both tables
    for f in ('first_bet_usd', 'first_bet_price', 'first_bet_won', 'entry_stage'):
        assert 0.45 < float(a[f]['auc']) < 0.55, f                       # what is known at the first bet: about 0.5
    assert float(a['active_days_week1']['auc']) == max(float(r['auc']) for r in a.values())


def test_final_day_by_day_and_by_market(reg):
    acq = {r['date_ny']: int(r['new_wallets']) for r in rows(S / 'marts' / 'mart_acq_daily.csv')}
    assert int(reg['M34']['numerator']) == acq['2026-07-19'] == 6647     # slide 3, by day
    assert int(reg['M35']['numerator']) <= int(reg['M22']['numerator'])   # slide 4 counts by market (Jul 15 to 19)


def test_returners_by_category(reg):
    g = {r['grp']: r for r in rows(S / 'v2' / 'returners_by_category.csv')}
    assert int(g['new']['n_ret']) == int(reg['M06']['numerator'])
    assert 0.48 < float(g['new']['soccer']) < 0.50                         # "49% traded football again"
    assert float(g['new']['soccer']) <= float(g['new']['sports'])
