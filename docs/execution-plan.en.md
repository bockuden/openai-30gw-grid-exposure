# Project Execution Plan

**Project:** US Grid AI Load Stress Test

**Initial region:** PJM system-wide

**Analysis horizon:** 2026-2030

**Plan status:** Active

**Last updated:** 2026-07-13

## 1. Purpose of this document

This is the canonical, Git-tracked execution plan. It defines project scope,
phase order, deliverables, acceptance criteria, decisions, and change history.
It must be updated whenever implementation status, methodology, scope, data
sources, or acceptance criteria change.

A Russian working translation is maintained locally at
`docs/execution-plan.ru.md`. It is intentionally excluded through the local
`.git/info/exclude` file and must not be committed. When this English plan is
changed, the Russian plan must be updated during the same work session. When a
Russian clarification changes project meaning, the English canonical plan must
be updated as well.

## 2. Status legend

- `DONE`: implemented, documented, and accepted.
- `IN PROGRESS`: currently being implemented or validated.
- `NEXT`: the next phase eligible to start.
- `PENDING`: intentionally waiting for prerequisite work.
- `BLOCKED`: cannot proceed without an explicit dependency or decision.
- `DEFERRED`: outside the current release but retained for later evaluation.

Only one implementation phase should normally be `IN PROGRESS`. Documentation
maintenance and corrections may occur in parallel.

## 3. Objective

Build an open-data, reproducible resource-adequacy stress-testing framework that
evaluates how uncertain data-center load growth, generator delays, retirements,
capacity accreditation, and import support could change PJM's planning margin
between 2026 and 2030.

The project must expose assumptions and uncertainty. It must not present its
output as a blackout forecast or as a substitute for PJM, NERC, utility, or
regulator reliability studies.

## 4. MVP scope

### Included

- PJM system-wide analysis.
- Historical hourly load and peak-demand reconstruction.
- Existing, proposed, canceled, delayed, and retired generation.
- Explicit distinction between nameplate and accredited/firm capacity.
- Low, base, and high data-center load scenarios.
- Generator completion and delay scenarios.
- Deterministic reserve-margin and shortfall screening.
- Vintage-aware historical backtests.
- Sensitivity analysis and documented limitations.
- Reproducible CLI workflow, machine-readable results, and published report.

### Excluded from the MVP

- Nodal or zonal transmission-constrained dispatch.
- Production-grade loss-of-load expectation modeling.
- Unit commitment, fuel-network constraints, and cascading failures.
- Claims about the probability of a blackout at a specific location or time.
- Simultaneous implementation of ERCOT and CAISO.
- A public API or dashboard before the research pipeline is validated.

## 5. Engineering and research principles

1. **Vintage awareness:** every backtest uses only information available at its
   declared cutoff.
2. **Source traceability:** every input has a URL, release date, retrieval time,
   checksum, scope, and unit definition.
3. **Configuration over hidden constants:** scenarios and capacity assumptions
   live in versioned configuration files.
4. **Units are types:** MW, MWh, GW, GWh, percentages, and probabilities are
   validated at boundaries.
5. **No nameplate-as-firm shortcut:** technology accreditation is explicit and
   sourced.
6. **Research before presentation:** no dashboard or API is prioritized before
   validation and backtesting.
7. **Honest uncertainty:** unsupported precision and causal language are
   prohibited.
8. **Small reproducible fixtures:** tests do not require full external datasets.

## 6. Phase plan

### Phase 0 — Repository foundation (`DONE`)

#### Tasks

- Initialize Git with `main` as the default branch.
- Add a public English README with scope and disclaimer.
- Add the MIT License.
- Add the tracked English and local untracked Russian execution plans.
- Add initial project metadata and assumption-file schemas.
- Establish raw/processed data exclusions.

#### Deliverables

- `README.md`
- `LICENSE`
- `pyproject.toml`
- `.gitignore`
- `docs/execution-plan.en.md`
- local `docs/execution-plan.ru.md`
- initial `configs/*.yaml`

#### Acceptance criteria

