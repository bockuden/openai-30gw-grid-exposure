# V3 Deterministic Adequacy Screening

## Status

Analysis snapshot: `v3-analysis-2026-07-13-qc1` (`accepted_with_exclusions`).

Every row is `not_assessable` as an adequacy conclusion: the frozen snapshot was accepted with exclusions, not accepted for adequacy arithmetic. The displayed calculations are an audit-friendly screening sensitivity.

## Method

For an available FCA period, `derived incremental requirement = incremental large-load MW * (official net ICR / matching CELT summer peak)`. This preserves the published period's requirement-to-peak relationship; it does not reproduce ISO-NE's ICR process.

## Scenario results

| Year | Scenario | Class | Status | FCA | Large load MW | Qualified MW | Net ICR MW | Derived requirement add MW | Adjusted surplus MW | Margin change pp |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2026 | iso_ne_celt2026_large_load_base | derived | not_assessable | 17 | 0.0 | 37,102.1 | 30,305.0 | 0.0 | 6,797.1 | 0.0 |
| 2027 | iso_ne_celt2026_large_load_base | derived | not_assessable | 18 | 0.0 | 35,734.8 | 30,550.0 | 0.0 | 5,184.8 | 0.0 |
| 2028 | iso_ne_celt2026_large_load_base | derived | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2029 | iso_ne_celt2026_large_load_base | derived | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2030 | iso_ne_celt2026_large_load_base | derived | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2026 | iso_ne_celt2026_large_load_high | sensitivity_only | not_assessable | 17 | 0.0 | 37,102.1 | 30,305.0 | 0.0 | 6,797.1 | 0.0 |
| 2027 | iso_ne_celt2026_large_load_high | sensitivity_only | not_assessable | 18 | 0.0 | 35,734.8 | 30,550.0 | 0.0 | 5,184.8 | 0.0 |
| 2028 | iso_ne_celt2026_large_load_high | sensitivity_only | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2029 | iso_ne_celt2026_large_load_high | sensitivity_only | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2030 | iso_ne_celt2026_large_load_high | sensitivity_only | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2026 | iso_ne_celt2026_large_load_low | sensitivity_only | not_assessable | 17 | 0.0 | 37,102.1 | 30,305.0 | 0.0 | 6,797.1 | 0.0 |
| 2027 | iso_ne_celt2026_large_load_low | sensitivity_only | not_assessable | 18 | 0.0 | 35,734.8 | 30,550.0 | 0.0 | 5,184.8 | 0.0 |
| 2028 | iso_ne_celt2026_large_load_low | sensitivity_only | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2029 | iso_ne_celt2026_large_load_low | sensitivity_only | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2030 | iso_ne_celt2026_large_load_low | sensitivity_only | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2026 | iso_ne_celt2026_large_load_official_near_term_zero | official | not_assessable | 17 | 0.0 | 37,102.1 | 30,305.0 | 0.0 | 6,797.1 | 0.0 |
| 2027 | iso_ne_celt2026_large_load_official_near_term_zero | official | not_assessable | 18 | 0.0 | 35,734.8 | 30,550.0 | 0.0 | 5,184.8 | 0.0 |
| 2028 | iso_ne_celt2026_large_load_official_near_term_zero | official | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2029 | iso_ne_celt2026_large_load_official_near_term_zero | official | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| 2030 | iso_ne_celt2026_large_load_official_near_term_zero | official | not_assessable | n/a | n/a | n/a | n/a | n/a | n/a | n/a |

## Interpretation boundary

- A zero near-term large-load increment is a source-backed project-timing statement, not a statement that no generation is planned.
- The 2028-2030 large-load paths are derived or sensitivity-only. The frozen snapshot lacks matching later FCA/net-ICR periods, so no adequacy result is emitted for them.
- A small MW increment can be small relative to total qualified capacity yet material relative to the remaining surplus. This report displays both quantities rather than presuming either outcome.
