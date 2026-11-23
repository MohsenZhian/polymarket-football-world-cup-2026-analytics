-- test: dim_team has 48 teams
SELECT count(*) FROM dim_team HAVING count(*) <> 48
-- test: every team has a group and plays 3+ matches
SELECT * FROM dim_team WHERE group_letter IS NULL OR fixtures < 3
-- test: 12 groups of 4 teams
SELECT group_letter, count(*) FROM dim_team GROUP BY 1 HAVING count(*) <> 4
UNION ALL SELECT 'groups', count(DISTINCT group_letter) FROM dim_team HAVING count(DISTINCT group_letter) <> 12
-- test: 104 fixtures, unique id
SELECT count(*), count(DISTINCT fixture_id) FROM dim_fixture HAVING count(*) <> 104 OR count(DISTINCT fixture_id) <> 104
-- test: matches per stage follow the 2026 format (72/16/8/4/2/1/1)
SELECT stage, count(*) FROM dim_fixture GROUP BY 1
HAVING count(*) <> CASE stage WHEN 'group' THEN 72 WHEN 'round_of_32' THEN 16 WHEN 'round_of_16' THEN 8
                              WHEN 'quarter_final' THEN 4 WHEN 'semi_final' THEN 2 ELSE 1 END
-- test: slug date equals the New York date of kickoff
SELECT fixture_id, date_ny, kickoff_ny FROM dim_fixture WHERE CAST(kickoff_ny AS DATE) <> date_ny
-- test: both teams of every fixture exist in dim_team
SELECT f.fixture_id FROM dim_fixture f
LEFT JOIN dim_team h ON h.team_code = f.home_code LEFT JOIN dim_team a ON a.team_code = f.away_code
WHERE h.team_code IS NULL OR a.team_code IS NULL
-- test: group-stage matches are between teams of the same group
SELECT f.fixture_id FROM dim_fixture f
JOIN dim_team h ON h.team_code = f.home_code JOIN dim_team a ON a.team_code = f.away_code
WHERE f.stage = 'group' AND h.group_letter <> a.group_letter
-- test: each team plays exactly 3 group matches
SELECT team_code, count(*) FROM (SELECT home_code AS team_code FROM dim_fixture WHERE stage = 'group'
                                 UNION ALL SELECT away_code FROM dim_fixture WHERE stage = 'group')
GROUP BY 1 HAVING count(*) <> 3
-- test: dim_date covers 2020-10-01..2026-10-17 without gaps
SELECT count(*), min(date_ny), max(date_ny) FROM dim_date
HAVING count(*) <> (DATE '2026-10-17' - DATE '2020-10-01' + 1) OR max(date_ny) <> DATE '2026-10-17'
-- test: 39 tournament days, 90 post-final days, 104 matches in the calendar
SELECT sum(is_tournament::int), sum(is_post_final_window::int), sum(n_matches) FROM dim_date
HAVING sum(is_tournament::int) <> 39 OR sum(is_post_final_window::int) <> 90 OR sum(n_matches) <> 104
