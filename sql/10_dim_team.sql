-- dim_team: one row per national team (48).
-- Codes are Polymarket's slug codes (note: 'kor' = Curaçao, 'kr' = Korea Republic).
-- Names come from the match titles ("A vs. B"); groups from the 12 "Group X Winner" events,
-- whose spellings are mapped to codes through seed_team_aliases.
CREATE OR REPLACE TABLE dim_team AS
WITH fx AS (
    SELECT DISTINCT event_slug, event_title
    FROM raw_market_universe
    WHERE regexp_matches(event_slug, '^fifwc-[a-z]{2,4}-[a-z]{2,4}-\d{4}-\d{2}-\d{2}$')
), sides AS (
    SELECT regexp_extract(event_slug, '^fifwc-([a-z]{2,4})-', 1) AS team_code,
           split_part(event_title, ' vs. ', 1) AS team_name FROM fx
    UNION ALL
    SELECT regexp_extract(event_slug, '^fifwc-[a-z]{2,4}-([a-z]{2,4})-', 1),
           split_part(event_title, ' vs. ', 2) FROM fx
), names AS (
    SELECT team_code, mode(team_name) AS team_name, count(*) AS fixtures
    FROM sides GROUP BY 1
), grp AS (
    SELECT a.team_code, any_value(regexp_extract(m.question, ' win Group ([A-L]) ', 1)) AS group_letter
    FROM raw_market_universe m
    JOIN seed_team_aliases a ON a.alias = regexp_extract(m.question, '^Will (.+) win Group [A-L] ', 1)
    WHERE regexp_matches(m.event_slug, '^world-cup-group-[a-l]-winner')
    GROUP BY 1
)
SELECT n.team_code, n.team_name, g.group_letter, n.fixtures
FROM names n LEFT JOIN grp g USING (team_code)
ORDER BY n.team_code;