- Repository initializes cleanly on branch `main`.
- Russian plan exists locally and is ignored without a public ignore rule.
- Scenario numbers are not invented; unsupported values remain `null`.
- README clearly states that the project is not a blackout forecast.

### Phase 1 — Methodology and data contracts (`DONE`)

#### Tasks

- Define canonical region, timestamp, timezone, and daylight-saving policies.
- Define demand, capacity, generator, scenario, result, and source-manifest
  schemas.
- Define generator-status normalization and fuel/technology taxonomy.
- Define MW/MWh conversion and aggregation rules.
- Decide how PJM membership and balancing-authority mappings are represented.
- Define source-vintage storage and immutable manifest conventions.
- Draft methodology, data dictionary, and limitations documents.

#### Deliverables

- `docs/methodology.md`
- `docs/data-dictionary.md`
- `docs/limitations.md`
- data-contract models in `src/grid_stress_test/contracts/`
- validation tests for required fields, units, uniqueness, and time ranges

#### Acceptance criteria

- A sample record for every canonical table validates successfully.
- Invalid units, duplicated keys, impossible dates, and unknown status codes fail
  with actionable errors.
- The PJM geographic/system boundary is documented and reproducible.
- Assumptions are classified as official, observed, derived, or sensitivity-only.

### Phase 2 — EIA-930 hourly load pipeline (`DONE`)

#### Tasks

- Implement acquisition with caching, retry, checksum, and manifest creation.
- Retrieve PJM demand, forecast demand, net generation, and interchange.
- Normalize timestamps and daylight-saving transitions.
- Detect duplicates, missing hours, revisions, negative values, and outliers.
- Produce daily, monthly, seasonal, summer-peak, and winter-peak summaries.
- Preserve the exact raw vintage used by every published run.

#### Deliverables

- `src/grid_stress_test/ingestion/eia930.py`
- normalized hourly PJM table
- data-quality report
- small offline EIA-930 fixture
- unit, contract, and integration tests

#### Acceptance criteria

- Row counts and time coverage reconcile to documented expectations.
- DST days are handled explicitly rather than silently dropped or duplicated.
- Re-running against the same cached source is deterministic.
- Peak calculations are reproducible from the normalized hourly table.

### Phase 3 — EIA-860 and EIA-860M generator pipeline (`DONE`)

#### Tasks

- Parse annual and monthly workbook layouts without hard-coded column positions.
- Normalize plant, generator, technology, status, capacity, location, and dates.
- Map relevant units to the PJM system boundary with documented rules.
- Track proposed, operating, standby, canceled, retired, and delayed states.
- Compare monthly proposal vintages to later realized outcomes.
- Preserve source workbook identity and schema-version differences.

#### Deliverables

- `src/grid_stress_test/ingestion/eia860.py`
- canonical generator inventory and project-vintage tables
- mapping diagnostics and unresolved-record report
- small offline workbooks or extracted fixtures
- parser and reconciliation tests

#### Acceptance criteria

- Generator identifiers are stable across vintages or explicitly reconciled.
- Operable, planned, canceled, and retired capacity totals are reported
  separately.
- No planned unit is counted as operating without a documented status change.
- Known schema changes are covered by tests.

#### Completion note

- Implemented header-based annual/monthly workbook parsing, immutable raw
  caching, manifests, canonical generator records, PJM membership diagnostics,
  and offline parser fixtures.
- Validated against the May 2026 EIA-860M workbook: 39,355 records parsed;
  5,685 source-BA `PJM` records, 31,452 explicitly excluded records, and 2,218
  unresolved records. These are ingestion diagnostics, not capacity results.

### Phase 4 — Historical demand baseline and peak backtest (`DONE`)

#### Tasks

- Establish transparent naive, trend, and seasonal baseline models.
- Define rolling-origin or expanding-window evaluation cutoffs.
- Forecast summer and winter peak demand without future leakage.
- Compare model output with published or observed PJM/EIA peaks.
- Record MAE, RMSE, MAPE where valid, directional bias, and peak-timing error.
- Select a baseline based on out-of-sample performance and interpretability.

