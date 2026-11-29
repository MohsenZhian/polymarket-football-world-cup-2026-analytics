-- What the wallets that came back traded in the return window, by kind of market.
-- Behind the 49% in the README ("Who stayed") and the note on slide 5; output:
-- data/sample/v2/returners_by_category.csv. Not part of the build; reads stg_activity.
--
-- Groups: the regular wallets of the tournament period that came back (returned), split into
-- new wallets (the 13,008 of the headline), dormant (no trade for 91 days or more before their
-- first World Cup trade) and active existing wallets. Window: trades on New York dates
-- 2026-08-19 .. 2026-10-17 in markets outside the World Cup (dim_market.counts_as_other).
-- soccer = any trade in a sports market whose sport is soccer (club and other football).
WITH last_before AS (
    SELECT d.wallet_id, max(d.date_ny) AS last_d
    FROM fact_wallet_day d JOIN dim_wallet x USING (wallet_id)
    WHERE d.date_ny < x.first_wc_date_ny AND d.trades_wc + d.trades_other + d.trades_combo_excluded > 0
    GROUP BY 1
), h AS (
    SELECT v.wallet_id,
           CASE WHEN v.tenure = 'new' THEN 'new'
                WHEN v.first_wc_date_ny - lb.last_d >= 91 THEN 'dormant' ELSE 'active_existing' END AS grp
    FROM v_wallet_v2 v LEFT JOIN last_before lb USING (wallet_id)
    WHERE v.in_v2_population AND v.entry_period = 'tournament' AND v.wallet_type = 'normal' AND v.returned
), mk AS (
    SELECT condition_id, category, CASE WHEN category = 'sports' THEN coalesce(sport, 'other') ELSE category END AS k
    FROM dim_market WHERE counts_as_other
), w AS (
    SELECT h.wallet_id, h.grp,
           bool_or(mk.category = 'sports') AS sports, bool_or(mk.k = 'soccer') AS soccer,
           bool_or(mk.category = 'crypto') AS crypto, bool_or(mk.category = 'combo') AS combo,
           bool_or(mk.category = 'esports') AS esports, bool_or(mk.category = 'politics') AS politics,
           bool_or(mk.category = 'economy_finance') AS economy_finance, bool_or(mk.category = 'geopolitics') AS geopolitics,
           bool_or(mk.category NOT IN ('sports', 'crypto', 'combo', 'esports', 'politics', 'economy_finance', 'geopolitics')) AS other_cat,
           count(*) AS trades, count(DISTINCT a.date_ny) AS dates
    FROM h JOIN stg_activity a USING (wallet_id) JOIN mk USING (condition_id)
    WHERE a.type = 'TRADE' AND a.date_ny BETWEEN DATE '2026-08-19' AND DATE '2026-10-17'
    GROUP BY 1, 2
)
SELECT w.grp, n.n_ret, count(*) AS n_seen,
       avg(sports::int) AS sports, avg(soccer::int) AS soccer, avg(crypto::int) AS crypto, avg(combo::int) AS combo,
       avg(esports::int) AS esports, avg(politics::int) AS politics, avg(economy_finance::int) AS economy_finance,
       avg(geopolitics::int) AS geopolitics, avg(other_cat::int) AS other_cat,
       median(trades) AS med_trades, median(dates) AS med_dates, avg((dates >= 3)::int) AS dates3
FROM w JOIN (SELECT grp, count(*) AS n_ret FROM h GROUP BY 1) n USING (grp)
GROUP BY ALL ORDER BY 1;
