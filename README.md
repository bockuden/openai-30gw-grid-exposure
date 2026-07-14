# US Grid AI Load Stress Test

> **V3 is the active study:** the research boundary is ISO New England because
> PJM and ERCOT public source endpoints were not reproducibly accessible. See
> [the migration decision](docs/v3-iso-ne-migration.md).

An open-data, reproducible resource-adequacy stress test for evaluating how
documented load growth, resource availability, and project realization could
affect the ISO New England planning-capacity margin between 2026 and 2030.

> This project is a scenario-analysis tool, not a forecast of blackouts and not
> a replacement for ISO-NE, NERC, utility, or regulator reliability studies.

## Project status

**V3 Phases 0-7 are complete.** All 19 frozen source members
were downloaded into the complete immutable snapshot `v3-2026-07-13` and
verified offline. ISO-NE scope, units, periods, claims, table contracts, and the
legacy-input quarantine are machine-enforced. Offline normalization, quality
control, leakage-safe demand backtest, official capacity ledger, and ISO-NE
project-realization backtest are complete. ISO-NE large-load sensitivities are
now source-backed where possible and otherwise explicitly labeled
`sensitivity_only`. No source-backed adequacy conclusion has been published.

See the [V3 execution plan](docs/execution-plan-v3.en.md),
[frozen source registry](configs/v3_source_registry.json), and
[source-access report](docs/v3-source-access-report.md). The formal boundary and
failure rules are in the [V3 research contract](docs/v3-research-contract.md),
with the current gates in the
[V3 acceptance checklist](docs/v3-acceptance-checklist.md). See the
[first acquisition run](docs/v3-acquisition-run.md) for the accepted raw
snapshot record.

## V3 offline normalization

Phase 3 runs without network access. It builds a separate ISO-NE SQLite database
from the verified immutable snapshot and retains source-member plus worksheet/cell
lineage:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli normalize-v3 `
  data/raw/snapshots/v3-2026-07-13/snapshot-index.json `
  --database-path data/processed/v3_iso_ne.sqlite
```

The command rejects non-V3 snapshots. It normalizes ISNE EIA-930 demand, CELT
peaks/energy, ICR values, FCA obligations, and the retirement tracker. Sources
without a safe bridge are explicitly marked `deferred`, never silently converted
to capacity-market quantities.

## V3 quality control

After normalization, freeze the quality-control reconciliation snapshot:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli quality-control-v3 `
  --database-path data/processed/v3_iso_ne.sqlite `
  --output-dir reports/tables
```

This reports gaps, duplicates, fixed-EST timestamp treatment, outliers, and the
documented EIA-930/CELT boundary difference. It does not authorize adequacy
arithmetic until the later capacity-ledger phase.

## V3 demand backtest

Phase 5 evaluates preserved CELT 2023 and 2024 vintages against post-cutoff
EIA-930 seasonal proxy outcomes:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli demand-backtest-v3 `
  --database-path data/processed/v3_iso_ne.sqlite `
  --output-dir reports/tables
```

The command writes machine-readable rows plus a markdown summary and SVG chart.
The current observed window contains 8 eligible target seasons, all completed
without leakage. The outcome bridge remains explicit and limited:
official CELT peaks are compared against EIA-930 seasonal proxy outcomes only.
See [docs/demand-backtest.md](docs/demand-backtest.md).

## V3 capacity ledger and supply backtest

Phase 6 runs one ISO-NE-native ledger and one leakage-safe generator
realization backtest:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli capacity-ledger-v3 `
  --database-path data/processed/v3_iso_ne.sqlite `
  --output-dir reports/tables
```

The command keeps native measures separate. It does not convert EIA nameplate
inventory into planning capacity. Current outputs show:

- FCA 14-18 all reconcile exactly to the published resource-level official total.
- The May 2024 to May 2026 ISO-NE included cohort contains 102 proposed units.
- By May 2026, 59 completed, 11 canceled, and 32 remained pending.
- The observed completion rate of completed-or-canceled outcomes is `84.29%`.

The active Phase 6 report is [reports/tables/v3_capacity_ledger.md](reports/tables/v3_capacity_ledger.md).

## V3 large-load sensitivities

