# Analysis database: design and decisions

## Headline definitions changed — 2026-11-08 (owner)

These two definitions replace decisions 11 and 12 as the **headline** metrics from
2026-11-08. The old columns stay in the database as sensitivity outputs.

| Metric | Headline from 2026-11-08 | Old headline (now sensitivity) |
|---|---|---|
| Conversion | at least one TRADE in an other market (`is_other`) within **7 days (168 h)** of the wallet's own first World Cup trade: existing column `converted_7d` | `converted_30d` |
| Return (retention) | at least one TRADE in an other market on a US Eastern date (ET) from **2026-08-19 to 2026-10-17** (months 2 and 3 after the final) | `retained_90d` (2026-07-20 .. 2026-10-17) |

Strict variants: at least 3 active dates in the same window, or active in both
months (2026-08-19 .. 09-17 and 09-18 .. 10-17). Month 1 after the final
(07-20 .. 08-18) is reported separately as part of the monthly curve, not dropped.

Why:
1. With a 30-day personal window and a return window starting on Jul 20, late
   entrants' conversion and return overlapped: 45% of returning tournament
   newcomers had a post-final other-market trade inside their own 30-day window,
   and old return rose for the last entry week (15% to 22%), an artifact.
2. Under the new pair the 7-day window ends by Jul 26 for every entrant up to
   Jul 19, at least three weeks before the return window. Every tournament
   entrant is eligible, so the Jun 19 cut-off for association analyses is no
   longer needed.
3. 38% of newcomers active after the final were active only in month 1: the
   one-month buffer keeps post-event spill-over out of "return".
4. 78% of 30-day converters had converted within 7 days; product teams usually
   measure conversion in a short fixed window and retention later.

Effect on tournament newcomers (normal, entry Jun 11 – Jul 19, 125,551 wallets):
conversion 30.1% → 23.4%; return 16.8% → 10.4%; return is flat across entry
weeks (9–12%). No finding reversed; the first-week gap grew from 4.4x to 5.6x.
Comparison: `reports/retention_options_20261108/` (outside the repo, aggregates
only). Implemented on 2026-11-08 in `sql/82_definitions_v2.sql`: table
`stg_wallet_return_v2`, view `v_wallet_v2` (adds `in_v2_population`, `active_m1..m3`,
`return_dates`, `returned`, `returned_3_dates`, `returned_both_months`) and marts
`mart_v2_headline`, `mart_v2_cohorts`; six tests in `sql/tests/82_definitions_v2.sql`.
Applied to a copy of the database and swapped in after 85 tests passed (the 5 raw-file
tests need the server paths, see SERVER_FINISH). Wallet-type threshold sensitivity
under v2: newcomer conversion 23.2–23.4%, return 10.3–10.4% across nine threshold sets.


## Review correction contract — 2026-10-31

Existing headline definitions and populations are unchanged. For associations
between early behaviour and post-final participation, require
`entry_epoch + feature_days * 86400 <= epoch('2026-07-20 04:00:00+00')`.
These are half-open personal feature windows and an exclusive end; exact equality
is eligible. For 30 days this includes entry **at** June 20 00:00 New York,
not the rest of June 20. For 7 days it includes entry at July 13 00:00 New York.
Do not approximate this with an inclusive calendar-day threshold.

The personal conversion curves expose `eligible_population` and
`converted_eligible`: after-final entrants do not all have 90 personal days before
the cutoff. All entrants have 30 days, so the headline is unchanged. Use the
eligible numerator/denominator for longer curves; the fixed post-final metric
retains its owner-approved population and has a separate after-final sensitivity.

First-week activity counts distinct US Eastern calendar dates (ET) within a rolling
168-hour window. That can span eight calendar dates (5,533 normal newcomers in
the previously reported eligible subset did so). The highest tier is therefore
labelled **4+ calendar dates**, not "4–7 days"; the 168-hour feature window and
membership of the original highest tier are unchanged.

Quality marts carry entry week, gateway family and separation flags. The original
all-converter quality table stays descriptive; `mart_conv_quality_mature` excludes
overlap. Seven-day sensitivity and conversion/non-conversion comparisons are in
`mart_conversion_return_separated`. First-week standardisation compares a common
entry-week × gateway-family mix, retaining only strata with >=20 wallets in each
activity tier. Coverage is reported; residual confounding remains.

