# Data model: what I built and why

The raw data is 785 million activity rows for 526,883 wallets. Answering questions on it
directly would be slow, and every answer would repeat the same cleaning. So I designed one
DuckDB database with a small set of tables, each with a clear purpose, and built it from
numbered SQL files with a test file per table (`sql/`, `scripts/build_db.py`).

## Layers

| Layer | What it holds | Stored as |
|---|---|---|
| raw | wallet histories, market trades, market list, Gamma event tags | views over Parquet, never changed |
| staging | raw rows plus helper columns: World Cup market or not, US Eastern date (ET), anomaly flag | views |
| core | the star schema below: dimension and fact tables linked by keys | tables |
| wallet view | `v_wallet_v2`: one row per wallet with every measure about a wallet (entry, first 7 days, return, wallet type) | view |
| marts | one small table per question or chart; the files in `data/sample/` come from here | tables |

The build runs on a copy of the database and replaces the real one only when every test
passes (90 tests).

## The core: a star schema with three fact tables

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

**Fact tables** hold events and numbers. Each has a different grain (what one row means):

| Fact table | One row per | Used for |
|---|---|---|
| `fact_wc_trade` | World Cup trade (~45.5M) | prices, bet sizes, timing around kickoff, first bet |
| `fact_wallet_day` | wallet × US Eastern date (ET) with activity | active days in the first 7 days, conversion, the return window |
| `fact_wallet_market` | wallet × market | profit and loss, markets traded, combos |

**Dimension tables** describe things: `dim_wallet` (526,883 wallets), `dim_market`
(3,336,999 markets, of which 41,611 are World Cup), `dim_date`, `dim_fixture` (104 matches)
and `dim_team` (48 teams).

The three fact tables share the same dimensions (wallet, market, date), so a number from one
table can be compared with a number from another without a second definition. This is
sometimes called a fact constellation. One corner is a small snowflake: market → match →
team. Those tables are tiny, so the extra join costs nothing.

The full diagram with key columns is in [`analysis_design.md`](analysis_design.md#7-schema-diagram).

## Why this design

- **The questions are counts and rates by wallet, day or market.** How many new wallets per
  day, how many came back, which markets they tried. A star schema is the standard shape for
  exactly this: short queries, and one definition behind every number.
- **The grain follows the question.** Active days and time windows need wallet × day; profit
  and loss need wallet × market; first bet price and timing need single trades. Building all
  three once keeps each query small, instead of scanning 785 million rows every time.
- **One row per wallet at the end.** `v_wallet_v2` joins everything a wallet did into one row,
  so each headline number is a single `GROUP BY` and the definitions live in one place.
- **Addresses are kept apart.** All analysis tables use an integer `wallet_id`. The table that
  links ids to blockchain addresses is used only during the build and is not published.
- **DuckDB fits it.** It is a columnar engine that reads Parquet directly and is fast on this
  kind of join and aggregate work, on a laptop, without a server.

**Considered and not used:** one wide table with every trade and every wallet attribute
(slow, and the same attributes repeated millions of times); dbt (the numbered SQL files can
move to it almost unchanged, so it was left for later).
