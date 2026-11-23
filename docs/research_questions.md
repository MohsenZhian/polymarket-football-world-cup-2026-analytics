# Research questions

Scope agreed with the owner on 2026-10-19. Unit of analysis: wallet (`proxyWallet`). Tournament window: 2026-06-11 to 2026-07-19 UTC.

## Core

1. **Acquisition**
   - How many new wallets did the World Cup bring? Segments use two independent dimensions:
     - Polymarket tenure: new (first-ever activity is the first World Cup trade) vs existing.
     - Entry timing (first World Cup trade): early (from 2025-07), build-up (~last month before kick-off, boundary from the daily entry curve), tournament (by stage).
     - Focus group: new wallets entering during the tournament; other cells are comparison groups.
   - Which matches and tournament stages acquired the most new wallets?
   - Which market type did wallets enter through (gateway market)?
2. **Retention**
   - D7 / D14 / D30 / D60 / D90 return rates and the full day 1–90 curve, with eligibility stored separately (right-censoring). D60 / D90 show whether tournament entrants stayed after the final.
   - Fixed data cutoff: 2026-10-18 00:00 UTC.
   - How do they differ by segment and by gateway market?
   - Which first-week behaviour goes with later return ("aha moment")?
3. **Cross-market conversion**
   - Only for new wallets (first-ever Polymarket activity was a World Cup trade): share that later traded a non-World-Cup market, and which categories they moved to.
   - Later, for existing wallets: how much earlier experience they had, e.g. in other sports markets.

## Supporting

4. **First-trade outcome:** do wallets that lost on their first trade return less often?
5. **Behaviour around events**
   - Pre-match vs in-play trading. Needs match kick-off times (external fixture data).
   - Google Trends interest vs daily new wallets (correlation and lag only). Trends is a sampled, relative 0–100 index: daily resolution is available for this window, values shift slightly between requests, so all terms are pulled in one request and saved with the pull date.
6. **Market prediction quality**
   - Calibration: implied price vs actual outcome.
   - Favorite-longshot bias.
   - Needs market resolution outcomes (Gamma API) and prices at fixed times before resolution.

## Dropped

- Pareto / whale / bot segmentation as standalone questions. Bot and market-maker filtering is still needed as a data-cleaning step.

## Out of reach

Acquisition channel, CAC / LTV, demographics, causal claims (observational study). One wallet is not necessarily one person.
