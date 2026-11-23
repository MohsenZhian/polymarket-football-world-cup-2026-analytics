#!/usr/bin/env python3
"""Build an auditable CSV of candidate Polymarket markets for the 2026 World Cup.

The script combines two independent discovery routes from Polymarket's public
Gamma API:

1. Keyword search through ``/public-search``.
2. Tag discovery through ``/tags`` and ``/events/keyset``.

Every output row represents one market. The final study decision columns are
left blank on purpose; they must be completed during manual review.

When executed in Google Colab, the script mounts Google Drive and saves the CSV
under ``MyDrive/Polymarket_WorldCup_2026/data/raw`` by default. Outside Colab,
it keeps the original local-file behavior.

No third-party Python packages are required.

Provenance: run once in Google Colab on 2026-08-08 (retrieved_at_utc
2026-08-08T15:14:07Z). Its output is kept unchanged as
``market_universe/worldcup_market_candidates.orginal.csv`` (50,161 markets in
2,345 events). Later cleaning steps are documented in
``docs/data_collection_and_validation.md``.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


GAMMA_BASE_URL = "https://gamma-api.polymarket.com"
COLAB_DRIVE_MOUNT = Path("/content/drive")
COLAB_DEFAULT_OUTPUT = Path(
    "/content/drive/MyDrive/Polymarket_WorldCup_2026/data/raw/"
    "worldcup_market_candidates.csv"
)
LOCAL_DEFAULT_OUTPUT = Path("worldcup_market_candidates.csv")

# These are discovery queries, not inclusion rules. Broad terms intentionally
# produce false positives that can later be marked exclude with a reason.
DEFAULT_KEYWORDS = [
    "2026 fifa world cup",
    "world-cup-2026",
    "world cup golden boot",
    "world cup opening ceremony",
]

OUTPUT_COLUMNS = [
    "event_id",
    "market_id",
    "condition_id",
    "event_slug",
    "event_title",
    "market_slug",
    "question",
    "start_date",
    "end_date",
    "event_start_date",
    "event_end_date",
    "event_created_at",
    "market_created_at",
    "market_closed_time",
    "event_active",
    "event_closed",
    "event_archived",
    "market_active",
    "market_closed",
    "market_archived",
    "restricted",
    "market_type_api",
    "sports_market_type_api",
    "volume",
    "liquidity",
    "open_interest",
    "outcomes",
    "outcome_prices",
    "clob_token_ids",
    "event_tag_ids",
    "event_tag_labels",
    "event_tag_slugs",
    "source_method",
    "matched_keyword",
    "matched_tag",
    "matched_text_terms",
    "duplicate_event_ids",
    "polymarket_url",
    "include_flag",
    "exclusion_reason",
    "review_notes",
    "retrieved_at_utc",
]


def eprint(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def normalized_text(value: Any) -> str:
    text = clean_text(value).casefold().replace("_", "-")
    text = re.sub(r"[-\s]+", " ", text)
    return text.strip()


def unique_join(values: Iterable[Any], separator: str = "; ") -> str:
    cleaned = {clean_text(value) for value in values if clean_text(value)}
    return separator.join(sorted(cleaned, key=str.casefold))


def readable_array(value: Any) -> str:
    """Convert Gamma JSON-array fields into a stable, readable CSV value."""
    if value is None or value == "":
        return ""
    parsed = value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return clean_text(value)
    if isinstance(parsed, (list, tuple)):
        return " | ".join(clean_text(item) for item in parsed)
    return clean_text(parsed)


def first_present(mapping: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value is not None and value != "":
            return value
    return ""


def is_relevant_seed_tag(tag: dict[str, Any]) -> bool:
    text = normalized_text(f"{tag.get('label', '')} {tag.get('slug', '')}")
    non_football_world_cups = (
        "basketball",
        "cricket",
        "esport",
        "fiba",
        "hockey",
        "ittf",
        "rugby",
        "table tennis",
        "t20",
    )
    world_cup_relevant = "world cup" in text and not any(
        blocker in text for blocker in non_football_world_cups
    )
    return (
        world_cup_relevant
        or "fifa" in text
        or text in {"soccer soccer", "football football", "soccer", "football"}
    )


def is_core_related_seed(tag: dict[str, Any]) -> bool:
    """Tags useful as one-hop relationship anchors."""
    text = normalized_text(f"{tag.get('label', '')} {tag.get('slug', '')}")
    return (
        "world cup" in text
        or "fifa" in text
        or text in {"soccer soccer", "football football", "soccer", "football"}
    )


def is_generic_sport_anchor(tag: dict[str, Any]) -> bool:
    """Generic tags help find relations but are too broad for event retrieval."""
    text = normalized_text(f"{tag.get('label', '')} {tag.get('slug', '')}")
    return text in {"soccer soccer", "football football", "soccer", "football"}


def is_relevant_related_tag(tag: dict[str, Any]) -> bool:
    return is_relevant_seed_tag(tag) and not is_generic_sport_anchor(tag)


@dataclass(frozen=True)
class Discovery:
    method: str
    keyword: str = ""
    tag: str = ""


class GammaClient:
    def __init__(
        self,
        base_url: str,
        timeout: float,
        max_retries: int,
        delay: float,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.delay = delay
        self.request_count = 0

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        query = urlencode(params or {}, doseq=True)
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{query}"

        for attempt in range(self.max_retries + 1):
            if self.delay > 0 and self.request_count > 0:
                time.sleep(self.delay)
            request = Request(
                url,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "polymarket-worldcup-research/1.0",
                },
            )
            try:
                self.request_count += 1
                with urlopen(request, timeout=self.timeout) as response:
                    body = response.read().decode("utf-8")
                return json.loads(body)
            except HTTPError as exc:
                retryable = exc.code == 429 or 500 <= exc.code < 600
                if not retryable or attempt >= self.max_retries:
                    detail = exc.read().decode("utf-8", errors="replace")[:500]
                    raise RuntimeError(
                        f"Gamma API returned HTTP {exc.code} for {url}: {detail}"
                    ) from exc
                retry_after = exc.headers.get("Retry-After")
                wait = float(retry_after) if retry_after else 2**attempt + random.random()
                eprint(f"HTTP {exc.code}; retrying in {wait:.1f}s")
                time.sleep(wait)
            except (URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt >= self.max_retries:
                    raise RuntimeError(f"Request failed for {url}: {exc}") from exc
                wait = 2**attempt + random.random()
                eprint(f"Network/JSON error; retrying in {wait:.1f}s: {exc}")
                time.sleep(wait)
        raise AssertionError("unreachable")


def fetch_all_tags(
    client: GammaClient,
    page_size: int,
    workers: int,
) -> list[dict[str, Any]]:
    tags_by_id: dict[str, dict[str, Any]] = {}
    offset = 0
    page_number = 0
    while True:
        offsets = [offset + index * page_size for index in range(workers)]

        def fetch_page(page_offset: int) -> tuple[int, Any]:
            payload = client.get(
                "/tags",
                {
                    "limit": page_size,
                    "offset": page_offset,
                    "order": "id",
                    "ascending": "true",
                },
            )
            return page_offset, payload

        with ThreadPoolExecutor(max_workers=workers) as executor:
            pages = sorted(executor.map(fetch_page, offsets), key=lambda item: item[0])

        reached_end = False
        batch_new_count = 0
        for _, page in pages:
            page_number += 1
            if not isinstance(page, list):
                raise RuntimeError("Unexpected /tags response: expected a JSON list")
            for tag in page:
                tag_id = clean_text(tag.get("id"))
                if tag_id and tag_id not in tags_by_id:
                    tags_by_id[tag_id] = tag
                    batch_new_count += 1
            if not page or len(page) < page_size:
                reached_end = True
                break
        if reached_end:
            break
        if batch_new_count == 0:
            raise RuntimeError("Tag pagination stopped making progress")
        offset += workers * page_size
        if page_number % 10 < workers:
            eprint(f"    tag snapshot: {len(tags_by_id)} tags fetched")
    return list(tags_by_id.values())


def fetch_related_tags(client: GammaClient, tag_id: str) -> list[dict[str, Any]]:
    payload = client.get(
        f"/tags/{tag_id}/related-tags/tags",
        {"status": "all", "omit_empty": "true"},
    )
    if not isinstance(payload, list):
        raise RuntimeError(f"Unexpected related-tags response for tag {tag_id}")
    return payload


def fetch_events_for_tag(
    client: GammaClient,
    tag: dict[str, Any],
    page_size: int,
) -> list[dict[str, Any]]:
    tag_id = clean_text(tag.get("id"))
    events_by_id: dict[str, dict[str, Any]] = {}
    cursor = ""
    seen_cursors: set[str] = set()
    while True:
        params: dict[str, Any] = {"tag_id": tag_id, "limit": page_size}
        if cursor:
            params["after_cursor"] = cursor
        payload = client.get("/events/keyset", params)
        if not isinstance(payload, dict):
            raise RuntimeError(f"Unexpected keyset response for tag {tag_id}")
        page = payload.get("events") or []
        for event in page:
            event_id = clean_text(event.get("id"))
            if event_id:
                events_by_id[event_id] = event
        next_cursor = clean_text(payload.get("next_cursor"))
        if not page or not next_cursor:
            break
        if next_cursor in seen_cursors:
            raise RuntimeError(f"Event keyset pagination loop for tag {tag_id}")
        seen_cursors.add(next_cursor)
        cursor = next_cursor
    return list(events_by_id.values())


def search_events(
    client: GammaClient,
    keyword: str,
    page_size: int,
    max_pages: int,
) -> list[dict[str, Any]]:
    events_by_id: dict[str, dict[str, Any]] = {}
    for page_number in range(1, max_pages + 1):
        payload = client.get(
            "/public-search",
            {
                "q": keyword,
                "page": page_number,
                "limit_per_type": page_size,
                "keep_closed_markets": 1,
                "search_profiles": "false",
                "search_tags": "false",
            },
        )
        if not isinstance(payload, dict):
            raise RuntimeError(f"Unexpected search response for {keyword!r}")
        page = payload.get("events") or []
        new_count = 0
        for event in page:
            event_id = clean_text(event.get("id"))
            if event_id and event_id not in events_by_id:
                events_by_id[event_id] = event
                new_count += 1
        pagination = payload.get("pagination") or {}
        has_more = bool(pagination.get("hasMore"))
        if not page or not has_more:
            break
        if new_count == 0:
            eprint(f"Search pagination made no progress for {keyword!r}; stopping")
            break
    else:
        eprint(
            f"WARNING: search for {keyword!r} reached --max-search-pages={max_pages}"
        )
    return list(events_by_id.values())


def fetch_event(client: GammaClient, event_id: str) -> dict[str, Any]:
    payload = client.get(f"/events/{event_id}")
    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected event response for event {event_id}")
    return payload


def fetch_event_tags(client: GammaClient, event_id: str) -> list[dict[str, Any]]:
    payload = client.get(f"/events/{event_id}/tags")
    if not isinstance(payload, list):
        raise RuntimeError(f"Unexpected event-tags response for event {event_id}")
    return payload


def tag_display(tag: dict[str, Any]) -> str:
    label = clean_text(tag.get("label"))
    slug = clean_text(tag.get("slug"))
    tag_id = clean_text(tag.get("id"))
    main = label or slug or tag_id
    details = ", ".join(part for part in (slug, tag_id) if part and part != main)
    return f"{main} [{details}]" if details else main


def text_matches(event: dict[str, Any], market: dict[str, Any]) -> str:
    haystack = normalized_text(
        " ".join(
            clean_text(value)
            for value in (
                event.get("title"),
                event.get("slug"),
                event.get("description"),
                market.get("question"),
                market.get("slug"),
                market.get("description"),
            )
        )
    )
    checks = {
        "2026": r"\b2026\b",
        "world cup": r"\bworld cup\b",
        "fifa": r"\bfifa\b",
        "golden boot": r"\bgolden boot\b",
        "golden ball": r"\bgolden ball\b",
        "golden glove": r"\bgolden glove\b",
    }
    return unique_join(label for label, pattern in checks.items() if re.search(pattern, haystack))


def build_row(
    event: dict[str, Any],
    market: dict[str, Any],
    tags: list[dict[str, Any]],
    discoveries: set[Discovery],
    retrieved_at: str,
) -> dict[str, Any]:
    event_slug = clean_text(event.get("slug"))
    event_url = f"https://polymarket.com/event/{event_slug}" if event_slug else ""
    return {
        "event_id": clean_text(event.get("id")),
        "market_id": clean_text(market.get("id")),
        "condition_id": clean_text(first_present(market, "conditionId", "condition_id")),
        "event_slug": event_slug,
        "event_title": clean_text(event.get("title")),
        "market_slug": clean_text(market.get("slug")),
        "question": clean_text(market.get("question")),
        "start_date": clean_text(first_present(market, "startDate", "startDateIso")),
        "end_date": clean_text(first_present(market, "endDate", "endDateIso")),
        "event_start_date": clean_text(event.get("startDate")),
        "event_end_date": clean_text(event.get("endDate")),
        "event_created_at": clean_text(first_present(event, "createdAt", "creationDate")),
        "market_created_at": clean_text(market.get("createdAt")),
        "market_closed_time": clean_text(market.get("closedTime")),
        "event_active": event.get("active", ""),
        "event_closed": event.get("closed", ""),
        "event_archived": event.get("archived", ""),
        "market_active": market.get("active", ""),
        "market_closed": market.get("closed", ""),
        "market_archived": market.get("archived", ""),
        "restricted": market.get("restricted", event.get("restricted", "")),
        "market_type_api": clean_text(market.get("marketType")),
        "sports_market_type_api": clean_text(market.get("sportsMarketType")),
        "volume": clean_text(first_present(market, "volumeNum", "volume")),
        "liquidity": clean_text(first_present(market, "liquidityNum", "liquidity")),
        "open_interest": clean_text(first_present(market, "openInterest", "open_interest")),
        "outcomes": readable_array(market.get("outcomes")),
        "outcome_prices": readable_array(market.get("outcomePrices")),
        "clob_token_ids": readable_array(market.get("clobTokenIds")),
        "event_tag_ids": unique_join(tag.get("id") for tag in tags),
        "event_tag_labels": unique_join(tag.get("label") for tag in tags),
        "event_tag_slugs": unique_join(tag.get("slug") for tag in tags),
        "source_method": unique_join(discovery.method for discovery in discoveries),
        "matched_keyword": unique_join(discovery.keyword for discovery in discoveries),
        "matched_tag": unique_join(discovery.tag for discovery in discoveries),
        "matched_text_terms": text_matches(event, market),
        "duplicate_event_ids": "",
        "polymarket_url": event_url,
        "include_flag": "",
        "exclusion_reason": "",
        "review_notes": "",
        "retrieved_at_utc": retrieved_at,
    }


def merge_duplicate_market(existing: dict[str, Any], incoming: dict[str, Any]) -> None:
    duplicate_ids = [existing.get("event_id"), incoming.get("event_id")]
    if existing.get("duplicate_event_ids"):
        duplicate_ids.extend(str(existing["duplicate_event_ids"]).split(";"))
    existing["duplicate_event_ids"] = unique_join(duplicate_ids)
    for field in (
        "source_method",
        "matched_keyword",
        "matched_tag",
        "matched_text_terms",
        "event_tag_ids",
        "event_tag_labels",
        "event_tag_slugs",
    ):
        values = str(existing.get(field, "")).split(";") + str(
            incoming.get(field, "")
        ).split(";")
        existing[field] = unique_join(values)


def write_csv(rows: list[dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def is_google_colab() -> bool:
    """Return True only when the script is running inside Google Colab."""
    try:
        import google.colab  # type: ignore[import-not-found]  # noqa: F401
    except ImportError:
        return False
    return True


def resolve_output_path(requested_output: Path | None) -> Path:
    """Mount Drive in Colab and select the effective CSV output path."""
    if not is_google_colab():
        return requested_output or LOCAL_DEFAULT_OUTPUT

    from google.colab import drive  # type: ignore[import-not-found]

    eprint("Google Colab detected: mounting Google Drive")
    drive.mount(str(COLAB_DRIVE_MOUNT), force_remount=False)

    output_path = requested_output or COLAB_DEFAULT_OUTPUT
    if not output_path.is_absolute():
        output_path = COLAB_DRIVE_MOUNT / "MyDrive" / output_path
    return output_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Discover candidate Polymarket markets for the 2026 FIFA World Cup."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=(
            "CSV output path. In Colab, the default is "
            "/content/drive/MyDrive/Polymarket_WorldCup_2026/data/raw/"
            "worldcup_market_candidates.csv; outside Colab, the default is "
            "./worldcup_market_candidates.csv. A relative Colab path is resolved "
            "inside MyDrive."
        ),
    )
    parser.add_argument(
        "--keyword",
        action="append",
        default=[],
        help=(
            "Replace the built-in keyword list; repeat the option as needed. "
            "Useful for a small test run."
        ),
    )
    parser.add_argument(
        "--extra-keyword",
        action="append",
        default=[],
        help="Add another public-search query; repeat the option as needed.",
    )
    parser.add_argument(
        "--skip-keyword-search", action="store_true", help="Disable public-search discovery."
    )
    parser.add_argument(
        "--skip-tag-search", action="store_true", help="Disable tag-based discovery."
    )
    parser.add_argument(
        "--skip-related-tags",
        action="store_true",
        help="Do not expand relevant FIFA/World Cup tag relationships.",
    )
    parser.add_argument(
        "--expand-all-related-tags",
        action="store_true",
        help="Use all one-hop related tags; can produce many false positives.",
    )
    parser.add_argument(
        "--skip-event-tag-enrichment",
        action="store_true",
        help="Do not call /events/{id}/tags when tags are absent from the event payload.",
    )
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument(
        "--tag-workers",
        type=int,
        default=4,
        help="Concurrent workers for the offset-paginated tag snapshot (default: %(default)s)",
    )
    parser.add_argument(
        "--event-workers",
        type=int,
        default=6,
        help="Concurrent workers for canonical event retrieval (default: %(default)s)",
    )
    parser.add_argument("--max-search-pages", type=int, default=50)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--max-retries", type=int, default=5)
    parser.add_argument(
        "--request-delay",
        type=float,
        default=0.05,
        help="Delay in seconds between API calls (default: %(default)s)",
    )
    parser.add_argument("--base-url", default=GAMMA_BASE_URL, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.page_size <= 0:
        parser.error("--page-size must be positive")
    if args.page_size > 100:
        parser.error("--page-size cannot exceed the Gamma API cap of 100")
    if args.max_search_pages <= 0:
        parser.error("--max-search-pages must be positive")
    if not 1 <= args.tag_workers <= 8:
        parser.error("--tag-workers must be between 1 and 8")
    if not 1 <= args.event_workers <= 12:
        parser.error("--event-workers must be between 1 and 12")
    return args


def main() -> int:
    args = parse_args()
    output_path = resolve_output_path(args.output)
    client = GammaClient(
        base_url=args.base_url,
        timeout=args.timeout,
        max_retries=args.max_retries,
        delay=args.request_delay,
    )
    discoveries_by_event: dict[str, set[Discovery]] = defaultdict(set)
    event_stubs: dict[str, dict[str, Any]] = {}

    base_keywords = args.keyword if args.keyword else DEFAULT_KEYWORDS
    keywords = list(dict.fromkeys(base_keywords + args.extra_keyword))
    if not args.skip_keyword_search:
        eprint(f"Keyword route: {len(keywords)} queries")
        for index, keyword in enumerate(keywords, start=1):
            events = search_events(client, keyword, args.page_size, args.max_search_pages)
            eprint(f"  [{index:02d}/{len(keywords):02d}] {keyword!r}: {len(events)} events")
            for event in events:
                event_id = clean_text(event.get("id"))
                if event_id:
                    event_stubs[event_id] = event
                    discoveries_by_event[event_id].add(
                        Discovery(method="keyword_search", keyword=keyword)
                    )

    if not args.skip_tag_search:
        eprint("Tag route: downloading the complete tag snapshot")
        all_tags = fetch_all_tags(client, args.page_size, args.tag_workers)
        seed_tags = {clean_text(tag.get("id")): tag for tag in all_tags if is_relevant_seed_tag(tag)}
        seed_tags = {tag_id: tag for tag_id, tag in seed_tags.items() if tag_id}
        eprint(f"  {len(all_tags)} total tags; {len(seed_tags)} relevant seed tags")

        # Do not retrieve every event under generic Football/Soccer. Those tags
        # are relationship anchors only; direct retrieval would pull the entire
        # sport and overwhelm the candidate review file.
        selected_tags = {
            tag_id: tag
            for tag_id, tag in seed_tags.items()
            if not is_generic_sport_anchor(tag)
        }
        tag_methods = {tag_id: "tag_search" for tag_id in selected_tags}
        if not args.skip_related_tags:
            for tag_id, tag in list(seed_tags.items()):
                if not is_core_related_seed(tag):
                    continue
                related = fetch_related_tags(client, tag_id)
                for related_tag in related:
                    if args.expand_all_related_tags or is_relevant_related_tag(related_tag):
                        related_id = clean_text(related_tag.get("id"))
                        if related_id and related_id not in selected_tags:
                            selected_tags[related_id] = related_tag
                            tag_methods[related_id] = "related_tag_search"
        eprint(f"  {len(selected_tags)} tags selected after related-tag expansion")

        for index, (tag_id, tag) in enumerate(
            sorted(selected_tags.items(), key=lambda item: tag_display(item[1]).casefold()),
            start=1,
        ):
            events = fetch_events_for_tag(client, tag, args.page_size)
            display = tag_display(tag)
            eprint(f"  [{index:02d}/{len(selected_tags):02d}] {display}: {len(events)} events")
            for event in events:
                event_id = clean_text(event.get("id"))
                if event_id:
                    event_stubs[event_id] = event
                    discoveries_by_event[event_id].add(
                        Discovery(method=tag_methods[tag_id], tag=display)
                    )

    if not discoveries_by_event:
        raise RuntimeError("No events were discovered. Check the API and search settings.")

    eprint(f"Canonical event fetch: {len(discoveries_by_event)} unique candidate events")
    rows_by_market: dict[str, dict[str, Any]] = {}
    retrieved_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    failures: list[str] = []
    event_ids = sorted(
        discoveries_by_event,
        key=lambda value: (0, int(value)) if value.isdigit() else (1, value),
    )

    def load_canonical_event(
        event_id: str,
    ) -> tuple[str, dict[str, Any] | None, list[dict[str, Any]], list[dict[str, Any]], str]:
        try:
            event = fetch_event(client, event_id)
            tags = event.get("tags") or []
            if not tags and not args.skip_event_tag_enrichment:
                tags = fetch_event_tags(client, event_id)
            markets = event.get("markets") or event_stubs.get(event_id, {}).get("markets") or []
            if not isinstance(markets, list):
                raise RuntimeError("event markets field is not a list")
            return event_id, event, tags, markets, ""
        except RuntimeError as exc:
            return event_id, None, [], [], str(exc)

    with ThreadPoolExecutor(max_workers=args.event_workers) as executor:
        loaded_events = executor.map(load_canonical_event, event_ids)
        for index, (event_id, event, tags, markets, error) in enumerate(
            loaded_events, start=1
        ):
            if error or event is None:
                failures.append(f"event {event_id}: {error or 'unknown error'}")
                continue
            for market in markets:
                market_id = clean_text(market.get("id"))
                if not market_id:
                    continue
                row = build_row(
                    event=event,
                    market=market,
                    tags=tags,
                    discoveries=discoveries_by_event[event_id],
                    retrieved_at=retrieved_at,
                )
                if market_id in rows_by_market:
                    merge_duplicate_market(rows_by_market[market_id], row)
                else:
                    rows_by_market[market_id] = row
            if index % 25 == 0 or index == len(discoveries_by_event):
                eprint(f"  fetched {index}/{len(discoveries_by_event)} events")

    if failures:
        preview = "\n".join(f"  - {failure}" for failure in failures[:10])
        raise RuntimeError(
            f"{len(failures)} canonical event fetches failed; CSV was not written.\n{preview}"
        )

    rows = sorted(
        rows_by_market.values(),
        key=lambda row: (
            clean_text(row.get("event_start_date")),
            clean_text(row.get("event_title")).casefold(),
            clean_text(row.get("question")).casefold(),
        ),
    )
    write_csv(rows, output_path)
    eprint(
        f"Done: {len(rows)} unique markets from {len(discoveries_by_event)} events; "
        f"{client.request_count} API requests"
    )
    print(output_path.resolve())
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        eprint("Interrupted")
        raise SystemExit(130)
    except Exception as exc:
        eprint(f"ERROR: {exc}")
        raise SystemExit(1)
