# OpenAI 30 GW U.S. Grid Exposure Screen — V4 Execution Plan

## Status and decision record

**Status:** `PLANNED` — no V4 source, result, or implementation has yet been
accepted.

V4 is a new national, balancing-authority (BA) level study. It does not extend,
replace, or reinterpret the completed ISO-NE V3 prototype. V3 remains a
single-region methodology and data-lineage demonstration.

**Research question:** Under transparent allocations of OpenAI's publicly
reported 30 GW compute ambition for 2030, which U.S. balancing authorities show
the greatest exposure in peak demand, observed generation, planned generator
capacity, and historical interchange dependence?

The result is a **feasibility and exposure screen**, not a blackout forecast,
an interconnection study, a power-flow study, a transmission transfer-capability
assessment, or a claim that a BA can import a stated number of MW.

## Evidence classification and claim boundary

| Statement | Treatment in V4 |
|---|---|
| OpenAI reported a plan for 30 GW of compute by 2030 | `company_target`, scenario budget; geographic allocation is not published |
| OpenAI's initial U.S. Stargate goal was 10 GW by 2029 | `company_target`, context and known-site floor |
| Publicly named Stargate locations | `company_site`; site existence does not imply a published MW allocation |
| EIA-930 demand, generation, and interchange | `observed` historical operating measure |
| EIA-860M existing/proposed/retired unit capacity | `observed_or_reported`; nameplate is not firm capacity |
| Planned generator operating dates | `reported_plan`; never treated as a commitment |
| Historical interchange | `observed_flow`; never treated as a transfer limit |
| Scenario allocation to a BA | `derived` or `sensitivity_only` |

The model must never claim that all 30 GW is U.S. electrical demand at a named
site. It must retain an explicit `unallocated_or_geographically_unknown_mw`
bucket whenever the public evidence cannot support a location.

## Non-negotiable rules

1. The analytical boundary is an EIA-930 balancing authority, not a state.
2. State and county are only geographic attributes used to map a named site to
   a BA or to mark that mapping unresolved.
3. Nameplate MW, hourly net generation, planned MW, and firm capacity are
   distinct measures and must remain distinct in every table.
4. A historical import or export is evidence of observed dependency, not of
   available future transmission capacity.
5. V4 must use one automated acquisition command; offline phases never access
   the network.
6. Every remote artifact must pass a normal, non-sandbox HTTP download test
   before it becomes a required source.
7. An unavailable source, unknown location, unresolved BA mapping, or missing
   year produces `not_assessable`, not an assumed zero or favourable result.
8. Company pages that return HTTP 403 are not runtime dependencies. A stable,
   directly downloadable official artifact or a documented manual-source
   exception is required before any claim based on them is accepted.
9. No V3 source, database table, report, or result becomes a V4 model input.

## Target geography

V4 begins with every contiguous-U.S. BA that is present in EIA-930. The
scenario allocation layer has two scopes:

- **known-site BAs:** BAs to which public OpenAI site evidence can be mapped;
- **candidate BAs:** all BAs eligible for explicitly labelled residual
  allocation scenarios.

This avoids an unjustified assumption that known Texas, New Mexico, Michigan,
Wisconsin, or other public locations account for the full 30 GW target.

## Phase 0 — Source-access and scope gate (`COMPLETE WITH DOCUMENTED EXCLUSIONS`)

Create `configs/v4_source_registry.json`, `configs/v4_acquisition_targets.json`,
and `configs/v4_scope.json`.

Required automatic sources:

- EIA-930 API: hourly actual demand, net generation, total interchange, and
  bilateral interchange where reported, for all target BAs and 2019–latest
  complete calendar year;
- EIA-860M: a current monthly generator inventory plus a declared historical
  vintage for project-realization checks;
- EIA-930A/reference tables needed to interpret BA/generator coverage;
- directly downloadable official OpenAI artifacts sufficient to preserve the
  10-GW and 30-GW statements and publicly named sites.

Context-only sources may include NERC, RTO, utility, Anthropic, Google, or
news material. A context source cannot become an arithmetic input unless it
passes the same reproducibility test.

For every automatic source, test an actual non-sandbox GET request, validate
the media type and minimum payload size, calculate SHA-256, and record final
URL, retrieval timestamp, license/terms note, and failure response.

Acceptance:

