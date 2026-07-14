# V3 Large-Load Sensitivities

## Decision

Phase 7 is accepted with one official near-term zero path and later screening paths that are either explicitly derived from the ISO-NE presentation or clearly labeled sensitivity-only.

## Scenarios

| Scenario | Class | 2026 | 2027 | 2028 | 2029 | 2030 |
|---|---|---:|---:|---:|---:|---:|
| iso_ne_celt2026_large_load_base | derived | 0.0 | 0.0 | 135.0 | 135.0 | 135.0 |
| iso_ne_celt2026_large_load_high | sensitivity_only | 0.0 | 0.0 | 180.0 | 180.0 | 180.0 |
| iso_ne_celt2026_large_load_low | sensitivity_only | 0.0 | 0.0 | 90.0 | 90.0 | 90.0 |
| iso_ne_celt2026_large_load_official_near_term_zero | official | 0.0 | 0.0 | n/a | n/a | n/a |

## Source-backed assumptions

- Included projects in the presentation are one 200 MW data center in NEMA through 2027 and one 85 MW general-electrification project through 2040.
- Immediate upcoming winter 2026/2027 and summer 2026 and 2027 impacts are zero because no listed project is under construction.
- Data centers use an explicit 70% utilization derate in the ISO-NE presentation.
- Medium-uncertainty projects typically map to 40-80% of reported nameplate after derating.

## Notes

- `iso_ne_celt2026_large_load_base`: Derived from the reported included-project nameplate inventory (200 MW data center, 85 MW general electrification), the medium-uncertainty 40-80% effective-nameplate range, and the explicit 70% data-center utilization factor.
- `iso_ne_celt2026_large_load_high`: Upper bound of the medium-uncertainty 40-80% effective-nameplate range combined with the explicit 70% data-center utilization factor.
- `iso_ne_celt2026_large_load_low`: Lower bound of the medium-uncertainty 40-80% effective-nameplate range combined with the explicit 70% data-center utilization factor.
- `iso_ne_celt2026_large_load_official_near_term_zero`: ISO-NE states that no listed project is under construction, so immediate upcoming winter 2026/2027 and summer 2026 and 2027 large-load impacts are zero.
