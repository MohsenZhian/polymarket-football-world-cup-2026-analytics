-- External checks (V10): our trade rows against volume figures published outside this project.
-- Polymarket "volume" = shares traded, counted once per trade; our /activity rows hold both
-- sides of every trade, so volume = sum(size) / 2. Published figures (World Cup Winner, event 30615):
--   2026-06-05  $1.6B           KuCoin       kucoin.com/news/flash/as-of-june-5-2026-polymarket-s-world-cup-winner-contract-hits-1-6-billion-in-trading-volume
--   2026-06-17  $2.54B          Bitcoin.com  news.bitcoin.com/france-quietly-overtakes-spain-as-two-world-cup-prediction-markets-near-3b-in-combined-volume/
--   2026-07-06  $3,996,191,303  24/7 Wall St 247wallst.com/investing/2026/07/07/polymarkets-world-cup-bets-hit-3-9-billion-now-trump-and-zuckerberg-want-a-piece/
--   2026-07-13  $4,213,257,847  Yellow       yellow.com/news/argentina-biggest-world-cup-money-polymarket
--   2026-07-20  $4.3B (final)   ForkLog      forklog.com/en/news/polymarket-traders-lose-over-37m-on-2026-world-cup-outcome
-- The time of day is unknown, so a figure passes if it lies between our running total at the start
-- and at the end of its New York day; half_unit allows for rounding in the article.
-- test: published World Cup Winner volume lies inside our running total on its date (5 sources)
WITH published(as_of_ny, volume, half_unit, source) AS (
    VALUES (DATE '2026-06-05', 1.6e9, 0.05e9, 'KuCoin'),
           (DATE '2026-06-17', 2.54e9, 0.005e9, 'Bitcoin.com'),
           (DATE '2026-07-06', 3996191303, 0.5, '24/7 Wall St'),
           (DATE '2026-07-13', 4213257847, 0.5, 'Yellow'),
           (DATE '2026-07-20', 4.3e9, 0.05e9, 'ForkLog')),
daily AS (
    SELECT t.date_ny, sum(t.size) / 2 AS volume
    FROM fact_wc_trade t JOIN dim_market m USING (condition_id)
    WHERE m.event_id = 30615 GROUP BY 1),
ours AS (
    SELECT p.source, p.volume, p.half_unit,
           coalesce(sum(d.volume) FILTER (WHERE d.date_ny < p.as_of_ny), 0) AS day_start,
           coalesce(sum(d.volume) FILTER (WHERE d.date_ny <= p.as_of_ny), 0) AS day_end
    FROM published p, daily d GROUP BY 1, 2, 3)
SELECT source, volume, day_start, day_end FROM ours
WHERE volume + half_unit < day_start OR volume - half_unit > day_end
-- test: total volume of all 41,611 markets = Polymarket's own Gamma volume within 0.01%
SELECT t.v, m.v FROM (SELECT sum(size) / 2 AS v FROM fact_wc_trade) t, (SELECT sum(gamma_volume) AS v FROM dim_market) m
WHERE abs(t.v / m.v - 1) > 0.0001
