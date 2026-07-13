# V3 Capacity Ledger and Supply Backtest

## Decision

Phase 6 is accepted for ISO-NE native-measure ledgering and leakage-safe project-realization backtesting. Nameplate inventory remains separate from ICR, net ICR, and resource qualified capacity.

## Generator normalization

- `eia860_annual_2023`: deferred; preserved but not accepted for V3 membership filtering.
- `eia860_annual_2024`: deferred; preserved but not accepted for V3 membership filtering.
- `eia860m_2024_05`: 35905 rows, 2587 ISO-NE included rows, 102 included proposed rows, 52,831.900 MW included nameplate
- `eia860m_2026_05`: 39355 rows, 2783 ISO-NE included rows, 60 included proposed rows, 55,031.200 MW included nameplate

## Official ledger

| FCA | CCP | Official qualified MW | Existing generator MW | Non-existing generator MW | Demand MW | Import MW | Retirement analyzed MW | Net ICR MW | Surplus vs net ICR MW | Reconciled |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 14 | 2023-2024 | 37,654.112 | 29,747.534 | 2,214.560 | 1,245.398 | 4,446.620 | 279.256 | 32,490.000 | 5,164.112 | yes |
| 15 | 2024-2025 | 38,448.029 | 28,554.477 | 2,961.078 | 3,300.022 | 3,632.452 | 241.526 | 33,270.000 | 5,178.029 | yes |
| 16 | 2025-2026 | 37,036.021 | 28,771.719 | 1,353.720 | 3,346.054 | 3,564.528 | 258.502 | 31,645.000 | 5,391.021 | yes |
| 17 | 2026-2027 | 37,102.138 | 29,214.396 | 1,128.426 | 3,086.450 | 3,672.866 | 20.362 | 30,305.000 | 6,797.138 | yes |
| 18 | 2027-2028 | 35,734.759 | 29,055.414 | 1,448.657 | 2,705.832 | 2,524.856 | 477.908 | 30,550.000 | 5,184.759 | yes |

## Supply backtest

- Scope: ISO-NE BA-code included records only
- Proposed units in May 2024 included cohort: 102
- Completed by May 2026: 59
- Canceled by May 2026: 11
- Pending by May 2026: 32
- Not observed by matching key: 0
- Completion rate of observed outcomes: 84.29%
- Mean delay months: 2.92

## Metadata note

- FCA resource-status categories captured: Existing=6237, New=1548