- all required V4 artifacts download programmatically outside the sandbox;
- no API key, token, raw response, or downloaded artifact is tracked in Git;
- every source is classified `required`, `optional`, `context_only`, or
  `manual_exception`;
- the 30-GW company target has an explicit source-confidence label.

### Result (2026-07-14)

- Registered the automatic EIA-930 API core and May 2024/May 2026 EIA-860M
  generator vintages. Each passed a non-sandbox GET check; both workbooks were
  also downloaded to `NUL` and passed media-type and payload-size checks.
- Registered the 30-GW statement through the public X oEmbed capture of the
  official OpenAI Newsroom account. It is classified as a platform capture,
  not as a directly downloadable OpenAI document.
- The OpenAI Stargate Community page returned HTTP 403 to an ordinary
  non-sandbox programmatic GET. Named-site evidence is therefore a
  `manual_exception` and cannot enter automatic V4 arithmetic. Until resolved,
  `known_sites_floor` is `not_assessable`; the automatic core retains the
  geographic residual explicitly.
- EIA's Grid Monitor reference page is available, but no stable static
  EIA-930A artifact URL was found through the public page. It remains context
  only; EIA-930 API metadata and EIA-860M reported BA codes form the automatic
  V4 core.

## Phase 1 — V4 contracts and quarantine (`COMPLETE`)

Define versioned contracts for:

- `company_capacity_target` — company, target year, MW, scope,
  classification, source and confidence;
- `company_site` — site name, state/county, lifecycle status, source,
  location precision, and BA mapping status;
- `ba_hourly_balance` — demand, net generation, total interchange, timestamp,
  reporting timezone, source revision;
- `generator_vintage` — unit, BA, state, status, nameplate/capability,
  planned operating date, source vintage;
- `ba_year_exposure` — scenario, year, peak, load addition, observed
  generation reference, planned additions/retirements, import-dependence
  measures, status and lineage;
- `allocation_assumption` — source/derived/sensitivity-only classification,
  allocation rule and residual handling.

Create an explicit V4 quarantine list covering V1–V3 source tables,
illustrative fixtures, and region-specific capacity-market logic.

Acceptance: contract tests reject cross-version inputs, unknown units, state
aggregation presented as a BA result, and a missing residual allocation bucket.

### Result (2026-07-14)

- Added a versioned V4 contract bundle for company targets and sites, hourly BA
  balance observations, generator vintages, allocation assumptions, and annual
  BA exposure results.
- Added machine-enforced boundaries: a result must be BA-level, must carry V4
  source lineage, cannot be labelled as a state aggregate, and allocation
  scenarios must reconcile with an explicit geographic-residual bucket.
- Added a V4 quarantine policy. V1–V3 inputs, illustrative fixtures, and
  region-specific capacity-market logic remain in the repository as historical
  work only; they cannot enter V4 inputs or results.

## Phase 2 — Immutable automated acquisition (`COMPLETE`)

Implement one command:

```powershell
python -m grid_stress_test.cli acquire-v4 --all --snapshot-id v4-YYYY-MM-DD
```

The command downloads each registered artifact into an immutable snapshot,
stores source metadata and checksums in `snapshot-index.json`, and fails the
whole acquisition if any required artifact is unavailable or content validation
fails. It must cache successful downloads, enforce sensible retries/timeouts,
and support a `--verify` mode without network access.

Acceptance: a clean non-sandbox run creates one complete, verified snapshot;
re-running it reproduces checksums or records a declared source revision.

### Result (2026-07-14)

- Added `python -m grid_stress_test.cli acquire-v4 --all --snapshot-id
  v4-YYYY-MM-DD`. It downloads every required automatic V4 artifact into an
  immutable snapshot, records SHA-256 hashes and source manifests, and reuses
  verified content-addressed cache entries.
- `verify-snapshot` works offline for V4 and verifies member hashes plus the
  required-versus-excluded source boundary.
- Manual-exception and context-only sources are recorded as `excluded` in the
  snapshot index; they cannot silently block or enter the automatic core.
- EIA-930 is acquired as independently verified monthly all-BA members rather
  than one seven-year API response, so an interruption can resume from the
  last completed month.

### Acquisition observation (2026-07-14)