Calibration includes every eligible resolved market, without the outcome-derived
absence flag, and is appendix-only. Export signed bias, mean absolute bin gap,
counts and fixture-level bootstrap intervals. The first-bet mart calls its flag
`first_direction_settlement_outcome`; the stored legacy fact `first_wc_bet_result`
remains for compatibility. First-market P&L is a different whole-position measure.
The close-time diagnostic does not imply that a result was known at that time.

The fresh path is a separate `--bootstrap` database, enrichment, then the complete
candidate build with production tests before atomic replacement. Small-sample
invariants and exact-boundary/position-accounting checks are separate from the
full snapshot's known-count suite. See `market_classification.md` and
[`reviews/SERVER_FINISH_2026-10-31.md`](reviews/SERVER_FINISH_2026-10-31.md).


Design of the DuckDB database that turns the validated raw data
([`data_collection_and_validation.md`](data_collection_and_validation.md)) into
tables that answer the research questions
([`research_questions.md`](research_questions.md)). Agreed with the owner on
2026-10-22. Status of each decision: **decided**, **later** (after seeing the
data) or **dropped**.

## 1. Approach

Plain SQL in one DuckDB database (`world_cup.duckdb`), built by numbered SQL
files (`sql/NN_*.sql`) with a test file per table, so the whole database can be
rebuilt from the raw files at any time. Python (pandas, plotting) is used only
on the small result tables at the end. dbt was considered and left for later:
the SQL files can be moved to it almost unchanged.

Layers:

| Layer | Content | Stored as |
|---|---|---|
| raw | wallet histories (785M rows), market trades, market file, Gamma event tags | views over Parquet, never modified |
| staging | raw rows plus helper columns (World Cup market or not, US Eastern date (ET), anomaly flag) | views |
| core | dimension and fact tables below, linked by keys | DuckDB tables |
| marts | one small table per question or chart | DuckDB tables |

## 2. Time conventions (decided)

- **Storage in UTC.** All timestamps stay in UTC: the data was collected in UTC, and UTC has no daylight-saving changes, so every instant is unambiguous.
- **Days counted in New York time (`America/New_York`).** Every date used for grouping or windows (daily entries, match days, the post-final window) is the US Eastern calendar date (ET). Reasons: Polymarket dates its match markets in New York time (e.g. `fifwc-tur-par-2026-06-19` kicked off 2026-06-20 03:00 UTC = 23:00 on 19 June in New York); the final was played in New Jersey; most matches were played in the Eastern time zone. A late-evening match is not split across two days. DuckDB handles the change between UTC−5 and UTC−4.
- **Data cutoff moved to 2026-10-18 00:00 New York time (= 04:00 UTC).** The main download stopped at 2026-10-18 00:00 UTC; the missing four hours were fetched for every wallet in a top-up run (window 2026-10-18 00:00:01 to 03:59:59 UTC), so the last day is complete in New York time.
- **Tournament end:** the final was on 2026-07-19 (New York); the post-final window starts 2026-07-20 00:00 New York time and ends at the cutoff: exactly 90 days.

## 3. Definitions

