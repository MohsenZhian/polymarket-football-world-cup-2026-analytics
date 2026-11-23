#!/usr/bin/env python3
"""Measure trade-fetch cost for a stratified sample of markets.

Input: CSV with columns tier, event_id, market_id, condition_id, market_slug,
volume, market_created_at (one row per market).

For each market, fetches all /trades rows (takerOnly=false) with the same
recursive time-window splitting as fetch_polymarket_event_parquet.py, writes
them incrementally to Parquet, and records request/row/wallet/size metrics.

Outputs under --out:
    trades/<condition_id>.parquet
    wallets/<condition_id>.parquet
    probe_metrics.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import pyarrow as pa
import pyarrow.parquet as pq
import requests

DATA_TRADES_URL = "https://data-api.polymarket.com/trades"
PAGE_SIZE = 1_000
OFFSET_BUDGET = 10_000
REQUEST_TIMEOUT_SECONDS = 60
MAX_RETRIES = 6
REQUEST_PAUSE_SECONDS = 0.12

SCHEMA = pa.schema([
    ("proxyWallet", pa.string()),
    ("side", pa.string()),
    ("asset", pa.string()),
    ("conditionId", pa.string()),
    ("size", pa.float64()),
    ("price", pa.float64()),
    ("timestamp", pa.int64()),
    ("title", pa.string()),
    ("slug", pa.string()),
    ("eventSlug", pa.string()),
    ("outcome", pa.string()),
    ("outcomeIndex", pa.int64()),
    ("name", pa.string()),
    ("pseudonym", pa.string()),
    ("transactionHash", pa.string()),
    ("fingerprint", pa.string()),
])

FP_KEYS = ("transactionHash", "proxyWallet", "conditionId", "asset", "side",
           "size", "price", "timestamp", "outcomeIndex")


class Counters:
    def __init__(self) -> None:
        self.requests = 0
        self.wasted_requests = 0
        self.splits = 0
        self.retries = 0


def request_json(session: requests.Session, params: Dict[str, Any], c: Counters) -> Any:
    last_error: Optional[BaseException] = None
    for attempt in range(MAX_RETRIES):
        try:
            c.requests += 1
            r = session.get(DATA_TRADES_URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
            if r.status_code == 429 or r.status_code >= 500:
                c.retries += 1
                time.sleep(min(30.0, 1.5 * (2 ** attempt)))
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            c.retries += 1
            time.sleep(min(30.0, 1.5 * (2 ** attempt)))
    raise RuntimeError(f"/trades failed after {MAX_RETRIES} attempts: {last_error}")


def iter_windows(session: requests.Session, cid: str, start: int, end: int,
                 c: Counters) -> Iterator[List[Dict[str, Any]]]:
    rows: List[Dict[str, Any]] = []
    offset = 0
    pages = 0
    while offset < OFFSET_BUDGET:
        page = request_json(session, {
            "market": cid, "takerOnly": "false", "start": start, "end": end,
            "limit": PAGE_SIZE, "offset": offset,
        }, c)
        pages += 1
        if not isinstance(page, list):
            raise RuntimeError(f"Unexpected response type {type(page).__name__}")
        rows.extend(x for x in page if isinstance(x, dict))
        if len(page) < PAGE_SIZE:
            if rows:
                yield rows
            return
        offset += len(page)
        time.sleep(REQUEST_PAUSE_SECONDS)
    if start >= end:
        raise RuntimeError(f">10,000 rows in one second for {cid} at {start}")
    c.splits += 1
    c.wasted_requests += pages
    mid = (start + end) // 2
    yield from iter_windows(session, cid, start, mid, c)
    yield from iter_windows(session, cid, mid + 1, end, c)


def to_float(v: Any) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def to_int(v: Any) -> Optional[int]:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def normalize(t: Dict[str, Any]) -> Dict[str, Any]:
    fp = hashlib.sha256(json.dumps([t.get(k) for k in FP_KEYS], separators=(",", ":")).encode()).hexdigest()
    return {
        "proxyWallet": (t.get("proxyWallet") or "").lower() or None,
        "side": t.get("side"),
        "asset": t.get("asset"),
        "conditionId": t.get("conditionId"),
        "size": to_float(t.get("size")),
        "price": to_float(t.get("price")),
        "timestamp": to_int(t.get("timestamp")),
        "title": t.get("title"),
        "slug": t.get("slug"),
        "eventSlug": t.get("eventSlug"),
        "outcome": t.get("outcome"),
        "outcomeIndex": to_int(t.get("outcomeIndex")),
        "name": t.get("name"),
        "pseudonym": t.get("pseudonym"),
        "transactionHash": t.get("transactionHash"),
        "fingerprint": fp,
    }


def parse_iso(s: str) -> Optional[int]:
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except (AttributeError, ValueError):
        return None


def probe_market(session: requests.Session, m: Dict[str, str], out: Path, end: int) -> Dict[str, Any]:
    cid = m["condition_id"]
    created = parse_iso(m.get("market_created_at", ""))
    start = max(1, created - 86_400) if created else 1
    trade_path = out / "trades" / f"{cid}.parquet"
    c = Counters()
    wallets: set = set()
    fps: set = set()
    rows_total = 0
    dup_rows = 0
    min_ts: Optional[int] = None
    max_ts: Optional[int] = None
    t0 = time.perf_counter()
    writer: Optional[pq.ParquetWriter] = None
    try:
        for window in iter_windows(session, cid, start, end, c):
            norm = [normalize(t) for t in window]
            for r in norm:
                if r["fingerprint"] in fps:
                    dup_rows += 1
                fps.add(r["fingerprint"])
                if r["proxyWallet"]:
                    wallets.add(r["proxyWallet"])
                ts = r["timestamp"]
                if ts is not None:
                    min_ts = ts if min_ts is None else min(min_ts, ts)
                    max_ts = ts if max_ts is None else max(max_ts, ts)
            if writer is None:
                writer = pq.ParquetWriter(trade_path, SCHEMA, compression="zstd")
            writer.write_table(pa.Table.from_pylist(norm, schema=SCHEMA))
            rows_total += len(norm)
    finally:
        if writer is not None:
            writer.close()
    elapsed = time.perf_counter() - t0
    pq.write_table(pa.table({"proxyWallet": sorted(wallets)}),
                   out / "wallets" / f"{cid}.parquet", compression="zstd")
    return {
        "tier": m["tier"],
        "event_id": m["event_id"],
        "condition_id": cid,
        "market_slug": m["market_slug"],
        "sports_market_type_api": m.get("sports_market_type_api", ""),
        "volume": float(m["volume"]),
        "rows": rows_total,
        "exact_dup_rows": dup_rows,
        "unique_wallets": len(wallets),
        "requests": c.requests,
        "wasted_requests": c.wasted_requests,
        "splits": c.splits,
        "retries": c.retries,
        "elapsed_s": round(elapsed, 2),
        "parquet_bytes": trade_path.stat().st_size if trade_path.exists() else 0,
        "min_ts": min_ts,
        "max_ts": max_ts,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--markets", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    (out / "trades").mkdir(parents=True, exist_ok=True)
    (out / "wallets").mkdir(parents=True, exist_ok=True)
    markets = list(csv.DictReader(open(args.markets)))
    end = int(time.time())
    metrics_path = out / "probe_metrics.csv"
    done = set()
    if metrics_path.exists():
        done = {r["condition_id"] for r in csv.DictReader(open(metrics_path))}
    session = requests.Session()
    session.headers["User-Agent"] = "world-cup-retention-research/0.1"
    print(f"snapshot_end={end} ({datetime.fromtimestamp(end, tz=timezone.utc).isoformat()})", flush=True)
    for i, m in enumerate(markets, 1):
        if m["condition_id"] in done:
            continue
        res = probe_market(session, m, out, end)
        new_file = not metrics_path.exists()
        with open(metrics_path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(res))
            if new_file:
                w.writeheader()
            w.writerow(res)
        print(f"[{i}/{len(markets)}] {res['tier']} {res['market_slug'][:50]} rows={res['rows']} "
              f"wallets={res['unique_wallets']} req={res['requests']} wasted={res['wasted_requests']} "
              f"t={res['elapsed_s']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