#### Deliverables

- `src/grid_stress_test/models/peak_demand.py`
- `src/grid_stress_test/backtest/demand.py`
- backtest tables and plots
- model-selection note

#### Acceptance criteria

- Every prediction records training cutoff and target period.
- No feature contains observations after its forecast cutoff.
- The selected baseline beats or meaningfully contextualizes a naive comparator.
- Weak performance is reported rather than hidden.

#### Completion note

- Added local SQLite storage for immutable EIA-930 normalized vintages; a
  backtest explicitly selects one source manifest and runs offline.
- Implemented naive-last-season, seasonal-mean, and linear-trend peak
  benchmarks with season-start rolling-origin cutoffs, per-prediction metadata,
  MAE/RMSE/MAPE/bias/timing metrics, aggregate tables, and an SVG chart.
- The 2020-2025 EIA-930 extract exposes a material 2020 summer anomaly. No
  baseline is approved for forward adequacy projections; the weak result and
  required reconciliation with PJM-published peaks are documented.

### Phase 5 — Firm-capacity and project-realization model (`DONE`)

#### Tasks

- Obtain PJM/NERC accreditation or defensible proxy sources by technology and
  season.
- Separate official values, empirical availability, and sensitivity ranges.
- Model retirements and planned additions by service date and vintage.
- Estimate historical completion and delay behavior from old EIA-860M vintages.
- Define import-support assumptions without double counting interchange.
- Implement capacity accounting with unit and reconciliation tests.

#### Deliverables

- sourced `configs/capacity_credits.yaml`
- `src/grid_stress_test/models/firm_capacity.py`
- project-realization analysis
- capacity-accounting report

#### Acceptance criteria

- Nameplate capacity is never silently substituted for firm capacity.
- Every accreditation value has source, season, vintage, and scope.
- Additions and retirements reconcile by year and status.
- Import support is explicit and sensitivity-tested.

#### Completion note

- Added a sourced PJM 2026/2027 ELCC/Accredited-UCAP class-rating registry,
  resource-specific-class exclusions, and an explicit zero-import sensitivity
  baseline.
- Implemented a firm-capacity ledger that requires an audited capacity basis
  and explicit credit; it rejects implicit EIA nameplate-to-firm conversion.
- Materialized May 2024 and May 2026 EIA-860M vintages in local SQLite and
  observed a PJM source-BA project cohort: 98 completed, 34 canceled/retired,
  107 pending, and 2 unmatched out of 241 originally proposed records.
- The resulting completion/delay values are descriptive nameplate-vintage
  observations only; system firm capacity remains intentionally uncalculated.

### Phase 6 — Data-center load scenarios (`DONE`)

#### Tasks

- Build a source hierarchy: PJM/utility/regulator forecasts first, project or
  company disclosures second, LBNL/NERC scenarios for broader context.
- Separate energy consumption from coincident peak-demand contribution.
- Define low, base, and high incremental PJM peak-load paths.
- Model realization, duplication, cancellation, timing, and load factor.
- Record every assumption's source or sensitivity-only status.
- Prevent national estimates from being allocated to PJM without a documented
  method and uncertainty range.

#### Deliverables

- sourced `configs/scenarios.yaml`
- data-center assumption registry
- scenario rationale document
- validation tests for monotonicity, units, and bounds

#### Acceptance criteria

- Scenario values are reproducible from cited inputs and transformations.
- Energy TWh and peak MW are never treated as interchangeable.
- Low/base/high scenarios represent coherent paths, not arbitrary multipliers.
- Speculative project lists are not represented as committed load.

#### Completion note

- Added a source registry that separates PJM RTO large-load-adjustment MW,
  PJM's prior data-center upper estimate, ramp/utilization context, and LBNL
  national TWh context.
- Implemented and validated cumulative low/base/high coincident-peak paths for
  2026-2030. The base path is an explicitly labeled PJM large-load proxy; the
  high path reaches PJM's prior approximately 30-GW data-center upper estimate;
  the low path is a declared 50% realization sensitivity.
