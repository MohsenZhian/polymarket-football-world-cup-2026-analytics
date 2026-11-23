# Data collection and validation

How the dataset behind this project was collected, and how it was checked
before any analysis. Every number below comes from a script in `scripts/` or
`probe/`, run on the dates given. All times are UTC.

## 1. Scope and snapshot

| Item | Value |
|---|---|
| Unit of analysis | Polymarket proxy wallet (`proxyWallet`) |
| Market universe | 41,611 World Cup 2026 markets in 1,154 events (`market_universe/worldcup_market_candidates.orginal_cleaned.xlsx`); qualifier markets excluded; cleaning in section 2.0 |
| Tournament window | 2026-06-11 to 2026-07-19 |
| Fixed data cutoff | 2026-10-18 00:00 New York time = 04:00 UTC (end of the 90-day window after the final, see `analysis_design.md`). The main download ran to 2026-10-18 00:00 UTC inclusive (the API's `end` is inclusive); a top-up run fetched 00:00:01–03:59:59 UTC for every wallet |
| Trade sides | maker and taker (`takerOnly=false` / `taker_only=false`) |
| Sources | Polymarket Data API (`/v2/trades`, `/activity`, `/traded`, legacy `/trades`), Gamma market metadata, Polygon blockchain (for validation only) |

The fixed cutoff makes every result reproducible: re-running the pipeline later
returns the same rows, because trades before the cutoff do not change.

## 2. Pipeline

| Stage | Script | Output | Result |
|---|---|---|---|
| 0. Market universe | `scripts/fetch_worldcup_market_candidates.py` (Google Colab), `scripts/fix_market_universe_20261022.py` | market file | 41,611 markets in 1,154 events; section 2.0 |
| 1. Sizing probes | `scripts/probe_market_trade_volume.py`, `probe/wallet_history_probe_20261020/`, `probe/compression_test_20261020/` | cost estimates | see section 3 |
| 2. Market trades | `scripts/fetch_market_trades_v2.py`, `scripts/compact_market_trades.py` | `data/market_trades/market_trades.parquet` | 45,520,741 rows, 41,589 markets, 68 min (2026-10-20) |
| 3. Wallet universe | `scripts/qc_market_trades.py` | `data/wallet_universe/wallet_universe.parquet` | 526,883 wallets with ≥ 1 World Cup trade |
| 4. Wallet histories | `scripts/fetch_wallet_history.py` | `data/wallet_history/shards/*.parquet` + `manifest*.csv` | 784,524,533 rows, all 526,883 wallets (finished 2026-10-21) |
| 4b. Top-up to midnight New York time | `scripts/fetch_wallet_history.py --start-epoch 1792281601 --end-epoch 1792295999` | `data/wallet_history_topup/` | 241,761 rows from 26,558 wallets; all 526,883 wallets queried, 0 failures, integrity QC passed (2026-10-22) |
| 5. QC and validation | `scripts/qc_wallet_history.py`, `scripts/validate_data.py`, `scripts/validate_onchain.py`, `scripts/validate_onchain_compare.py`, `scripts/validate_traded_diff.py` | logs in `logs/` on the server | section 5 |

Each wallet is fetched once, with its **full** history (all activity types,
including deposits and withdrawals) from its first activity up to the cutoff.

### 2.0 Market universe: discovery and cleaning (stage 0)

Discovery (2026-08-08, `scripts/fetch_worldcup_market_candidates.py`, run in Google
Colab) searched Polymarket's Gamma API by tag (`fifa-world-cup`,
`2026-fifa-world-cup`, `world-cup`, `fifa`, related friendly, club and qualifier
tags) and by four fixed phrases. The raw candidate list has 50,161 markets in
2,345 events. Cleaning steps, in order:

