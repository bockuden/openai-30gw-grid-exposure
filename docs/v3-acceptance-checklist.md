# V3 acceptance checklist

## Phase 0 — source access

- [x] Exact direct URLs are frozen before acquisition.
- [x] All 19 members passed HTTP, MIME, and signature preflight outside the sandbox.
- [x] EIA-930 returned respondent `ISNE`.
- [x] CELT and Forecast Data vintages 2023-2026 are accessible.
- [x] ICR and FCA obligation workbooks share FCA 14-18 coverage.

## Phase 1 — contracts and quarantine

- [x] ISO-NE demand and FCM capacity boundaries are explicit.
- [x] Summer, winter, FCA, and CCP labels and joins are explicit.
- [x] Peak, nameplate, seasonal capability, ICR, HQICC, net ICR,
  representative net ICR, and CSO are distinct measures.
- [x] Allowed/prohibited claims and `not_assessable` failure behavior are
  machine-readable.
- [x] Normalized tables, lineage fields, permitted joins, and prohibited joins
  are declared.
- [x] V2 configs, legacy reports, and legacy snapshot path patterns are marked
  archived/non-input.
- [x] Every reusable implementation component has one explicit V3 status and
  required change.
- [x] V3 registry validation rejects PJM/ERCOT artifact IDs, hosts, terms, and
  capacity units before acquisition.
- [x] V3 snapshot validation rejects V1/V2 IDs, unknown members, legacy URLs,
  incompatible units, and non-`ISNE` EIA payloads.
- [x] EIA acquisition explicitly forwards the configured `ISNE` respondent.
- [x] README and English/Russian plans report the same phase state.

## Gates carried forward

- [x] Phase 2 freezes complete immutable snapshot `v3-2026-07-13` (19/19 members).
- [ ] Phase 3 parses every required source offline with row-level lineage.
- [ ] Phase 4 reconciles demand/capacity boundaries and freezes an analysis snapshot.
- [ ] Phases 5-10 use only the accepted analysis snapshot.
- [ ] Phase 11 regenerates every substantive report from V3 inputs.
- [ ] Phase 12 proves a clean offline build and release.