- No national TWh value is allocated to PJM or converted into peak MW.

### Phase 7 — Deterministic adequacy engine (`DONE`)

#### Tasks

- Implement demand, firm-capacity, reserve-margin, and shortfall calculations.
- Support configurable year/scenario combinations.
- Produce component-level audit tables for every result.
- Add invariants for nonnegative capacity, probability bounds, and unit
  consistency.
- Add a CLI command that runs the complete deterministic study from config.

#### Deliverables

- `src/grid_stress_test/models/adequacy.py`
- `src/grid_stress_test/scenarios/runner.py`
- `src/grid_stress_test/cli.py`
- machine-readable result tables
- deterministic end-to-end fixture test

#### Acceptance criteria

- The same inputs produce byte-stable or numerically stable outputs.
- Every result can be decomposed into source demand and capacity components.
- Threshold crossing is configurable and never hard-coded as a universal rule.
- CLI failure messages identify missing inputs or invalid assumptions.

#### Implementation notes (2026-07-13)

- Added a pure deterministic engine that calculates projected peak, reconciled
  firm capacity, reserve margin, target-relative shortage MW, and a configurable
  threshold flag.
- Added a versioned JSON study runner and CLI. Outputs are sorted, stable JSON
  and CSV audit tables.
- Added an intentionally illustrative fixture. It validates the end-to-end
  contract but is explicitly not a PJM capacity assessment; Phase 8 must supply
  vintage-aware source data before substantive results can be published.

### Phase 8 — Vintage-aware supply and full-model backtest (`DONE`)

#### Tasks

- Select historical cutoff dates with preserved EIA-860M and forecast vintages.
- Predict later peak demand, generator completion, retirements, and margin.
- Compare planned service dates with realized outcomes.
- Measure demand error, completion calibration, delay error, and margin error.
- Document missing vintages and survivorship risks.

#### Deliverables

- `src/grid_stress_test/backtest/supply.py`
- `src/grid_stress_test/backtest/full_model.py`
- historical-vintage backtest report
- error and calibration tables

#### Acceptance criteria

- At least one complete historical cutoff is reproduced end to end.
- Backtests use only information available by each cutoff.
- Missing historical vintages are disclosed and not filled using later truth.
- Model limitations are updated from observed errors.

#### Implementation notes (2026-07-13)

- Preserved an end-to-end supply realization backtest: cutoff 2024-06-01,
  May 2024 EIA-860M source vintage, and May 2026 outcome vintage. The runner
  enforces that the source vintage predates the cutoff and outcome truth follows it.
- The observed PJM source-BA cohort contains 241 proposed records: 98 completed,
  34 canceled/retired, 107 pending, and 2 unmatched. Completion and delay values
  remain descriptive nameplate-vintage observations.
- Added a full-model assessment contract that refuses reserve-margin error
  calculations when dated accredited/firm capacity inputs are missing. The
  historical full adequacy result is therefore not assessable, rather than
  contaminated by EIA nameplate substitution or later truth.

### Phase 9 — Probabilistic and sensitivity layer (`DONE`)

#### Tasks

- Define distributions for load realization, project completion, delay, and
  availability using evidence or explicitly labeled sensitivities.
- Implement reproducible Monte Carlo simulation with configurable seed.
- Report probability below target, probability of shortfall, expected shortfall,
  and upper-tail shortfall.
- Perform one-at-a-time and global sensitivity analysis where justified.
- Check Monte Carlo convergence and scenario consistency.

#### Deliverables

- probabilistic model module
- calibrated distribution configuration
- sensitivity tables and tornado chart
- convergence tests and fixed-seed regression test

#### Implementation notes (2026-07-13)

- Added fixed-seed Monte Carlo simulation with target-risk, physical-shortfall,
  expected-shortfall, p95-shortfall, and batch convergence outputs.
- Added one-at-a-time minimum/maximum sensitivity ranking for the five declared
  uncertainty inputs.
