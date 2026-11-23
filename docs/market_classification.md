# Market classification: categories, tags and combos

How every market in the analysis database gets a category, and how combo (parlay)
markets are handled. Done on 2026-10-24 and 2026-10-25. Decisions: 13 and 12 in
[`analysis_design.md`](analysis_design.md); notes M5 and F21–F22 in
[`findings.md`](findings.md).

## 1. Why this was needed

Conversion and retention ask whether a World Cup wallet traded **other markets**,
and where it went (crypto? other sports? politics?). The wallet histories name
each market only by its slug; there is no category. The universe wallets traded
3.30 million non-World-Cup markets, so the categories had to come from a
reproducible source, not from hand labelling.

## 2. Which markets

| Group | Markets | Source |
|---|---|---|
| World Cup markets | 41,611 | the cleaned market file (see `data_collection_and_validation.md`, stage 0) |
| Non-World-Cup markets with at least one TRADE by a universe wallet | 3,295,390 | the wallet histories (`/activity`) |
| of which combo (parlay) markets | 679,503 | rows with `isCombo = true`; no slug, no event |

The non-World-Cup list is built by `sql/14_stg_other_market.sql`. One query over
all 785M rows grouped by market spilled 85 GB to disk (the files are sorted by
wallet, so rows of one market are spread everywhere); the step therefore runs per
batch of 20 files (`-- per batch:` in `build_db.py`) and takes about 40 seconds.

## 3. Categories from Polymarket's own tags

1. **Fetch tags.** `scripts/fetch_event_tags.py` asks Gamma `/events` for every
   event slug of the non-World-Cup markets: 1,031,586 events, 100 slugs per
   request (more fails; long URLs are split, HTTP 414), about 15 requests per
   second, resumable. Result: 1,030,955 events found, 28 without tags, 631 no
   longer returned. Output `data/gamma_events/event_tags.parquet`.
2. **Map tags to categories.** `sql/seeds/tag_category.csv` maps 183 tags to 11
   categories: combo, esports, sports, crypto, weather and science, mentions,
   geopolitics, economy and finance, politics, tech and AI, culture (plus
   "other"). It holds the main tags (`sports`, `crypto`, `politics`, ...) and the
   specific tags found on events without a main tag (`nfl`, `oil`, `epstein`, ...).
   The `games` tag is not mapped: it is also used for video games (Steam Awards,
   GTA VI), and every real sports match already has `sports`.
3. **One category per event.** When an event has tags of several categories, the
   category with the lowest number in `sql/seeds/category_priority.csv` wins, e.g.
   "Israel strike on Iran" (politics + geopolitics) is geopolitics.
4. **Fallback.** Events with no mapped tag get keyword rules on the slug
   (`sql/15_dim_market_other.sql`), e.g. `btc-updown` → crypto, `temperature` →
   weather. Sports rules run before politics so that "NHL Presidents' Trophy" is
   not politics.
5. **Sport.** Sports markets also get a sport from `sql/seeds/tag_sport.csv`
   (soccer, tennis, basketball, baseball, American football, hockey, cricket,
   golf, motorsport, combat, table tennis, Olympics; "other" when none).
   World Cup markets are sports / soccer.

Coverage by trades: 99.6% by tags, 0.04% by slug rules, 0.3% combos, 0.02% "other".

| Category | Share of non-World-Cup trades | Share of dollars |
|---|---|---|
| crypto | 35.5% | 12.9% |
| sports | 29.5% | 42.7% |
| politics | 7.0% | 10.0% |
| esports | 6.7% | 11.4% |
| weather and science | 6.6% | 1.8% |
| geopolitics | 5.2% | 10.6% |
| economy and finance | 3.4% | 5.7% |
| mentions | 2.8% | 1.8% |
| culture | 2.0% | 1.8% |
| tech and AI | 0.9% | 0.7% |
| combo | 0.3% | 0.5% |

**Checks:** a random sample of events per category was read by eye; the events
left to slug rules were listed and the wrong ones fixed; tests in
`sql/tests/15_dim_market_other.sql` (one row per market, known counts, every
category valid, sport set only for sports, slug rules and "other" under 1%).

## 4. Combo (parlay) markets

**What they are.** A combo joins two or more outcomes into one position that pays
only if every leg is right. Polymarket's documentation and press coverage agree
that combos are for sports markets; the user picks the legs and market makers
quote a price through a request-for-quote (RFQ) system. In our data the first
combos appear in the week of 1 June 2026 and grow fast from 8 June, the start of
the World Cup.

**The problem.** In `/activity` a combo trade has no slug and no event, so its
legs are not visible. Counting every combo as "another market" raised the 30-day
conversion of tournament newcomers from 30.1% to 35.7%, and the sample legs we
looked at were World Cup matches.

