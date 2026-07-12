# Data Dictionary

Source adapters may retain source-specific staging fields. Modeling, backtesting,
and reporting consume only the following canonical fields.

## `source_manifest`

One row per immutable downloaded artifact.

| Field | Type | Required | Definition |
|---|---|---:|---|
| `source_id` | string | yes | Stable project identifier, e.g. `eia930-pjm-2025-07`. |
| `source_url` | HTTPS URL | yes | Direct or canonical source page. |
| `published_at` | aware datetime | no | Publication/release timestamp when known. |
| `retrieved_at` | aware datetime | yes | Project retrieval timestamp. |
| `sha256` | string | yes | 64-character lowercase SHA-256 digest. |
| `geographic_scope` | string | yes | Artifact coverage, not inferred project scope. |
| `temporal_coverage_start` / `end` | aware datetimes | together | First and last covered instants. |
| `units` | string | yes | Source units or `mixed`. |
| `local_path` | string | yes | Ignored local raw-artifact path. |
| `notes` | string | no | Release caveats, revisions, or schema notes. |

Primary key: `source_id`.

## `hourly_demand`

One row per EIA-930 PJM BA hour-ending interval.

| Field | Type | Required | Definition |
|---|---|---:|---|
| `ba_code` | string | yes | `PJM` for the MVP. |
| `interval_end_local` | aware datetime | yes | PJM local hour ending, including offset. |
| `interval_end_utc` | aware datetime | yes | Same instant converted to UTC. |
| `reporting_timezone` | string | yes | `America/New_York`. |
| `demand_mw` | float | yes | Canonical hourly-average MW, explicitly converted from EIA API `megawatthours` over one hour. |
| `demand_forecast_mw` | float | no | Forecast for the operating hour. |
| `net_generation_mw` | float | no | Reported net generation. |
| `total_interchange_mw` | float | no | Signed source-defined total interchange. |
| `source_manifest_id` | string | yes | Foreign key to `source_manifest`. |

Primary key: (`ba_code`, `interval_end_utc`).

## `generator_vintage`

One row per EIA generator and source vintage, not per plant.

| Field | Type | Required | Definition |
|---|---|---:|---|
| `source_manifest_id` | string | yes | Source artifact identifier. |
| `source_vintage_date` | aware datetime | yes | Publication/source vintage date. |
| `report_year` | integer | yes | EIA reporting year. |
| `plant_id_eia` | integer | yes | EIA plant identifier. |
| `generator_id` | string | yes | Source generator identifier. |
| `generator_status` | enum | yes | `operating`, `out_of_service`, `standby`, `proposed`, `canceled`, `retired`, or `unknown`. |
| `technology` | enum | yes | Normalized technology taxonomy. |
| `nameplate_mw` | float | no | Nameplate rating, never firm capacity by itself. |
| `summer_capability_mw` | float | no | Source-reported summer capability. |
| `winter_capability_mw` | float | no | Source-reported winter capability. |
| `operating_date` | aware datetime | no | Actual operation date if reported. |
| `planned_operating_date` | aware datetime | conditional | Required for `proposed`. |
| `retirement_date` | aware datetime | conditional | Required for `retired`. |
| `pjm_membership` | enum | yes | `included`, `excluded`, or `unresolved`. |
| `membership_evidence` | string | yes | Mapping rule or source evidence. |

Primary key: (`plant_id_eia`, `generator_id`, `source_vintage_date`).

## `scenario_assumption`

One scalar input in a named scenario.

| Field | Type | Required | Definition |
|---|---|---:|---|
| `scenario_id` | string | yes | Scenario such as `low`, `base`, or `high`. |
| `parameter_name` | string | yes | Stable parameter identifier. |
| `value` | float | yes | Numeric value; unit is separate. |
| `unit` | string | yes | Dimension, e.g. `MW`, `fraction`, or `months`. |
| `assumption_class` | enum | yes | `official`, `observed`, `derived`, or `sensitivity_only`. |
| `source_manifest_id` | string | conditional | Required except for `sensitivity_only`. |
| `rationale` | string | yes | Transformation or sensitivity explanation. |
| `effective_start_year` | integer | yes | First year within 2026-2030. |
| `effective_end_year` | integer | yes | Last year within 2026-2030. |

Primary key: (`scenario_id`, `parameter_name`, `effective_start_year`).

## `adequacy_result`

One annual deterministic scenario result for the PJM system-wide screen.

| Field | Type | Required | Definition |
|---|---|---:|---|
| `region_id` | string | yes | `PJM_RTO` for the MVP. |
| `year` | integer | yes | Target year, 2026-2030. |
| `scenario_id` | string | yes | Input scenario identifier. |
| `source_cutoff` | aware datetime | yes | Latest allowed source publication date for the run. |
| `projected_peak_demand_mw` | float | yes | Projected system coincident peak. |
| `incremental_data_center_peak_mw` | float | yes | Data-center component within peak demand. |
| `existing_firm_capacity_mw` | float | yes | Existing eligible firm/accredited capacity. |
| `planned_firm_capacity_mw` | float | yes | Realized eligible planned capacity. |
| `retirements_mw` | float | yes | Capacity removed from existing firm capacity. |
| `import_support_mw` | float | yes | Explicit scenario import support. |
| `reserve_margin_pct` | float | yes | Fraction internally, percentage only in presentation. |
| `shortage_mw` | float | yes | `max(0, demand - firm_capacity)`. |
| `threshold_pct` | float | yes | Configured screening threshold, 0-1. |
| `capacity_measure` | enum | yes | Must be `firm_capacity_mw` in MVP output. |

Primary key: (`region_id`, `year`, `scenario_id`, `source_cutoff`).
