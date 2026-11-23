#!/usr/bin/env python3
"""Fetch Polymarket's own tags for every non-World-Cup event traded by the wallet universe.

Input:  the analysis database, built up to 13_dim_market.sql: every event slug of a
        non-World-Cup TRADE in raw_activity. Run order: build_db.py --bootstrap, this
        script, then build_db.py (15_dim_market_other.sql reads the output).
Output: data/gamma_events/event_tags.jsonl  (one line per event, appended, so a
        stopped run resumes where it left off)
        data/gamma_events/event_tags.parquet (written at the end)

Gamma /events accepts up to 100 `slug` parameters per request (200 fails), and
rejects URLs that are too long (HTTP 414), so batches also stop at MAX_URL_CHARS.
Events that Gamma does not return are written with "found": false, so they can be
counted and classified by slug rules instead.

Usage (on the server, from the project root):
    .venv/bin/python scripts/fetch_event_tags.py [--workers 8] [--max-rps 15]
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import duckdb
import requests

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
DB = ROOT / "data" / "analysis" / "world_cup.duckdb"
OUT_DIR = ROOT / "data" / "gamma_events"
JSONL = OUT_DIR / "event_tags.jsonl"
PARQUET = OUT_DIR / "event_tags.parquet"
URL = "https://gamma-api.polymarket.com/events"
BATCH = 100
MAX_URL_CHARS = 6000


class RateLimiter:
    def __init__(self, rps: float) -> None:
        self.interval = 1.0 / rps
        self.next = time.monotonic()
        self.lock = threading.Lock()

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            delay = self.next - now
            self.next = max(now, self.next) + self.interval
        if delay > 0:
            time.sleep(delay)


def fetch(slugs: list[str], limiter: RateLimiter, session: requests.Session) -> list[dict]:
    params = [("slug", s) for s in slugs] + [("limit", len(slugs))]
    for attempt in range(8):
        limiter.wait()
        try:
            r = session.get(URL, params=params, timeout=60)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list):
                    break
            elif r.status_code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        except requests.RequestException:
            pass
        time.sleep(min(60, 2 ** attempt))
    else:
        raise RuntimeError(f"gave up on batch starting {slugs[0]}")
    found = {}
    for e in data:
        found[e["slug"]] = {
            "event_slug": e["slug"],
            "found": True,
            "event_id": int(e["id"]),
            "title": e.get("title"),
            "tags": [t.get("slug") for t in e.get("tags") or []],
            "tag_labels": [t.get("label") for t in e.get("tags") or []],
            "series_slug": (e.get("series") or [{}])[0].get("slug") if e.get("series") else None,
            "n_markets": len(e.get("markets") or []),
            "start_date": e.get("startDate"),
            "end_date": e.get("endDate"),
        }
    return [found.get(s, {"event_slug": s, "found": False}) for s in slugs]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-rps", type=float, default=15)
    ap.add_argument('--db', type=Path, default=DB.with_name('world_cup.bootstrap.duckdb'),
                    help='base database made by build_db.py --bootstrap')
    a = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    db = duckdb.connect(str(a.db), read_only=True)
    db.execute("SET TimeZone = 'UTC'")
    slugs = [r[0] for r in db.execute("""
        SELECT DISTINCT eventSlug FROM raw_activity
        WHERE type = 'TRADE' AND eventSlug IS NOT NULL AND eventSlug <> ''
          AND conditionId NOT IN (SELECT condition_id FROM dim_market WHERE is_world_cup)
        ORDER BY 1""").fetchall()]
    db.close()
    done = set()
    if JSONL.exists():
        with JSONL.open() as f:
            done = {json.loads(line)["event_slug"] for line in f}
    todo = [s for s in slugs if s not in done]
    print(f"events: {len(slugs):,}  already done: {len(done):,}  to fetch: {len(todo):,}", flush=True)

    limiter = RateLimiter(a.max_rps)
    session = requests.Session()
    lock = threading.Lock()
    batches, cur, size = [], [], 0
    for s in todo:
        if cur and (len(cur) == BATCH or size + len(s) + 6 > MAX_URL_CHARS):
            batches.append(cur)
            cur, size = [], 0
        cur.append(s)
        size += len(s) + 6
    if cur:
        batches.append(cur)
    t0 = time.time()
    with JSONL.open("a") as out, ThreadPoolExecutor(a.workers) as pool:
        futures = [pool.submit(fetch, b, limiter, session) for b in batches]
        for n, fut in enumerate(as_completed(futures), 1):
            rows = fut.result()
            with lock:
                out.write("".join(json.dumps(r) + "\n" for r in rows))
            if n % 200 == 0 or n == len(batches):
                out.flush()
                print(f"{n:,}/{len(batches):,} batches  {time.time() - t0:.0f}s", flush=True)

    con = duckdb.connect()
    con.execute(f"""COPY (SELECT DISTINCT ON (event_slug) * FROM read_json('{JSONL}', format = 'newline_delimited',
                     columns = {{event_slug: 'VARCHAR', found: 'BOOLEAN', event_id: 'BIGINT', title: 'VARCHAR',
                                 tags: 'VARCHAR[]', tag_labels: 'VARCHAR[]', series_slug: 'VARCHAR', n_markets: 'INTEGER',
                                 start_date: 'VARCHAR', end_date: 'VARCHAR'}}))
                   TO '{PARQUET}' (FORMAT parquet, COMPRESSION zstd)""")
    print(con.sql(f"SELECT count(*) events, count(*) FILTER (WHERE found) found, "
                  f"count(*) FILTER (WHERE found AND len(tags) = 0) no_tags FROM '{PARQUET}'"), flush=True)


if __name__ == "__main__":
    main()
