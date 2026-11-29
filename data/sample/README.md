# Aggregate sample data

Small CSV tables that let the README, the slides and the tests run without the 50 GB of raw
histories or the 7 GB database. No table contains a wallet address or wallet id; every row is a
group of wallets.

| Folder / file | What | Produced by |
|---|---|---|
| `metrics_registry.csv` | every headline number with population, window, numerator, denominator and SQL source | `scripts/export_metrics_registry.py` (read-only on the database; M31 to M35 added 2026-11-29) |
| `v2/` | tables behind the slides under the 2026-11-08 definitions: `headline`, `two_by_two`, `months`, `by_week` (entry cohorts), `stage`, `fw_days_cal`, `fw_days_cal_exact` and `fw_std_cal` (first week as 7 calendar days, raw and standardised; `fw_days`/`fw_std` are the older 168-hour version), `combo_clean` (combo use counted before the final only), `combo_by_sports` (return by combo use x other-sports trading before the final; `R_without_combo_trades` drops combo trades from the return window; `R_recomputed` re-derives `R` from raw trades as a check), `dest_before_return` (first non-World-Cup market traded before Aug 19), `auc_calendar` (single-signal AUC, raw, first week = 7 calendar days), `conv_curve_headline` (cumulative conversion days 1-30 for the 125,551 headline wallets; replaces marts/mart_conv_curve.csv, whose tournament rows hold all 126,076 tournament-period newcomers of every wallet type, incl. 124 that entered after the final), `dest` (first destination), `sensitivity` (nine wallet-type thresholds), `winback`, `quality`, `pnl_grid`, `staircase` (return on at least 1, 2, 3, 5 and 10 dates; figure F2) | report code of 2026-11-08, from `v_wallet_v2` |
| `v2/auc_first_bet.csv` | single-signal AUC for return: first bet size, price and result, entry stage, official volume and active days in the first 7 days (slide 8, figure F12) | `sql/analysis/first_bet_signals.sql`, 2026-11-29 |
| `v2/returners_by_category.csv` | wallets that came back, by kind of market traded from Aug 19 to Oct 17 (new, dormant, active existing); `soccer` is the 49% in the README | `sql/analysis/returners_by_category.sql`, 2026-11-21 |
| `overview/` | extra tables used in the report and slides: Google Trends check, combo weekly users, people markets (`people_v3`), buyer-spend bases, fee-gap check, P&L by activity, dormant users | report code of 2026-11-08 to 2026-11-10 |
| `marts/` | the mart tables exported from the database on 2026-10-31 (`mart_*`), with `manifest.json` (schemas, hashes, cutoff) | `scripts/export_analysis.py` |
| `../google_trends/` | Google Trends series used in the search-vs-sign-ups check | `scripts/fetch_google_trends.py`, 2026-10-25 |

Conventions: timestamps are stored in UTC; every date is an America/New_York calendar date;
"dollars" means `usdcSize` of TRADE rows; "volume" means Polymarket's official share count
(`sum(size) / 2`). Rates in `v2/` are fractions (0.234 = 23.4%).

Tables in `marts/` were exported before the 2026-11-08 definition change, so their
`converted_30d` / `retained_90d` columns are the old headline definitions, kept as sensitivity.
The current headline is in `metrics_registry.csv` and `v2/`.
