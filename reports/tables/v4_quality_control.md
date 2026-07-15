# V4 Historical Quality and BA Boundary Audit

Audit id: `v4-quality-release-2026-07-15`

## Decision

This audit classifies BA-years for descriptive historical screening only. It does not authorize any transmission or adequacy claim.

## Summary

- BA count: 55
- BA-year rows: 376
- Hourly balance rows: 3,258,790
- Issue rows: 7,523
- Accepted for historical screening: 201
- Accepted with exclusions: 113
- Not assessable: 62

## Notes

- Negative-demand EIA-930 rows remain preserved separately in ba_hourly_balance_issue and are treated as machine-readable exclusions rather than coerced values.
- Coverage and gaps are assessed on source-reported fixed-EST local labels so the audit follows preserved EIA-930 timestamp semantics.
- Accepted_for_historical_screening means the BA-year can enter descriptive historical screening only; it is not a reliability or adequacy approval.
- EIA-calculated regional and US48 aggregates are classified in eia930_entity and excluded from BA-level arithmetic.