| # | Topic | Decision | Status |
|---|---|---|---|
| 1 | Source of trades | `/activity` wallet histories (matched the blockchain on every sampled key) | decided |
| 2 | Time | UTC storage, US Eastern dates (ET) (section 2) | decided |
| 3 | World Cup entry | first TRADE (buy or sell) in a World Cup market | decided |
| 4 | New vs existing wallet | new = no TRADE on Polymarket before its first World Cup trade (deposits allowed). Limitation: `/activity` shows trades from Dec 2022 on | decided |
| 5 | Entry period by time | three periods by the US Eastern date (ET) of the first World Cup trade: **early** (2 Jul 2025 – 15 May 2026), **build-up** (16 May – 10 Jun 2026), **tournament** (from 11 Jun 2026, including the 368 wallets that entered after the final). 16 May is where daily newcomers doubled against the January–mid-May level; total entries only returned to their April level then and rose clearly from 1 June. Chosen from the daily entry curve (owner, 2026-10-24); timestamps stay stored, so boundaries can change | decided |
| 6 | Entry stage | taken from the **market** of the first World Cup trade, not from its date: a first trade on 20 June in a round-of-16 match market is a round-of-16 entry. Markets not tied to one match (winner, golden boot, specials) get their market family instead of a stage | decided |
| 7 | Being active / returning | only TRADE counts. REDEEM, SPLIT, MERGE, CONVERSION, YIELD and rewards can happen at any time and are not trading activity. Deposits and withdrawals stay in the data, but DEPOSIT rows are incomplete (2026-11-08, findings_log F35): no deposit or withdrawal analysis in any output | decided |
| 8 | Counting days since each wallet's entry | not needed: retention is measured in one fixed window after the final | dropped |
| 9 | Sessions (30-minute gap) | no session table for now; can be added later from the raw data | dropped for now |
| 10 | Eligibility / right-censoring | not needed: every wallet has the same 90-day post-final window | dropped |
| 11 | Retention | **Retained = at least one TRADE in an other market** (`is_other`: a named non-World-Cup market or a combo with a non-World-Cup leg, decision 13) **in the fixed 90-day window after the final** (2026-07-20 .. 2026-10-17, US Eastern dates (ET)), the same calendar window for every wallet. World Cup markets still traded after the final (settlement at prices near 0 or 1, markets decided later) do not count. Population: all 526,883 wallets; the 368 post-final entrants stay in the tournament period. Column `retained_90d` in `v_wallet`. Breakdowns (by month or week of the window, by group, by activity level) are analyses on top of this definition. Descriptive only: no outside comparison group (findings_log M6) | decided (owner, 2026-10-25); **headline replaced 2026-11-08**, see top |
| 12 | Conversion to other markets | Converted = at least one TRADE in an other market (`is_other`, decision 13: combos count by their legs) within N days of the wallet's **own** first World Cup trade (same opportunity for every wallet). Headline **30 days**, also 3 and 7 days; 30 days is the maximum window. Population: **new wallets of the build-up and tournament periods** (`in_conversion_population`, 134,382 wallets); early newcomers left out (a different kind of user, F20) unless decided otherwise later. One trade is enough; the quality of conversions (how much, which destinations, who converts better) is a later deep-dive. Columns `converted_3d/7d/30d`, `days_to_other_market`, `other_trades_30d` in `v_wallet` (owner, 2026-10-24) | decided; **headline replaced by 7 days on 2026-11-08**, see top |
| 13 | Categories of non-World-Cup markets | 11 broad categories from **Polymarket's own event tags** (Gamma, fetched for all 1.03M events by `scripts/fetch_event_tags.py`), mapped by `sql/seeds/tag_category.csv`; an event with tags of several categories takes the first by `sql/seeds/category_priority.csv` (combo, esports, sports, crypto, weather and science, mentions, geopolitics, economy and finance, politics, tech and AI, culture, other). Events without a mapped tag (0.04% of trades) use slug keyword rules. **Combo** (parlay) markets have no slug or event and their legs are not visible, so they are a separate category. Sports markets also get `sport` (`sql/seeds/tag_sport.csv`). World Cup markets are sports / soccer. Columns `category`, `sport`, `category_source` in `dim_market` (`sql/14_stg_other_market.sql`, `sql/15_dim_market_other.sql`; findings_log M5). **Combos count by their legs** (owner, 2026-10-25): legs fetched by `scripts/fetch_combo_legs.py`; a combo of World Cup legs only is World Cup betting, a combo with at least one non-World-Cup leg counts as an other market, legs not found (1.2%) count on neither side (`combo_kind`, `counts_as_other`). Full process: [`market_classification.md`](market_classification.md) | decided (owner, 2026-10-24/25) |
| 14 | Countries | match-level volume belongs to the match; volume is attributed to a team only for markets about that team ("Will Brazil win?", "Brazil to win the cup"). Whether team comparisons are meaningful is decided after seeing results | later |
| 15 | USD amounts | `usdcSize` of TRADE rows | decided |
| 16 | Bots and market makers | `wallet_type` in `v_wallet` (`sql/70_v_wallet.sql`), from `wallet_features` (`sql/60_wallet_features.sql`). Paid = liquidity `REWARD` + `MAKER_REBATE` in USD. **market_maker** = paid on ≥ 30 days and ≥ $200 in total, or ≥ $1,000 in total on any number of days (7,969 wallets, 409 new; 61% of World Cup trades, 73.6% of World Cup dollars); **high_frequency** = ≥ 500 trades per active trading day and not a market maker (831, 74 new); **normal** (518,083). Flagged, never removed; results reported with and without them. Coordinated groups (e.g. the 5 June farm) were investigated but not labelled: clear cases are few and mostly old wallets, a general rule also caught real users (see `findings.md` (private full log: findings_log.md) M3). Owner decisions 2026-10-24; dollar threshold added at the owner's request | decided |
| 17 | Anomalous rows | TRADE rows without `conditionId`, with a missing, non-finite or out-of-range price, missing size or USD, or a side other than BUY/SELL are flagged (`is_valid`, never NULL) and excluded from metrics: 8 rows in the snapshot (5 prices outside [0, 1], 3 without `conditionId`); a test checks the domain of every valid row | decided (NULL-safe since 2026-10-26, review) |
| 18 | Anonymisation | integer `wallet_id` with 7 digits for every wallet (1,000,001 to 1,526,883, ordered by a hash of the address); `wallet_map` keeps id ↔ address so we can always go back. Results are reported at group level; whether any address is published (e.g. well-known public accounts) is decided at the end | decided |
| 19 | Market subject | each market gets a subject (player, person, team, none) and a name, from Gamma `groupItemTitle` and question text, for questions such as "which player attracted the most money" | decided |
| 21 | Profit and loss | `net_cash_flow_to_cutoff` = cash in and out until the cutoff (not profit; was `realised_pnl`). `pnl_at_resolution` = every position valued at the market's final payout (`dim_market.payout_first`; 23 markets settled 50/50), NULL for the 0.7% of wallet-markets with shares obtained outside trades, splits and merges. Market resolution in `resolution_status` (resolved, split_50_50, unknown: none). First-trade result `first_wc_bet_result` (won, lost, split) and `first_wc_market_pnl` in `dim_wallet`. Sums to −0.66% of dollars bought over all wallets (fees), a test | decided (2026-10-26, review finding A) |
| 20 | Wallets whose first World Cup trade came after the final | kept and collected like all others (368 wallets); analysed separately | decided |

