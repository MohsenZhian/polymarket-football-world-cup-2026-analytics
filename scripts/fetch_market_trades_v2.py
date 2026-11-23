#!/usr/bin/env python3
"""Download every trade (maker and taker) of every target World Cup market.

Endpoint: Polymarket Data API `/v2/trades` with cursor pagination
(`condition=<conditionId>`, `taker_only=false`, `limit=1000`).
Why v2 and not legacy `/trades` (checked 2026-10-20):
- legacy `/trades` stops at offset 10,000, so big markets need time-window
  splitting and many wasted requests;
- v2 uses a keyset cursor (timestamp + sequence), has no offset cap, and gave
  exactly the same row counts as legacy `/trades?takerOnly=false`
  (103,751 rows for fifwc-bra-mar-2026-06-13-bra with 104 requests instead of 328);
- v2 has no time filter (start/end are silently ignored), so each market is
  read as one cursor chain and markets run in parallel. The largest markets
  start first because they are the critical path.
- v2 silently ignores unknown query parameters: a typo in `taker_only` would
  quietly return taker rows only. Row counts are therefore checked against
  known answers in the test run.

Rows after the fixed data cutoff (2026-10-18 00:00 UTC) are dropped and counted.
No row is deduplicated: identical rows are real separate fills
(docs/PROJECT_STATE.md, finding 1).

Output under --out (default $WORLD_CUP_ROOT/data/market_trades):
    markets/<conditionId>.parquet   one file per market with at least one row
    manifest.csv                    one line per finished market (resume key)
    failures.csv                    markets that failed (re-run to retry)
    run_<utc>.json                  run settings and totals

Usage (on the VPS, from ~/world_cup):
    .venv/bin/python scripts/fetch_market_trades_v2.py --only <cid>,<cid>   # test
    .venv/bin/python scripts/fetch_market_trades_v2.py                      # all markets
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pyarrow as pa
import pyarrow.parquet as pq
import requests

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
MARKET_FILE = ROOT / "market_universe" / "worldcup_market_candidates.orginal_cleaned.xlsx"

URL = "https://data-api.polymarket.com/v2/trades"
PAGE_SIZE = 1_000  # v2 maximum
CUTOFF_EPOCH = int(datetime(2026, 10, 18, tzinfo=timezone.utc).timestamp())
REQUEST_TIMEOUT_SECONDS = 60
MAX_RETRIES = 7
MAX_DISK_USE = 0.85  # stop starting new markets above this disk usage

SCHEMA = pa.schema([
    ("conditionId", pa.string()),
    ("proxyWallet", pa.string()),
    ("side", pa.string()),
    ("asset", pa.string()),
    ("outcome", pa.string()),
    ("outcomeIndex", pa.int64()),
    ("size", pa.float64()),
    ("price", pa.float64()),
    ("timestamp", pa.int64()),
    ("transactionHash", pa.string()),
    ("slug", pa.string()),
    ("eventSlug", pa.string()),
    ("api_order", pa.int64()),  # position in the API's cursor order within the market
])

MANIFEST_FIELDS = [
    "conditionId", "market_slug", "volume", "rows", "rows_after_cutoff_dropped",
    "unique_wallets", "min_ts", "max_ts", "wrong_condition_rows", "requests",
    "retries", "http_429", "elapsed_s", "parquet_bytes", "finished_at_utc",
]


class RateLimiter:
    def __init__(self, max_rps: float) -> None:
        self.interval = 1.0 / max_rps
        self.lock = threading.Lock()
        self.next_allowed = 0.0

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            if now < self.next_allowed:
                delay = self.next_allowed - now
                self.next_allowed += self.interval
            else:
                delay = 0.0
                self.next_allowed = now + self.interval
        if delay > 0:
            time.sleep(delay)


_local = threading.local()


def session() -> requests.Session:
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
        _local.s.headers["User-Agent"] = "world-cup-retention-research/0.2"
    return _local.s


def get_page(limiter: RateLimiter, params: Dict[str, Any], c: Dict[str, int]) -> Dict[str, Any]:
    last: Optional[BaseException] = None
    for attempt in range(MAX_RETRIES):
        limiter.wait()
        c["requests"] += 1
        try:
            r = session().get(URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
            if r.status_code == 429 or r.status_code >= 500:
                c["retries"] += 1
                c["http_429"] += r.status_code == 429
                time.sleep(min(30.0, 2 ** attempt))
                continue
            if r.status_code == 400:
                raise RuntimeError(f"HTTP 400: {r.text[:300]}")
            r.raise_for_status()
            j = r.json()
            if not isinstance(j, dict) or not isinstance(j.get("data"), list):
                raise ValueError("unexpected /v2/trades response shape")
            return j
        except (requests.RequestException, ValueError) as exc:
            last = exc
            c["retries"] += 1
            time.sleep(min(30.0, 2 ** attempt))
    raise RuntimeError(f"/v2/trades failed after {MAX_RETRIES} attempts: {last}")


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


def fetch_market(m: Dict[str, Any], out: Path, limiter: RateLimiter) -> Dict[str, Any]:
    cid = m["conditionId"]
    c = {"requests": 0, "retries": 0, "http_429": 0}
    t0 = time.perf_counter()
    final = out / "markets" / f"{cid}.parquet"
    tmp = out / "markets" / f"{cid}.partial"
    writer: Optional[pq.ParquetWriter] = None
    rows = dropped = wrong = 0
    wallets: set = set()
    min_ts = max_ts = None
    cursor: Optional[str] = None
    seen_cursors: set = set()
    try:
        while True:
            params: Dict[str, Any] = {"condition": cid, "taker_only": "false", "limit": PAGE_SIZE}
            if cursor:
                params["cursor"] = cursor
            j = get_page(limiter, params, c)
            batch: List[Dict[str, Any]] = []
            for x in j["data"]:
                ts = to_int(x.get("timestamp"))
                if ts is not None and ts >= CUTOFF_EPOCH:
                    dropped += 1
                    continue
                if x.get("condition_id") != cid:
                    wrong += 1
                w = (x.get("proxy_wallet") or "").lower() or None
                batch.append({
                    "conditionId": x.get("condition_id"),
                    "proxyWallet": w,
                    "side": x.get("side"),
                    "asset": x.get("token_id"),
                    "outcome": x.get("outcome"),
                    "outcomeIndex": to_int(x.get("outcome_index")),
                    "size": to_float(x.get("size")),
                    "price": to_float(x.get("price")),
                    "timestamp": ts,
                    "transactionHash": x.get("transaction_hash"),
                    "slug": x.get("slug"),
                    "eventSlug": x.get("event_slug"),
                    "api_order": rows + len(batch),
                })
                if w:
                    wallets.add(w)
                if ts is not None:
                    min_ts = ts if min_ts is None else min(min_ts, ts)
                    max_ts = ts if max_ts is None else max(max_ts, ts)
            if batch:
                if writer is None:
                    writer = pq.ParquetWriter(tmp, SCHEMA, compression="zstd")
                writer.write_table(pa.Table.from_pylist(batch, schema=SCHEMA))
                rows += len(batch)
            pg = j.get("pagination") or {}
            if not pg.get("has_more"):
                break
            cursor = pg.get("next_cursor")
            if not cursor or cursor in seen_cursors:
                raise RuntimeError(f"cursor loop or missing cursor for {cid}")
            seen_cursors.add(cursor)
    except BaseException:
        if writer is not None:
            writer.close()
        tmp.unlink(missing_ok=True)
        raise
    if writer is not None:
        writer.close()
        tmp.rename(final)
    if wrong:
        raise RuntimeError(f"QC: {wrong} rows with a different conditionId in {cid}")
    return {
        "conditionId": cid,
        "market_slug": m.get("market_slug", ""),
        "volume": m.get("volume", ""),
        "rows": rows,
        "rows_after_cutoff_dropped": dropped,
        "unique_wallets": len(wallets),
        "min_ts": min_ts,
        "max_ts": max_ts,
        "wrong_condition_rows": wrong,
        "requests": c["requests"],
        "retries": c["retries"],
        "http_429": c["http_429"],
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "parquet_bytes": final.stat().st_size if final.exists() else 0,
        "finished_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def load_markets(only: Optional[List[str]]) -> List[Dict[str, Any]]:
    import pandas as pd
    df = pd.read_excel(MARKET_FILE, usecols=["condition_id", "market_slug", "volume"])
    df = df.dropna(subset=["condition_id"]).drop_duplicates("condition_id")
    if only:
        df = df[df["condition_id"].isin(only)]
    df = df.sort_values("volume", ascending=False, na_position="last")  # critical path first
    return [{"conditionId": r.condition_id, "market_slug": r.market_slug,
             "volume": r.volume} for r in df.itertuples()]


def append_csv(path: Path, row: Dict[str, Any], fields: List[str]) -> None:
    new = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerow(row)
        f.flush()
        os.fsync(f.fileno())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data" / "market_trades"))
    ap.add_argument("--only", default="", help="comma-separated conditionIds (test runs)")
    ap.add_argument("--workers", type=int, default=20)
    ap.add_argument("--max-rps", type=float, default=20.0)  # 30 req/s gets HTTP 429 (2026-10-20)
    a = ap.parse_args()

    out = Path(a.out)
    (out / "markets").mkdir(parents=True, exist_ok=True)
    for p in (out / "markets").glob("*.partial"):
        p.unlink()
    manifest = out / "manifest.csv"
    done = set()
    if manifest.exists():
        done = {r["conditionId"] for r in csv.DictReader(open(manifest))}
    only = [x.strip() for x in a.only.split(",") if x.strip()] or None
    markets = [m for m in load_markets(only) if m["conditionId"] not in done]
    started = datetime.now(timezone.utc)
    print(f"{len(markets)} markets to fetch ({len(done)} already done), workers={a.workers}, "
          f"max_rps={a.max_rps}, cutoff={datetime.fromtimestamp(CUTOFF_EPOCH, tz=timezone.utc).isoformat()}",
          flush=True)

    limiter = RateLimiter(a.max_rps)
    totals = {"markets": 0, "rows": 0, "requests": 0, "failed": 0, "http_429": 0}
    t0 = time.perf_counter()
    queue = list(markets)
    stopped_for_disk = False
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        running: Dict[Any, Dict[str, Any]] = {}
        while queue or running:
            while queue and len(running) < a.workers:
                du = shutil.disk_usage(out)
                if du.used / du.total > MAX_DISK_USE:
                    stopped_for_disk = True
                    queue.clear()
                    print("STOP: disk usage above limit; no new markets started", flush=True)
                    break
                m = queue.pop(0)
                running[ex.submit(fetch_market, m, out, limiter)] = m
            if not running:
                break
            finished, _ = wait(running, return_when=FIRST_COMPLETED)
            for f in finished:
                m = running.pop(f)
                try:
                    res = f.result()
                except Exception as exc:
                    totals["failed"] += 1
                    append_csv(out / "failures.csv", {
                        "conditionId": m["conditionId"], "error": str(exc)[:500],
                        "at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    }, ["conditionId", "error", "at_utc"])
                    print(f"  FAILED {m['market_slug']}: {exc}", flush=True)
                    continue
                append_csv(manifest, res, MANIFEST_FIELDS)
                totals["markets"] += 1
                totals["rows"] += res["rows"]
                totals["requests"] += res["requests"]
                totals["http_429"] += res["http_429"]
                if totals["markets"] % 500 == 0 or res["rows"] >= 100_000 or len(markets) <= 50:
                    el = time.perf_counter() - t0
                    print(f"  [{totals['markets']}/{len(markets)}] {res['market_slug'][:50]} rows={res['rows']} "
                          f"req={res['requests']} | total rows={totals['rows']:,} req={totals['requests']:,} "
                          f"{totals['requests'] / el:.1f} req/s, {el / 60:.1f} min, 429s={totals['http_429']}",
                          flush=True)

    summary = {
        "started_utc": started.isoformat(timespec="seconds"),
        "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_min": round((time.perf_counter() - t0) / 60, 2),
        "cutoff_epoch": CUTOFF_EPOCH,
        "workers": a.workers, "max_rps": a.max_rps, "only": only,
        "stopped_for_disk": stopped_for_disk, **totals,
    }
    (out / f"run_{started.strftime('%Y%m%dT%H%M%SZ')}.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary), flush=True)
    if totals["failed"] or stopped_for_disk:   # incomplete download: do not go on to QC
        print(f"INCOMPLETE: failed={totals['failed']} stopped_for_disk={stopped_for_disk}; re-run to finish", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
