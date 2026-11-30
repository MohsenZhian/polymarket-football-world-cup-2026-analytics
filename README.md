# After the final whistle of the 2026 World Cup: did the event bring retained users to Polymarket, or short term ones?

A marketing analysis of global Polymarket. I collected the full history of the 526,883 wallets that traded in 2026 football World Cup markets (785 million records) and checked it against the Polygon blockchain. 146,655 of these wallets were new: their first trade was in a World Cup market. Retention was measured on the 125,551 regular new wallets acquired during the tournament.

## Key findings

- 10.4% of new wallets were still trading in other markets 1 to 3 months after the final. [Details](#retention-who-came-back)
- What a wallet did in its first 7 days was a sign of whether it would stay or turn out to be a short term user. Wallets that traded on 4 or more of their first 7 days came back 5.3 times as often as wallets that traded on only 1 day. The first trade (its size, price, result and market) gave almost no sign of whether a wallet would stay. [Details](#finding-2-the-first-7-days-were-a-sign-of-retention)
- The World Cup also brought dormant wallets back. 30,981 older wallets that had not traded for 3 months or more came back for the tournament. During the tournament they were less active than new wallets, but after the final a larger share of them came back: 13.4% vs 10.4%. [Details](#finding-6-dormant-wallets)
- The final day brought the most new wallets. Wallets that came in through the markets on the final match were the least likely to convert, that is, to trade in another market within 7 days of their first trade (15.3%). But they came back as often as the rest (10.2%). [Details](#finding-3-the-final-brought-the-most-new-wallets)

## Recommendations

This data is observational: it shows correlation, not cause. So these are suggestions to test:

- Acquisition campaigns could be measured by activity in the first 7 days, not only by the number of new wallets. The share of wallets that trade on 4 or more of their first 7 days is known one week after acquisition, and those wallets were more likely to stay.
- Two A/B tests could be run around the first 7 days. The first would run during those 7 days, for all new wallets, for example with a reminder about the next match or an introduction to other sports markets. The second would start after day 7, only for wallets that traded little in their first 7 days and are more likely to churn. This group is large: 45% of new wallets traded on only 1 day, and 4.4% of them came back, against 10.4% of all new wallets. To find these wallets, activity in the first 7 days was a much better sign than the size of the first trade.
- Before the next big event, dormant wallets could be invited too. They came back for the World Cup, and after the final a larger share of them returned than of new wallets.

[Slides (PDF)](reports/slides.pdf) · [Findings](docs/findings.md) · [The definition of every number](data/sample/metrics_registry.csv) · [Data model](docs/data_model.md)

## Tools

Python (requests and pandas) to collect and validate the data, Parquet for storage, DuckDB and SQL for the analysis database (with 90 automated tests), pytest and GitHub Actions to run the tests on every push, matplotlib for the charts, Excel to clean the market list by hand, and Google Trends to compare acquisition with searches. I used AI assistants for the code and the documentation (ChatGPT, Codex and Claude Code). What I did and what they did is described in [docs/ai_workflow.md](docs/ai_workflow.md).

## Retention: who came back

10.4% of new wallets (13,008 wallets) were still trading in other markets 1 to 3 months after the final. The wallets that came back were not equally active: some traded on 1 day, others on 10 days or more. 6.0% of all new wallets came back on 3 or more days, and 2.9% on 10 or more.

*125,551 regular new wallets; return = a trade outside World Cup markets from Aug 19 to Oct 17. Each bar is the share of all new wallets with such a trade on at least that many days.*

![After the final, 10% of new wallets came back](reports/figures/f02_came_back_by_days.png)

## For comparison

There is no exact public benchmark for this measure. Mobile apps keep about 4 to 8% of new users on day 30, with a stricter measure. Betting sites have said that 14 to 31% of the people who deposited during the World Cup were still active three to six months later (the companies’ own figures, with a definition they did not publish).

## Who stayed

Of the new wallets that stayed, 58% traded on 3 or more days, 62% were still there three months after the final (they also traded in the third month, Sep 18 to Oct 17), and 49% traded football again, in markets outside the World Cup. With the 4,140 dormant wallets that came back, 17,148 wallets stayed in total. Football here means at least one trade in a soccer market outside the World Cup from Aug 19 to Oct 17; the query is in [sql/analysis/returners_by_category.sql](sql/analysis/returners_by_category.sql).

## Finding 1: new wallets came with the news

86% of the 146,655 new wallets were acquired in the 39 days of the tournament. The busiest days were Brazil’s squad announcement (614 wallets, the most of any day before June), the opening match (5,536) and the final (6,647). Searches for “World Cup” on Google Trends rose and fell with the same wave (daily correlation of 0.91 from May 1 to Jul 19). The two only match in timing. This does not show an acquisition channel.

*New wallet = a wallet whose first trade was in a World Cup market; all wallet types. Dates are in US Eastern Time (ET).*

![86% of 146,655 new wallets were acquired in the 39 tournament days](reports/figures/f01_new_wallets_daily.png)

## Finding 2: the first 7 days were a sign of retention

Wallets that were active on 4 or more of their first 7 days came back 5.3 times as often as wallets active on only 1 day (23.0% vs 4.3%, after adjusting for entry week and entry market). Nothing known at the first bet gives much signal for return: its size and price 0.49 each, whether it won 0.51, and where the wallet entered 0.52 (AUC, where 0.5 means no signal). Volume in the first 7 days reaches 0.63, and the number of active days in the first 7 days 0.70.

*Regular new wallets that entered from Jun 11 to Jul 19; return = a trade outside World Cup markets from Aug 19 to Oct 17.*

![First 7 days of each wallet: 1 active day, 4.4% came back; 7 active days, 29.2%](reports/figures/f03_first_week_active_days.png)

*AUC of each signal on its own for return; 125,551 wallets, of which 13,008 came back; first 7 days = 7 days from the day of each wallet’s first trade; volume = official volume in all markets; the entry stage is scored by its own return rate; an AUC below 0.5 means a slightly reversed relationship. Query: [sql/analysis/first_bet_signals.sql](sql/analysis/first_bet_signals.sql).*

![The first bet shows almost no signal; the first 7 days do](reports/figures/f12_single_signal_auc.png)

## Finding 3: the final brought the most new wallets

The final day brought more new wallets than any other single day (6,647, Finding 1). But the 5,369 wallets that came in through the markets on the final match converted the least (15.3%), and they came back as often as the rest (10.2%). On a stricter measure, return on 3 or more days, they were a little lower: 4.6% against 6.0% for the rest.

*Same population and same definition of return. The 6,647 counts wallets by the day of their first trade; the 5,369 counts them by the market of their first trade (Jul 15 to 19), so 2,630 wallets of the final day that entered through other markets are in other rows. Entry point = the first World Cup market the wallet traded; “Team markets (whole tournament)” means markets such as “Which team will win the World Cup?”. The “Other” group is not shown, because it is too small to compare.*

![Entry point changed how many tried other markets, not how many came back](reports/figures/f04_entry_stage.png)

## Finding 4: the first destination after the World Cup

Of the 40,066 new wallets that traded in another market before the return window, 43% went to crypto first. 17% of those came back, against about 30% of the rest. 83% of the first crypto trades were on 5 minute “Up or Down” markets, bets that settle within minutes.

*40,066 regular new wallets that traded in another market before Aug 19; all crypto categories are combined. The groups cover 100% of the wallets.*

![Crypto was the largest first destination; sports and economy and finance were linked to about twice the return rate](reports/figures/f07_first_other_market.png)

## Finding 5: combos

A combo puts 2 to 10 picks from different markets into one bet, and it only wins if every pick is right. Up to the end of this project’s data (Oct 17), combos were offered almost exclusively on sports and esports markets. New wallets that used a combo before the final came back 19.6% of the time, the others 8.6% (all new wallets: 10.4%). But combo users were more interested in other sports than the rest: 21% of them had also traded in a sports market outside the World Cup before the final, against 8% of the others. Wallets that trade other sports come back more anyway, so part of the gap comes from who the combo users were. When the wallets are split on this basis, the gap gets smaller but does not go away:

| Before the final, the new wallet… | used a combo | did not |
|---|---|---|
| had also traded other sports | 35.8% came back (3,097 wallets) | 28.8% (8,411) |
| had not | 15.4% (11,838) | 6.9% (101,415) |
| all | 19.6% (14,935) | 8.6% (109,826) |

So in both groups, wallets that used a combo came back more often, but this does not show that combos are the cause. If the combo trades themselves are counted as a return, only about 1 percentage point is added. Combo use also did not disappear after the final: the number of wallets trading combos fell from a peak of 29,520 a week, but then stayed almost flat, and up to Oct 17 between 3,600 and 4,700 wallets used them every week.

*Weeks start on Monday (US Eastern Time); Oct 12 to 17 is a partial week (6 days). Side panel: regular new wallets.*

![Combos launched with the World Cup and kept ~4,000 wallets a week](reports/figures/f09_combo_weekly.png)

## Finding 6: dormant wallets

30,981 older wallets that had not traded for 3 months or more came back for the World Cup. These returning dormant wallets were less active than new wallets:

- In their first 7 days: 17% traded on 4 or more days, against 28% of new wallets.
- Over the whole tournament, from their first day to the final: a median of 3 World Cup trades, against 5 for new wallets; 3.8 active days on average, against 4.7; and a median trading volume of $161, against $198.

Even so, a larger share of them came back after the final: 13.4% vs 10.4%.

On timing, this comparison is fair, because the two groups came in at the same time: in both groups the median day of the first World Cup trade was Jun 29. So half of each group had come in by Jun 29 and half after it, and both groups typically had 21 days of the tournament still ahead of them. The lower activity of the dormant wallets did not come from having less time.

## Finding 7: volume is not money

There are two correct numbers for World Cup markets, with two different definitions:

- Official volume, $10.4 billion: Polymarket’s own measure, which counts every traded share at its $1 payout value.
- Money paid, $5.8 billion: the dollars that buyers actually paid for those same shares.

The gap comes from shares of low probability outcomes: a share bought for 5 cents adds $1 to official volume but only 5 cents to money paid. 83% of the gap comes from tournament team markets, such as “Which team will win the World Cup?”, where most teams have a low probability. These markets hold 43% of official volume, but only 10% of money paid. In single match markets the two numbers are close: $5.7 and $5.1 billion. The slides show official volume only.

*World Cup markets, with these two measures; each bar has three parts: tournament team markets, single match markets, and the rest.*

![Volume is not money](reports/figures/f10_volume_vs_money.png)

## Checks on the method

Where the 7 day window came from: most conversions happen in the first few days (day 7: 23.4%, day 30: 30.1%).

![Most wallets that tried another market did so in the first days; we use 7 days](reports/figures/f05_activation_curve.png)

Why return is counted from the second month after the final: the first month still carries the effect of the event itself; from the second month on, the entry groups look alike.

![Month 1 still carries the event; from month 2 cohorts look alike](reports/figures/f06_entry_cohorts.png)

Wallets that traded in other markets on more days came back more often: of those that traded in another market on 1 day, 14.3% came back; on 4 or more days, 37.0%; and of those that did not convert, 7.1%.

![Wallets that traded other markets on more days came back more often](reports/figures/f08_activation_quality.png)

Market makers and bots: I wanted to separate the trades of market makers and bots from those of regular users, because they behave differently and skew the numbers. Market makers are only 1.5% of wallets, but they bring 78% of money paid. To separate them I set thresholds. Market maker: a wallet that received liquidity rewards and maker rebates on 30 days or more and at least $200, or at least $1,000 in total. Bot (high frequency): an average of 500 trades or more per active day. Any threshold is somewhat arbitrary, so I repeated the same work with 8 other combinations (9 in total): from 14 to 60 days, amounts from $100 to $5,000, and a bot cutoff from 100 to 1,000 trades a day. The return rate of new wallets stayed between 10.3% and 10.4%, so the result does not depend on the choice of threshold.

![Nine threshold choices: the return rate barely moves (10.3% to 10.4%)](reports/figures/f11_threshold_sensitivity.png)

## Scope and data

| Item | Value |
|---|---|
| Venue | Global Polymarket only (wallets on the blockchain). It does not cover Polymarket US (accounts with identity checks, and no public data per user) |
| Unit of analysis | The wallet. Each wallet counts as one user; one person may have several wallets |
| Markets | 41,611 markets of the 2026 football World Cup in 1,154 events; qualifying matches are excluded |
| Wallets | 526,883 wallets with at least one World Cup trade; 146,655 of them new |
| Records | 784,766,294 activity rows (trades, deposits, rewards and so on) from the first activity of each wallet to the cutoff date; 45,521,115 World Cup trade rows |
| Period | The tournament ran from Jun 11 to Jul 19, 2026; fixed cutoff on Oct 18, 2026 at 00:00 US Eastern Time, that is, 90 days after the final |
| Time | Times are stored in UTC; all dates are in US Eastern Time (ET, the New York time zone) |
| Sources | Polymarket Data API, Gamma API (market, event and tag data), Polygon RPC (for validation only), Google Trends |

## Definitions

| Term | Definition | Why |
|---|---|---|
| New wallet | A wallet whose first trade is in a 2026 football World Cup market | The question is about the users the event brought in |
| Acquired (signed up) | The same as a new wallet. The signup itself is not in the data, but for 95% of new wallets the first trade is on the same day as the first record of any kind (such as a deposit), and for 99.8% it is within 30 days | It backs the word “acquired” with data |
| Regular wallet | Neither a market maker (liquidity rewards and maker rebates on 30 days or more and at least $200, or at least $1,000 in total; 7,969 wallets) nor high frequency (an average of 500 trades or more per active day; 831 wallets) | Market makers, 1.5% of wallets, bring 78% of money paid; the results were tested without them and with 9 different thresholds |
| Dormant wallet | An older wallet that made no trades in the 91 days or more before its first World Cup trade | For Finding 6 |
| First 7 days | 7 days from the day of each wallet’s first trade | Every wallet gets the same window, whenever it came in |
| Conversion (7 days) | At least one trade in a market outside the World Cup, within 168 hours of the first World Cup trade | A short personal window that ends before the return window (Aug 19) for everyone |
| Return (retention) | At least one trade in a market outside the World Cup, from Aug 19 to Oct 17, 2026 (US Eastern Time) | One fixed window for everyone; the first month after the final is reported separately because it still carries the effect of the event |
| Other market | Any market outside the World Cup markets, or a combo with at least one pick outside the World Cup markets | A combo whose picks all come from the World Cup is still a bet on the World Cup |
| Volume and money paid | Volume = the number of shares traded, each counted by Polymarket as $1 ($10.39 billion); money paid = the dollars buyers paid for the shares ($5.77 billion) | A share in a low probability outcome is worth a few cents, so volume makes the money look bigger. The split between periods also differs: the 39 tournament days hold 81% of volume but 95% of money paid. Rankings do not change. The slides show volume only |

## Definitions that changed

At first I measured conversion within 30 days of entry, and return within 90 days after the final (from Jul 20). Then I saw that for wallets that came in late, these two windows overlapped: a trade after the final counted both as conversion and as return. The first month after the final also still carried the effect of the event itself. With that definition, return was 16.8%. I separated the windows: conversion within 7 days (168 hours) of each wallet’s first trade, and return from the second month after the final (Aug 19 to Oct 17). Return became 10.4%. This number makes more sense, because no trade is counted twice. The old definitions stay in the database for comparison.

## Mistakes found and fixed

- Removing duplicates also deleted real trades (proved on the blockchain).
- An API parameter was silently ignored.
- Metric windows overlapped (see Definitions that changed).
- A calibration result was built on a stray last trade.
- Deposit rows were incomplete, so they were set aside.

Details are in [docs/ai_workflow.md](docs/ai_workflow.md) and [docs/reviews/](docs/reviews/).

## Method in six steps

1. Finding the markets with Gamma tags and phrases, and cleaning the list by hand, with a note for every changed row.
2. Sizing the job with stratified sampling before downloading.
3. Downloading all trades of every market, building the wallet list, and then downloading the full history of each wallet once, in split files that pick up again after a failure.
4. Validation against sources the data was not built from: Polymarket’s own volume for each market (99.9998% of shares), five volume figures published in the media, a second download of 1,000 wallets (identical), a third endpoint, and 589 trades on the Polygon blockchain: a random sample from both data sources, plus every row where the two sources disagreed. Existence, block time and number of fills matched for all 589.
5. Building the database in DuckDB: raw views over Parquet, cleaning, dimension and fact tables, and answer tables, with numbered SQL files and one test file for each layer.
6. Analysis in plain SQL; Python only on the small result tables.

## Data model

A star schema in DuckDB, with one branch. Three fact tables with different grains (each World Cup trade, each wallet on each day, each wallet in each market) share the wallet, market and date dimensions. The market dimension links to the match, and the match links to the team; this branch (snowflake) keeps the match and team details in one place, not in every market row. A view with one row per wallet (`v_wallet_v2`) gathers the wallet measures. The design and the reasons for it are in [docs/data_model.md](docs/data_model.md).

```mermaid
erDiagram
  dim_team ||--o{ dim_fixture : "plays in"
  dim_fixture ||--o{ dim_market : "has markets"
  dim_market ||--o{ fact_wc_trade : "traded in"
  dim_wallet ||--o{ fact_wc_trade : makes
  dim_date ||--o{ fact_wc_trade : "on date"
  dim_wallet ||--o{ fact_wallet_day : "active on"
  dim_date ||--o{ fact_wallet_day : "for date"
  dim_wallet ||--o{ fact_wallet_market : holds
  dim_market ||--o{ fact_wallet_market : "per market"
```

## Folder structure

| Folder or file | What it is |
|---|---|
| [`README.md`](README.md) | This page |
| [`docs/data_model.md`](docs/data_model.md) | The database design and the reasons for it |
| [`docs/analysis_design.md`](docs/analysis_design.md) | Every definition and decision, with the full table diagram |
| [`docs/data_collection_and_validation.md`](docs/data_collection_and_validation.md) | The collection pipeline, safeguards, checks V1 to V10, and the problems found |
| [`docs/market_classification.md`](docs/market_classification.md) | Categories of markets outside the World Cup, and combos by their picks |
| [`docs/research_questions.md`](docs/research_questions.md) | The scope agreed at the start |
| [`docs/findings.md`](docs/findings.md) | Findings under the current definitions, with the status of each |
| [`docs/ai_workflow.md`](docs/ai_workflow.md) | How AI was used, what was checked, and where it was wrong |
| [`docs/reviews/`](docs/reviews/) | Internal review rounds and the log of fixes made on the server |
| [`scripts/`](scripts/) | Collection, quality control, validation, build and export (Python) |
| [`sql/`](sql/) | The model (`NN_*.sql` files), seeds, tests/, checks/ |
| [`market_universe/`](market_universe/) | The cleaned market list (xlsx, 41,611 rows) |
| [`data/sample/`](data/sample/) | Aggregate tables and the metrics list; no data at wallet level |
| [`data/google_trends/`](data/google_trends/) | Google Trends series used in one check |
| [`reports/`](reports/) | The slides (PDF) and the 12 README charts |
| [`tests/`](tests/) | pytest on the sample tables (runs in CI) |

## Reproducing the results

Three ways, from easy to hard.

**1. Without any data (a few seconds):**

- Install pytest and run the tests: `pip install pytest`, then `pytest -q`.
- The tests check that the metrics list agrees with itself and with the aggregate tables.

**2. With the database (a few minutes):**

- Set `WORLD_CUP_ROOT` to the folder that holds `data/analysis/world_cup.duckdb` (7 GB, DuckDB 1.5 or later).
- Run `python scripts/build_db.py --tests-only`; the 90 database tests will run.
- If the raw Parquet files have been moved, run `python scripts/relocate_raw_views.py` once first.

**3. From scratch (a few days, about 60 GB, with internet access):**

- The commands are in [docs/data_collection_and_validation.md](docs/data_collection_and_validation.md) (section 8) and [docs/market_classification.md](docs/market_classification.md) (section 5).
- The result can be reproduced, because the cutoff date is fixed.
- Note: according to Polymarket’s migration guide, version 1 of the Data API was retired on Nov 2, 2026, so `fetch_wallet_history.py` has to be moved to version 2 before a fresh download.

## Limitations

- The data is observational. Nothing here shows that activity in the first 7 days causes return.
- A wallet is not a person. Market makers and bots were separated; coordinated groups of wallets were checked but not labeled.
- Wallet histories are visible from Dec 2022; “new” means there is no earlier recorded trade.
- Only wallets that traded in a World Cup market were collected, so there is no outside comparison group and no acquisition number for the whole site.
- Deposit and withdrawal rows in `/activity` are incomplete (checked on the blockchain), so no analysis of money flows was done.
- Polymarket US users are not included, and global Polymarket restricts trading in several countries, so users from those countries are missing or few; the results are only about global Polymarket.

## Data and license

The code is under the MIT license. The repository publishes only aggregate tables; the raw history and the wallet identifiers are not published. The data was collected for research from the public Polymarket APIs; Polymarket, Gamma and Polygon data belong to their own sources.

Mohsen Zhian · Data Analyst · [LinkedIn](https://www.linkedin.com/in/mohsenzhian) · November 2026