## 4. Core tables

| Table | One row per | Rows (approx.) | Main columns | Keys |
|---|---|---|---|---|
| `dim_team` | national team | 48 | code, name, group | `team_code` |
| `dim_fixture` | World Cup match | 104 | home and away team, US Eastern date (ET), kickoff (UTC), stage (group, round of 32, round of 16, quarter-final, semi-final, third place, final) | `fixture_id` → `dim_team` |
| `dim_market` | market traded by the universe wallets | 3,336,999 (World Cup: 41,611; other: 3,295,390, of which 679,503 combos) | question, slugs, World Cup or not, family (match, tournament future, player award, special), market type, fixture, subject type and name, broad category (non-World-Cup), resolution | `condition_id` → `dim_fixture` |
| `dim_date` | US Eastern calendar date (ET) | ~2,200 | match day, number of matches, stage of the day's matches; later Google Trends | `date_ny` |
| `dim_wallet` | wallet | 526,883 | `wallet_id`, first activity, first TRADE, first deposit, first World Cup trade (time and market), new/existing flag, counts and USD before and after entry, bot flag | `wallet_id` |
| `fact_wc_trade` | World Cup trade (from `/activity`) | ~45.5M | wallet, market, time (UTC), US Eastern date (ET), side, price, size, USD, minutes from kickoff (match markets) | → `dim_wallet`, `dim_market`, `dim_date` |
| `fact_wallet_day` | wallet × US Eastern date (ET) with activity | tens of millions (to be measured) | trades and USD split into World Cup / other, markets traded, deposits, withdrawals | → `dim_wallet`, `dim_date` |
| `fact_wallet_market` | wallet × market | tens of millions | first and last trade, trades, USD bought and sold, net shares (for outcome and P&L questions) | → `dim_wallet`, `dim_market` |

```
dim_team ── dim_fixture ── dim_market ── fact_wc_trade ── dim_wallet
                                │                              │
                         fact_wallet_market           fact_wallet_day ── dim_date
```

Example path: "which matches attracted the most new wallets" = `dim_wallet`
(first World Cup market) → `dim_market` → `dim_fixture`.

## 5. Marts (built after the core)

`sql/80_marts.sql`, tests in `sql/tests/80_marts.sql`. Every mart keeps
`entry_period`, `tenure` and `wallet_type` where they apply, so results can be
read with and without market makers and bots. Dollars in a market = `sum(usd) / 2`;
a group's dollars = its own side.

