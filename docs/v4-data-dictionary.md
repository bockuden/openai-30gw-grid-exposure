# V4 Data Dictionary

| Field | Meaning |
|---|---|
| `annual_peak_demand_mw` | Observed historical annual peak BA demand in MW |
| `peak_hour_net_generation_to_demand_ratio` | Ratio of observed net generation to demand in the annual peak hour |
| `peak_period_net_import_share_pct` | Share of annual-peak demand supplied by net imports in the annual peak hour, when positive |
| `allocation_mw` | Scenario-assigned AI incremental peak MW for a BA |
| `scenario_peak_mw` | Baseline peak plus AI incremental peak MW |
| `planned_additions_nameplate_mw_through_2030` | Cumulative current-vintage proposed nameplate with reported operating dates after the source cutoff and through 2030 |
| `planned_retirements_nameplate_mw_through_2030` | Future retirements through 2030 when published by the accepted source; otherwise null/not assessable |
| `exposure_level` | Declared descriptive label derived from peak-growth and import-dependence thresholds |
| `accepted_with_exclusions` | BA-year passed into descriptive screening but carries machine-readable exclusions |
| `unallocated_or_geographically_unknown_mw` | Portion of the 30-GW target not supported by automatic geographic evidence |
