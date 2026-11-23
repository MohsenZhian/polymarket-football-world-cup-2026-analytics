-- dim_market, part 2: every non-World-Cup market traded by the universe wallets
-- (stg_other_market_part), with a broad category (decision 13).
--
-- category_source:
--   tags       Polymarket's own event tags (raw_gamma_events), mapped to a category by
--              seed_tag_category. An event with tags of several categories gets the one
--              with the lowest priority number in seed_category_priority, e.g. "Israel
--              strike on Iran" (politics + geopolitics) -> geopolitics.
--   slug_rule  no mapped tag (event not returned by Gamma, or only niche tags):
--              keyword rules on the event slug. About 0.05% of trades.
--   combo      combo (parlay) markets have no slug and no event; the markets inside a
--              combo are not visible in the data, so they get their own category.
-- sport: for sports markets only, from seed_tag_sport ('other' when no sport tag).
--
-- Combos are classified by their legs (raw_combo_legs; owner decision 2026-10-25):
--   combo_kind     all_world_cup | mixed | no_world_cup | legs_unknown
--   counts_as_other  TRUE when trading the market counts as activity in "other
--                  markets" for conversion and retention: every named non-World-Cup
--                  market, and a combo with at least one non-World-Cup leg. A combo of
--                  World Cup legs only is World Cup betting; a combo whose legs could
--                  not be fetched (1.2%) counts on neither side.
DELETE FROM dim_market WHERE NOT is_world_cup;

INSERT INTO dim_market BY NAME
WITH mk AS (
    SELECT condition_id, any_value(market_slug) AS market_slug, any_value(event_slug) AS event_slug
    FROM stg_other_market_part
    GROUP BY 1
), ev AS (
    SELECT event_slug, event_id, title, tags FROM raw_gamma_events WHERE found
), ev_tag AS (
    SELECT event_slug, unnest(tags) AS tag FROM ev
), ev_cat AS (
    SELECT t.event_slug, min_by(c.category, CAST(p.priority AS INT)) AS category
    FROM ev_tag t
    JOIN seed_tag_category c USING (tag)
    JOIN seed_category_priority p USING (category)
    GROUP BY 1
), ev_sport AS (
    SELECT t.event_slug, min_by(s.sport, CAST(s.priority AS INT)) AS sport
    FROM ev_tag t
    JOIN seed_tag_sport s USING (tag)
    GROUP BY 1
), combo AS (
    SELECT l.combo_condition_id AS condition_id,
           count(*) AS combo_legs,
           count(*) FILTER (WHERE w.condition_id IS NOT NULL) AS combo_wc_legs
    FROM raw_combo_legs l
    LEFT JOIN (SELECT condition_id FROM dim_market WHERE is_world_cup) w ON w.condition_id = l.leg_condition_id
    GROUP BY 1
), cls AS (
    SELECT mk.*, ev.event_id, ev.title AS event_title, es.sport,
           CASE WHEN mk.market_slug IS NULL THEN 'combo'
                WHEN ec.category IS NOT NULL THEN 'tags'
                ELSE 'slug_rule' END AS category_source,
           ec.category AS tag_category,
           lower(coalesce(mk.event_slug, mk.market_slug)) AS k
    FROM mk
    LEFT JOIN ev USING (event_slug)
    LEFT JOIN ev_cat ec USING (event_slug)
    LEFT JOIN ev_sport es USING (event_slug)
)
SELECT condition_id,
       event_id,
       event_slug,
       event_title,
       market_slug,
       FALSE AS is_world_cup,
       category,
       CASE WHEN category = 'sports' THEN coalesce(sport, 'other') END AS sport,
       category_source,
       category <> 'combo' OR combo_kind IN ('mixed', 'no_world_cup') AS counts_as_other,
       combo_kind,
       combo_legs,
       combo_wc_legs
FROM (
    SELECT *,
           CASE WHEN category <> 'combo' THEN NULL
                WHEN combo_legs IS NULL THEN 'legs_unknown'
                WHEN combo_wc_legs = combo_legs THEN 'all_world_cup'
                WHEN combo_wc_legs = 0 THEN 'no_world_cup'
                ELSE 'mixed' END AS combo_kind
    FROM (
    SELECT *,
           CASE category_source
             WHEN 'combo' THEN 'combo'
             WHEN 'tags' THEN tag_category
             ELSE CASE
               WHEN regexp_matches(k, '^(cs2|dota2|lol|val|valorant|blast|iem|esl|pgl|r6|codmw|mlbb)-|counter-strike|valorant|league-of-legends|circuito-desafiante') THEN 'esports'
               WHEN regexp_matches(k, '(^|-)(btc|eth|sol|xrp|doge|bnb|hype)-updown-|bitcoin|ethereum|solana|airdrop|crypto|memecoin|(^|-)coin(-|$)') THEN 'crypto'
               WHEN regexp_matches(k, 'temperature|weather|hurricane|wildfire|earthquake|rainfall|(^|-)snow(-|$)') THEN 'weather_science'
               WHEN regexp_matches(k, 'inflation|(^|-)(cpi|gdp|ipo|oil|spy|eps)(-|$)|unemployment|(^|-)fed-|rate-(cut|hike)|earnings|stock|nasdaq|hedge-fund|tariff') THEN 'economy_finance'
               WHEN regexp_matches(k, '(^|-)(nba|nfl|mlb|nhl|ufc|wsop|f1)(-|$)|chess|tour-de-france|super-bowl|premier-league|champions-league|grand-prix|-vs-') THEN 'sports'
               WHEN regexp_matches(k, '^what-will-.+-say|-say-during-|mentions') THEN 'mentions'
               WHEN regexp_matches(k, '(^|-)(iran|iranian|israel|russia|ukraine|putin|gaza|nato|ceasefire|missile)(-|$)') THEN 'geopolitics'
               WHEN regexp_matches(k, 'election|senate|governor|president|congress|cabinet|speaker|trump|biden|harris|(^|-)dnc(-|$)|primary|secretary-general|prime-minister|parliament') THEN 'politics'
               ELSE 'other' END
           END AS category
    FROM cls
    LEFT JOIN combo USING (condition_id)
    )
);
