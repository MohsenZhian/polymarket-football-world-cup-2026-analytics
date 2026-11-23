-- dim_market: one row per market. This step loads the 41,611 World Cup markets of
-- the market file; 14_dim_market_other.sql adds the non-World-Cup markets (decision 13).
--
-- family:
--   match              market of one of the 104 matches (any of its events)
--   tournament_team    tournament-long market about teams (winner, reach stage, groups, ...)
--   tournament_player  tournament-long market about players (awards, top scorer, ...)
--   tournament_other   tournament-wide outcomes (records, total goals, penalties, ...)
--   special            off-pitch / entertainment (halftime show, announcers, Trump, ...)
-- event_group (match markets): main, more-markets, player-props, exact-score, ...
-- subject (decision 19): who the market is about, parsed from the question text.
CREATE OR REPLACE TABLE dim_market AS
WITH src AS (
    SELECT *,
           nullif(regexp_extract(event_slug, '^(fifwc-[a-z]{2,4}-[a-z]{2,4}-\d{4}-\d{2}-\d{2})', 1), '') AS fixture_id,
           regexp_extract(event_slug, '^fifwc-[a-z]{2,4}-[a-z]{2,4}-\d{4}-\d{2}-\d{2}-(.+)$', 1) AS fx_suffix
    FROM raw_market_universe
), cls AS (
    SELECT *,
           CASE
             WHEN fixture_id IS NOT NULL THEN 'match'
             WHEN regexp_matches(event_slug, 'golden-boot|golden-ball|golden-glove-winner|silver-(ball|boot)|bronze-(ball|boot)|young-player|most-assists|most-clean-sheets-gk|most-goal-contributions|player-to-score|player-of-the-match|player-to-miss-penalty|player-to-make|top-goalscorer|goals-h2h|goal-contributions-h2h|hat-trick|messi-to-score|ronaldo-to-score|goalkeeper-to-score|-to-play-vs|play-in-the-world-cup|^world-cup-[a-z-]+-goals-\d{8,}|starting-11|ronaldo-or-neymar-advance')
                  THEN 'tournament_player'
             WHEN regexp_matches(event_slug, 'world-cup-winner|which-continent|nation-to-reach|team-to-advance|group-[a-l]-winner|stage-of-elimination|third-place-teams|team-to-concede|team-with-the-most|team-to-go-unbeaten|highest-ranking-nation|top-scorer-nation|nation-of-top-goalscorer|unbeaten-champion|winless-team|scoreless-team|fair-play|never-won|will-argentina-play|will-the-usa-play|any-team-|iran-play|iran-removed|furthest-advancing|worst-placed|place-finish|exact-matchup|group-[a-l]-(second|last)-place|group-of-champion|highest-scoring-team-in-group|replace-iran|continent-to-score')
                  THEN 'tournament_team'
             WHEN regexp_matches(event_slug, 'record-broken|total-tournament-goals|penalty|own-goal|even-or-odd|missed-penalties|extra-time|suspended-by-weather|var-decision|method-of-victory|goal-scored-during-minute')
                  THEN 'tournament_other'
             ELSE 'special'
           END AS family,
           -- specials and stats tied to one match ("announcers ... during A vs B", "... at Brazil vs Scotland game")
           regexp_extract(event_title, '\b(?:during|at) (?:the )?(.+?) [vV]s\.? (.+?) (?:FIFA )?(?:World Cup )?(?:[mM]atch|game)', ['home', 'away']) AS pair
    FROM src
), subj AS (
    SELECT *,
           CASE
             WHEN family = 'match' AND fx_suffix = '' AND regexp_matches(question, ' end in a draw\?$') THEN ''
             WHEN family = 'match' AND fx_suffix = '' THEN regexp_extract(question, '^Will (.+) win on \d{4}', 1)
             WHEN family = 'match' AND fx_suffix = 'player-props' THEN regexp_extract(question, '^(.+?): ', 1)
             WHEN family = 'match' THEN ''
             WHEN regexp_matches(event_slug, 'exact-matchup') THEN ''
             WHEN regexp_matches(event_title, 'H2H: ') THEN regexp_extract(event_title, 'H2H: (.+)$', 1)
             WHEN regexp_matches(event_slug, '^world-cup-[a-z-]+-goals-\d{8,}') THEN regexp_extract(event_title, '^World Cup: (.+) Goals$', 1)
             WHEN regexp_matches(event_title, '^World Cup: \w+ to Score') THEN regexp_extract(event_title, '^World Cup: (\w+) to Score', 1)
             WHEN family IN ('tournament_team', 'tournament_player')
                  THEN regexp_extract(question, '^Will (?:the )?(.+?) (?:win|be|reach|advance|score|record|make|miss|play|go|concede|have|finish|top|lead|keep|get|qualify|receive)\b', 1, 'i')
             WHEN family = 'special' AND regexp_matches(event_title, '(?i)trump') THEN 'Donald Trump'
             WHEN family = 'special' AND regexp_matches(event_title, '(?i)ronaldo cry') THEN 'Cristiano Ronaldo'
             WHEN family = 'special' AND regexp_matches(event_title, '(?i)messi and ronaldo') THEN 'Messi & Ronaldo'
             WHEN family = 'special' AND regexp_matches(question, '^Will (.+?) (perform|attend)\b') THEN regexp_extract(question, '^Will (.+?) (?:perform|attend)\b', 1)
             WHEN family = 'special' AND regexp_matches(event_title, 'First (.+?) Song') THEN regexp_extract(event_title, 'First (.+?) Song', 1)
             WHEN family = 'special' AND regexp_matches(event_title, 'will (.+?) perform') THEN regexp_extract(event_title, 'will (.+?) perform', 1)
             ELSE ''
           END AS subject_raw
    FROM cls
), fx_pair AS (
    -- link match-specific specials to their fixture through the two team names
    SELECT c.condition_id, f.fixture_id AS pair_fixture_id
    FROM cls c
    JOIN seed_team_aliases h ON h.alias = c.pair.home
    JOIN seed_team_aliases a ON a.alias = c.pair.away
    JOIN dim_fixture f ON (f.home_code, f.away_code) IN ((h.team_code, a.team_code), (a.team_code, h.team_code))
    WHERE c.family <> 'match'
)
SELECT s.condition_id,
       CAST(s.market_id AS BIGINT) AS market_id,
       CAST(s.event_id AS BIGINT) AS event_id,
       s.event_slug,
       s.event_title,
       s.market_slug,
       s.question,
       TRUE AS is_world_cup,
       s.family,
       CASE WHEN s.family = 'match' THEN coalesce(nullif(s.fx_suffix, ''), 'main') END AS event_group,
       coalesce(s.sports_market_type_api, 'other') AS market_type,
       coalesce(s.fixture_id, fp.pair_fixture_id) AS fixture_id,
       CASE WHEN a.team_code IS NOT NULL THEN 'team'
            WHEN s.subject_raw = '' THEN 'none'
            WHEN regexp_matches(lower(s.subject_raw), '^(a|b|another|any other|other|another team|another player|any other team|any other player|team [a-z]{1,2}|country [a-z])$')
                 OR regexp_matches(lower(s.subject_raw), '^(another|any other) ') THEN 'other_option'
            WHEN s.family = 'tournament_team' THEN 'other_option'
            WHEN regexp_matches(s.subject_raw, ' vs\.? | & ') THEN 'player_pair'
            WHEN s.family = 'special' AND s.subject_raw <> 'Cristiano Ronaldo' THEN 'person'
            ELSE 'player' END AS subject_type,
       nullif(s.subject_raw, '') AS subject_name,
       -- grouping key: 'Kylian Mbappé' and 'Kylian Mbappe' become one subject
       nullif(lower(strip_accents(s.subject_raw)), '') AS subject_key,
       a.team_code AS subject_team_code,
       s.outcomes,
       -- resolution from Gamma's final outcome prices: 1 | 0 or 0 | 1 = resolved; 0.5 | 0.5 =
       -- settled 50/50 (the 22 shoot-out kick markets of the final, which had no shoot-out,
       -- and one tied head-to-head); anything else = unknown (none in the snapshot)
       CASE s.outcome_prices WHEN '1 | 0' THEN split_part(s.outcomes, ' | ', 1)
                             WHEN '0 | 1' THEN split_part(s.outcomes, ' | ', 2)
                             WHEN '0.5 | 0.5' THEN 'split' END AS winning_outcome,
       CASE s.outcome_prices WHEN '1 | 0' THEN 'resolved' WHEN '0 | 1' THEN 'resolved'
                             WHEN '0.5 | 0.5' THEN 'split_50_50' ELSE 'unknown' END AS resolution_status,
       CASE s.outcome_prices WHEN '1 | 0' THEN 1.0 WHEN '0 | 1' THEN 0.0 WHEN '0.5 | 0.5' THEN 0.5 END AS payout_first,
       CAST(s.market_created_at AS TIMESTAMPTZ) AS created_at,
       CAST(s.market_closed_time AS TIMESTAMPTZ) AS closed_at,
       CAST(s.volume AS DOUBLE) AS gamma_volume,
       -- broad category (decision 13); non-World-Cup markets are added by 14_dim_market_other.sql
       'sports' AS category,
       'soccer' AS sport,
       'market_file' AS category_source,
       FALSE AS counts_as_other,          -- see 15_dim_market_other.sql
       CAST(NULL AS VARCHAR) AS combo_kind,
       CAST(NULL AS INTEGER) AS combo_legs,
       CAST(NULL AS INTEGER) AS combo_wc_legs
FROM subj s
LEFT JOIN fx_pair fp USING (condition_id)
-- team names may carry a FIFA ranking, e.g. 'Egypt (29)'
LEFT JOIN seed_team_aliases a ON a.alias = regexp_replace(s.subject_raw, ' \(\d+\)$', '');
