# V3 Quality Control and Boundary Reconciliation

Analysis snapshot: `v3-analysis-2026-07-13-qc1`

## Decision

Accepted with exclusions for downstream data-quality and backtest work. It is **not** an accepted adequacy result snapshot.

## Checks

- Hourly ISNE rows: 52,603
- Duplicate UTC intervals: 0
- UTC gaps: 4
- Repeated local labels (DST evidence): 0
- Six-sigma outliers: 0

## Boundary reconciliation

EIA-930 calendar maximum and CELT published seasonal peak are retained as distinct measures. For 2025 the difference is documented in the JSON report; no silent correction or join is made.

## Exclusions

- EIA-930 demand is accepted for interval-quality checks and later observed outcomes only; it is not substituted for CELT seasonal coincident peak.
- Deferred source members cannot enter substantive capacity or load calculations.
- No CSO-versus-net-ICR arithmetic is accepted until Phase 6 documents matching FCA, CCP, scope, and HQICC treatment.