- The checked-in configuration is intentionally illustrative. It is explicit
  that probability output is conditional on sensitivity assumptions, not a PJM
  blackout or reliability forecast.

#### Acceptance criteria

- Fixed-seed runs are reproducible.
- Probability and quantile outputs pass mathematical invariants.
- Distribution choices are sourced or explicitly labeled subjective.
- The report distinguishes scenario uncertainty from estimated probability.

### Phase 10 — Reporting and portfolio release (`PENDING`)

#### Tasks

- Generate the peak-demand chart, capacity waterfall, scenario heatmap, and
  sensitivity chart.
- Write methodology, baseline results, backtest, and limitations reports.
- Add a one-command reproduction workflow for the sample and full study.
- Add an offline automated test workflow after tests are stable.
- Review README claims against actual artifacts.
- Create the first tagged release and pin the repository only when complete.

#### Deliverables

- `reports/baseline-results.md`
- `reports/backtest.md`
- published tables and figures
- final README quick start and evidence summary
- automated offline tests
- release tag

#### Acceptance criteria

- A new user can reproduce the sample study from documented commands.
- Public tables and figures identify data cutoff and configuration version.
- README claims are supported by tracked artifacts.
- Limitations are visible near results, not hidden at the end.
- Repository contains no credentials, restricted data, or large raw downloads.

## 7. Testing strategy

### Unit tests

- Unit conversion and percentage calculations.
- Reserve-margin and shortfall identities.
- Date, cutoff, and status normalization.
- Capacity-credit application.
- Scenario validation and monotonicity.

### Contract tests

- Required columns and types.
- Stable keys and duplicate detection.
- Allowed statuses and technology mapping.
- Temporal coverage and geographic scope.

### Integration tests

- Parsers against small representative EIA fixtures.
- Cache and manifest behavior.
- Cross-source joins and reconciliation.

### Backtest and regression tests

- Explicit cutoff enforcement.
- Fixed historical fixtures.
- Fixed-seed probabilistic output tolerances.
- Published-table schema stability.

Automated tests must not require API keys or full external downloads.

## 8. Principal risks and mitigations

| Risk | Consequence | Mitigation |
|---|---|---|
| PJM boundary mismatch across sources | Incorrect demand/capacity comparison | Document mappings and publish unresolved records |
| EIA workbook schema changes | Silent parser corruption | Contract tests and header-based parsing |
| Missing historical vintages | Look-ahead leakage | Preserve files now; disclose gaps; do not backfill with later truth |
| Data-center project double counting | Inflated load scenarios | Source hierarchy, entity matching, realization scenarios |
| TWh converted directly to peak MW | Invalid demand estimate | Explicit load-factor and coincidence assumptions |
| Nameplate treated as firm capacity | Inflated supply | Sourced accreditation and sensitivity ranges |
| Imports double counted | Inflated margin | Separate gross capacity, interchange, and assumed support |
| Overclaiming blackout risk | Misleading portfolio result | Stress-test language and prominent limitations |
| Scope expansion to multiple regions | Shallow or unfinished MVP | Finish PJM before evaluating ERCOT |

## 9. Current decisions

| Date | Decision | Rationale |
|---|---|---|
| 2026-07-12 | Use PJM system-wide for the MVP | High data-center relevance and sufficient public planning context |
| 2026-07-12 | Use 2026-2030 as the initial horizon | Portfolio-scale scope with near-term project and load uncertainty |
| 2026-07-12 | Frame output as resource-adequacy stress testing | Available public data do not justify blackout forecasting claims |
| 2026-07-12 | Preserve data vintages and cutoff dates | Required for credible backtesting and leakage control |
| 2026-07-12 | Keep unsupported scenario values null | Prevent placeholder numbers from becoming accidental findings |
| 2026-07-12 | License original work under MIT | Clear reuse terms for a public portfolio repository |
| 2026-07-12 | Track English plan; keep Russian mirror local | Public documentation remains English while local planning stays bilingual |
| 2026-07-12 | Use EIA-930 BA `PJM` for hourly demand and `PJM_RTO` for adequacy output | Prevents state aggregation from silently replacing the operating-system boundary |
| 2026-07-12 | Require both local PJM and UTC hour-ending timestamps | Preserves DST 23/25-hour days and supports cross-source joins |
| 2026-07-12 | Require generator membership evidence | Generator state geography is not sufficient PJM inclusion evidence |
| 2026-07-12 | Convert EIA API hourly MWh explicitly to MW-average | API returns `megawatthours`; conversion is numerically equal only because the interval is one hour |
| 2026-07-12 | Sanitize EIA echoed API keys before caching | Raw artifacts must never persist credentials |
| 2026-07-12 | Preserve revised API responses by content hash | Supports later source-vintage comparison and prevents silent replacement |

