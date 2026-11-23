#!/usr/bin/env python3
"""Fetch the legs of every combo (parlay) market traded by the wallet universe.

In /activity a combo trade has isCombo = true and no slug or event: the markets
inside the combo (its legs) are not visible. Data API /v1/activity/combos returns
a user's combo lifecycle events (Split, Merge, Redeem, ...) with the legs of each
combo (leg condition ID, outcome, market slug and title).

Input:  the analysis database (raw_activity only, so it can run before the model is
        built): every (wallet, combo) pair of an isCombo TRADE. Run order:
        build_db.py --bootstrap, fetch_event_tags.py, this script, build_db.py.
Output: data/combo_legs/events.jsonl   one line per combo event (appended; resumable)
        data/combo_legs/stage1_done.txt wallets whose full combo history is fetched
        data/combo_legs/combo_legs.parquet   one row per combo and leg
        data/combo_legs/combo_events.parquet one row per combo event (no legs)

Stage 1: every wallet with at most STAGE1_MAX combos: full combo history (cursor
         pagination). Wallets with more (market makers quoting thousands of combos)
         are left to stage 2. The first run (2026-10-24) skipped market-maker wallets
         by their label instead; the output is the same set of legs.
Stage 2: combos still without legs: for each, one wallet that traded it (the wallet
         covering most missing combos first), filtered by market_id in chunks.

Usage (on the server, from the project root):
    .venv/bin/python scripts/fetch_combo_legs.py [--workers 16] [--max-rps 30]
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import duckdb
import requests

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
DB = ROOT / "data" / "analysis" / "world_cup.duckdb"
OUT = ROOT / "data" / "combo_legs"
EVENTS = OUT / "events.jsonl"
DONE1 = OUT / "stage1_done.txt"
URL = "https://data-api.polymarket.com/v1/activity/combos"
STAGE1_MAX = 300
CHUNK = 40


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


def get(params: dict, limiter: RateLimiter, session: requests.Session) -> dict:
    for attempt in range(10):
        limiter.wait()
        try:
            r = session.get(URL, params=params, timeout=60)
            if r.status_code == 200:
                return r.json()
            # 403 came back once in stage 2 and cleared by itself (a temporary block)
            if r.status_code not in (403, 429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        except requests.RequestException:
            pass
        time.sleep(min(120, 2 ** attempt))
    raise RuntimeError(f"gave up: {params}")


def fetch_all(user: str, combo_ids: list[str] | None, limiter: RateLimiter, session: requests.Session) -> list[dict]:
    params = {"user": user, "limit": 500}
    if combo_ids:
        params["market_id"] = ",".join(combo_ids)
    rows = []
    while True:
        d = get(params, limiter, session)
        for a in d.get("activity") or []:
            rows.append({
                "user": user,
                "combo_condition_id": a.get("combo_condition_id"),
                "type": a.get("side"),
                "amount_usdc": a.get("amount_usdc"),
                "payout_usdc": a.get("payout_usdc"),
                "timestamp": a.get("timestamp"),
                "tx_hash": a.get("tx_hash"),
                "log_index": a.get("log_index"),
                "legs": [{
                    "leg_index": l.get("leg_index"),
                    "leg_condition_id": l.get("leg_condition_id"),
                    "leg_outcome_index": l.get("leg_outcome_index"),
                    "leg_outcome_label": l.get("leg_outcome_label"),
                    "leg_status": l.get("leg_status"),
                    "slug": (l.get("market") or {}).get("slug"),
                    "title": (l.get("market") or {}).get("title"),
                } for l in a.get("legs") or []],
            })
        cursor = (d.get("pagination") or {}).get("next_cursor")
        if not cursor or not (d.get("pagination") or {}).get("has_more"):
            return rows
        params["cursor"] = cursor


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--max-rps", type=float, default=30)
    ap.add_argument('--db', type=Path, default=DB.with_name('world_cup.bootstrap.duckdb'),
                    help='base database made by build_db.py --bootstrap')
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    db = duckdb.connect(str(a.db), read_only=True)
    pairs = db.execute("""
        SELECT DISTINCT '0x' || lower(hex(proxyWallet)) AS addr, conditionId AS combo
        FROM raw_activity
        WHERE type = 'TRADE' AND isCombo""").fetchall()
    db.close()
    by_wallet: dict[str, set[str]] = defaultdict(set)
    for addr, combo in pairs:
        by_wallet[addr].add(combo)
    all_combos = {c for cs in by_wallet.values() for c in cs}
    print(f"pairs {len(pairs):,}  wallets {len(by_wallet):,}  combos {len(all_combos):,}", flush=True)

    covered: set[str] = set()
    if EVENTS.exists():
        with EVENTS.open() as f:
            covered = {json.loads(line)["combo_condition_id"] for line in f}
    done1 = set(DONE1.read_text().split()) if DONE1.exists() else set()

    limiter = RateLimiter(a.max_rps)
    session = requests.Session()
    lock = threading.Lock()

    def save(rows: list[dict], out, done_wallet: str | None = None) -> None:
        with lock:
            out.write("".join(json.dumps(r) + "\n" for r in rows))
            covered.update(r["combo_condition_id"] for r in rows)
            if done_wallet:
                with DONE1.open("a") as d:
                    d.write(done_wallet + "\n")

    # Stage 1: wallets with few combos, full history
    stage1 = [w for w, cs in by_wallet.items() if len(cs) <= STAGE1_MAX and w not in done1]
    print(f"stage 1: {len(stage1):,} wallets", flush=True)
    t0 = time.time()
    with EVENTS.open("a") as out, ThreadPoolExecutor(a.workers) as pool:
        futs = {pool.submit(fetch_all, w, None, limiter, session): w for w in stage1}
        for n, fut in enumerate(as_completed(futs), 1):
            save(fut.result(), out, futs[fut])
            if n % 2000 == 0 or n == len(futs):
                out.flush()
                print(f"  {n:,}/{len(futs):,} wallets  combos covered {len(covered & all_combos):,}/{len(all_combos):,}  {time.time() - t0:.0f}s", flush=True)

    # Stage 2: missing combos, filtered by market_id, greedy by wallet
    missing = all_combos - covered
    print(f"stage 2: {len(missing):,} combos missing", flush=True)
    tasks = []
    for w in sorted(by_wallet, key=lambda x: len(by_wallet[x] & missing), reverse=True):
        cs = sorted(by_wallet[w] & missing)
        if not cs:
            continue
        tasks += [(w, cs[i:i + CHUNK]) for i in range(0, len(cs), CHUNK)]
        missing -= set(cs)
    print(f"  {len(tasks):,} requests", flush=True)
    with EVENTS.open("a") as out, ThreadPoolExecutor(a.workers) as pool:
        futs = [pool.submit(fetch_all, w, cs, limiter, session) for w, cs in tasks]
        for n, fut in enumerate(as_completed(futs), 1):
            save(fut.result(), out)
            if n % 2000 == 0 or n == len(futs):
                out.flush()
                print(f"  {n:,}/{len(futs):,}  combos covered {len(covered & all_combos):,}/{len(all_combos):,}  {time.time() - t0:.0f}s", flush=True)

    con = duckdb.connect()
    con.execute(f"CREATE TABLE ev AS SELECT * FROM read_json('{EVENTS}', format = 'newline_delimited', maximum_object_size = 100000000)")
    con.execute(f"""COPY (SELECT DISTINCT ON (combo_condition_id, l.leg_index) combo_condition_id, l.*
                         FROM (SELECT combo_condition_id, unnest(legs) AS l FROM ev))
                   TO '{OUT / 'combo_legs.parquet'}' (FORMAT parquet, COMPRESSION zstd)""")
    con.execute(f"""COPY (SELECT DISTINCT user, combo_condition_id, type, amount_usdc, payout_usdc, timestamp, tx_hash, log_index FROM ev)
                   TO '{OUT / 'combo_events.parquet'}' (FORMAT parquet, COMPRESSION zstd)""")
    n = con.execute(f"SELECT count(DISTINCT combo_condition_id) FROM '{OUT / 'combo_legs.parquet'}'").fetchone()[0]
    print(f"combos with legs: {n:,} of {len(all_combos):,} traded", flush=True)


if __name__ == "__main__":
    main()