| Date | Step | Events | Markets |
|---|---|---|---|
| 2026-08-08 | raw candidate list | 2,345 | 50,161 |
| before 2026-09-19 | removed other competitions: 802 FIFA friendlies, 161 Club World Cup, 155 women's qualifiers, 37 qualifiers, 10 created after the final, 26 others (cricket, esports, app-store, NASCAR, 4 World Cup duplicates or empty events) | 1,154 | 41,591 |
| 2026-09-19 | removed a stale Iran market (no `condition_id`, no volume) | 1,154 | 41,590 |
| 2026-09-28 | removed a qualification parlay | 1,153 | 41,589 |
| 2026-10-22 | added the archived event "Algeria vs. Austria - Total Corners"; unified Bosnia titles | 1,154 | 41,611 |

**Completeness check (2026-10-22).** Every event slug that appears in the 784M
wallet-history rows was compared with the market file, and each World
Cup-looking event that was missing was looked up on Gamma by ID or slug.

- Gamma's list and search endpoints silently hide archived and inactive events,
  even when asked for archived ones; they are reachable only by ID or slug. The
  discovery therefore could not see them. One of them was a regular match event:
  the corners markets of Algeria vs Austria (22 markets, $2.5k, versus
  $370k-$620k for the corners events of the other matches that day), archived by
  Polymarket and traded only in the 4 hours around kickoff, by 42 wallets. It was
  added and its trades fetched (244 rows, the same as in the wallet histories).
  All 42 wallets were already in the wallet universe and none gets an earlier
  World Cup entry, so no result changes.
- Polymarket spells one country two ways within the same match: the main event
  says "Bosnia-Herzegovina", the "More Markets" event "Bosnia and Herzegovina".
  Grouping by title split 3 matches in two (107 "matches" instead of 104). The
  four side events now use the main event's spelling (140 rows), and analysis
  groups the 8 events of a match by slug (`fifwc-<home>-<away>-<date>`). After
  the fix every one of the 104 matches has its 8 events.
- Left out on purpose: archived duplicates and tiny events (each < $700), and
  events without a World Cup tag, such as mention markets about the December 2025
  draw ($229k and $61k), a U.S. game relocation market ($23k) and a streamer's
  word-mention market ($11k). An ID scan of every Gamma event created between
  2025-12-01 and 2025-12-06, hidden ones included, found no other draw market.
  Everything left out is below 0.01% of total volume.

Every changed or added row carries a note in `review_notes`, and the file before
each step is kept in `market_universe/archive/`.

### 2.1 Market trades (stage 2)

- Endpoint: `/v2/trades?condition=<conditionId>&taker_only=false&limit=1000`, keyset cursor pagination.
- Chosen over legacy `/trades`, which stops at offset 10,000 and forced time-window splitting (≈70% of requests wasted in large markets). On five markets with known counts, `/v2/trades` returned exactly the legacy row and wallet counts with 3× fewer requests.
- `/v2/trades` silently ignores unknown parameters; without `taker_only=false` it returns taker rows only (10,650 instead of 27,846 rows on one market). Counts were therefore checked against known answers before the full run.
- Rate limit measured with a step test (5–30 req/s for 30 s each): no HTTP 429 up to 20 req/s, 10% at 30 req/s. Full run at 20 req/s: 82,173 requests, 0 failures.

### 2.2 Wallet histories (stage 4)

- Endpoint: `/activity?user=<wallet>&start=1&end=<cutoff>&sortBy=TIMESTAMP&sortDirection=ASC&limit=500&excludeDepositsWithdrawals=false`.
- Without `excludeDepositsWithdrawals=false` the API silently drops deposits and withdrawals (checked on two wallets).
- Pagination: a probe at offset 4,500 detects windows with ≥ 5,000 rows; dense windows are split by time without downloading them first, and the leaf windows of heavy wallets are fetched in parallel. This design won an earlier worker benchmark and was re-validated on 500 wallets against a plain sequential fetch (identical rows).
- Throughput work, each change verified before use: more window workers (heavy wallets had blocked all slots), batching small wallets into large Parquet row groups, `orjson` plus column-wise Arrow conversion (output tables identical to the old code). The run moved from AWS Lightsail to a Hetzner server when Lightsail's burstable CPU ran out of credits (CPU steal ≈ 55%).
- The job was stopped and resumed several times (tuning, server move, size limit). It is restart-safe by design (section 4), and an integrity check passed after every restart.
- One wallet failed after seven consecutive HTTP 429 responses; it was logged and fetched by a retry run (2.6M rows).

