#!/usr/bin/env python3
"""Two cleaning fixes to the market universe file (2026-10-22).

1. Add the missing event "Algeria vs. Austria - Total Corners" (Gamma event 584456,
   22 markets). Polymarket archived it, and Gamma list/search endpoints hide archived
   events even with `archived=true`, so the 2026-08-08 discovery never saw it. It was
   found because the wallet histories contain trades in its markets
   (docs/PROJECT_STATE.md, finding 17). Its rows are fetched again from Gamma by ID.
2. Make the event titles of three Bosnia matches consistent. Polymarket spells the
   country "Bosnia-Herzegovina" in the main event but "Bosnia and Herzegovina" in the
   "More Markets" (and for Canada also "Total Corners") event of the same match, so
   grouping by title split one match into two. The four side events get the spelling
   of their main event; the slug (fifwc-<home>-<away>-<date>) was already the same.

Every changed or added row gets a note in `review_notes`. The old file is copied to
market_universe/archive/ first. The workbook is edited with openpyxl (cells only),
so all other rows stay byte-for-byte the same values.

Usage (needs access to gamma-api.polymarket.com, e.g. on the Hetzner server):
    .venv/bin/python scripts/fix_market_universe_20261022.py
"""

from __future__ import annotations

import json
import math
import os
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(os.environ.get("WORLD_CUP_ROOT", Path(__file__).resolve().parent.parent))
FILE = ROOT / "market_universe" / "worldcup_market_candidates.orginal_cleaned.xlsx"
BACKUP = ROOT / "market_universe" / "archive" / (
    "worldcup_market_candidates.before_corners_and_bosnia_fix_2026-10-22.xlsx")
SHEET = "worldcup_market"
EVENT_ID = 584456
EXPECTED_MARKETS = 22
BOSNIA_EVENTS = {  # event_id -> title of the main event of the same match + suffix
    510394: "Bosnia-Herzegovina vs. Qatar - More Markets",
    511482: "Canada vs. Bosnia-Herzegovina - More Markets",
    577161: "Canada vs. Bosnia-Herzegovina - Total Corners",
    511459: "Switzerland vs. Bosnia-Herzegovina - More Markets",
}


