# Findings

Findings under the current definitions (2026-11-08: conversion = other-market trade within
168 h of entry; return = other-market trade on a US Eastern date (ET) 2026-08-19 .. 2026-10-17).
Numbers come from `data/analysis/world_cup.duckdb` (`v_wallet_v2`, `mart_v2_*`) and are
listed with numerator and denominator in `data/sample/metrics_registry.csv`. Earlier
exploratory values under the old definitions (30-day conversion, 90-day return from Jul 20)
are kept only as sensitivity outputs in the database and are not repeated here.

Status: **verified** = recomputed from the database and independently re-run in the
2026-11-12 audit; **descriptive** = correct as a description of this snapshot, but a
self-selected comparison; **side topic** = outside the main story.

## Headline population

Regular newcomers (not market makers, not high-frequency) whose first World Cup trade fell
on 2026-06-11 .. 2026-07-19 US Eastern dates (ET): **125,551 wallets**. The 368 wallets that entered
after the final are excluded from rates and reported separately.

## Acquisition

- **A1. 86% of newcomers arrived during the tournament.** 125,952 of 146,655 newcomers made
  their first World Cup trade between 11 June and 19 July. Opening day 5,536 newcomers, final
  day 6,647 (counted by day, all wallet types). Of the 6,639 regular ones of the final day,
  4,009 entered through a market on the final match and 2,630 through whole-tournament and
  other markets (registry M34, M35); B7 counts by market instead. *verified*
- **A2. Newcomer share rose as the tournament approached.** Share of entering wallets that were
  new: 8% before 16 May, 16% in the build-up (16 May – 10 Jun), 39% during the tournament.
  *verified*
- **A3. Real-world news moved entries more than market launches.** The Brazil squad
  announcement (18 May) was the biggest pre-June newcomer day (614); opening match and extra
  market launches (6 April, 21 May) show no jump. *verified; external dates confirmed*
- **A4. Searches and sign-ups moved together.** Daily worldwide Google Trends for "World Cup"
  vs daily newcomers, 1 May – 19 July: correlation 0.91 in levels, 0.54 in day-to-day changes.
  Association, not a channel. *verified*

## Conversion and return

- **B1. 23.4% converted, 10.4% returned.** 29,338 converted within 168 h; 13,008 traded a
  non-World-Cup market in months 2–3 after the final; 7,511 (6.0%) on 3+ dates; 5,293 (4.2%)
  in both months. Depth of return: 2+ dates 7.4%, 5+ dates 4.5%, 10+ dates 2.9% (registry
  M31 to M33, `data/sample/v2/staircase.csv`). Of the 13,008 that came back, 49% traded a
  soccer market outside the World Cup in the same window (`data/sample/v2/returners_by_category.csv`,
  `sql/analysis/returners_by_category.sql`). *verified*
- **B2. Not a nested funnel.** Both 6,190 (4.9%), converted only 23,148 (18.4%), returned only
  6,818 (5.4%), neither 89,395 (71.2%). *verified*
- **B3. Month by month: 12.5%, 8.1%, 6.5%.** Share of the population active in other markets
  in months 1, 2 and 3 after the final. Every weekly entry cohort (8 Jun .. 13 Jul) shows the
  same shape; month 1 is higher for the last cohort, which is why return starts in month 2.
  *verified*
- **B4. First-week activity is the strongest association.** First week = each wallet's own first 7
  calendar days from its entry day (US Eastern dates, ET), not the tournament's first week; an active day is a day with at least one trade.
  Standardised by entry week × gateway family (22 strata, 99.8% coverage): return 4.3% for
  one active day, 10.1% for 2–3, 23.0% for 4+ (5.3x). Raw: 4.4% (1 day) .. 29.2% (7 days); exact counts in `data/sample/v2/fw_days_cal_exact.csv`.
  An earlier 168-hour definition gave 5.6x; it was replaced because a rolling 168 hours can
  touch eight calendar dates, which is hard to explain. *verified; association*
- **B5. The first bet barely separates stayers from leavers.** Single-signal AUC for return,
  each signal on its own: first bet size 0.49, first bet price 0.49, first bet won 0.51, entry
  stage 0.52 (scored by its own return rate, so an upper bound), official volume in the first
  7 days 0.63, converted in 7 days 0.64, World Cup markets in the first 7 days 0.67, trades in
  the first 7 days 0.68, active days in the first 7 days 0.70 (each wallet's own first 7
  calendar days; `data/sample/v2/auc_first_bet.csv` from `sql/analysis/first_bet_signals.sql`,
  and `data/sample/v2/auc_calendar.csv`; an earlier 168 hour version gave 0.49 / 0.51 / 0.64 /
  0.69 / 0.71 / 0.71). Results during the World Cup (in profit, used combos) reach 0.55 to 0.58.
  *verified; in sample, no held out model*
- **B6. First destination: 5-minute crypto.** Of 7-day activators, 40% first traded a
  5-minute crypto market (return 15%), 20% other sports (27%), 10% esports (26%); inside
  sports, soccer is a minority. *verified; descriptive*