## 10. Definition of MVP complete

The MVP is complete only when all of the following are true:

- EIA-930 acquisition and normalization work for PJM.
- EIA-860/860M generator and project-vintage processing work.
- PJM boundary and mapping rules are documented.
- Three sourced data-center load scenarios exist.
- Capacity accreditation assumptions are sourced and versioned.
- Deterministic adequacy calculations produce audited result components.
- At least one vintage-aware historical backtest is complete.
- Unit, contract, and end-to-end fixture tests pass offline.
- Methodology, data dictionary, limitations, and results are published.
- At least three decision-useful figures are generated.
- A sample study is reproducible with one documented command.
- README claims match the actual results and limitations.

## 11. Plan maintenance procedure

At the end of every material implementation session:

1. Update phase statuses and completed checklists.
2. Record any scope, data, modeling, or acceptance-criterion decision.
3. Update risks and mitigations if new evidence appears.
4. Add a dated change-log entry.
5. Update `Last updated`.
6. Apply equivalent changes to the local Russian plan.
7. Verify with `git status --ignored` that the Russian plan remains untracked and
   ignored only locally.

If implementation invalidates the plan, correct the plan before continuing. The
plan is a maintained project control document, not a frozen initial estimate.

## 12. Change log

### 2026-07-12

- Created the repository foundation.
- Defined PJM system-wide MVP scope and 2026-2030 horizon.
- Added source, scenario, and capacity-credit configuration schemas.
- Added the English canonical plan and local Russian mirror policy.
- Added MIT licensing and explicit non-blackout-forecast language.
- Completed Phase 1 methodology, limitations, canonical data dictionary, typed contracts, and offline validation tests.
- Advanced Phase 2, EIA-930 hourly load ingestion, to the next implementation phase.
- Completed Phase 2 EIA-930 acquisition, sanitation, cache/manifest handling, normalization, DST handling, quality reporting, fixtures, and tests.
- Advanced Phase 3, EIA-860 and EIA-860M generator ingestion, to the next implementation phase.
- Added a Git-ignored local `.env` workflow and tracked `.env.example` for EIA API credentials.
- Completed Phase 3 EIA-860/EIA-860M workbook acquisition, header-based parsing,
  canonical generator normalization, source manifests, PJM membership diagnostics,
  offline fixtures, and live-workbook validation.
- Advanced Phase 4, historical demand baseline and peak backtest, to the next
  implementation phase.
- Completed Phase 4 local SQLite storage, leakage-safe peak-demand benchmarks,
  offline backtest outputs, and explicit reporting of source-quality limits.
- Advanced Phase 5, firm-capacity and project-realization modeling, to the next
  implementation phase.
- Completed Phase 5 PJM ELCC registry, capacity-accounting safeguards, local
  generator-vintage persistence, and observed project-realization analysis.
- Advanced Phase 6, data-center load scenarios, to the next implementation phase.
- Completed Phase 6 sourced, unit-safe data-center/large-load peak scenario
  paths, validation tests, and scenario rationale.
- Completed Phase 7 deterministic adequacy engine and Phase 8 vintage-aware
  supply realization backtest, and Phase 9 probabilistic sensitivity layer.
  Phase 10, reporting and portfolio release, is now the next implementation phase.