The non-sandbox API run successfully persisted January and February 2019 as
verified local members (about 44 MB and 40 MB respectively). It also measured
roughly three minutes per monthly all-BA member, which is too slow for a
practical full historical snapshot. The official EIA Grid Monitor documents
downloadable six-month balance CSV files; their stable direct URLs must be
registered and access-tested before replacing the slow API member layout.
Phase 2 is accepted with the verified immutable snapshot
`data/raw/snapshots/v4-2026-07-14`.

## Phase 3 — Offline normalization and BA geography (`COMPLETE AFTER RELEASE AUDIT CORRECTION`)

Normalize the snapshot into a new SQLite database:

- EIA-930 hourly BA demand, generation and interchange;
- EIA-860M generator records and reported BA code;
- BA reference/crosswalk records;
- company targets, site evidence, site-to-BA mappings and unresolved mappings;
- source manifest, field lineage, units, and snapshot membership.

Preserve source timestamps as reported, including EIA-930 fixed-EST semantics.
Do not infer a BA from state alone. A county-to-BA mapping requires explicit
source evidence; otherwise it is `unresolved` and the site remains outside
known-site arithmetic.

Acceptance: normalized counts reconcile to source rows; every model row has
source lineage; no network access is attempted.

### Result (2026-07-15)

- Added the offline `normalize-v4` CLI and the separate
  `data/processed/v4_openai_30gw.sqlite` database.
- Imported all 87 preserved source members from the verified V4 snapshot.
- Classified all `81` EIA-930 respondents as `67` balancing authorities,
  `13` EIA-calculated regional aggregates, or the `US48` aggregate. Regional
  and U.S. aggregates remain auditable but are excluded from BA arithmetic.
- Normalized `3,258,790` BA-hour rows and excluded `2,576,190` aggregate source
  rows before hourly grouping, eliminating national/regional double counting.
- Preserved `7,523` negative-demand EIA-930 rows in the dedicated
  `ba_hourly_balance_issue` table rather than discarding them or coercing them
  into a favourable value. This keeps raw lineage for the later quality audit.
- Normalized `75,260` generator-vintage rows from the May 2024 and May 2026
  EIA-860M workbooks with reported BA code, state, status, technology, and
  capacity fields.
- Normalized the preserved OpenAI Newsroom platform capture into two company
  target rows: `10,000 MW` for the initial 2029 goal and `30,000 MW` for the
  2030 compute ambition.

## Phase 4 — Historical data quality and BA boundary audit (`COMPLETE AFTER RELEASE AUDIT CORRECTION`)

For each BA and year, calculate coverage, duplicate intervals, gaps, negative
or impossible values, daylight-saving label behaviour, peak demand, peak net
generation, and import/export observations.

Publish a BA eligibility table:

- `accepted_for_historical_screening`;
- `accepted_with_exclusions`;
- `not_assessable`.

Do not compare sums of BA generation to national EIA generation without
explaining coverage differences. EIA-930 measures BA-reported operations; it
is not a complete substitute for all plant-level generation statistics.

Acceptance: every BA/year entering a scenario passes declared coverage and
quality thresholds; excluded records are machine-readable.

### Result (2026-07-15)

- Added the offline `quality-control-v4` CLI and the machine-readable BA-year
  eligibility outputs:
  `reports/tables/v4_ba_year_eligibility.{json,csv}`.
- Added the audit reports:
  `reports/tables/v4_quality_control.{json,md}`.
- Audited `55` demand-reporting balancing authorities and `376` BA-year rows
  across `2019-2025`; the gate asserts `aggregate_rows_in_ba_table = 0`.
- Classified `201` BA-years as `accepted_for_historical_screening`,
  `113` as `accepted_with_exclusions`, and `62` as `not_assessable`.
- Preserved the `7,523` negative-demand EIA-930 rows as machine-readable
  exclusions through `ba_hourly_balance_issue`; they are not silently corrected
  or merged into accepted historical rows.
- The most common exclusion driver was limited missing local-hour labels,
  while the most common `not_assessable` driver was coverage below the minimum
  threshold.

## Phase 5 — Baseline BA exposure metrics (`COMPLETE AFTER CORRECTIVE REBUILD`)

Build descriptive, historical metrics for every eligible BA:

- annual and seasonal peak demand;
- peak demand growth and trailing-year growth;
- net-generation-to-demand ratio at peak and annual level;
- total-interchange distribution and peak-period net-import share;
- bilateral neighbour concentration where bilateral data are reported;
- planned and retired generator nameplate by operating year and technology.

