# How I worked with AI

This project was built by one analyst with AI assistants: ChatGPT and Codex in the Colab phase (finding the markets, the first sample, the first collectors), Claude Code on the server (parallel collection, validation, the DuckDB model and its tests, reports), and a separate Codex session for an independent review of the final reports. The division of work:

| My work | The AI’s work |
|---|---|
| The business question, the metric definitions, every population and every window | First drafts of code and SQL |
| Accepting or rejecting each number | Data profiling, speed benchmarks, running long jobs |
| Recording decisions in analysis_design.md and findings.md | First drafts of documents and slide layouts |
| The final wording of every claim | Independent recalculation and review rounds |

The working loop: a question, then an AI draft, then a test against a known answer, and finally my decision. Every table in the model has tests that stop the build if they fail; every headline number has its numerator, denominator and SQL source in [data/sample/metrics_registry.csv](../data/sample/metrics_registry.csv).

## Where AI was wrong, and how it was caught

1. **Removing duplicates deleted real trades.** An early quality control step dropped rows that were identical in every column. Sampled keys on the Polygon blockchain showed one `OrderFilled` event for each row: the “duplicates” were separate fills. Fixed by keeping the rows and checking the counts on the blockchain (`validate_onchain.py`).
2. **An API parameter was silently ignored.** `/v2/trades` returned only taker rows unless `taker_only=false` was written exactly like that. A count with a known answer on five markets (10,650 vs 27,846 rows) showed this before the full run.
3. **The wallet estimate was 3 times too low.** A sample of 20 markets predicted 100 to 200 thousand wallets; the real number was 527 thousand. A second sample, a random one, corrected the storage plan (sampling frame bias).
4. **Day counts differed between Tehran time and UTC.** In the first sample, wallets active on more than one day numbered 1,985 in local time and 2,309 in UTC. Now every connection sets `TimeZone='UTC'`, and dates, by decision, are US Eastern dates (ET).
5. **A calibration result was built on a stray last trade.** “Priced at 90% or more, won 77%” came from the last trade before kickoff; the weighted price over the last hour gave 93% or more. The result was withdrawn and replaced.
6. **Two metric windows overlapped.** The early definitions, 30 day conversion and 90 day return, overlapped for wallets that came in late and made return look bigger (16.8% vs 10.4%). The table of entry week groups showed it; it was fixed on Nov 8, 2026, and the old definitions were kept for comparison.
7. **The slides claimed more than the data showed.** Review rounds on Oct 23, 26 and 31 and on Nov 12 and 14 removed causal wording (calling it a “natural A/B test”, or a free campaign that won users back). They also removed “fees matched every trade”, which had not been proven, and a claim about the first trade ever, where the data only shows the first recorded trade. The corrections are in [docs/reviews/](../docs/reviews/).

## What this means for reading the repository

AI wrote most of the first drafts of the code. The definitions, the acceptance of each number and the decisions are mine, and each one is recorded with its date. If a number in the slides cannot be traced to the metrics list, the SQL and a test, treat it as unverified.
