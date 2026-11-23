#!/usr/bin/env python3
"""Download the full Polymarket activity history of every wallet in the universe.

Input:  data/wallet_universe/wallet_universe.parquet (qc_market_trades.py)
Output: --out (default data/wallet_history):
    shards/part-<run>-<seq>.parquet  many wallets per file (storage test, finding 13)
    manifest.csv                     one line per finished wallet (resume key)
    failures.csv                     wallets that failed (re-run to retry)
    run_<utc>.json                   settings and totals of each run
    tmp/                             per-wallet temp files, emptied on start

API: /activity, all types, excludeDepositsWithdrawals=false (finding 10),
start=1 .. fixed cutoff 2026-10-18 00:00 UTC, sortBy=TIMESTAMP ASC, limit=500.

Fetch design = winner of the 2026-08-25 worker benchmark, re-validated on 500
wallets on 2026-10-20 (identical rows to a plain sequential fetch):
- many wallets in parallel, one global request-start cap;
- a cheap probe at offset 4,500 tells whether a time window holds >= 5,000 rows;
  dense windows are split without downloading them first;
- leaf windows of heavy wallets are fetched in parallel.

Storage: typed columns only, no raw_json and no profile fields (name, bio, …);
transactionHash and proxyWallet as BLOB (read back with '0x' || lower(hex(col))).
Memory: each wallet streams its rows to its own temp file, so a wallet with
millions of rows never sits in RAM; the main thread appends finished wallets to
the current shard. Commit order: close the shard file (.partial), write and fsync
its manifest lines, then rename it to .parquet. Readers only read .parquet. On start,
reconcile_shards() repairs an interrupted commit: a complete .partial whose wallets
are all in the manifest is renamed; any other .partial is removed together with its
manifest lines (those wallets are fetched again); a .parquet that no manifest names
is moved to shards_orphan/, never read and never deleted. (Before 2026-10-25 the
rename came first; the review of 2026-10-23 showed a crash between the two steps
could store a wallet twice. The integrity QC found no such case in the snapshot.)

Stops starting new wallets when the shards reach --max-gb (default 50) or the
disk is 90% full.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import threading
import time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, as_completed, wait
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import orjson
import pyarrow as pa
import pyarrow.parquet as pq
import requests

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
UNIVERSE = ROOT / "data" / "wallet_universe" / "wallet_universe.parquet"

URL = "https://data-api.polymarket.com/activity"
PAGE_SIZE = 500
PROBE_OFFSET = 4_500
CUTOFF_EPOCH = int(datetime(2026, 10, 18, tzinfo=timezone.utc).timestamp())
# Fetch window, inclusive on both ends (the API's `end` is inclusive). The main
# run used [1, 2026-10-18 00:00 UTC]; a top-up run (--start-epoch/--end-epoch)
# extended it to the end of 2026-10-17 New York time (2026-10-18 03:59:59 UTC).
WINDOW_START = 1
WINDOW_END = CUTOFF_EPOCH
REQUEST_TIMEOUT_SECONDS = 60
MAX_RETRIES = 7
MAX_SPLIT_DEPTH = 64
MAX_DISK_USE = 0.90
ROW_GROUP_ROWS = 250_000  # shard row-group size; one row group per tiny wallet was the bottleneck
WRITE_BATCH_ROWS = 10_000  # x up to 100 heavy wallets in RAM at once

SCHEMA = pa.schema([
    ("proxyWallet", pa.binary()),
    ("timestamp", pa.int64()),
    ("type", pa.string()),
    ("conditionId", pa.string()),
    ("asset", pa.string()),
    ("side", pa.string()),
    ("outcome", pa.string()),
    ("outcomeIndex", pa.int64()),
    ("size", pa.float64()),
    ("usdcSize", pa.float64()),
    ("price", pa.float64()),
    ("transactionHash", pa.binary()),
    ("slug", pa.string()),
    ("eventSlug", pa.string()),
    ("isCombo", pa.bool_()),
])
KNOWN_KEYS = {"proxyWallet", "timestamp", "type", "conditionId", "asset", "side", "outcome",
              "outcomeIndex", "size", "usdcSize", "price", "transactionHash", "slug", "eventSlug",
              "isCombo", "title", "icon", "name", "pseudonym", "bio", "profileImage",
              "profileImageOptimized"}

MANIFEST_FIELDS = [
    "proxyWallet", "rows", "trade_rows", "deposit_rows", "withdrawal_rows", "other_rows",
    "first_ts", "first_trade_ts", "last_ts", "heavy", "requests", "retries", "http_429",
    "splits", "other_wallet_rows", "out_of_window_rows", "unknown_keys", "elapsed_s", "shard",
]


# ---------------------------------------------------------------- HTTP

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


class Counts:
    def __init__(self) -> None:
        self.c: Counter = Counter()
        self.lock = threading.Lock()

    def inc(self, key: str, n: int = 1) -> None:
        with self.lock:
            self.c[key] += n


_local = threading.local()


def session() -> requests.Session:
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
        _local.s.headers["User-Agent"] = "world-cup-retention-research/0.2"
    return _local.s


def get_page(limiter: RateLimiter, wallet: str, start: int, end: int, offset: int,
             c: Counts) -> List[Dict[str, Any]]:
    p = {"user": wallet, "start": start, "end": end, "limit": PAGE_SIZE, "offset": offset,
         "sortBy": "TIMESTAMP", "sortDirection": "ASC", "excludeDepositsWithdrawals": "false"}
    last: Optional[BaseException] = None
    for attempt in range(MAX_RETRIES):
        limiter.wait()
        c.inc("requests")
        try:
            r = session().get(URL, params=p, timeout=REQUEST_TIMEOUT_SECONDS)
            if r.status_code == 429 or r.status_code >= 500:
                c.inc("retries")
                if r.status_code == 429:
                    c.inc("http_429")
                time.sleep(min(30.0, 2 ** attempt))
                continue
            if r.status_code == 400:
                raise RuntimeError(f"HTTP 400: {r.text[:300]}")
            r.raise_for_status()
            page = orjson.loads(r.content)  # ~2x faster than r.json()
            if not isinstance(page, list) or any(not isinstance(x, dict) for x in page):
                raise ValueError("unexpected /activity response shape")
            return page
        except (requests.RequestException, ValueError) as exc:
            last = exc
            c.inc("retries")
            time.sleep(min(30.0, 2 ** attempt))
    raise RuntimeError(f"/activity failed after {MAX_RETRIES} attempts: {last}")


# ---------------------------------------------------------------- one wallet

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


def to_blob(v: Any) -> Optional[bytes]:
    if not isinstance(v, str) or not v.startswith("0x"):
        return None
    try:
        return bytes.fromhex(v[2:])
    except ValueError:
        return None


class WalletWriter:
    """Streams one wallet's rows to a temp Parquet file and keeps QC counters.

    Rows are converted column by column straight into Arrow arrays: the earlier
    per-row dicts + Table.from_pylist cost ~55 ms of CPU per 500-row page and made
    the 2-vCPU server CPU-bound (measured 2026-10-20)."""

    def __init__(self, wallet: str, path: Path) -> None:
        self.wallet = wallet
        self.path = path
        self.writer: Optional[pq.ParquetWriter] = None
        self.lock = threading.Lock()
        self.types: Counter = Counter()
        self.first_ts: Optional[int] = None
        self.last_ts: Optional[int] = None
        self.first_trade_ts: Optional[int] = None
        self.other_wallet = 0
        self.out_of_window = 0
        self.unknown_keys: set = set()
        self.buffer: List[pa.Table] = []
        self.buffer_rows = 0
        self.table: Optional[pa.Table] = None

    def add(self, rows: List[Dict[str, Any]]) -> None:
        # Called from several leaf threads of a heavy wallet: convert outside the
        # lock, then merge counters and buffer under it.
        if not rows:
            return
        table, st = self._convert(rows)
        with self.lock:
            self.types.update(st["types"])
            self.other_wallet += st["other_wallet"]
            self.out_of_window += st["out_of_window"]
            self.unknown_keys |= st["unknown_keys"]
            for k, fn in (("first_ts", min), ("last_ts", max), ("first_trade_ts", min)):
                v = st[k]
                if v is not None:
                    cur = getattr(self, k)
                    setattr(self, k, v if cur is None else fn(cur, v))
            self.buffer.append(table)
            self.buffer_rows += table.num_rows
            if self.buffer_rows >= WRITE_BATCH_ROWS:
                self._flush()

    def _flush(self) -> None:
        if not self.buffer:
            return
        if self.writer is None:
            self.writer = pq.ParquetWriter(self.path, SCHEMA, compression="zstd")
        self.writer.write_table(pa.concat_tables(self.buffer))
        self.buffer, self.buffer_rows = [], 0

    def _convert(self, rows: List[Dict[str, Any]]) -> Tuple[pa.Table, Dict[str, Any]]:
        col = lambda k: [x.get(k) for x in rows]  # noqa: E731
        ts = [to_int(v) for v in col("timestamp")]
        typ = col("type")
        wallets = [(v or "").lower() for v in col("proxyWallet")]
        st: Dict[str, Any] = {
            "types": Counter(typ),
            "other_wallet": sum(w != self.wallet for w in wallets),
            "out_of_window": sum(t is None or t < WINDOW_START or t > WINDOW_END for t in ts),
            "unknown_keys": set().union(*(x.keys() for x in rows)) - KNOWN_KEYS,
        }
        valid = [t for t in ts if t is not None]
        st["first_ts"] = min(valid) if valid else None
        st["last_ts"] = max(valid) if valid else None
        trade_ts = [t for t, y in zip(ts, typ) if y == "TRADE" and t is not None]
        st["first_trade_ts"] = min(trade_ts) if trade_ts else None
        empty_none = lambda vals: [v if v else None for v in vals]  # noqa: E731
        table = pa.table({
            "proxyWallet": pa.array([to_blob(w) for w in wallets], pa.binary()),
            "timestamp": pa.array(ts, pa.int64()),
            "type": pa.array(typ, pa.string()),
            "conditionId": pa.array(empty_none(col("conditionId")), pa.string()),
            "asset": pa.array(empty_none(col("asset")), pa.string()),
            "side": pa.array(empty_none(col("side")), pa.string()),
            "outcome": pa.array(empty_none(col("outcome")), pa.string()),
            "outcomeIndex": pa.array([to_int(v) for v in col("outcomeIndex")], pa.int64()),
            "size": pa.array([to_float(v) for v in col("size")], pa.float64()),
            "usdcSize": pa.array([to_float(v) for v in col("usdcSize")], pa.float64()),
            "price": pa.array([to_float(v) for v in col("price")], pa.float64()),
            "transactionHash": pa.array([to_blob(v) for v in col("transactionHash")], pa.binary()),
            "slug": pa.array(empty_none(col("slug")), pa.string()),
            "eventSlug": pa.array(empty_none(col("eventSlug")), pa.string()),
            "isCombo": pa.array([v if isinstance(v, bool) else None for v in col("isCombo")], pa.bool_()),
        }, schema=SCHEMA)
        return table, st

    def close(self) -> None:
        """Small wallets (never flushed) stay in memory as `self.table`; big ones go to disk."""
        with self.lock:
            if self.writer is None:
                self.table = pa.concat_tables(self.buffer) if self.buffer else None
                self.buffer, self.buffer_rows = [], 0
            else:
                self._flush()
        if self.writer is not None:
            self.writer.close()

    @property
    def rows(self) -> int:
        return sum(self.types.values())


def fetch_leaf(limiter, wallet, start, end, probe, c, ww: WalletWriter) -> None:
    """A window known to hold < 5,000 rows; the offset-4,500 probe page is reused."""
    offset = 0
    while offset < PROBE_OFFSET:
        page = get_page(limiter, wallet, start, end, offset, c)
        ww.add(page)
        if len(page) < PAGE_SIZE:
            return
        offset += PAGE_SIZE
    ww.add(probe)


def fetch_wallet(wallet: str, limiter: RateLimiter, window_ex: ThreadPoolExecutor,
                 tmp_dir: Path) -> Tuple[Dict[str, Any], Any]:
    c = Counts()
    t0 = time.perf_counter()
    start, end = WINDOW_START, WINDOW_END
    path = tmp_dir / f"{wallet}.parquet"
    ww = WalletWriter(wallet, path)
    heavy = False
    try:
        first = get_page(limiter, wallet, start, end, 0, c)
        if len(first) < PAGE_SIZE:
            ww.add(first)
        else:
            probe = get_page(limiter, wallet, start, end, PROBE_OFFSET, c)
            if len(probe) < PAGE_SIZE:
                ww.add(first)
                offset = PAGE_SIZE
                while offset < PROBE_OFFSET:
                    page = get_page(limiter, wallet, start, end, offset, c)
                    ww.add(page)
                    if len(page) < PAGE_SIZE:
                        break
                    offset += PAGE_SIZE
                else:
                    ww.add(probe)
            else:
                heavy = True
                mid = (start + end) // 2
                pending = [(start, mid, 1), (mid + 1, end, 1)]
                leaves: List[Tuple[int, int, List[Dict[str, Any]]]] = []
                while pending:
                    futs = {window_ex.submit(get_page, limiter, wallet, s, e, PROBE_OFFSET, c): (s, e, d)
                            for s, e, d in pending}
                    pending = []
                    for f in as_completed(futs):
                        s, e, d = futs[f]
                        pr = f.result()
                        if len(pr) == PAGE_SIZE:
                            if s >= e or d > MAX_SPLIT_DEPTH:
                                raise RuntimeError(f">=5,000 rows in one second for {wallet} at {s}")
                            c.inc("splits")
                            m = (s + e) // 2
                            pending += [(s, m, d + 1), (m + 1, e, d + 1)]
                        else:
                            leaves.append((s, e, pr))
                leaves.sort(key=lambda x: x[0])
                if leaves[0][0] != start or leaves[-1][1] != end or any(
                        leaves[i][0] != leaves[i - 1][1] + 1 for i in range(1, len(leaves))):
                    raise RuntimeError(f"leaf coverage gap/overlap for {wallet}")
                futs2 = [window_ex.submit(fetch_leaf, limiter, wallet, s, e, pr, c, ww)
                         for s, e, pr in leaves]
                for f in futs2:
                    f.result()
    except BaseException:
        ww.close()
        path.unlink(missing_ok=True)
        raise
    ww.close()
    if ww.other_wallet or ww.out_of_window:
        path.unlink(missing_ok=True)
        raise RuntimeError(f"QC: {ww.other_wallet} rows of other wallets, "
                           f"{ww.out_of_window} rows outside the window for {wallet}")
    t = ww.types
    rec = {
        "proxyWallet": wallet,
        "rows": ww.rows,
        "trade_rows": t.get("TRADE", 0),
        "deposit_rows": t.get("DEPOSIT", 0),
        "withdrawal_rows": t.get("WITHDRAWAL", 0),
        "other_rows": ww.rows - t.get("TRADE", 0) - t.get("DEPOSIT", 0) - t.get("WITHDRAWAL", 0),
        "first_ts": ww.first_ts,
        "first_trade_ts": ww.first_trade_ts,
        "last_ts": ww.last_ts,
        "heavy": heavy,
        "requests": c.c["requests"],
        "retries": c.c["retries"],
        "http_429": c.c["http_429"],
        "splits": c.c["splits"],
        "other_wallet_rows": ww.other_wallet,
        "out_of_window_rows": ww.out_of_window,
        "unknown_keys": "|".join(sorted(ww.unknown_keys)),
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "shard": "",
    }
    return rec, (ww.table if ww.writer is None else path)


# ---------------------------------------------------------------- shards

class ShardWriter:
    """Appends finished wallets to the open shard; commits shard + manifest lines together."""

    def __init__(self, out: Path, run_id: str, max_rows: int, manifest: Path) -> None:
        self.out = out
        self.manifest = manifest
        self.run_id = run_id
        self.max_rows = max_rows
        self.seq = 0
        self.writer: Optional[pq.ParquetWriter] = None
        self.part: Optional[Path] = None
        self.rows = 0
        self.pending: List[Dict[str, Any]] = []
        self.buf: List[pa.Table] = []
        self.buf_rows = 0

    def add(self, rec: Dict[str, Any], data: Any) -> None:
        """`data` is an in-memory table (small wallet), a temp file path (big wallet) or None."""
        if self.writer is None:
            self.seq += 1
            self.part = self.out / "shards" / f"part-{self.run_id}-{self.seq:05d}.partial"
            self.writer = pq.ParquetWriter(self.part, SCHEMA, compression="zstd",
                                           compression_level=3)
        if isinstance(data, pa.Table):
            # Many tiny wallets: collect them and write one large row group, not one per wallet.
            self.buf.append(data)
            self.buf_rows += data.num_rows
            if self.buf_rows >= ROW_GROUP_ROWS:
                self._flush_buf()
        elif isinstance(data, Path) and data.exists():
            self._flush_buf()
            pf = pq.ParquetFile(data)
            for batch in pf.iter_batches(batch_size=ROW_GROUP_ROWS):
                self.writer.write_table(pa.Table.from_batches([batch], schema=SCHEMA))
            data.unlink()
        self.rows += rec["rows"]
        self.pending.append(rec)
        if self.rows >= self.max_rows:
            self.commit()

    def _flush_buf(self) -> None:
        if self.buf:
            self.writer.write_table(pa.concat_tables(self.buf))
            self.buf, self.buf_rows = [], 0

    def commit(self) -> None:
        if self.writer is None:
            return
        self._flush_buf()
        self.writer.close()
        final = self.part.with_suffix(".parquet")
        # 1) manifest lines first (fsync), 2) then make the shard visible
        new = not self.manifest.exists()
        with open(self.manifest, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
            if new:
                w.writeheader()
            for rec in self.pending:
                rec["shard"] = final.name
                w.writerow(rec)
            f.flush()
            os.fsync(f.fileno())
        os.replace(self.part, final)
        self.writer, self.part, self.rows, self.pending = None, None, 0, []


def read_manifest(path: Path) -> List[Dict[str, str]]:
    """Manifest rows; a row cut short by a crash (missing fields) is dropped."""
    with open(path, newline="") as f:
        return [r for r in csv.DictReader(f)
                if all(r.get(k) not in (None, "") for k in ("proxyWallet", "shard"))]


def write_manifest(path: Path, rows: List[Dict[str, str]]) -> None:
    tmp = path.with_suffix(".csv.tmp")
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def reconcile_shards(out: Path, manifest: Path, partial_glob: str, shard_glob: str) -> None:
    """Repair an interrupted commit (see the module docstring)."""
    rows, changed = [], False
    if manifest.exists():
        rows = read_manifest(manifest)
        with open(manifest, newline="") as f:
            changed = sum(1 for _ in csv.reader(f)) - 1 != len(rows)   # a cut-short row was dropped
    by_shard: Dict[str, set] = {}
    for r in rows:
        by_shard.setdefault(r["shard"], set()).add(r["proxyWallet"])
    for part in sorted((out / "shards").glob(partial_glob)):
        final = part.with_suffix(".parquet")
        try:
            col = pq.read_table(part, columns=["proxyWallet"]).column("proxyWallet")
            in_file = {"0x" + b.hex() for b in col.unique().to_pylist() if b is not None}
        except Exception:
            in_file = None   # not a complete parquet file: the commit never reached the manifest
        if in_file and in_file == by_shard.get(final.name):
            os.replace(part, final)
            print(f"reconcile: committed {final.name} ({len(in_file)} wallets)", flush=True)
        else:
            part.unlink()
            if final.name in by_shard:
                rows = [r for r in rows if r["shard"] != final.name]
                by_shard.pop(final.name)
                changed = True
            print(f"reconcile: removed unfinished {part.name}", flush=True)
    if changed:
        write_manifest(manifest, rows)
    named = {r["shard"] for mf in out.glob("manifest*.csv") for r in read_manifest(mf)}
    for shard in sorted((out / "shards").glob(shard_glob)):
        if shard.name not in named:
            (out / "shards_orphan").mkdir(exist_ok=True)
            os.replace(shard, out / "shards_orphan" / shard.name)
            print(f"reconcile: {shard.name} is in no manifest, moved to shards_orphan/", flush=True)


def shards_bytes(out: Path) -> int:
    return sum(p.stat().st_size for p in (out / "shards").glob("*.parquet"))


# ---------------------------------------------------------------- main

def load_wallets(sample: int, seed: int) -> List[str]:
    import duckdb
    con = duckdb.connect()
    q = f"SELECT proxyWallet FROM read_parquet('{UNIVERSE}')"
    if sample:
        q += f" USING SAMPLE reservoir({sample} ROWS) REPEATABLE ({seed})"
    # Deterministic order by address: effectively random with respect to behaviour,
    # so a run stopped at the size limit covers a random-like part of the universe.
    return sorted(r[0] for r in con.execute(q).fetchall())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data" / "wallet_history"))
    ap.add_argument("--sample", type=int, default=0, help="random sample size (test runs)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--wallet-workers", type=int, default=100)
    ap.add_argument("--window-workers", type=int, default=150)  # 40 starved heavy wallets (2026-10-20)
    ap.add_argument("--max-rps", type=float, default=55.0)  # 60 gave 0.6% HTTP 429 (2026-10-20)
    ap.add_argument("--max-gb", type=float, default=50.0)
    ap.add_argument("--shard-rows", type=int, default=2_000_000)
    ap.add_argument("--part", default="0/1",
                    help="k/n: fetch only wallets with int(address) %% n == k (parallel processes)")
    ap.add_argument("--ip", choices=["any", "4", "6"], default="any",
                    help="force IPv4 or IPv6; each address family has its own API rate limit")
    ap.add_argument("--start-epoch", type=int, default=1, help="window start, inclusive (top-up runs)")
    ap.add_argument("--end-epoch", type=int, default=CUTOFF_EPOCH, help="window end, inclusive (top-up runs)")
    a = ap.parse_args()
    global WINDOW_START, WINDOW_END
    WINDOW_START, WINDOW_END = a.start_epoch, a.end_epoch
    k, n = (int(x) for x in a.part.split("/"))
    if a.ip != "any":
        import socket
        import urllib3.util.connection as uc
        family = socket.AF_INET if a.ip == "4" else socket.AF_INET6
        uc.allowed_gai_family = lambda: family

    out = Path(a.out)
    # Each part has its own manifest, temp folder and shard names, so parallel
    # processes never write the same file; "done" is the union of all manifests.
    suffix = "" if k == 0 else f"_p{k}"
    tmp_dir = out / f"tmp{suffix}"
    for d in (out / "shards", tmp_dir):
        d.mkdir(parents=True, exist_ok=True)
    for p in tmp_dir.glob("*"):
        p.unlink()
    manifest = out / f"manifest{suffix}.csv"
    reconcile_shards(out, manifest,
                     f"*-p{k}-*.partial" if n > 1 else "*.partial",
                     f"*-p{k}-*.parquet" if n > 1 else "*.parquet")
    done = set()
    for mf in out.glob("manifest*.csv"):
        done |= {r["proxyWallet"] for r in read_manifest(mf)}
    wallets = [w for w in load_wallets(a.sample, a.seed)
               if w not in done and int(w, 16) % n == k]

    started = datetime.now(timezone.utc)
    run_id = started.strftime("%Y%m%dT%H%M%SZ") + f"-p{k}"
    print(f"{len(wallets):,} wallets to fetch ({len(done):,} done), wallet_workers={a.wallet_workers}, "
          f"window_workers={a.window_workers}, max_rps={a.max_rps}, max_gb={a.max_gb}, "
          f"part={a.part}, ip={a.ip}, "
          f"window={datetime.fromtimestamp(WINDOW_START, tz=timezone.utc).isoformat()}.."
          f"{datetime.fromtimestamp(WINDOW_END, tz=timezone.utc).isoformat()}", flush=True)

    limiter = RateLimiter(a.max_rps)
    shard = ShardWriter(out, run_id, a.shard_rows, manifest)
    totals: Counter = Counter()
    stop_reason = ""
    t0 = time.perf_counter()
    queue = list(wallets)
    max_bytes = a.max_gb * 1e9
    last_size_check = 0.0
    size_now = shards_bytes(out)
    with ThreadPoolExecutor(max_workers=a.window_workers) as window_ex, \
            ThreadPoolExecutor(max_workers=a.wallet_workers) as ex:
        running: Dict[Future, str] = {}
        while queue or running:
            if time.monotonic() - last_size_check > 30:
                size_now = shards_bytes(out)
                du = shutil.disk_usage(out)
                last_size_check = time.monotonic()
                if not stop_reason and size_now >= max_bytes:
                    stop_reason = f"size limit {a.max_gb} GB reached"
                elif not stop_reason and du.used / du.total > MAX_DISK_USE:
                    stop_reason = "disk 90% full"
                if stop_reason and queue:
                    print(f"STOP: {stop_reason}; finishing running wallets", flush=True)
                    queue.clear()
            while queue and len(running) < a.wallet_workers * 2:
                w = queue.pop(0)
                running[ex.submit(fetch_wallet, w, limiter, window_ex, tmp_dir)] = w
            if not running:
                break
            finished, _ = wait(running, timeout=10, return_when=FIRST_COMPLETED)
            for f in finished:
                w = running.pop(f)
                try:
                    rec, data = f.result()
                except Exception as exc:
                    totals["failed"] += 1
                    fail_path = out / f"failures{suffix}.csv"
                    new = not fail_path.exists()
                    with open(fail_path, "a", newline="") as fh:
                        cw = csv.writer(fh)
                        if new:
                            cw.writerow(["proxyWallet", "error", "at_utc"])
                        cw.writerow([w, str(exc)[:500], datetime.now(timezone.utc).isoformat(timespec="seconds")])
                    print(f"  FAILED {w}: {str(exc)[:200]}", flush=True)
                    continue
                shard.add(rec, data)
                totals["wallets"] += 1
                totals["rows"] += rec["rows"]
                totals["requests"] += rec["requests"]
                totals["http_429"] += rec["http_429"]
                if totals["wallets"] % 1000 == 0 or totals["wallets"] == len(wallets):
                    el = time.perf_counter() - t0
                    print(f"  [{totals['wallets']:,}/{len(wallets):,}] rows={totals['rows']:,} "
                          f"req={totals['requests']:,} {totals['requests'] / el:.1f} req/s "
                          f"{totals['wallets'] / el * 60:.0f} wallets/min, {el / 60:.1f} min, "
                          f"shards={size_now / 1e9:.2f} GB, 429s={totals['http_429']}, failed={totals['failed']}",
                          flush=True)
    shard.commit()
    summary = {
        "run_id": run_id,
        "started_utc": started.isoformat(timespec="seconds"),
        "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_min": round((time.perf_counter() - t0) / 60, 2),
        "window_start_epoch": WINDOW_START, "window_end_epoch": WINDOW_END,
        "sample": a.sample, "seed": a.seed, "part": a.part, "ip": a.ip,
        "wallet_workers": a.wallet_workers, "window_workers": a.window_workers,
        "max_rps": a.max_rps, "max_gb": a.max_gb,
        "stop_reason": stop_reason, "shards_gb": round(shards_bytes(out) / 1e9, 3),
        **{k: int(v) for k, v in totals.items()},
    }
    (out / f"run_{run_id}.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary), flush=True)
    # non-zero exit when wallets failed or the run stopped early, so a pipeline does
    # not go on to QC and the database as if the download were complete
    if totals["failed"] or stop_reason:
        print(f"INCOMPLETE: failed={totals['failed']} stop_reason={stop_reason!r}; re-run to finish", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