### 2.3 Storage

Parquet with zstd level 3. `transactionHash` and `proxyWallet` are stored as
32/20-byte binary (read back as text with `'0x' || lower(hex(col))`; lossless
round trip checked on all 45.5M market-trade rows). Profile fields (name,
pseudonym, bio, images) and display fields are not stored. A storage test on the
market trades chose this layout: fewer, larger files saved 29%, binary hashes a
further 10%; higher zstd levels gained 2–6% at up to 15× the CPU time.

## 3. Sizing before the full download

| Probe | What it showed |
|---|---|
| 20 markets, 4 random per volume tier (2026-09-29) | ≈ 49M trade rows in total, heavy tail (top 1,000 markets ≈ 88% of volume) |
| 500 wallets from the 20 probe markets | rows per wallet heavily skewed; pre-entry history only a third of rows |
| 1,000 random wallets of the real universe (2026-10-20) | 842 rows per wallet on average, ≈ 34 GB in total; the 20-market frame had overestimated rows per wallet 5× (sampling-frame bias) |

The final dataset (≈ 50 GB, 1,489 rows per wallet on average) is within the
range expected from the random sample once the very heavy tail is included.

## 4. Built-in safeguards

- **Crash-safe commits:** rows are written to an open shard (`.partial`). To commit, the shard file is closed, its wallets are written to the manifest (fsync), and only then is it renamed to `.parquet`; readers read `.parquet` only. On start, an interrupted commit is repaired: a complete `.partial` whose wallets are all in the manifest is renamed, any other `.partial` is removed with its manifest lines (those wallets are fetched again), and a `.parquet` that no manifest names is moved to `shards_orphan/`. Until 2026-10-25 the rename came before the manifest; an independent review (2026-10-23) showed a crash between the two could store a wallet twice. The integrity QC finds no such case in the snapshot, and the new order was tested by injecting a crash at each step.
- **Resume:** a wallet counts as done only if it is in a manifest; temp folders are emptied at start.
- **Exit codes:** collectors exit 1 when a wallet or market failed or the run stopped early; both QC scripts check explicit pass conditions and exit 1 ("QC FAILED") otherwise, and the market QC writes the wallet universe only when it passes. A pipeline therefore stops instead of building on an incomplete download.
- **In-flight checks per wallet:** rows belonging to another wallet, rows outside `[1, cutoff]`, unknown API fields, gaps or overlaps between time windows, cursor loops. Any of these fails the wallet instead of storing it.
- **Size and disk guards:** the run stops starting new wallets at a size limit or at 90% disk use.

## 5. Validation

Each check compares the data with something it was **not** built from.

| # | Check | Compared against | Result |
|---|---|---|---|
| Q1 | Market-trade files vs manifest | download manifest | rows equal for all 34,029 non-empty markets |
| Q2 | Known answers | 20 markets of the 2026-09-29 probe (legacy endpoint) | rows and wallets equal in 20/20 |
| Q3 | Wallet shards vs manifest, after all restarts | manifest | 784,524,533 rows on both sides; 0 wallets twice, 0 orphan rows, 0 wrong row counts |
| Q4 | Server migration | SHA-256 of all 33 data files on both servers | identical |
| V1 | Market volume | Polymarket's own volume per market (Gamma) | total 10.38792 bn vs 10.38794 bn shares (99.9998%); 33,901 of 33,999 markets within 1% (33,856 within 0.01%) |
| V2 | Re-download through a different endpoint | legacy `/trades` (offset pagination) for 170 markets: the 110 markets with V3 differences + 60 random | 60 random markets: legacy = `/v2/trades` = `/activity` (26,139 rows). 110 disputed markets: legacy = `/v2/trades` (2,300,035 rows), `/activity` has 130 more. No wallet seen by legacy `/trades` is missing from the universe |
| V3 | Same trades from two endpoints | `/v2/trades` (by market) vs `/activity` (by wallet), 7.6M wallet × market pairs | 99.998% identical; differences explained in section 6 |
| V4 | Re-download | 1,000 random wallets fetched again on 2026-10-21 | 1,000/1,000 identical (4,030,400 rows, trade/deposit/withdrawal counts, first and last timestamps) |
| V5 | Third endpoint | `/traded` (markets traded per wallet), 1,000 random wallets | 942 equal; all 58 differences are markets first traded after the cutoff (58/58 explained) |
| V6 | Blockchain | Polygon receipts for 589 sampled trade keys (random rows of both datasets plus all disputed rows) | 589/589 transactions exist and succeeded; block time = our timestamp for 589/589; number of `OrderFilled` events = our `/activity` rows for 589/589 |
| V7 | Universe coverage | wallet histories | every one of the 526,883 universe wallets has its World Cup trades in its history |
| V8 | Value ranges and nulls | domain rules | market trades: 0 violations; wallet history: 5 TRADE rows with price outside [0, 1], 3 TRADE rows without `conditionId` |
| V9 | Two sources agree on entry | first-ever TRADE (`/activity`) vs first World Cup trade (`/v2/trades`) | 0 contradictions for 526,883 wallets |
| V10 | Published figures (2026-10-23) | World Cup Winner volume reported by 5 outlets on 5 dates (below) | 5/5 inside our running total on that New York day; e.g. Jun 17 13:28 UTC: ours $2.5401B vs $2.54B; Jul 13: $4.2111–4.2169B vs $4,213,257,847. Automated in `sql/tests/30_external_volume.sql`, with V1 |