def gamma_event(event_id: int) -> dict:
    req = urllib.request.Request(f"https://gamma-api.polymarket.com/events/{event_id}",
                                 headers={"User-Agent": "Mozilla/5.0"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def flag(v) -> float:
    return 1.0 if str(v).lower() == "true" else 0.0


def num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def pipe(v) -> str | None:
    """Gamma gives '["Over", "Under"]'; the file stores 'Over | Under'."""
    if v in (None, ""):
        return None
    return " | ".join(str(x) for x in (json.loads(v) if isinstance(v, str) else v))


def market_rows(e: dict, now: str) -> list[dict]:
    tags = sorted(e.get("tags", []), key=lambda t: t["label"])
    note = ("added 2026-10-22: event archived by Polymarket, hidden from Gamma "
            "list/search, found via wallet-history trades (PROJECT_STATE finding 17)")
    rows = []
    for m in e["markets"]:
        rows.append({
            "event_id": float(e["id"]), "market_id": float(m["id"]),
            "condition_id": m["conditionId"], "event_slug": e["slug"],
            "event_title": e["title"], "market_slug": m["slug"], "question": m["question"],
            "start_date": m.get("startDate"), "end_date": m.get("endDate"),
            "event_start_date": e.get("startDate"), "event_end_date": e.get("endDate"),
            "event_created_at": e.get("createdAt"), "market_created_at": m.get("createdAt"),
            "market_closed_time": m.get("closedTime"),
            "event_active": flag(e.get("active")), "event_closed": flag(e.get("closed")),
            "event_archived": flag(e.get("archived")),
            "market_active": flag(m.get("active")), "market_closed": flag(m.get("closed")),
            "market_archived": flag(m.get("archived")), "restricted": flag(m.get("restricted")),
            "sports_market_type_api": m.get("sportsMarketType"),
            "volume": num(m.get("volume")), "liquidity": num(m.get("liquidity")),
            "outcomes": pipe(m.get("outcomes")), "outcome_prices": pipe(m.get("outcomePrices")),
            "clob_token_ids": pipe(m.get("clobTokenIds")),
            "event_tag_ids": "; ".join(sorted((t["id"] for t in tags), key=int)),
            "event_tag_labels": "; ".join(t["label"] for t in tags),
            "event_tag_slugs": "; ".join(sorted(t["slug"] for t in tags)),
            "source_method": "manual_archived_event", "matched_keyword": None,
            "matched_tag": None, "matched_text_terms": None,
            "polymarket_url": f"https://polymarket.com/event/{e['slug']}",
            "review_notes": note, "retrieved_at_utc": now,
        })
    return rows


def main() -> None:
    before = pd.read_excel(FILE, sheet_name=SHEET)
    before = before[before.market_id.notna()]
    if EVENT_ID in set(before.event_id):
        raise SystemExit(f"event {EVENT_ID} is already in the file; nothing to do")

    e = gamma_event(EVENT_ID)
    if e.get("slug") != "fifwc-alg-aut-2026-06-27-total-corners" or len(e["markets"]) != EXPECTED_MARKETS:
        raise SystemExit(f"unexpected Gamma answer: {e.get('slug')} with {len(e.get('markets', []))} markets")
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    new = market_rows(e, now)
    if set(r["condition_id"] for r in new) & set(before.condition_id):
        raise SystemExit("some condition_id is already in the file")

    BACKUP.parent.mkdir(exist_ok=True)
    if not BACKUP.exists():
        shutil.copy2(FILE, BACKUP)

    wb = openpyxl.load_workbook(FILE)
    ws = wb[SHEET]
    header = [c.value for c in ws[1]]
    col = {h: i + 1 for i, h in enumerate(header)}
    if set(new[0]) != set(header):
        raise SystemExit(f"column mismatch: {set(new[0]) ^ set(header)}")

    renamed = 0
    last = 1
    for r in range(2, ws.max_row + 1):
        eid = ws.cell(r, col["event_id"]).value
        if eid is None:
            continue
        last = r
        target = BOSNIA_EVENTS.get(int(eid))
        if target and ws.cell(r, col["event_title"]).value != target:
            old = ws.cell(r, col["event_title"]).value
            ws.cell(r, col["event_title"]).value = target
            ws.cell(r, col["review_notes"]).value = (
                f"2026-10-22: event_title changed from '{old}' to the spelling of the "
                f"match's main event (same slug, Polymarket spelling differs)")
            renamed += 1
    for i, row in enumerate(new, start=last + 1):
        for h, v in row.items():
            ws.cell(i, col[h]).value = v
    tmp = FILE.with_suffix(".partial.xlsx")
    wb.save(tmp)

    after = pd.read_excel(tmp, sheet_name=SHEET)
    after = after[after.market_id.notna()]
    sfx = r" - (?:More Markets|Exact Score|First Team to Score|Halftime Result|Player Props|Second Half Result|Total Corners)$"
    fam = after[after.event_title.str.contains(sfx) | after.sports_market_type_api.eq("moneyline")]
    per_match = fam.groupby(fam.event_title.str.replace(sfx, "", regex=True)).event_id.nunique()
    # rows outside the fixed events must keep every value. dtypes may differ: the old file
    # ended with an empty row (so pandas read id/flag columns as float) and the new rows
    # fill it (now int). Numbers are compared as float, everything else as text.
    keep_a = after[~after.event_id.isin(list(BOSNIA_EVENTS) + [EVENT_ID])].reset_index(drop=True)
    keep_b = before[~before.event_id.isin(BOSNIA_EVENTS)].reset_index(drop=True)

    def same(x: pd.Series, y: pd.Series) -> bool:
        if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
            return x.astype(float).equals(y.astype(float))
        return x.astype(str).equals(y.astype(str))

    changed_cols = [c for c in header if len(keep_a) != len(keep_b) or not same(keep_a[c], keep_b[c])]
    if changed_cols:
        print("columns with changed values outside the fixed events:", changed_cols)
    checks = {
        "markets": (len(after), len(before) + EXPECTED_MARKETS),
        "events": (after.event_id.nunique(), before.event_id.nunique() + 1),
        "matches": (len(per_match), 104),
        "events_per_match_all_8": (int((per_match == 8).sum()), 104),
        "bosnia_rows_renamed": (renamed, int(before.event_id.isin(BOSNIA_EVENTS).sum())),
        "columns_changed_outside_fix": (len(changed_cols), 0),
    }
    for k, (got, want) in checks.items():
        print(f"{k}: {got} (expected {want})")
    if any(got != want for got, want in checks.values()):
        tmp.unlink()
        raise SystemExit("QC failed; file not changed")
    tmp.replace(FILE)
    print(f"written {FILE}; backup {BACKUP}")


if __name__ == "__main__":
    main()
