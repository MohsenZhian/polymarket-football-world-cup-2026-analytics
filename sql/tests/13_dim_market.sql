-- test: one row per World Cup market (41,611), unique condition_id
SELECT count(*), count(DISTINCT condition_id) FROM dim_market WHERE is_world_cup
HAVING count(*) <> 41611 OR count(DISTINCT condition_id) <> 41611
-- test: every match market points to an existing fixture
SELECT m.condition_id FROM dim_market m LEFT JOIN dim_fixture f USING (fixture_id)
WHERE m.family = 'match' AND f.fixture_id IS NULL
-- test: every fixture has its 3 main markets (two teams and the draw)
SELECT fixture_id, count(*) FROM dim_market WHERE event_group = 'main' GROUP BY 1 HAVING count(*) <> 3
-- test: main-market subjects are the fixture's own teams (or none for the draw)
SELECT m.condition_id, m.subject_name FROM dim_market m JOIN dim_fixture f USING (fixture_id)
WHERE m.event_group = 'main' AND m.subject_type <> 'none'
  AND m.subject_team_code NOT IN (f.home_code, f.away_code)
-- test: every player-prop market has a player subject
SELECT condition_id, question FROM dim_market WHERE event_group = 'player-props' AND subject_type <> 'player'
-- test: resolved outcome is known for every market
SELECT condition_id FROM dim_market WHERE is_world_cup AND winning_outcome IS NULL
-- test: every "announcers ... during A vs B" market is linked to its fixture
SELECT condition_id, event_title FROM dim_market
WHERE is_world_cup AND event_title ILIKE '%announcers say during%' AND fixture_id IS NULL
-- test: no tournament-team market keeps an unmapped team name with a ranking suffix
SELECT condition_id, subject_name FROM dim_market WHERE subject_type = 'other_option' AND regexp_matches(subject_name, '\(\d+\)$')
-- test: every World Cup market has a known resolution; 23 were settled 50/50 (known answer)
SELECT count(*) FILTER (WHERE resolution_status NOT IN ('resolved', 'split_50_50')) AS unknown,
       count(*) FILTER (WHERE resolution_status = 'split_50_50') AS split
FROM dim_market WHERE is_world_cup
HAVING count(*) FILTER (WHERE resolution_status NOT IN ('resolved', 'split_50_50')) > 0
    OR count(*) FILTER (WHERE resolution_status = 'split_50_50') <> 23
-- test: payout of the first outcome matches the winning outcome
SELECT condition_id FROM dim_market WHERE is_world_cup AND NOT (
    (payout_first = 1 AND winning_outcome = split_part(outcomes, ' | ', 1))
 OR (payout_first = 0 AND winning_outcome = split_part(outcomes, ' | ', 2))
 OR (payout_first = 0.5 AND winning_outcome = 'split'))
