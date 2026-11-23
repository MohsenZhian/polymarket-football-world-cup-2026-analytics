# Aggregate inputs for final charts — 2026-10-31

These are aggregate exports from the validated snapshot, not the final report.
They can be read with pandas on the Mac without the VPS or raw wallet histories.
`manifest.json` records row counts, file hashes, schemas, code hashes, market
universe fingerprint, cutoff and a fingerprint of the private wallet mapping.
No wallet-level exports or addresses are included.

- `mart_conv_curve` / `mart_conv_curve_segmented`: use
  `converted_eligible / eligible_population` for the day-by-day rate. The
  after-final entrants can have less than 90 days of follow-up; all have 30 days.
  The legacy `converted / population` columns preserve descriptive raw counts.
- `mart_*`: SQL result tables. Retention fields mean at least one other-market
  TRADE during July 20–October 17, New York time, not continuous retention/D90.
- `quality_overlap_comparison`: descriptive all-converter/mature comparisons;
  their difference is not a causal estimate of leakage.
- `separated_conversion_comparison`: time-separated 7/30-day exposure comparisons.
- `first_week_standardised`: normal new wallets, direct standardisation on common
  entry-week × gateway-family strata, at least 20 wallets per tier in each
  retained stratum. Compare coverage before interpreting adjusted rates.
  Tiers count distinct New York calendar dates inside 168 hours: the highest
  tier is 4+ dates, since a rolling 7-day interval can span eight dates.
- `calibration_market_inputs`: public market identifiers, no wallets; all eligible
  resolved markets retained. Supports reproducible fixture-level resampling.
- `calibration_fixture_bootstrap` / `calibration_error_summary`: appendix-only,
  1,000 fixture-cluster bootstrap draws, seed 20261031. Small bins remain weak
  evidence; the interval does not capture market-selection/model uncertainty.
- `mart_first_direction_timing`: retrospective direction at settlement, not
  experienced first-trade profit. Recorded close is only a knowledge-time proxy.
- `mart_after_final_sensitivity`: permits exact with/without-after-final reporting.
- `mart_pnl_coverage`: excludes incomplete wallets when counting profitability;
  rewards are separate. Near-zero aggregate trading P&L does not prove fee totals.

Conversion and post-final participation are different, non-nested measures: do
not present them as a sequential funnel. Wallet types use full history and are
retrospective sensitivity labels, not features available at entry.

Money: market dollars and shares use a one-sided total (both wallet sides / 2);
group dollars use that group's own side. A group's share of the wallet-side
market total divides by twice the one-sided market total.

Recreate with `.venv/bin/python scripts/export_analysis.py` on the full snapshot.
No API calls are made. See `docs/SERVER_FINISH_2026-10-31.md` for verification.