Phase 7 extracts the ISO-NE 2026 large-load presentation and writes one
official near-term zero path plus derived/sensitivity screening paths:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli large-loads-v3 `
  --database-path data/processed/v3_iso_ne.sqlite `
  --output-dir reports/tables
```

Current active paths are:

- official near-term zero for `2026` and `2027`;
- derived base path `135 MW` for `2028-2030`;
- sensitivity-only low/high paths `90 MW` and `180 MW` for `2028-2030`.

The active Phase 7 description is [docs/data-center-scenarios.md](docs/data-center-scenarios.md).

## V3 deterministic adequacy screening

Phase 8 joins the latest preserved CELT summer peaks, official FCA qualified
capacity/net ICR, and the Phase 7 large-load paths without converting generator
nameplate into planning capacity:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli adequacy-scenarios-v3 `
  --database-path data/processed/v3_iso_ne.sqlite `
  --output-dir reports/tables
```

The incremental load is translated through the matching published
`net ICR / CELT peak` ratio. This is a derived screening sensitivity, not an
ISO-NE ICR calculation or an adequacy conclusion. The current frozen snapshot
is accepted with exclusions, so every output stays `not_assessable` for a
substantive adequacy claim.

The active Phase 8 result is [reports/tables/v3_adequacy_scenarios.md](reports/tables/v3_adequacy_scenarios.md).

## V3 acquisition

Phase 2 uses one complete, checksummed ISO-NE snapshot. With `EIA_API_KEY` in
the ignored `.env`, run:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli acquire --all `
  --snapshot-id v3-2026-07-13
```

The command defaults to the frozen V3 registry, rejects legacy inputs before it
uses the network, and never treats a partial directory as data. See
[V3 acquisition](docs/v3-acquisition.md) for verification and recovery details.

## Archived V2 prototype

The V1/V2 implementation below is retained as development evidence. Its PJM
configs, partial snapshots, illustrative reports, and terminology are not V3
model inputs. Phase 1 quarantines reusable components behind V3 contracts; their
individual status is recorded in the
[V3 component map](docs/v3-component-map.md).

The previous V2 roadmap is in [docs/execution-plan.en.md](docs/execution-plan.en.md).
The frozen V2 scope, unit rules, historical cutoffs, claim policy, and failure
conditions are defined in [docs/v2-research-contract.md](docs/v2-research-contract.md)
and [configs/v2_scope.json](configs/v2_scope.json).
The complete pre-acquisition inventory and canonical data contracts are in
[docs/v2-source-registry.md](docs/v2-source-registry.md),
[configs/v2_source_registry.json](configs/v2_source_registry.json), and
[configs/v2_data_contracts.json](configs/v2_data_contracts.json).
The executable source targets, immutable snapshot layout, retry behavior, and
verification command are documented in
[docs/v2-acquisition.md](docs/v2-acquisition.md).

## V2 acquisition

Copy `.env.example` to `.env`, add a free `EIA_API_KEY`, and run the one
network-enabled full-study command:

```powershell
python -m grid_stress_test.cli acquire --all --snapshot-id v2-YYYY-MM-DD
```

If a source is temporarily unavailable, rerun the same command. Verified files
in the ignored partial snapshot are reused. Once the run is complete, verify it
without network access:

```powershell
python -m grid_stress_test.cli verify-snapshot `
  data/raw/snapshots/v2-YYYY-MM-DD/snapshot-index.json
