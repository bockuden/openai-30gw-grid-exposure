# Methodology

## Purpose and claim boundary

This project is an open-data resource-adequacy stress test for PJM. It measures
how the planning margin changes under transparent assumptions about peak demand,
data-center load, generator retirements and additions, accreditation, and import
support.

It does **not** forecast blackouts, dispatch the transmission system, estimate
nodal congestion, or reproduce PJM's production adequacy process. Results are
conditional scenario outputs, not operational reliability statements.

## Canonical system boundary

The MVP uses two distinct boundaries.

| Concept | Canonical representation | Rule |
|---|---|---|
| Hourly demand | EIA-930 balancing authority `PJM` | Physical BA-level demand; not a sum of states or a retail-sales measure. |
| Adequacy result | `PJM_RTO` | Annual system-wide screening result. |
| Generator membership | `included`, `excluded`, or `unresolved` | State geography alone is never inclusion evidence. |
| Transmission | System-wide only | No zonal, nodal, or interface constraint is modeled in the MVP. |

EIA describes EIA-930 as BA-level operational data representing a physical view
of demand, net generation, and interchange. Pseudo-ties and commercial
arrangements can affect that view; the project preserves this limitation rather
than trying to reconstruct market accounting.

## Time convention

EIA-930 publishes hourly integrated, hour-ending values in the local reporting
time zone selected by each BA. Every PJM record therefore stores both:

- `interval_end_local`: timezone-aware local PJM hour ending;
- `interval_end_utc`: the same instant in UTC.

The raw layer never silently removes or duplicates source observations. The
2020-2025 PJM EIA-930 extract uses an uninterrupted source-hour clock across
daylight-saving transitions; its apparent spring and fall labels are preserved
with an explicit UTC-05:00 source offset unless a source vintage supplies a
duplicated fall hour. A local timestamp without an offset is not a valid
canonical key.

Daily, monthly, seasonal, and peak metrics use PJM local time. Cross-source
hourly joins use UTC. Planning-data joins use explicit publication or as-of
dates. A forecast always records its data cutoff separately from its target
period.

## Units and aggregation

| Quantity | Canonical unit | Interpretation |
|---|---|---|
| Hourly demand and generation | MW | EIA API returns `megawatthours` for each one-hour interval; adapter explicitly converts it to hourly-average MW. |
| Energy | MWh or GWh | Calculated only from MW and explicit duration. |
| Generator nameplate | MW | Installed rating; not firm capacity. |
| Summer/winter capability | MW | Seasonal capability reported by source. |
| Accredited/firm capacity | MW | Capacity usable in an adequacy calculation under defined source, season, and scope. |
| Reserve margin | Fraction internally | Presented as percent only in reports. |

```text
MWh = MW × hours
GWh = MWh / 1,000
GW  = MW / 1,000
```

The project never derives coincident peak MW directly from annual TWh without
an explicit load-factor and coincidence assumption.

## Capacity accounting

```text
projected_peak_demand
    = baseline_peak_demand
    + incremental_data_center_peak
    + other_incremental_peak_load

firm_capacity
    = existing_firm_capacity
    - retirements
    + realized_planned_firm_capacity
    + import_support

shortage
    = max(0, projected_peak_demand - firm_capacity)

reserve_margin
    = (firm_capacity - projected_peak_demand) / projected_peak_demand
```

Every capacity component must expose its generator, technology, vintage, status,
capacity measure, and source. `nameplate_mw` may not enter `firm_capacity`
without an explicit, sourced transformation. PJM ELCC and accredited-UCAP values
will be used only when their documented scope matches the calculation; proxies
are labeled as proxies or sensitivities.

## Data provenance and vintage policy

Every downloaded artifact receives a manifest with a stable identifier, HTTPS
URL, publication date if known, retrieval time, SHA-256 checksum, geographic
scope, temporal coverage, units, local storage path, and notes.

Raw data remain local and excluded from Git. Published results identify source
manifest IDs and configuration version. A historical backtest may only use
artifacts published on or before its `source_cutoff`.

## Assumption classification

| Class | Meaning | Manifest requirement |
|---|---|---|
| `official` | Published by authority, ISO/RTO, utility, or regulator for the claimed scope | Required |
| `observed` | Measured or reported historical value | Required |
| `derived` | Reproducible transformation of sourced inputs | Input manifests required |
| `sensitivity_only` | Deliberately hypothetical response test | No manifest; rationale required |

## Validation policy

Canonical records are validated before modeling. Contracts enforce timezone-aware
timestamps, matching local/UTC instants, unique BA-hour and generator-vintage
keys, known categories, nonnegative MW, membership evidence, source-manifest
identity, scenario provenance, and shortfall reconciliation. The contract
package precedes real ingestion so source-specific adapters cannot silently
change the model schema.

## Primary references

- [EIA-930 Hourly Electric Grid Monitor documentation](https://www.eia.gov/electricity/gridmonitor/about)
- [EIA-860 annual generator inventory](https://www.eia.gov/electricity/data/eia860/)
- [PJM Load Forecast Development Process](https://www.pjm.com/en/planning/resource-adequacy-planning/load-forecast-dev-process)
- [PJM Resource Reports and Information](https://www.pjm.com/planning/resource-adequacy-planning/resource-reports-info)
- [PJM ELCC documentation](https://www.pjm.com/planning/resource-adequacy-planning/effective-load-carrying-capability)