| Mart | One row per | Answers |
|---|---|---|
| `mart_wallet_segments` | group x entry market (stage or family, event group, market type) | acquisition by gateway; conversion and retention (90 days, by month, all three months) by group |
| `mart_acq_daily` | US Eastern day (ET) | daily entries, new and existing |
| `mart_fixture` | match | dollars, volume, traders, share after kickoff, newcomers it brought, their conversion and retention |
| `mart_stage` | stage or market family | dollars, volume, traders |
| `mart_team` | team | team markets (decision 14) and the team's matches |
| `mart_subject` | person or player (aliases in `seeds/subject_aliases.csv`) | most-traded people |
| `mart_conv_curve` | entry period x day 1..90 | cumulative conversion |
| `mart_conv_quality` | converted wallets by tier and first destination | conversion quality |
| `mart_ret_weekly` | group x week after the final | weekly retention curve |
| `mart_ret_by_entry_week` | entry week x group | who stayed, by when they came |
| `mart_first_week` | first-week tiers (new wallets entered 16 May – 12 July) | first-week behaviour vs retention |
| `mart_inplay` | timing to kickoff x group | pre-match vs in-play |
| `mart_calibration` | match event group x price bin | were prices right |
| `mart_combo_weekly` | week x combo kind x group | combos as a product |
| `mart_first_bet` | first-bet result x first-market P&L tier x group (new wallets) | first-trade outcome vs conversion and retention |

Google Trends series are in `data/google_trends/` (`scripts/fetch_google_trends.py`).
Results: `findings.md` (private full log: findings_log.md) F12, F14, F19–F33.

## 6. Build order and tests

1. `dim_team`, `dim_fixture`, `dim_date` (kickoff times checked against the official schedule for a sample of matches).
2. Gamma metadata for World Cup markets (subject names); `dim_market` for World Cup markets.
3. `dim_wallet`: one row per wallet; known answer 146,655 new wallets (with the extended cutoff the count is unchanged, entries happen before it).
4. `fact_wc_trade`, `fact_wallet_day`, `fact_wallet_market`: unique keys; totals reconcile with the raw data (rows, USD).
5. Bot flags; categories of non-World-Cup markets: `build_db.py --to 13`, then `fetch_event_tags.py`, then `build_db.py --from 14` (the first run fetches the tags; later rebuilds reuse them).
6. Marts.

Every SQL file has a matching test query; a table is used only after its tests pass.

## 7. Schema diagram

GitHub renders this diagram. Only the key columns are shown; full column lists are in `sql/`.

```mermaid
erDiagram
  dim_team ||--o{ dim_fixture : "plays in"
  dim_date ||--o{ dim_fixture : "match day"
  dim_fixture ||--o{ dim_market : "has markets"
  dim_team ||--o{ dim_market : "subject team"
  wallet_map ||--|| dim_wallet : "id to address"
  dim_market ||--o{ dim_wallet : "entry market"
  dim_wallet ||--o{ fact_wc_trade : makes
  dim_market ||--o{ fact_wc_trade : "traded in"
  dim_date ||--o{ fact_wc_trade : "on date"
  dim_wallet ||--o{ fact_wallet_day : "active on"
  dim_date ||--o{ fact_wallet_day : "for date"
  dim_wallet ||--o{ fact_wallet_market : holds
  dim_market ||--o{ fact_wallet_market : "per market"
  dim_team { string team_code PK
    string team_name
    string group_letter }
  dim_fixture { string fixture_id PK
    string home_code FK
    string away_code FK
    date date_ny FK
    timestamp kickoff_utc
    string stage }
  dim_date { date date_ny PK
    int n_matches
    bool is_tournament
    bool is_post_final_window }
  dim_market { string condition_id PK
    string fixture_id FK
    string family
    string market_type
    string subject_name
    string subject_team_code FK
    string winning_outcome
    string category
    string sport }
  wallet_map { int wallet_id PK
    string wallet_address }
  dim_wallet { int wallet_id PK
    bigint first_wc_trade_ts
    string first_wc_condition_id FK
    string first_wc_stage
    bool is_new
    date first_post_final_other_trade_date }
  fact_wc_trade { int wallet_id FK
    string condition_id FK
    date date_ny FK
    string side
    double price
    double usd
    double minutes_from_kickoff }
  fact_wallet_day { int wallet_id PK
    date date_ny PK
    int trades_wc
    int trades_other
    double usd_wc
    double usd_other }
  fact_wallet_market { int wallet_id PK
    string condition_id PK
    int trades
    double usd_bought
    double net_cash_flow_to_cutoff
    double pnl_at_resolution }
```
