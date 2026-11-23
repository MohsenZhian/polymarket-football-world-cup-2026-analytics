#!/usr/bin/env python3
"""Explain V5 differences: is /traded higher only because of activity after the cutoff?

For the same 1,000-wallet sample as `validate_data.py traded`, takes the wallets
where /traded > distinct markets traded in our history and fetches their
/activity from the cutoff (2026-10-18) until now. If the extra markets are all
post-cutoff, our stored history is complete up to the cutoff.
"""

import os
import sys
import time

import duckdb
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from validate_data import CUTOFF, connect  # noqa: E402

con = connect()
wallets = [r[0] for r in con.execute("SELECT proxyWallet FROM u USING SAMPLE 1000 ROWS (reservoir, 31)").fetchall()]
s = requests.Session()


def get(url, params):
    for attempt in range(6):
        r = s.get(url, params=params, timeout=60)
        if r.status_code == 200:
            return r.json()
        time.sleep(2 ** attempt)
    raise RuntimeError(url)


traded = {w: get("https://data-api.polymarket.com/traded", {"user": w}).get("traded") for w in wallets}
con.execute("CREATE TABLE tr (proxyWallet VARCHAR, traded BIGINT)")
con.executemany("INSERT INTO tr VALUES (?, ?)", list(traded.items()))
rows = con.execute("""
    SELECT tr.proxyWallet, tr.traded, list(DISTINCT h.conditionId) FILTER (WHERE h.type = 'TRADE') AS mk
    FROM tr JOIN wh h ON h.proxyWallet = unhex(substr(tr.proxyWallet, 3))
    GROUP BY 1, 2""").fetchall()
diff = [(w, t, set(m or [])) for w, t, m in rows if t != len(m or [])]
print(f"wallets where /traded differs: {len(diff)}")
explained = 0
for w, t, ours in diff:
    new, offset = set(), 0
    while True:
        page = get("https://data-api.polymarket.com/activity",
                   {"user": w, "start": CUTOFF, "limit": 500, "offset": offset, "type": "TRADE"})
        new |= {x["conditionId"] for x in page if x.get("conditionId")}
        if len(page) < 500 or offset >= 4500:
            break
        offset += 500
    after = len(new - ours)
    ok = len(ours) + after == t
    explained += ok
    print(f"{w} traded={t} ours={len(ours)} new_markets_after_cutoff={after} explained={ok}")
print(f"explained by post-cutoff trading: {explained}/{len(diff)}")
