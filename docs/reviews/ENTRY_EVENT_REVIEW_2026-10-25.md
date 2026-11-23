# Investigating events behind newcomer growth

Reviewed 2026-10-25. Scope clarified by the owner: identify concrete news,
marketing, product or tournament developments that could explain newcomer
bursts, rather than assume every increase is simply proximity to kick-off.
This is an exploratory review, not a causal estimate or a change to agreed
cohort definitions.

## Evidence examined

- Current `analysis_design.md`, `findings.md` (private full log: findings_log.md), `TODO.md`, the entry SQL
  (`sql/40_dim_wallet.sql`, `sql/70_v_wallet.sql`) and the earlier independent review.
- Read-only queries of Hetzner `data/analysis/world_cup.duckdb` on 2026-10-25.
  No production data, schema, collectors or definitions were changed.
- Public federation/FIFA announcements and advertising-industry reporting.
  Event dates and publication dates are distinguished below.

Entry means first World Cup TRADE. New means no earlier valid Polymarket TRADE.
All database dates below use America/New_York. Counts concern wallets, not people.

## Confirmed database results

| Interval | Calendar days | New wallets | Mean per day |
|---|---:|---:|---:|
| 1 January–15 May 2026 | 135 | 11,432 | 84.68 |
| 9–15 May | 7 | 867 | 123.86 |
| 16–31 May | 16 | 3,107 | 194.19 |
| 16–31 May, excluding 18 May | 15 | 2,493 | 166.20 |
| 1–10 June | 10 | 5,199 | 519.90 |

The approximate doubling depends on the reference interval. Relative to the
immediately preceding week, late May was about 57% higher, or 34% higher when
18 May is removed. Removing the day is an influence check, not an estimate of
what would have happened without the announcement. Other dates and baseline
lengths must also be checked before choosing a headline.

There was no discrete upward jump on 16 May itself: new entries were 123 on
14 May, 131 on 15 May, 109 on 16 May, 186 on 17 May and 614 on 18 May.
16 May remains the owner's descriptive cohort boundary; it is not evidence
that an external intervention began on that date.

On 18 May there were 2,663 World Cup entrants, 614 new to Polymarket:

- 399 new wallets first traded in **Will Neymar play in the World Cup?**
  (1,110 entrants including existing wallets): 65.0% of that day's newcomers.
- Another 31 new wallets first traded in the Neymar outcome of **World Cup:
  Player to make Brazil Squad**. The two outcomes together account for 430,
  or 70.0%, of the day's newcomers.
- A broad text screen for Brazil or Neymar in the first market's title/question
  finds 483 newcomers (78.7%). This is an exploratory string filter, not a
  validated team mapping, country inference or geographic attribution.

For the Neymar text screen, hourly newcomers peaked at 15:00–15:59 New York
(88) and 16:00–16:59 (78); substantial activity also preceded those hours.
CBF's press advisory scheduled the announcement for 17:00 Rio (16:00 New York).
The advisory is a scheduled time, not verified actual speech time. The older
finding's market-close timestamp cannot substitute for the announcement time.
This supports a **squad-announcement news cycle**, including anticipation;
it does not establish that the final announcement caused every entry.

## External events and strength of interpretation

### Brazil squad announcement: strongest current event-specific lead

CBF's dated 18 May announcement confirms that Ancelotti named the squad that
day, including Neymar. CBF also published a 17 May press advisory for the event.
The subject and timing match a concentrated newcomer spike in Neymar markets.
This is stronger than merely finding any headline on a high-volume day.

