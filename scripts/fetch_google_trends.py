#!/usr/bin/env python3
"""Fetch Google Trends search interest for "Polymarket" (and "World Cup" for scale).

Google Trends has no official API; this uses the pytrends library (pip install pytrends).
Values are Google's 0-100 index, scaled separately in every request (100 = the peak
of that request), so series from different requests are not on one scale.

Requests:
  weekly_world.csv / weekly_us.csv     "Polymarket", weekly, 2025-07-01 .. 2026-10-17
  daily_world.csv / daily_us.csv       "Polymarket", daily, 2026-05-01 .. 2026-10-17
                                       (Google returns daily values for windows under ~9 months)
  daily_world_vs_world_cup.csv         "Polymarket" and "World Cup" on one scale, daily, same window

Output: data/google_trends/*.csv plus fetched_at.txt (the values change slightly between
fetches, so the fetch time is part of the data).

On 2026-10-25 the daily US request came back identical to the worldwide one (the weekly
US series differs), so outputs of different requests are now compared and an identical
pair stops the run. Google answers HTTP 429 after a few requests; wait and rerun.

Usage: python scripts/fetch_google_trends.py [name ...]   (a venv with pytrends and pandas)
"""

from __future__ import annotations

import hashlib
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from pytrends.request import TrendReq

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
OUT = ROOT / "data" / "google_trends"

REQUESTS = [
    ("weekly_world", ["Polymarket"], "2025-07-01 2026-10-17", ""),
    ("weekly_us", ["Polymarket"], "2025-07-01 2026-10-17", "US"),
    ("daily_world", ["Polymarket"], "2026-05-01 2026-10-17", ""),
    ("daily_us", ["Polymarket"], "2026-05-01 2026-10-17", "US"),
    ("daily_world_vs_world_cup", ["Polymarket", "World Cup"], "2026-05-01 2026-10-17", ""),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    for name, terms, timeframe, geo in REQUESTS:
        if only and name not in only:
            continue
        trends = TrendReq(hl="en-US", tz=0, timeout=(10, 30))   # fresh session per request
        for attempt in range(5):
            try:
                trends.build_payload(terms, timeframe=timeframe, geo=geo)
                df = trends.interest_over_time()
                break
            except Exception as e:  # pytrends raises on HTTP 429 and similar
                print(f"{name}: {type(e).__name__}, retrying", flush=True)
                time.sleep(30 * (attempt + 1))
        else:
            raise RuntimeError(f"{name}: gave up")
        df.to_csv(OUT / f"{name}.csv")
        print(f"{name}: {len(df)} rows", flush=True)
        time.sleep(5)
    digests: dict[str, str] = {}
    for f in sorted(OUT.glob("*.csv")):
        d = hashlib.md5(f.read_bytes()).hexdigest()
        if d in digests:
            raise RuntimeError(f"{f.name} is identical to {digests[d]}: refetch it later")
        digests[d] = f.name
    with (OUT / "fetched_at.txt").open("a") as f:
        f.write(f"{datetime.now(timezone.utc).isoformat()} {' '.join(sorted(only)) or 'all'}\n")


if __name__ == "__main__":
    main()
