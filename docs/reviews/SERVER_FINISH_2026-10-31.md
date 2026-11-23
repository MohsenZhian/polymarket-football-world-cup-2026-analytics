# Server work completed — 2026-10-31

Both authorised tasks are complete. Full build passed all 84 checks (73 original
and 11 new) before atomic replacement. The original database and code remain in
backup_before_finish_20261031/. No raw data was re-downloaded or deleted.

Analytical corrections: exact timestamp separation of conversion and post-final
participation; mature-only quality and seven-day sensitivity; entry-week/gateway
stratification and common-support standardisation; removal of outcome-derived
player-absence filtering; calibration bin counts, absolute error and 1,000
fixture-cluster bootstrap draws; first-direction outcome distinguished from
whole-position P&L and recorded-close timing; after-final entrant sensitivity;
P&L coverage; eligible follow-up denominators for conversion curves beyond 30
days. Rolling 168 hours can span eight New York dates, so the highest first-week
tier now says 4+ dates rather than 4–7. Membership is unchanged.

Fresh construction: separate bootstrap database with no enrichment dependency;
enrichment readers default to it; complete candidate build and mandatory final
tests. Verified on 14 private sampled wallets, with 4 bootstrap checks, 15
sample/common checks, 9 exact-boundary cases using actual wallet SQL, and 6
controlled accounting cases using actual position SQL. Final mart edits and
exporter were rechecked on the sample. Archive relocation to a different absolute
root passed all sample/common checks and external-view path assertions.

A full production rebuild was additional verification, NOT required merely to
update the analysis tables. A targeted rebuild plus the clean fixture would have
sufficed for those changes.

Recomputed snapshot: 784,766,294 activity records; 41,611 WC markets;
526,883 wallets; 45,521,115 WC trade rows.
Among 41,445 30-day converters, 25,342 have overlapping feature/outcome windows
and 3,661 first convert inside the post-final window. These associations must
not be interpreted causally. Mature normal-tournament converters: participation
840/4,661 (18.02%) for one active date versus 905/1,328 (68.15%) for 10+ dates.
First-week standardised tournament rates are 6.97%, 13.73%, 30.80% for 1, 2–3,
4+ dates, using common entry-week x gateway-family strata with >=20 per tier;
see exported coverage, residual confounding remains.
17,762 of 41,110 eligible normal converters converted before recorded entry-market
close. Close is only a knowledge-time proxy.
Calibration main markets: 312 markets/104 fixtures; observed-minus-predicted bias
-0.178 percentage points; weighted absolute bin gap 3.763 points. Appendix only,
with sparse-bin counts and fixture resampling uncertainty.

outputs/server_finish_20261031/ holds 30 aggregate/input CSVs, manifest and README,
approximately 3.2 MB, with no exported wallet IDs/addresses. Every CSV hash and
parsed row count was checked. Manifest records schemas, code hashes, cutoff,
market-universe hash and private wallet-map fingerprint.

Evidence logs: build_full_20261031.log; fresh_build_20261031_v3.log;
sample_final_marts_20261031.log; archive_relocation_20261031.log;
export_full_20261031.log. Earlier failed fixture attempts are retained: a
text/binary sample wallet join and unsupported correlated GROUP BY ALL in a new
test were fixed; production data was unaffected.

After the owner instructed VPS-only work, outputs stayed on the server and no
files were copied to the Mac. Before that instruction, only the approximately
28 KB Google Trends cache was copied locally. No bulk download or external-disk
transfer has started. Server remains running; no commit/push.

Remaining: choose findings, charts, narrative, README/release review, then a
separately authorised complete archive transfer and hash/read verification before
server deletion. No further full rebuild is planned. The small exports support
chart creation without the VPS.

To reconnect raw/staging views after preserving the project layout on an archive:
WORLD_CUP_ROOT=/absolute/archive/project python scripts/relocate_raw_views.py
Materialised facts/marts are not rebuilt. This path was tested on the fixture.