**Fetching the legs.** Data API `/v1/activity/combos` returns a user's combo
events with the legs of each combo (leg condition ID, outcome, market slug).
`scripts/fetch_combo_legs.py`:
- stage 1: full combo history of every wallet with few combos (65,595 wallets);
- stage 2: combos still missing, asked for one wallet that traded them, filtered
  by combo ID (40 per request).
A temporary HTTP 403 in stage 2 cleared by itself; the script retries and
resumes. Result: legs for 671,626 of 679,503 traded combos (98.8%). Output
`data/combo_legs/combo_legs.parquet` (one row per combo and leg).

**What the legs show.**
- Combos are sports in practice: of the 2.05 million non-World-Cup legs, 82% are
  sports, 15% esports and 3% markets our wallets never traded directly; about
  300 legs are other categories.
- Mostly 2 to 7 legs (2 legs: 31%, 3: 23%, 4: 16%); 10% have 8 or more.
- A combo ID is derived from its legs, so two users who pick the same legs share
  a combo: 65% of combos have one buyer among normal wallets, but simple popular
  combos have many (the most popular, "France–Spain: both teams score + France to
  advance", about 1,900 wallets). The other side is usually a market maker.

| Combo kind | Combos | Share |
|---|---|---|
| no World Cup leg | 463,948 | 68.3% |
| World Cup legs only | 198,550 | 29.2% |
| mixed | 9,128 | 1.3% |
| legs not found | 7,877 | 1.2% |

**Decision (owner, 2026-10-25): combos count by their legs.** A combo of World
Cup legs only is World Cup betting, not conversion or retention. A combo with at
least one non-World-Cup leg counts as activity in other markets. Combos whose
legs were not found count on neither side. In the model: `dim_market.combo_kind`
and `dim_market.counts_as_other`; `stg_activity.is_other`; conversion, retention
and `fact_wallet_day.trades_other` use `is_other`; combo trades that are neither
are kept in `fact_wallet_day.trades_combo_excluded`.

Effect on 30-day conversion (decision 12 population):

| Rule | Build-up | Tournament |
|---|---|---|
| every combo counts | 42.8% | 35.7% |
| no combo counts | 39.2% | 30.1% |
| **by legs (adopted)** | **39.2%** | **30.3%** |

So nearly all wallets that "converted" only through combos had bet on World Cup
parlays. 12.5% of build-up and tournament newcomers used combos at least once.

## 5. Reproducing

```
.venv/bin/python scripts/build_db.py --bootstrap  # separate base DB, no enrichment needed
.venv/bin/python scripts/fetch_event_tags.py      # Gamma tags (about 20 minutes)
.venv/bin/python scripts/fetch_combo_legs.py      # combo legs (about 1 hour)
.venv/bin/python scripts/build_db.py              # full candidate build, all tests, atomic promotion
```

The bootstrap writes `data/analysis/world_cup.bootstrap.duckdb` after base-only
checks. It never replaces the final database. Both enrichment scripts default to
that bootstrap (`--db` can override it). Enrichment views are created at step 14,
not in `00_raw.sql`; the final build requires the cached Parquet inputs and still
runs the complete production suite before promotion. A truncated `--to` build is
rejected explicitly rather than accidentally publishing an incomplete database.

Offline reproducibility check (private sampled histories, no API calls):

```bash
.venv/bin/python scripts/verify_fresh_build.py
```

This creates a new isolated root, runs bootstrap with NO enrichment files, installs
small cached enrichment subsets, and runs the full SQL model under the sample
invariant suite. It also exercises actual label SQL at time boundaries and actual
position-accounting SQL on controlled cases. Known-count production tests remain
mandatory for the full snapshot; sample tests do not substitute for them. The
private sample includes wallet addresses and must not be published.

Both fetch scripts append to a JSONL file and skip what is already there, so a
stopped run continues where it left off.

## 6. Limitations

- Tags are Polymarket's, as returned on 2026-10-24; the priority order between
  categories is ours.
- The 631 events Gamma no longer returns, and events with only niche tags, rely
  on slug keywords (0.04% of trades).
- Combo legs are as returned on 2026-10-24/25; 1.2% of combos have no legs and
  count on neither side.
- Entry into the World Cup (decision 3) still uses direct World Cup markets only:
  a wallet whose first World Cup bet was a combo enters at its first direct trade,
  and a wallet that bet on the World Cup only through combos is not in the
  universe at all (the universe comes from the trades of the World Cup markets).

## 7. Later

Combos as a product deserve their own section in the report: a new feature
launched with the World Cup and used by one in eight newcomers (owner,
2026-10-25). Listed in `TODO.md`.