These are exposure metrics. They must not be relabelled as reserve margin,
firm capacity, available transfer capability, or reliability risk.

Acceptance: all metrics include a denominator, time window, measure definition,
and `not_assessable` treatment for incomplete BAs.

### Result (2026-07-15)

- Added the offline `baseline-metrics-v4` CLI and the descriptive outputs:
  `reports/tables/v4_baseline_ba_metrics.{json,csv}`,
  `reports/tables/v4_generator_nameplate_timeline.{json,csv}`, and
  `reports/tables/v4_baseline_metrics.md`.
- Built baseline metrics for `314` eligible BA-year rows:
  `201` accepted rows plus `113` rows accepted with exclusions.
- Added annual and seasonal peak demand, annual-average demand, year-over-year
  and trailing-three-year peak growth, annual and peak-hour
  net-generation-to-demand ratios, annual average and p95 absolute interchange,
  peak-period net-import share, and annual net-import-hour share.
- Added current-vintage (`2026-05`) planned-addition and retirement nameplate
  measures per BA-year without relabelling them as firm capacity.

## Phase 6 — OpenAI evidence ledger and location mapping (`COMPLETE`)

Create a source-backed ledger for the 30-GW target and public sites. Record
each statement verbatim within copyright limits or as a short paraphrase with
source URL, date, scope, confidence, and machine-readable extraction notes.

Map locations in two stages:

1. `site → county/state` only where the official announcement supports it;
2. `county/state → BA` only where a reproducible crosswalk supports it.

Do not force a mapping merely because a site is geographically near a BA. Keep
the exact `unallocated_or_geographically_unknown_mw` amount visible in every
scenario and report.

Acceptance: named sites, target amounts, mappings, and unknowns are visibly
separated; company target total never changes through mapping.

### Result (2026-07-15)

- Added the offline `openai-ledger-v4` CLI and the outputs:
  `reports/tables/v4_openai_evidence_ledger.{json,md}`.
- Published the current company target ledger from the normalized OpenAI
  Newsroom capture: `10,000 MW` for 2029 and `30,000 MW` for 2030.
- Published the current site-mapping boundary explicitly:
  `reported_site_rows = 0`, `known_sites_floor_status = not_assessable`, and
  `unallocated_or_geographically_unknown_mw_2030 = 30,000 MW`.
- Preserved the boundary that the named-site artifact remains a
  `manual_exception`; no automatic BA mapping is invented from state proximity.

## Phase 7 — Allocation scenarios (`COMPLETE AFTER METHODOLOGY CORRECTION`)

Implement configuration-driven scenarios totaling exactly 30,000 MW before any
curtailment assumption:

- `known_sites_floor`: only named, BA-mapped sites receive MW; all remaining
  MW stays unallocated;
- `balanced_candidate_ba`: allocate the residual across eligible candidate
  BAs under a published, neutral rule;
- `texas_concentrated`: allocate a higher residual share to Texas-connected
  BAs;
- `midwest_concentrated`: allocate a higher residual share to Midwest BAs;
- `import_exposed_stress`: allocate residual to BAs with historically high
  peak-period net-import dependence;
- `geographically_unknown`: retain the entire 30,000 MW as unallocated,
  proving the model does not need invented locations to run.

Every allocation must have MW, allocation share, target year/path, load factor
or peak-coincidence assumption, classification, and a double-counting check.

Acceptance: each scenario reconciles exactly to 30,000 MW across allocated plus
unallocated buckets; no site gets a nonzero MW solely from its state label.

### Result (2026-07-15)

- Added the offline `allocation-scenarios-v4` CLI and the outputs:
  `reports/tables/v4_allocation_scenarios.{json,csv}`,
  `reports/tables/v4_allocation_scenario_summary.json`, and
  `reports/tables/v4_allocation_scenarios.md`.
- Created seven reconciliation-safe scenarios:
  `known_sites_floor`, `geographically_unknown`, `balanced_candidate_ba`,
  `equal_ba_stress`, `texas_concentrated`, `midwest_concentrated`, and
  `import_exposed_stress`.
- The neutral scenario allocates proportionally to latest eligible historical
  peak demand. Equal MW per BA is retained only as an explicit stress test.
- Every row now carries target year, allocation share, peak-coincidence factor,
  incremental peak MW, classification, source lineage where applicable, and a
  machine-readable double-count check.
- Every scenario reconciles exactly to `30,000 MW` through
  `allocated_mw + unallocated_or_geographically_unknown_mw`.
