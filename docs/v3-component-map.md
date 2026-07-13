# V1/V2 to V3 component map

The machine-readable map is
[`configs/v3_component_map.json`](../configs/v3_component_map.json). A status
permits only the reuse explicitly named in that row; it does not pre-approve the
component's legacy boundary assumptions or outputs.

| Component | V3 phase | Status | Main requirement |
|---|---:|---|---|
| Immutable acquisition engine | 2 | Approved with V3 guard | V3 defaults and final manifest workflow |
| EIA-930 client/normalizer | 3 | Requires V3 refactor | Keep generic API machinery; replace PJM normalization with ISNE |
| EIA-860/860M adapter | 3 | Requires V3 refactor | Explicit ISO-NE membership crosswalk |
| SQLite storage | 3 | Requires schema extension | CELT, ICR, CSO, lineage, and analysis-snapshot tables |
| Demand backtest | 5 | Algorithm only | CELT vintages and ISO-NE seasonal definitions |
| Supply backtest | 6 | Algorithm only | ISO-NE cohort and capacity bases |
| Full-model backtest | 10 | Algorithm only | Matched historical CELT/ICR/CSO vintages |
| Data-center scenarios | 7 | Archived non-input | Replace with source-backed generic large-load treatment |
| Deterministic engine | 8 | Algorithm only | Reconciled ISO-NE measures and `not_assessable` gates |
| Probabilistic engine | 9 | Algorithm only | Sourced distributions, calibration, and convergence |
| Legacy contract models | 3 | Requires V3 refactor | Remove PJM membership, region, timezone, and unit assumptions |
| Legacy reports and figures | 11 | Archived non-input | Regenerate from frozen V3 analysis snapshot |
| Legacy tests and fixtures | 12 | Regression fixture only | Add V3 fixtures; never treat legacy outputs as findings |
| CLI | 2 | Requires V3 refactor | V3 defaults and one later offline-build command |