```

Raw files, credentials, content cache, and partial snapshots are Git-ignored.
Only source/target registries, code, documentation, and small offline fixtures
belong in the repository.

Stage 1 defines the project boundary and canonical contracts before data
ingestion. See the [methodology](docs/methodology.md),
[data dictionary](docs/data-dictionary.md), and
[limitations](docs/limitations.md).

The first ingestion adapter is documented in
[docs/eia930-pipeline.md](docs/eia930-pipeline.md).

The generator-workbook adapter and its conservative PJM membership rule are
documented in [docs/eia860-pipeline.md](docs/eia860-pipeline.md).

The leakage-safe seasonal peak-demand baseline and its intentionally limited
backtest results are in [docs/demand-backtest.md](docs/demand-backtest.md).

The sourced, unit-safe data-center peak scenarios are documented in
[docs/data-center-scenarios.md](docs/data-center-scenarios.md).
The deterministic calculation, audit rules, and fixture command are documented
in [docs/deterministic-adequacy.md](docs/deterministic-adequacy.md).
The active ISO-NE vintage-aware supply backtest and ledger limits are documented
in [docs/vintage-backtest.md](docs/vintage-backtest.md).
The fixed-seed illustrative Monte Carlo model and sensitivity interpretation are
documented in [docs/probabilistic-sensitivity.md](docs/probabilistic-sensitivity.md).

## Research question

Under which combinations of load growth, generator completion
rates, retirement schedules, capacity qualification patterns, and import
support could ISO New England fall below a configurable resource-adequacy margin between
2026 and 2030?

## Initial scope

- Region: PJM, system-wide first; no zonal transmission model in the MVP.
- Horizon: 2026-2030.
- Historical load: hourly balancing-authority data.
- Supply: existing, planned, canceled, delayed, and retired generating units.
- Demand uncertainty: low, base, and high data-center realization scenarios.
- Validation: vintage-aware historical backtests with explicit cutoff dates.
- Outputs: reserve margin, shortfall MW, sensitivity, and later probabilistic
  risk measures.

## Planned data sources

| Source | Intended use |
|---|---|
| [EIA-930](https://www.eia.gov/electricity/gridmonitor/about) | Hourly demand, demand forecast, net generation, and interchange |
| [EIA-860](https://www.eia.gov/electricity/data/eia860/) and [EIA-860M](https://www.eia.gov/electricity/data/eia860m/) | Existing, proposed, canceled, and retired generators |
| [NERC Long-Term Reliability Assessment](https://www.nerc.com/pa/RAPA/ra/Pages/default.aspx) | Regional load growth and resource-adequacy context |
| [PJM Resource Adequacy Planning](https://www.pjm.com/planning/resource-adequacy-planning) | PJM forecasts, accreditation assumptions, and planning context |
| [Lawrence Berkeley National Laboratory](https://eta.lbl.gov/) | National data-center electricity-use scenarios and background assumptions |

Every downloaded artifact will have a recorded source URL, publication or
release date, retrieval time, checksum, geographic scope, units, and data
vintage. Large raw and processed files will not be committed.

## Modeling outline

The deterministic MVP will begin with the following accounting identities:

```text
projected_peak_demand
    = baseline_peak_demand
    + incremental_data_center_load
    + other_load_growth

firm_capacity
    = existing_accredited_capacity
    - retirements
    + realized_planned_capacity
    + import_support

reserve_margin
    = (firm_capacity - projected_peak_demand)
      / projected_peak_demand
```

Nameplate capacity will not be treated as firm capacity. Technology-specific
capacity credits, accreditation values, and uncertainty ranges will be stored
as versioned assumptions with sources. A later probabilistic layer will model
project completion, delay, forced availability, and load realization.

## Planned outputs

- Historical and projected PJM peak-demand chart.
- Firm-capacity waterfall from existing supply to remaining margin.
- Year-by-scenario reserve-margin heatmap.
- Sensitivity or tornado chart for the most influential assumptions.
- Machine-readable scenario table with demand, capacity, reserve margin,
  shortfall, and risk fields.
- Vintage-aware backtest report and limitations document.

## Repository layout

```text
configs/                    Versioned source and scenario assumptions
data/                       Local raw/processed data; only samples are tracked
docs/                       Methodology and maintained execution plan
reports/                    Published figures, tables, and research reports
src/grid_stress_test/       Reusable Python package
tests/                      Unit, contract, integration, and backtest tests
```

The complete target structure and staged acceptance criteria are documented in
the [execution plan](docs/execution-plan.en.md).

## Reproducibility policy

- Historical backtests use explicit as-of dates and only information available
  by each cutoff.
- Source vintages and transformations are recorded rather than silently
  replaced by newer files.
- Scenario assumptions are configuration, not hidden constants in notebooks.
- Small deterministic fixtures support local and automated tests.
- Every public result identifies its data cutoff and configuration version.

## Limitations

The MVP will not model nodal or zonal transmission constraints, unit commitment,
fuel deliverability, cascading failures, or loss-of-load probability with the
fidelity of an ISO/RTO production model. Reserve margin is a screening metric,
not proof that outages will or will not occur.

## License

The source code and original documentation are licensed under the
[MIT License](LICENSE). External datasets and third-party publications remain
subject to their original providers' terms and licenses.