- The concentrated scenarios are labelled `sensitivity_only` and use explicit,
  documented derived groupings rather than claiming confirmed OpenAI site
  geography.

## Phase 8 — Deterministic exposure engine (`COMPLETE AFTER PIPELINE CORRECTION`)

For each eligible BA/year/scenario, calculate:

```text
scenario_peak_mw = baseline_peak_mw + AI_incremental_peak_mw
peak_growth_pct = AI_incremental_peak_mw / baseline_peak_mw

historical_net_import_mw = demand_mw - net_generation_mw
historical_import_dependency_pct = historical_net_import_mw / demand_mw

planned_nameplate_delta_mw = reported_additions_mw - reported_retirements_mw
```

Publish a component waterfall and a status-aware table. `planned_nameplate_delta`
is a reported-inventory measure, not a claim of firm capacity. Do not construct
a false surplus by adding nameplate MW to historical net generation.

The engine may emit `exposure_level` only from declared descriptive thresholds,
for example relative peak growth and historical import dependence. It must not
emit `adequate`, `safe`, blackout probability, or available import MW.

Acceptance: arithmetic reconciles; all affected BA-years have a data-quality
status; unknown mapping and missing capacity cases remain `not_assessable`.

### Result (2026-07-15)

- Added the offline `deterministic-exposure-v4` CLI and the outputs:
  `reports/tables/v4_ba_year_exposure.{json,csv}`,
  `reports/tables/v4_exposure_summary.json`,
  `reports/tables/v4_exposure_waterfall.{json,csv}`, and
  `reports/tables/v4_deterministic_exposure.md`.
- Published `270` assessable BA-scenario rows for target year `2030`. Each row
  carries a `baseline_reference_year` from the latest eligible historical BA
  baseline, rather than pretending that 2030 is already observed.
- Preserved the explicit geographic-residual boundary in the final summary:
  all `6` scenarios are present, including the zero-row
  `known_sites_floor` and `geographically_unknown` paths where the full
  `30,000 MW` remains unallocated.
- Added a descriptive `exposure_level` policy with declared thresholds only.
  The engine does not emit adequacy, safety, blackout-probability, or transfer
  capability claims.
- Proposed additions are now cumulative after the `2026-05` cutoff through
  2030. The accepted workbook does not publish source-backed future retirement
  rows, so retirement and net-delta fields remain `not_assessable` rather than
  being reported as zero.

## Phase 9 — Robustness and retrospective checks (`COMPLETE WITH EXPLICIT UNMODELED BOUNDARIES`)

Run checks that test model sensitivity rather than invent precision:

- repeat historical metrics over multiple weather years;
- compare current EIA-860M proposed cohorts with later vintages to estimate
  completion/cancellation/delay rates by BA and technology;
- vary allocation concentration, peak coincidence, generator realization, and
  import-dependence windows;
- test whether rankings change materially under each sensitivity;
- freeze a past snapshot/cutoff and reproduce historical exposure rankings
  without temporal leakage.

Acceptance: report rank stability, missing-data sensitivity, and realization
outcomes separately from the main scenario table.

### Result (2026-07-15)

- Added the offline `robustness-checks-v4` CLI and the outputs:
  `reports/tables/v4_rank_stability.{json,csv}`,
  `reports/tables/v4_realization_outcomes.{json,csv}`,
  `reports/tables/v4_robustness_summary.json`, and
  `reports/tables/v4_robustness_checks.md`.
- Published `20` robustness comparison rows:
  `15` weather-year comparisons for the `2023`, `2024`, and `2025` baselines
  against the `2025` reference year across `5` allocated scenarios, plus
  `5` missing-data sensitivity comparisons that drop BA-years marked
  `accepted_with_exclusions`.
- The average top-10 overlap across weather-year comparisons is `63.33%`,
  while the average overlap under missing-data sensitivity is `88.00%`.
  The corrected proportional and concentrated scenarios are therefore
  materially sensitive to the historical reference year.
- Published retrospective realization outcomes for the `2024-05` proposed
  generator cohort with planned operating dates through `2030`, matched
  against the later `2026-05` vintage by plant and generator id.
- The matched cohort contains `1,634` projects: `814` completed
  (`49.82%`), `188` canceled (`11.51%`), and `606` still proposed by the
  later vintage, plus `26` other/missing outcomes. Of the still-proposed
  projects, `463` have a later planned date; all outcome buckets reconcile.
