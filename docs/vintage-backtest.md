# V3 ISO-NE Capacity Ledger and Supply Backtest

## Scope and reproducibility

Phase 6 is the active ISO-NE supply-side phase. It does two things in one
offline command:

- builds an official resource-qualified capacity ledger from ISO-NE FCA, ICR,
  HQICC, net ICR, and retirement sources;
- runs a leakage-safe project-realization backtest from preserved EIA-860M
  May 2024 to May 2026 vintages.

Run it after Phases 2-5:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli capacity-ledger-v3 `
  --database-path data/processed/v3_iso_ne.sqlite `
  --output-dir reports/tables
```

Outputs:

- `reports/tables/v3_capacity_ledger.csv`
- `reports/tables/v3_capacity_ledger_summary.json`
- `reports/tables/v3_supply_backtest_summary.json`
- `reports/tables/v3_supply_backtest_outcomes.json`
- `reports/tables/v3_capacity_ledger.md`

## Native-measure rules

The phase preserves native measures instead of forcing one basis into another:

- `FCA qualified capacity` remains the official resource-level total.
- `ICR`, `HQICC`, and `net ICR` remain separate ISO-NE requirement measures.
- EIA-860M `nameplate`, `summer capability`, and `winter capability` remain
  inventory measures only.
- No nameplate total is presented as planning capacity.

The annual EIA-860 generator workbooks remain preserved but deferred. They do
not expose the monthly `Balancing Authority Code` field required for explicit
ISO-NE membership evidence, so they are not accepted as Phase 6 membership
inputs.

## Official ledger results

The phase now reconciles five common capacity commitment periods, FCA 14 through
FCA 18. For each one, the decomposition exactly matches the published
resource-level official total.

| FCA | CCP | Official qualified MW | Existing generator MW | Non-existing generator MW | Demand MW | Import MW | Retirement analyzed MW | Net ICR MW | Surplus vs net ICR MW |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 14 | 2023-2024 | 37,654.112 | 29,747.534 | 2,214.560 | 1,245.398 | 4,446.620 | 279.256 | 32,490.000 | 5,164.112 |
| 15 | 2024-2025 | 38,448.029 | 28,554.477 | 2,961.078 | 3,300.022 | 3,632.452 | 241.526 | 33,270.000 | 5,178.029 |
| 16 | 2025-2026 | 37,036.021 | 28,771.719 | 1,353.720 | 3,346.054 | 3,564.528 | 258.502 | 31,645.000 | 5,391.021 |
| 17 | 2026-2027 | 37,102.138 | 29,214.396 | 1,128.426 | 3,086.450 | 3,672.866 | 20.362 | 30,305.000 | 6,797.138 |
| 18 | 2027-2028 | 35,734.759 | 29,055.414 | 1,448.657 | 2,705.832 | 2,524.856 | 477.908 | 30,550.000 | 5,184.759 |

Interpretation:

- `Official qualified MW` is a decomposition of the published FCA workbook.
- `Surplus vs net ICR MW` is descriptive only at this phase; it does not yet
  combine with Phase 5 demand outcomes into a full adequacy backtest.
- `Retirement analyzed MW` is reported separately and is not subtracted again
  from the qualified total because the official FCA total already reflects the
  published resource set.

## Leakage-safe supply backtest

The historical cutoff is fixed at `2024-06-01T00:00:00Z`.

- Source-side inventory: preserved `eia860m_2024_05`
- Outcome-side truth: preserved `eia860m_2026_05`
- Membership scope: ISO-NE included rows only, using source `Balancing
  Authority Code = ISNE`

Observed outcomes for the included proposed cohort:

- Proposed units in May 2024: `102`
- Completed by May 2026: `59`
- Canceled by May 2026: `11`
- Pending by May 2026: `32`
- Not observed by matching key: `0`
- Completion rate of completed-or-canceled outcomes: `84.29%`
- Mean delay for completed units: `2.92` months
- Proposed included nameplate: `3,244.4 MW`
- Completed included nameplate: `1,627.8 MW`

These are historical **inventory-vintage** outcomes, not firm-capacity
estimates.

## What remains incomplete

Phase 6 is enough to support native-measure ledgering and supply realization.
It is not yet a full adequacy backtest because:

- the demand side still uses the explicit Phase 5 proxy-only bridge;
- the ledger has not yet been combined with large-load sensitivities from Phase 7;
- no end-to-end historical demand-plus-capacity replay has been accepted yet.

Those pieces are the next phases, not missing hidden work inside Phase 6.
