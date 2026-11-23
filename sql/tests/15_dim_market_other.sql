-- test: condition_id is unique across World Cup and other markets
SELECT condition_id, count(*) FROM dim_market GROUP BY 1 HAVING count(*) > 1
-- test: known answer: 3,295,390 non-World-Cup markets with trades, 679,503 of them combos
SELECT count(*), count(*) FILTER (WHERE category = 'combo') FROM dim_market WHERE NOT is_world_cup
HAVING count(*) <> 3295390 OR count(*) FILTER (WHERE category = 'combo') <> 679503
-- test: every category is one of the seed categories
SELECT condition_id, category FROM dim_market
WHERE category IS NULL OR category NOT IN (SELECT category FROM seed_category_priority)
-- test: sport is set exactly for sports markets
SELECT condition_id, category, sport FROM dim_market WHERE (category = 'sports') <> (sport IS NOT NULL)
-- test: World Cup markets are sports / soccer from the market file
SELECT condition_id FROM dim_market
WHERE is_world_cup AND (category <> 'sports' OR sport <> 'soccer' OR category_source <> 'market_file')
-- test: slug rules and 'other' stay marginal (< 1% of non-World-Cup markets each)
SELECT count(*) FILTER (WHERE category_source = 'slug_rule') AS slug_rule, count(*) FILTER (WHERE category = 'other') AS other, count(*) AS n
FROM dim_market WHERE NOT is_world_cup
HAVING count(*) FILTER (WHERE category_source = 'slug_rule') > 0.01 * count(*) OR count(*) FILTER (WHERE category = 'other') > 0.01 * count(*)
-- test: every seed tag maps to a known category
SELECT tag, category FROM seed_tag_category WHERE category NOT IN (SELECT category FROM seed_category_priority)
-- test: a tag maps to one category only
SELECT tag FROM seed_tag_category GROUP BY 1 HAVING count(*) > 1
-- test: every combo has a combo_kind; legs are known for at least 98% of combos
SELECT count(*) FILTER (WHERE combo_kind IS NULL), count(*) FILTER (WHERE combo_kind = 'legs_unknown'), count(*)
FROM dim_market WHERE category = 'combo'
HAVING count(*) FILTER (WHERE combo_kind IS NULL) > 0 OR count(*) FILTER (WHERE combo_kind = 'legs_unknown') > 0.02 * count(*)
-- test: counts_as_other follows the combo rule (owner decision 2026-10-25)
SELECT condition_id FROM dim_market
WHERE counts_as_other IS DISTINCT FROM (NOT is_world_cup AND (category <> 'combo' OR combo_kind IN ('mixed', 'no_world_cup')))
-- test: combo_kind matches the leg counts
SELECT condition_id FROM dim_market WHERE category = 'combo' AND combo_kind <> 'legs_unknown'
  AND combo_kind <> CASE WHEN combo_wc_legs = combo_legs THEN 'all_world_cup' WHEN combo_wc_legs = 0 THEN 'no_world_cup' ELSE 'mixed' END