- Peak-coincidence, future-retirement, and future-import-capability
  sensitivities remain explicitly not assessable rather than receiving
  invented assumptions.
- Zero-row allocation scenarios remain visible in Phase 8, but they do not
  produce ranking rows in Phase 9 because no BA allocation exists to rank.

## Phase 10 — Research package and visual outputs (`COMPLETE AFTER RELEASE PACKAGING CORRECTION`)

Publish:

- methodology, data dictionary, limitations, source inventory and acquisition
  reproducibility note;
- OpenAI evidence ledger and BA mapping audit;
- machine-readable scenario, exposure, and quality tables;
- map of BA exposure (only for accepted BA geometries);
- 30-GW allocated versus unallocated waterfall;
- BA-by-scenario heatmap of peak-growth and import-dependence exposure;
- planned-additions/retirements versus AI-load comparison;
- robustness/rank-stability chart.

Every figure must state its metric and limitation. No chart may visually imply
physical transmission capability or firm resource adequacy.

### Result (2026-07-15)

- Added the offline `research-package-v4` CLI and the package manifest:
  `reports/tables/v4_research_package_manifest.json`.
- Published V4-specific package docs:
  `docs/v4-methodology.md`,
  `docs/v4-data-dictionary.md`,
  `docs/v4-limitations.md`,
  `docs/v4-source-inventory.md`, and
  `docs/v4-research-package.md`.
- Published offline SVG figures:
  `reports/figures/v4_allocated_unallocated_waterfall.svg`,
  `reports/figures/v4_scenario_heatmap.svg`,
  `reports/figures/v4_planned_vs_ai_load.svg`,
  `reports/figures/v4_rank_stability.svg`, and
  `reports/figures/v4_top_ba_exposure.svg`.
- Every figure carries a metric-and-limitation statement and avoids implying
  transmission capability or firm resource adequacy.
- The package does **not** publish a geographic BA map because no accepted BA
  geometry source exists in the automatic V4 core. This omission is explicit in
  the package manifest and in the top-BA exposure figure, rather than being
  filled by a guessed or unofficial map.
- Generated Markdown now uses portable relative repository links, reports the
  nested evidence-ledger values correctly, and states that future retirements
  are not assessable.

## Phase 11 — Release gate (`COMPLETE`)

Before publishing or pinning:

- run all tests offline; CI cannot download data or require an API key;
- provide one documented acquisition command and one offline regeneration
  command;
- validate source checksums, schemas, units, allocation reconciliation, and
  deterministic report checksums;
- verify a clean clone, MIT license, README, source terms, secret scan, commit
  attribution, and exclusion of raw data/credentials;
- confirm V3 and V4 are distinct in CLI names, databases, reports and docs;
- state prominently: **V4 is a BA-level hypothetical allocation-sensitivity
  and exposure screen, not a transmission or resource-adequacy determination.**

## Completion definition

V4 is complete only when a clean user can acquire all required automatic
sources outside a sandbox, reproduce all tracked outputs offline, identify
which share of 30 GW is geographically supported versus unallocated, and see
every limitation in the report itself.

### Result (2026-07-15)

- Added one resumable network command (`scripts/acquire_v4_api.ps1`) and one
  complete offline command (`build-v4`). The verified source snapshot contains
  `87` members; the clean offline rebuild completed in about `470` seconds on
  the release workstation.
- Added API-key-free GitHub Actions and a development dependency extra.
- The full local suite passes `115` tests. A local clean clone passes `114`
  tests with one intentional V3 integration skip because the ignored V3 SQLite
  database is not distributed.
- Added release-contract tests for EIA aggregate exclusion, 30-GW allocation
  reconciliation, future-retirement `not_assessable` handling, portable links,
  canonical output hashes, and API-key-free CI.
- Added canonical LF/UTF-8 checksums for all generated V4 outputs so the build
  manifest is stable across Windows and Linux checkouts.
- Confirmed MIT license, relative README/report links, source terms, ignored
  `.env` and raw/processed data, no staged credential, GitHub noreply commit
  attribution, and distinct V3/V4 CLI/database/report namespaces.
- The release statement remains explicit: **V4 is a BA-level hypothetical
  allocation-sensitivity and exposure screen, not a transmission or
  resource-adequacy determination.**