V6 relies on the exchange's `OrderFilled` event (one per filled order, wallet as
order maker). Two exchange contract versions emit it under different topic
hashes; both are counted.

V2 shows that both market-level endpoints share the same 130 omissions, so the
gap sits in Polymarket's market-level trade index, not in our pagination.

V10 compares with sources outside Polymarket's API. Polymarket's "volume" is
shares traded, counted once per trade; our rows hold both sides of every trade,
so volume = `sum(size) / 2` (summing both sides is the double counting Paradigm
described in December 2025). Real dollars paid are much lower: one-sided
`sum(usd) / 2` is about $3.49B for the universe (vs $10.39B volume) and $0.45B
for the World Cup Winner market (vs $4.33B), because long-shot shares cost
cents. Results always state which measure they use.

| As of (New York) | Published | Source | Ours: start – end of that day |
|---|---|---|---|
| 2026-06-05 | $1.6B | [KuCoin](https://www.kucoin.com/news/flash/as-of-june-5-2026-polymarket-s-world-cup-winner-contract-hits-1-6-billion-in-trading-volume) | $1.577B – $1.614B |
| 2026-06-17 09:28 EDT | $2.54B | [Bitcoin.com](https://news.bitcoin.com/france-quietly-overtakes-spain-as-two-world-cup-prediction-markets-near-3b-in-combined-volume/) | $2.540B at 13:28 UTC |
| 2026-07-06 | $3,996,191,303 | [24/7 Wall St](https://247wallst.com/investing/2026/07/07/polymarkets-world-cup-bets-hit-3-9-billion-now-trump-and-zuckerberg-want-a-piece/) | $3.950B – $4.010B |
| 2026-07-13 | $4,213,257,847 | [Yellow](https://yellow.com/news/argentina-biggest-world-cup-money-polymarket) | $4.211B – $4.217B |
| 2026-07-20 (final) | $4.3B | [ForkLog](https://forklog.com/en/news/polymarket-traders-lose-over-37m-on-2026-world-cup-outcome) | $4.328B |

Other figures seen in search results ($368M on Mar 25, $4.25B on Jul 15,
$4.33B at the final) could not be traced to an article and are not used.

## 6. Issues found and how they are handled

| Issue | Size | Evidence | Handling |
|---|---|---|---|
| Market-level endpoints (`/v2/trades` and legacy `/trades`) omit some real fills | 130 rows in 110 markets (0.0003%) | present in `/activity`, confirmed on chain (V6); legacy endpoint has the same gap (V2) | `/activity` wallet histories are the source of truth for trade rows; market trades are used only to build the wallet universe |
| `/v2/trades` reports size net of fee on some BUY fills | 2,477 rows (0.005%), median −1.6% | `/activity` size equals the on-chain amount in 60/60 sampled cases | use `/activity` sizes |
| Wallets whose only World Cup fills were omitted would be missing from the universe | expected ≈ 0.3 wallets: omission rate 130 / 45.5M rows ≈ 2.9 × 10⁻⁶, times 94,204 wallets with a single World Cup trade | cannot be observed through the market endpoints | negligible; stated as a limitation |
| Gamma volume lower than our rows | 96 small markets (2026-06-24 player props), plus one market where we are 10 shares short (one of the 130 above) | our extra rows are complementary BUY Yes + BUY No fills | Gamma definition; our rows kept |
| `/activity` coverage starts late | earliest TRADE 2022-12-12, DEPOSIT/WITHDRAWAL 2023-05 | data | "new to Polymarket" = no TRADE before the first World Cup trade; trading before Dec 2022 is invisible (limitation) |
| New activity type | `MIGRATION`, 2,993 rows | not in the test sample | kept; examined before analysis |
| Rare anomalies | 5 out-of-range prices, 3 missing `conditionId` | V8 | flagged, excluded where they matter |
| Gamma list/search hides archived and inactive events | 1 match event missing (Algeria vs Austria corners, 22 markets, $2.5k) plus small duplicates | wallet histories trade markets that are not in the file; found on Gamma by ID | match event added; trades fetched; no wallet or entry date changed (section 2.0) |
| Same country spelled two ways inside one match | 3 matches, 4 side events, 140 rows | identical slugs, different titles | titles unified; group matches by slug |
| World Cup events without a World Cup tag | e.g. draw mention markets, $229k and $61k | found through the wallet histories | left out by decision; stated as a limitation |

## 7. Limitations

- Observational data: no causal claims.
- One wallet is not necessarily one person; one person may use several wallets.
- Wallet addresses are pseudonymous and will be anonymised in published results.
- Activity after the cutoff (2026-10-18) is out of scope by design.
- An event with no World Cup tag that none of the 526,883 wallets traded cannot be found by the completeness check.
- **Polymarket US is not included** (see `findings.md` (private full log: findings_log.md) M7). The data covers the global, on-chain Polymarket only. Users of the separate US exchange (CFTC-regulated, KYC accounts) cannot be collected per user, so they are absent from every acquisition, conversion and retention figure.

## 8. Reproducing

On a server with the project at `$WORLD_CUP_ROOT` and the venv from `requirements.txt`:

```bash
set -e   # every step exits non-zero on failure, so the chain stops there
.venv/bin/python scripts/fix_market_universe_20261022.py
.venv/bin/python scripts/fetch_market_trades_v2.py
.venv/bin/python scripts/compact_market_trades.py
.venv/bin/python scripts/qc_market_trades.py
.venv/bin/python scripts/fetch_wallet_history.py --max-gb 120
QC_MEMORY_LIMIT=10GB .venv/bin/python scripts/qc_wallet_history.py
# the 4-hour top-up to midnight New York time (section 1)
.venv/bin/python scripts/fetch_wallet_history.py --out data/wallet_history_topup --start-epoch 1792281601 --end-epoch 1792295999
QC_MEMORY_LIMIT=10GB .venv/bin/python scripts/qc_wallet_history.py data/wallet_history_topup --partial-window
QC_MEMORY_LIMIT=10GB .venv/bin/python scripts/validate_data.py local
.venv/bin/python scripts/validate_data.py traded
.venv/bin/python scripts/validate_data.py refetch-markets
.venv/bin/python scripts/validate_onchain.py data/validate/onchain_keys.csv data/validate/onchain_result.csv
.venv/bin/python scripts/validate_onchain_compare.py
.venv/bin/python scripts/validate_traded_diff.py
```

The analysis database and its inputs from Gamma and the Data API are built as in
[`market_classification.md`](market_classification.md) section 5 (`build_db.py`
builds on a copy and replaces the database only when every test passes).

The wallet download ran as five parallel parts (`--part k/5`) over the server's
IPv4 and IPv6 addresses at about 105 req/s in total; a single process gives the
same data more slowly.