Sources:
- [CBF, squad announcement, 18 May](https://www.cbf.com.br/selecao-brasileira/noticias/selecao-masculina/a/carlo-ancelotti-convoca-os-26-jogadores-que-vao-tentar-o-hexa-na-copa-do-mundo)
- [CBF, press arrangements, 17 May](https://www.cbf.com.br/selecao-brasileira/noticias/convocacoes/convocacoes-selecao-masculina/convocacao-da-selecao-brasileira-informacoes-e-orientacoes-para-a-imprensa)

Defensible wording: "The 18 May entry spike coincided with Brazil's squad
announcement and was concentrated in Neymar-related entry markets."
Do not write "the announcement acquired 614 users" or extrapolate this one
day to all growth from mid-May onward.

### Player release, team arrivals, friendlies and official squads: plausible broader leads

- FIFA's 6 May explainer specified **25 May** as the start of mandatory player
  release, with exceptions for certain club finals through 30 May. This was a
  scheduled preparation milestone, not evidence of a newly introduced rule on
  16 May.
- FIFA's **28 May** article describes teams arriving in North America,
  preparatory friendlies and team camps. CBF's **18 May** announcement scheduled
  Brazil's departure for **1 June**, following a 31 May friendly; that source
  establishes the plan, not independent confirmation of the actual departure.
- FIFA actually published confirmed squads on **2 June** (submitted 1 June).

These events overlap the late-May/early-June rise, but a country/subject-specific
decomposition has not yet tested which contributed. None explains a unique
16 May break simply by its existence.

Sources:
- [FIFA, squad-list rules and release period, 6 May](https://www.fifa.com/en/tournaments/mens/worldcup/canadamexicousa2026/articles/squad-lists-number-date)
- [FIFA, arrivals and preparation, 28 May](https://inside.fifa.com/organisation/news/world-cup-2026-countdown-final-stretch)
- [FIFA, squads confirmed, 2 June](https://www.fifa.com/en/articles/fifa-world-cup-2026-squads-confirmed)

### Marketing: existence documented, attribution and start dates unresolved

Better Half's own post confirms its work on **Questions Are Everything**.
Agency-supplied coverage in The Howler lists **23 June** as the campaign launch
date, while also describing shorter cuts as airing earlier during the World
Cup. iSpot's page for the 75-second spot is dated **26 June**; that is a page
publication date, not proof of the first airing. Do not treat all creatives as
having one verified start date or use the late-June hero launch to explain May.

A 16 June SBC News report describes World Cup influencer outreach and an email
shared by creator Ellis Platten the preceding week. It is secondary reporting,
not a complete campaign delivery log or a verified mid-May start date.

Sources:
- [Better Half, own campaign description](https://www.linkedin.com/posts/betterhalfcreative_polymarket-had-never-run-a-brand-campaign-activity-7480996028188606464-GJfx)
- [The Howler, campaign details supplied by Better Half, 1 July](https://thehowler.news/better-half-and-polymarket-insist-questions-are-everything/)
- [iSpot, 75-second spot page dated 26 June](https://www.ispot.tv/ad/gcmj/polymarket-predictions-questions-are-everything)
- [SBC News, influencer outreach, 16 June](https://sbcnews.co.uk/marketing/2026/06/16/polymarket-targeting-uk-influencers-for-ads/)

In this bounded search, no reliable evidence established a specific campaign
starting **16 May**. This is not evidence that no marketing existed then.
Also verify whether each promotion served Polymarket Global, Polymarket US,
or both before linking it to this project's Polygon wallet population.

## Recommended analysis with existing data

1. Build a small event calendar before explaining additional spikes: event date,
   exact time when verified, announcement publication date, affected team/player,
   event type, source, platform served, and confidence. Include market launches,
   incentives and access/product changes alongside football and advertising news.
2. Plot daily entries and newcomer share with event markers, then inspect hourly
   entry for a short list of events with verified times. Show 7-, 14- and 28-day
   reference windows, weekdays and the underlying trend. Do not pick only windows
   that produce large differences; include ordinary event days without spikes.
3. Decompose each spike by first market, subject and family. Check whether growth
   is concentrated in the topic named in the news, and whether unrelated entry
   markets rose too. Unrelated markets are descriptive comparisons, not an
   automatically valid untreated control: attention may spill across markets.
4. Repeat summaries excluding the biggest event days and with/without flagged
   market makers/high-frequency wallets. The lifetime wallet labels are suitable
   for retrospective sensitivity, not information available for live targeting.
5. For event-day newcomers, compare later conversion quality and post-final
   participation with nearby entrants using equal follow-up and clear entry
   definitions. Correctly classify World Cup combo legs before treating combos
   as activity beyond the tournament. Entry through a market is not an observed
   advertising exposure or acquisition channel.
6. Use three explicit conclusion levels: **verified external event**, **data
   consistent with a link**, **unresolved explanation**. A campaign's existence
   does not reveal its incremental users without exposure/referral data or a
   credible comparison design. Changes in outcomes after a data-selected date
   cannot independently validate that date as an intervention.

The business question this enables is: "Which news moments brought a burst of
first-time traders, and which of those groups continued beyond the initial
topic?" It can guide the timing and subjects of future experiments. It does
not yet justify campaign ROI, a budget allocation or a causal user count.

## Reproducing the central counts

Run against the analysis database in a read-only connection:

```sql
SELECT first_wc_date_ny AS entry_day,
       count(*) AS entrants,
       count(*) FILTER (WHERE is_new) AS newcomers
FROM v_wallet
WHERE first_wc_date_ny BETWEEN DATE '2026-05-09' AND DATE '2026-06-10'
GROUP BY 1 ORDER BY 1;

SELECT m.event_title, m.question,
       count(*) AS entrants,
       count(*) FILTER (WHERE w.is_new) AS newcomers
FROM v_wallet w
JOIN dim_market m ON m.condition_id = w.first_wc_condition_id
WHERE w.first_wc_date_ny = DATE '2026-05-18'
GROUP BY 1, 2 ORDER BY newcomers DESC;
```

First-market ties still follow the existing larger-trade/condition-id rule;
sensitivity to same-second entry ties remains a project TODO. These queries
do not establish ad exposure, nationality or causality.
