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
