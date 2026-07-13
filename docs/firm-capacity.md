# Firm Capacity and Project Realization

## Boundary

EIA-860/EIA-860M reports generator inventory attributes such as nameplate,
summer capability, and winter capability. Those fields are not PJM Accredited
UCAP and must not be used as firm capacity by default.

The capacity ledger therefore requires an explicit audited capacity basis in
MW, a PJM capacity class or resource-specific accreditation, a source and
delivery-year vintage, and a component role: existing, planned addition,
retirement, or import support. The code fails if a generator component has no
`CapacityCredit`; it never reads `GeneratorRecord.nameplate_mw` as the
accredited basis implicitly.

## Official class-rating registry

[`configs/capacity_credits.yaml`](../configs/capacity_credits.yaml) contains
the final PJM ELCC class ratings for the 2026/2027 delivery year and third
incremental auction. They are Accredited UCAP fractions for specific PJM
classes, including 38% onshore wind, 10% fixed-tilt solar, 95% nuclear, and
77% gas combined cycle. They are not generic technology availability factors.

The registry intentionally has no automatic EIA technology mapping. An EIA
`Natural Gas` record can represent several PJM classes, while an EIA solar
record does not establish fixed versus tracking configuration. Some PJM classes
are resource-specific and deliberately remain without a class value.

Import support is explicitly `0 MW` as a `sensitivity_only` choice to avoid
double counting. A nonzero value needs its own PJM-compatible source.

## Project-realization observation

Local SQLite stores two immutable EIA-860M inventories: May 2024
(`eia860m-20240501-8086aaefdff5`) and May 2026
(`eia860m-20260501-46ff71d90723`). For projects reported as `proposed` and
source-BA `PJM` in May 2024, matching `(plant_id_eia, generator_id)` in May
2026 produces:

| Outcome | Projects | Planned nameplate context |
|---|---:|---:|
| Completed (operating/out-of-service/standby) | 98 | 4,743.4 MW |
| Canceled/retired | 34 | included in original project set |
| Pending | 107 | included in original project set |
| Not observed under the same key | 2 | included in original project set |
| Total proposed 2024 cohort | 241 | 17,840.3 MW |

Among the 132 observed completed-or-canceled projects, the completion rate is
74.24%. For completed projects with both dates, mean reported delay is 3.62
months. These are descriptive vintage outcomes, not probabilities or firm MW.
The derived records are in
[`reports/tables/pjm_project_realization_may2024_to_may2026.json`](../reports/tables/pjm_project_realization_may2024_to_may2026.json).

```powershell
python -m grid_stress_test.models.firm_capacity `
  --planned-manifest-id eia860m-20240501-8086aaefdff5 `
  --later-manifest-id eia860m-20260501-46ff71d90723 `
  --database-path data/processed/grid_stress_test.sqlite `
  --output-path reports/tables/pjm_project_realization_may2024_to_may2026.json
```

## Limitations

- A match by EIA plant/generator ID can miss renamed, reconfigured, split, or
  aggregated projects; `not_observed` is not automatically cancellation.
- The source-BA rule is a conservative physical-boundary proxy, not a market
  eligibility crosswalk.
- One 2024-to-2026 cohort must not be extrapolated without older vintages and
  selection-bias analysis.
- This stage does not yet produce a system firm-capacity total or reserve margin.

## References

- [PJM final 2026/2027 ELCC class ratings](https://www.pjm.com/-/media/DotCom/planning/res-adeq/elcc/2026-27-3ia-elcc-class-ratings.pdf)
- [PJM ELCC process](https://www.pjm.com/planning/resource-adequacy-planning/effective-load-carrying-capability)
- [NERC 2025 Long-Term Reliability Assessment](https://www.nerc.com/globalassets/our-work/assessments/nerc_ltra_2025.pdf)
