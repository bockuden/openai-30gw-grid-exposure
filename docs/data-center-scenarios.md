# V3 ISO-NE Large-Load Sensitivities

## Scope

Phase 7 replaces the old PJM data-center page with ISO-NE-specific large-load
assumptions. The active source is ISO-NE's **Final Draft 2026 Large Load
Forecast** presentation from March 27, 2026.

This stage does **not** claim to publish an official ISO-NE annual MW path for
2028-2030. Instead it separates:

- an official near-term zero statement,
- one derived screening path from the published included-project inventory and
  derating guidance,
- and explicit `sensitivity_only` low/high variants.

The machine-readable outputs are:

- `reports/tables/v3_large_load_scenarios.csv`
- `reports/tables/v3_large_load_scenarios.json`
- `reports/tables/v3_large_load_scenarios.md`

## Source-backed assumptions

The ISO-NE presentation states:

- prospective large loads in New England remain limited in number and scale;
- included projects must be at least 20 MW and have entered a formal study
  agreement;
- listed projects are one `200 MW` NEMA data center through 2027 and one
  `85 MW` general-electrification project through 2040;
- none of the listed projects are currently under construction, so the
  immediate upcoming winter `2026/2027` and summer `2026` and `2027` impacts
  are zero;
- data centers currently use a `70%` capacity-utilization derate;
- medium-uncertainty projects typically reduce to `40-80%` of reported
  nameplate after derating.

Because the presentation does not publish a full annual peak-MW trajectory after
the CELT waterfall, later years are handled as derived or sensitivity-only
screening paths rather than as official ISO-NE forecasts.

## Active paths

| Scenario | Class | 2026 | 2027 | 2028 | 2029 | 2030 | Meaning |
|---|---|---:|---:|---:|---:|---:|---|
| `iso_ne_celt2026_large_load_official_near_term_zero` | official | 0 | 0 | n/a | n/a | n/a | ISO-NE source-backed near-term exclusion because no listed project is under construction |
| `iso_ne_celt2026_large_load_base` | derived | 0 | 0 | 135 | 135 | 135 | Derived from 200 MW data center + 85 MW general electrification, 60% milestone factor, and 70% data-center utilization |
| `iso_ne_celt2026_large_load_low` | sensitivity_only | 0 | 0 | 90 | 90 | 90 | Lower bound using the 40% end of ISO-NE's medium-uncertainty range |
| `iso_ne_celt2026_large_load_high` | sensitivity_only | 0 | 0 | 180 | 180 | 180 | Upper bound using the 80% end of ISO-NE's medium-uncertainty range |

All values are MW peak increments for screening. They are not company
commissioning forecasts, not annual energy conversions, and not blackout
probabilities.

## Timing and double counting

- The official source explicitly excludes non-construction projects from the
  immediate upcoming winter `2026/2027` and summer `2026` and `2027` periods.
- The later `2028-2030` values are held flat because the source provides no
  more detailed annual MW timing after the near-term exclusion rule.
- No public project announcement, national LBNL data-center energy figure, or
  other external proxy is added on top of the ISO-NE large-load waterfall.

## Why the label is `large_load`

The V3 contract permits the `data_center` label only with explicit source
classification. This presentation includes one explicit data-center project, but
the stage output remains an aggregate `large_load` path because the second
included project is general electrification and the published forecast process
combines both in one waterfall treatment.

That keeps the project honest: the page reflects what ISO-NE actually published,
not a stronger attribution than the source supports.
