# V2 Acceptance Checklist and V1 Mapping

## Phase 0 acceptance

- [x] PJM RTO boundary and exclusions are explicit.
- [x] Forward horizon is 2026–2030 with `not_assessable` for unsupported years.
- [x] Historical demand, supply, and full-study cutoff pairs are declared.
- [x] Peak MW, nameplate/ICAP, UCAP, and requirement UCAP are distinct.
- [x] Allowed and prohibited claims are machine-readable and documented.
- [x] Substantive-result gates and failure conditions are defined.
- [x] Existing V1 components are mapped without being pre-accepted in V2.
- [x] README reports the V2 restart.

## V1 component map

| Existing component | V2 destination | V2 status |
|---|---|---|
| EIA-930 acquisition and normalization | Phases 1–4 | Revalidate after unified snapshot |
| EIA-860/860M ingestion | Phases 1–4 | Revalidate after unified snapshot |
| SQLite storage | Phase 3 | Extend for PJM forecast/capacity sources |
| Demand peak backtest | Phase 5 | Re-run against declared cutoffs |
| Project realization analysis | Phase 6 | Re-run from frozen snapshot |
| PJM ELCC class registry | Phase 6 | Match to delivery-year artifacts |
| Data-center scenarios | Phase 7 | Rebuild from frozen registered sources |
| Deterministic adequacy engine | Phase 8 | Correct UCAP/peak compatibility |
| Supply/full-model backtest contract | Phase 9 | Complete or name exact blocker |
| Monte Carlo and tornado sensitivity | Phase 10 | Replace substantive illustrative defaults |
| Existing reports and figures | Phase 11 | Regenerate with V2 metadata |
| Tests and CLI | Phase 12 | Consolidate into two workflows |

## Decision log

| Date | Decision | Reason |
|---|---|---|
| 2026-07-13 | Replace V1 execution order with V2 | Additional PJM capacity data was discovered late in V1 |
| 2026-07-13 | Permit full-study network access only in Phase 2 | Make acquisition complete, auditable, and reproducible |
| 2026-07-13 | Use PJM RTO only | Avoid incompatible state/LDA/system aggregation |
| 2026-07-13 | Use `not_assessable` for unsupported years | Prevent invented capacity paths |
| 2026-07-13 | Separate procured/required UCAP from peak MW | These quantities have different bases and cannot be directly subtracted |
| 2026-07-13 | Keep V1 illustrative fixtures | They remain valuable software regression tests, not findings |

Future decisions must be appended with date, decision, evidence, and affected
phase. Existing rows are not silently rewritten.
