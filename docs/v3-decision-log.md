# V3 decision log

Rows are append-only. A correction adds a new row and references the superseded
decision rather than silently rewriting history.

| Date | ID | Decision | Evidence/reason | Affected phases |
|---|---|---|---|---|
| 2026-07-13 | V3-D001 | Replace PJM V2 with ISO New England V3 | PJM and ERCOT public sources were not reproducibly accessible; ISO-NE Phase 0 preflight passed | 0-12 |
| 2026-07-13 | V3-D002 | Permit network access only during bounded Phase 0 probes and complete Phase 2 acquisition | Prevent late, hidden downloads and make the source set auditable | 0, 2-12 |
| 2026-07-13 | V3-D003 | Use `ISO_NE_SYSTEM` / explicitly matched FCM scope | Prevent state, zone, control-area, and capacity-market boundary mixing | 1-12 |
| 2026-07-13 | V3-D004 | Preserve native ICR, HQICC, net ICR, representative net ICR, and CSO measures | They have different definitions and cannot inherit legacy PJM units | 1, 3-11 |
| 2026-07-13 | V3-D005 | Require an explicit FCA/CCP map | Calendar year, season, auction, and commitment period are not interchangeable | 1, 3-11 |
| 2026-07-13 | V3-D006 | Treat EIA respondent `ISNE` as a candidate observed-demand series pending reconciliation | EIA and ISO-NE published series may differ in timing, revisions, or boundary | 1, 3-5, 10 |
| 2026-07-13 | V3-D007 | Exclude EIA generators without explicit ISO-NE membership evidence | State location is not an FCM/control-area membership rule | 1, 3, 4, 6, 8-10 |
| 2026-07-13 | V3-D008 | Keep V1/V2 code and outputs as quarantined development evidence | Algorithms may be reusable, but legacy inputs, terms, and findings are prohibited | 1-12 |
| 2026-07-13 | V3-D009 | Use generic `large_load` unless an official source explicitly classifies a load as data-center | Avoid unsupported attribution and double counting | 1, 3, 4, 7-11 |
| 2026-07-13 | V3-D010 | Keep the end-to-end historical test `not_assessable` until publication vintages are audited | A current rolling workbook is not proof of a preserved pre-cutoff view | 1, 4, 10 |
