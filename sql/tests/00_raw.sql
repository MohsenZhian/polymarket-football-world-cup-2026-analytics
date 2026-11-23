-- test: raw_activity = main download (784,524,533) + 4-hour top-up (241,761)
SELECT count(*) FROM raw_activity HAVING count(*) <> 784524533 + 241761
-- test: nothing after 2026-10-18 00:00 New York time (03:59:59 UTC)
SELECT max("timestamp") FROM raw_activity HAVING max("timestamp") > 1792295999