- **B7. Final-match entrants: converted least, returned as often.** 5,369 wallets whose first
  World Cup trade was in a market on the final match (1,360 of them entered Jul 15 to 18);
  conversion 15.3% (lowest), return 10.2% (group stage 10.8%); on 3+ dates 4.6% against 6.0%
  for the rest; median 2 World Cup trades. The earlier "final-week
  entrants retained best" result was an artefact of overlapping windows and is withdrawn.
  *verified*
- **B8. Winners of a near-50¢ first bet converted more, returned barely more.** Among 12,217
  newcomers whose first bet was a match market priced 45–55¢: conversion 20.9% vs 13.2%,
  return 10.8% vs 8.4% (adjusted for side × market type × week: +7.6 and +2.0 points). Winners
  and losers differed in bet side and market type, so this is an observational comparison,
  not a natural experiment. *descriptive*
- **B9. Activity beats profit.** By World Cup result: in profit 7.8% return with one market vs
  28.5% with 11+; at a loss 3.2% vs 18.4%. 23% of newcomers ended the World Cup in profit.
  *descriptive*
- **B10. Dormant wallets came back, lightly.** 30,981 existing regular wallets with no trade for
  91+ days before their first World Cup trade: return 13.4% (vs 10.4% for newcomers), but
  3+ dates 5.2% (vs 6.0%). *descriptive; no campaign data*
- **B11. Combos.** Combos (multi-match parlays) launched on the global venue on June 10, 2026
  (trade press) and appear in the data from the week of June 8, with World Cup legs only for
  three weeks; weekly users peaked near 29,500 and settled near 4,100 after the final, on other
  sports. Counting only combo use before July 20 (so that it cannot overlap the return window),
  14,943 newcomers (12%) used combos and 19.6% of them returned, against 8.6% of the 109,819
  who did not (3+ dates: 12.4% vs 4.7%). The earlier 24% vs 10% counted combo use through the
  cutoff and is withdrawn. *verified; association*
- **B12. Existing wallets of the same period** (190,715 regular): conversion 39.5%, return
  32.2%. Not a fair benchmark: they had already survived their own early churn. *verified*

## Market and money

- **C1. Volume is not dollars.** World Cup markets: 10.39 bn shares of official volume
  (matches Gamma to 99.9998% and five press figures), $5.77 bn paid by buyers, $3.49 bn
  one-sided. Long-shot shares cost cents; the Winner market has $4.33 bn volume and $0.45 bn
  one-sided dollars. *verified*
- **C2. 1.5% of wallets, 78% of buyers' dollars.** 7,969 market makers (409 new) made 61% of
  World Cup trade rows; the headline rates move by at most 0.2 points across nine threshold
  choices. *verified*
- **C3. 95% of buyers' money was paid during the 39 tournament days;** the final was the
  biggest match ($183 m buy-side). *verified*
- **C4. Gains and losses reconcile through a fee-sized gap.** Wallet-level World Cup P&L at
  resolution sums to −$36.4 m; BUY rows paid $31.2 m above price × size and SELL rows received
  $4.3 m below it. Consistent with trading fees; not verified fill by fill, and not platform
  revenue. *verified as a gap*
- **C5. Who attracted the most money depends on the count.** Ronaldo leads on all buy-side dollars
  ($62.7 m, mostly "Will Ronaldo cry?" after the answer was known); excluding trades at
  >= 98¢ or <= 2¢, Messi leads ($15.7 m) and also has the most wallets (25,822). *verified;
  side topic*
- **C6. 44% of match dollars traded during the match.** *verified; side topic*
- **C7. Pre-kickoff prices were well calibrated** for match winner, exact score and
  half-time markets (size-weighted last-hour price, bias −0.2 points); player props and total
  corners lean "Yes". Appendix only. *verified*

## Data quality (method findings)

- **D1. Identical rows were real separate fills.** De-duplicating on all columns deleted real
  trades; confirmed on the blockchain. Keep rows; fills have no unique id in `/activity`.
- **D2. Market-level endpoints omit a few fills** (130 rows of 45.5 M); wallet histories are the
  source of truth and were re-fetched for 1,000 wallets with identical results.
- **D3. Deposit rows are incomplete.** 45% of newcomers have no DEPOSIT row; 19 of 19 sampled
  on chain held USDC before their first trade. No cash-flow analysis is made.
- **D4. Wallet-type thresholds barely matter** for newcomer rates (nine threshold sets:
  conversion 23.2–23.4%, return 10.3–10.4%).

## Methodology notes (M1–M7, summarised)

- **M1** build-up starts 16 May because the daily newcomer rate doubled there.
- **M2** market makers and high-frequency wallets are flagged, never removed.
- **M3** coordinated groups (e.g. ~4,000 old wallets entering on 5 June) were investigated;
  a general rule also caught real users, so no label was added; effect on newcomer metrics
  < 2%.
- **M4** conversion uses a personal window, return a fixed calendar window.
- **M5** non-World-Cup categories come from Polymarket's own event tags.
- **M6** return is one fixed post-event window, in the style of 90-day post-tournament
  retention used in the betting industry, with a one-month buffer since 2026-11-08.
- **M7** Polymarket US has no public per-user data, so it cannot be included.

Full exploratory log with dates, tables and withdrawn results: the project's private
`findings_log.md` (F1–F37); decisions: `analysis_design.md`.
