# V4 Methodology

V4 is a balancing-authority-level allocation-sensitivity and exposure screen for transparent hypothetical allocations of OpenAI's publicly reported 30-GW compute ambition by 2030.

## Method summary

1. Acquire reproducible automatic artifacts into an immutable snapshot.
2. Normalize hourly BA balance observations, generator vintages, and OpenAI target evidence into a dedicated SQLite database.
3. Audit BA-year quality and retain explicit `accepted_for_historical_screening`, `accepted_with_exclusions`, and `not_assessable` boundaries.
4. Build descriptive historical baseline metrics.
5. Preserve the OpenAI evidence ledger and the explicit geographically unknown residual.
6. Create reconciliation-safe allocation scenarios totaling 30,000 MW including the residual bucket.
7. Convert the latest eligible baseline BA rows into descriptive 2030 scenario exposure rows.
8. Run robustness checks for weather-year stability, missing-data sensitivity, and project realization across vintages.

## Current audited scope

- BA-year rows audited: 376
- Accepted for historical screening: 201
- Accepted with exclusions: 113
- Not assessable: 62
- 2030 geographically unknown MW in automatic core: 30,000

## Claim boundary

V4 does not publish resource adequacy, blackout probability, transfer capability, or a physical statement that a BA can import a stated number of MW.
