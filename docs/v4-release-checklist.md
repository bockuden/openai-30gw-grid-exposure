# V4 Release Checklist

Release audit date: 2026-07-15

## Reproducibility

- [x] Complete immutable snapshot `v4-2026-07-14` verified: 87 source members.
- [x] One resumable acquisition command documented.
- [x] One offline `build-v4` command rebuilds phases 3-10.
- [x] Clean offline rebuild completed in approximately 470 seconds on the release workstation.
- [x] Canonical LF/UTF-8 output hashes recorded in `v4_offline_build_manifest.json`.

## Correctness gates

- [x] 13 EIA regional aggregates and `US48` excluded from BA arithmetic.
- [x] `aggregate_rows_in_ba_table = 0`.
- [x] All seven scenarios reconcile to exactly 30,000 MW including the unknown residual.
- [x] Proposed additions are cumulative after the May 2026 cutoff through 2030.
- [x] Unsupported future retirements remain null and `not_assessable`.
- [x] All 1,634 generator realization outcomes reconcile across status buckets.

## Clean environment

- [x] Full local suite: 115 passed.
- [x] Clean clone: 114 passed, 1 intentional V3 integration skip.
- [x] CLI help works in the clean clone.
- [x] GitHub Actions runs without an API key or network data acquisition.
- [x] `.env`, raw data, processed databases, caches, and local release clones are ignored.
- [x] No credential is present in the committed diff.

## Publication boundary

- [x] MIT license and third-party source terms are stated.
- [x] README and generated documents use portable relative links.
- [x] V3 and V4 retain distinct commands, databases, reports, and plans.
- [x] The full 30 GW remains geographically unknown in the source-backed site floor.
- [x] The package does not claim transmission capability, firm capacity, adequacy, or blackout probability.
