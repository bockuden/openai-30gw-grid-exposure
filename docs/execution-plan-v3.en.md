# ISO-NE Resource-Adequacy Stress Test — V3 Execution Plan

## Status and decision record

V3 replaces the active PJM V2 study boundary with ISO New England (ISO-NE).
The reason is reproducibility: PJM public sources were unavailable from multiple
networks (DNS/HTTP 403), and the same preflight found ERCOT CDR sources returned
HTTP 403. V2 code, documents, and partial snapshots are historical evidence only
and are prohibited from V3 model inputs.

**Research question:** Under documented ISO-NE load-growth, resource-availability,
and project-realization scenarios, when does the planning-capacity margin fall
below a declared threshold between 2026 and 2030?

This is a scenario analysis, not a blackout forecast or a replacement for ISO-NE,
NERC, utility, or regulator studies.

## Non-negotiable rules

1. Boundary is the ISO-NE control area / explicitly matched FCM scope.
2. Native terms stay native: ICR, CSO, FCA, and ISO-NE capacity values are never
   relabeled as PJM UCAP, BRA, or FRR.
3. Every model number must trace to a V3 snapshot member, field, vintage, unit,
   scope, and transformation.
4. National data-center energy figures never become ISO-NE coincident peak MW.
5. No phase after acquisition may access the network.
6. An unavailable or incompatible source makes the affected result
   `not_assessable`; it is never replaced by an invented value.
7. If a later phase discovers a missing source, work returns to Phase 0 and a
   new immutable snapshot ID is created; an accepted snapshot is never mutated.

## V1 component carryover

V1 already contains useful implementations, but none are accepted into V3
without revalidation against ISO-NE contracts:

| V1 component | V3 destination | Required V3 change |
|---|---|---|
| EIA-930 ingestion | Phases 2–4 | Parameterize respondent/boundary for ISO-NE |
| EIA-860/860M ingestion | Phases 2–6 | Replace PJM membership logic with explicit ISO-NE evidence |
| SQLite storage | Phase 3 | Add CELT, ICR, CSO, FCA, and lineage tables |
| Demand backtest | Phase 5 | Use CELT vintages and declared cutoffs |
| Project-realization backtest | Phase 6 | Rebuild the cohort inside the ISO-NE boundary |
| Deterministic engine | Phase 8 | Enforce ISO-NE-compatible capacity bases |
| Monte Carlo/tornado analysis | Phase 9 | Replace illustrative defaults and add convergence checks |
| Existing figures/reports | Phase 11 | Regenerate only from the frozen V3 analysis snapshot |
| CLI/tests | Phase 12 | Consolidate into one acquisition and one offline build workflow |

## Phase 0 — Source-access gate and V3 registry (`COMPLETE`)

Create `configs/v3_source_registry.json` and
`configs/v3_acquisition_targets.json`. Each candidate must have a direct HTTPS
URL, source-page URL, format, publication date, scope, units, extraction fields,
and required/context status.

Required source families:

- EIA-930 hourly ISO-NE respondent data, 2020–2025.
- EIA-860 annual and monthly generator vintages used solely for unit-level
  reconciliation; ISO-NE membership must be explicit.
- ISO-NE CELT forecast workbooks for 2023, 2024, 2025, and 2026.
- ISO-NE forecast-data workbooks for the same vintages where CELT does not carry
  the required field.
- ISO-NE Installed Capacity Requirement / related-values material for relevant
  capacity commitment periods.
- ISO-NE FCM capacity-supply-obligation and auction-result material.
- ISO-NE capacity/outlook reports for dated resource availability and retirement
  interpretation.
- ISO-NE large-load treatment, if published; otherwise only labeled
  sensitivity-only load increments.
- NERC LTRA as context only.

For **every direct artifact URL**, run outside the sandbox:

```powershell
curl.exe -L -sS --fail --max-time 90 -o NUL -w "%{http_code} %{content_type}\n" <URL>
```

Acceptance:

- HTTP 200 and expected content type; download a representative byte stream and
  verify PDF (`%PDF`) or XLSX/ZIP (`PK`) signature.
- At least two historical CELT vintages and one current vintage are accessible.
- At least one accessible ICR/related-values source and one accessible CSO/FCA
  outcome source cover a common capacity commitment period.
- The exact URL list is committed before any bulk acquisition.

Completion record (2026-07-13):

- Frozen 19 acquisition members in `configs/v3_source_registry.json` and
  `configs/v3_acquisition_targets.json`.
- Probed all members outside the sandbox: 19 passed, 0 failed.
- Confirmed EIA respondent `ISNE`, CELT and forecast-data vintages 2023-2026,
  and matching ICR/FCA coverage for FCA 14-18.
- Added a reproducible bounded probe in `scripts/preflight_v3_sources.py` and
  recorded evidence in `docs/v3-source-access-report.md`.
- Performed no bulk acquisition; full downloads remain exclusively in Phase 2.

## Phase 1 — V3 contracts and migration quarantine (`COMPLETE`)

- Create V3 scope, unit, claim, and data-contract files.
- Create a V3 acceptance checklist, V1-to-V3 component map, and decision log.
- Define ISO-NE demand boundary, ICR/CSO capacity boundary, seasonal labels,
  capacity commitment periods, and permitted joins.
- Mark all V2 PJM configs and raw snapshot paths as archived/non-input.
- Update README and English/Russian V3 plans.

Acceptance: automated tests reject PJM artifacts, PJM units, and V2 snapshot
members in any V3 run; every reusable V1 component has an explicit V3 status.

Completion record (2026-07-13):

- Added machine-readable scope, unit, claim, time, failure, and normalized-table
  contracts in `configs/v3_scope.json` and `configs/v3_data_contracts.json`.
- Added `configs/v3_quarantine.json`; legacy configs, outputs, and snapshot path
  patterns are explicitly archived/non-input.
- Added the machine-readable component map, acceptance checklist, research
  contract, component-map document, and append-only decision log.
- Added a runtime V3 guard before acquisition and after snapshot verification.
  It rejects legacy snapshot IDs/members, PJM/ERCOT sources, legacy capacity
  terms, unknown artifacts, and EIA payloads whose respondent is not `ISNE`.
- Fixed raw EIA acquisition to forward the configured respondent instead of
  silently using the legacy default.
- Full acquisition is still deferred to Phase 2; Phase 1 made no network calls
  and created no V3 data snapshot.

## Phase 2 — One immutable V3 acquisition snapshot (`COMPLETE`)

- Adapt the acquisition CLI to accept V3 registry/target defaults.
- Download every preflight-approved artifact once into
  `data/raw/snapshots/v3-YYYY-MM-DD/`.
- Store each member's checksum, final URL, retrieval time, source vintage, scope,
  units, and local path.
- Cache by SHA-256; resume only byte-verified partial members.
- Fail the snapshot when any required artifact fails or returns an HTML block page.

Acceptance: a complete V3 index exists; a clean clone can verify it offline;
partial directories are not model inputs.

Completion record (2026-07-13):

- Switched the acquisition CLI defaults to the frozen V3 registry, targets, and
  V3 content-addressed cache.
- Created complete snapshot `v3-2026-07-13`: all 19 members downloaded, 18
  required artifacts present, zero unavailable artifacts, and 142,266,830
  verified bytes.
- Ran offline verification of every SHA-256 and byte length; the V3 guard also
  confirmed that the EIA-930 raw payload contains only respondent `ISNE`.
- Fixed NERC binary content negotiation: its PDF endpoint returns a JSON wrapper
  only when `application/json` is advertised, so the binary downloader now
  requests binary formats only.
- The snapshot index, manifests, raw files, cache, and `.env` remain ignored by
  Git. The tracked run record is `docs/v3-acquisition-run.md`.

## Phase 3 — Offline normalization into SQLite (`COMPLETE`)

- Parse EIA-930 ISO-NE hourly demand and retain local/UTC timestamps.
- Normalize CELT and forecast-data worksheets into seasonal peak and annual
  energy forecast tables with a source-vintage key.
- Normalize ICR, CSO, auction, and capacity-outlook fields without collapsing
  their distinct capacity bases.
- Store lineage from every normalized row to snapshot member and worksheet/cell.

Acceptance: all required tables reconcile to their raw artifacts; unknown unit
or scope mappings fail loudly.

Completed with the separate `data/processed/v3_iso_ne.sqlite` database and the
offline `normalize-v3` CLI. The initial snapshot imports all 19 manifests, 52,603
ISNE demand intervals, 132 CELT seasonal peaks, CELT annual energy rows, 18
FCA/ICR period mappings, 7,376 FCA resource records, and 365 retirement records.
Every imported workbook value retains worksheet and cell/row lineage. Eleven
members remain explicitly `deferred` for their dedicated later phase rather than
being assigned an invented capacity basis.

## Phase 4 — Quality control and boundary reconciliation (`COMPLETE`)

- Check hourly gaps, duplicates, DST transitions, revisions, and outliers.
- Compare EIA-930 ISO-NE peaks to ISO-NE published values; document rather than
  silently correct boundary differences.
- Reconcile CELT forecast vintage, target year, seasonal definition, ICR, and
  CSO scope before any adequacy calculation.
- Freeze a separate analysis snapshot containing the accepted normalized source
  IDs, cutoff timestamps, exclusions, and reconciliation decisions.

Acceptance: a published reconciliation report lists all material differences and
their treatment; later phases consume only the frozen analysis snapshot.

Completed offline through `quality-control-v3`. It freezes
`v3-analysis-2026-07-13-qc1` in the V3 SQLite database and writes the
reconciliation report to `reports/tables/v3_quality_control.{md,json}`. The
audit found 52,603 rows, no duplicate UTC intervals, four source-hour gaps, and
no six-sigma outliers. EIA-930's fixed-EST period labels are preserved as such;
they are not silently treated as an IANA DST civil-time series. The 2025 EIA
calendar maximum (25,898 MW) differs from CELT's published 2025 summer peak
(25,187 MW) by 711 MW (2.82%); they remain separate measures. The snapshot is
accepted with exclusions for QC/backtest work only, not for adequacy arithmetic.

## Phase 5 — Leakage-safe demand backtests (`COMPLETE`)

- Use CELT 2023 and 2024 as historical cutoffs and later published/observed data
  only as outcomes.
- Benchmark seasonal naive, seasonal mean, and trend baselines against official
  forecast vintages.
- Report MAE, RMSE, MAPE, signed bias, peak-timing error, coverage, and missing
  information.

Acceptance: no post-cutoff observation or revision enters a forecast feature.

Completion record (2026-07-13):

- Added `demand-backtest-v3` to the CLI and a dedicated V3 backtest module that
  reads preserved CELT vintages plus normalized ISNE hourly demand from the V3
  SQLite database.
- Fixed backtest cutoffs to registry `published_on` dates, applied as
  end-of-day UTC because the frozen registry preserves publication dates rather
  than intraday timestamps.
- Declared and enforced a `proxy_only_eia930_seasonal_peak` outcome bridge:
  CELT remains the official forecast measure and EIA-930 seasonal maxima remain
  observed proxy outcomes only.
- Restricted evaluation to target seasons fully inside the observed EIA window.
  Results: 8 eligible targets, 8 completed proxy outcomes, 4 pre-cutoff
  exclusions, and 32 post-observation-window exclusions.
- Wrote `reports/tables/v3_demand_backtest_rows.csv`,
  `reports/tables/v3_demand_backtest_summary.json`,
  `reports/tables/v3_demand_backtest.md`, and
  `reports/figures/v3_demand_backtest_mae.svg`.
- Current proxy-window metrics show `seasonal_mean` outperforming preserved
  official CELT values on both seasons:
  summer MAE 1,207.5 MW vs 2,079.2 MW for `official_celt`, winter MAE 620.0 MW
  vs 3,019.0 MW for `official_celt`.

## Phase 6 — ISO-NE capacity ledger and supply backtest (`COMPLETE`)

- Build one ledger per capacity commitment period: ICR/related values, CSOs,
  observed resource status, planned additions, retirements, and explicitly
  qualified imports.
- Keep ICR, CSO, nameplate MW, seasonal capability, and any resource credit as
  separate fields until an official conversion is documented.
- Backtest project realization using dated EIA/ISO-NE vintages.

Acceptance: at least one common capacity commitment period reconciles to an
official ISO-NE total; no nameplate total is presented as planning capacity.

Completion record (2026-07-13):

- Added a V3-only Phase 6 runner and CLI command `capacity-ledger-v3`.
- Added V3 database tables `iso_ne_membership_crosswalk`,
  `generator_vintage`, and `fca_resource_metadata`; no legacy PJM storage or
  PJM membership rule is used.
- Accepted EIA-860M May 2024 and May 2026 as the Phase 6 generator vintages
  because they preserve the source `Balancing Authority Code` needed for
  explicit ISO-NE inclusion evidence (`ISNE`).
- Preserved annual EIA-860 2023/2024 workbooks but kept them `deferred`
  because their annual generator workbook does not expose the monthly
  `Balancing Authority Code` field required by the V3 membership contract.
- Normalized 35,905 rows from `eia860m_2024_05` and 39,355 rows from
  `eia860m_2026_05`; ISO-NE included rows are 2,587 and 2,783 respectively.
- Normalized 7,785 FCA resource metadata rows and observed only two published
  status classes in the current workbook set: `Existing` and `New`.
- Reconciled five common capacity commitment periods, FCA 14 through FCA 18, to
  the published resource-level official total with zero decomposition gap.
- The May 2024 to May 2026 ISO-NE included proposed cohort contains 102 units:
  59 completed, 11 canceled, 32 pending, and 0 not observed; the observed
  completion rate of completed-or-canceled outcomes is 84.29% and the mean
  delay of completed units is 2.92 months.

## Phase 7 — Large-load sensitivities (`COMPLETE`)

- Extract ISO-NE-published large-load assumptions if available.
- Otherwise model low/base/high increments as sensitivity-only assumptions with
  no data-center attribution.
- Specify timing, load shape, realization, and double-counting controls.

Acceptance: every scenario parameter is source-backed or explicitly labeled
`sensitivity_only`.

Completion record (2026-07-14):

- Extracted source-backed assumptions from the ISO-NE `Final Draft 2026 Large
  Load Forecast` presentation preserved in the V3 snapshot.
- Added the V3 table `large_load_assumption` and the CLI command
  `large-loads-v3`.
- Preserved the official near-term statement that large-load impacts are zero
  for winter 2026/2027 and summer 2026 and 2027 because no listed project is
  under construction.
- Recorded the published included-project inventory: one 200 MW NEMA data
  center through 2027 and one 85 MW general-electrification project through
  2040.
- Derived a base screening path for 2028-2030 from the reported inventory, the
  explicit 70% data-center utilization factor, and the source's medium-
  uncertainty 40-80% effective-nameplate range; the resulting base is 135 MW.
- Added `sensitivity_only` low/high paths of 90 MW and 180 MW for 2028-2030.
- Kept the aggregate label `large_load` rather than `data_center` because the
  source combines one explicit data-center project with one general-
  electrification project in one published waterfall treatment.

## Phase 8 — Deterministic adequacy scenarios (`COMPLETE — SCREENING ONLY`)

- Joined the latest preserved CELT summer peak, the matching published FCA
  qualified-capacity/net-ICR period, and the Phase 7 large-load scenarios.
- Derived the incremental capacity requirement as `large-load MW × (net ICR /
  CELT peak)` for the matching period. This is explicitly a screening
  translation, not a reproduction of ISO-NE's ICR process.
- Published low/base/high tables with qualified capacity, requirement, surplus,
  margin change, target shortfall, and component-level audit fields.
- Retained `not_assessable` for every substantive adequacy result because the
  frozen analysis snapshot is `accepted_with_exclusions`, not `accepted`.
- Retained missing late FCA/net-ICR periods as missing; no 2028–2030 capacity
  assumption is silently invented merely to complete a chart.

## Phase 9 — Probabilistic stress test (`PENDING`)

- Add distributions only to uncertainties supported by Phase 6/7 evidence.
- Use a fixed seed, calibration checks, probability below target, expected
  shortfall, p95 shortfall, and tornado sensitivity.
- Run sample-size/convergence checks and document whether reported probability
  changes are larger than Monte Carlo sampling error.

## Phase 10 — Historical end-to-end backtest (`PENDING`)

- Freeze a past CELT/ICR/CSO vintage, reproduce the then-available view, and
  compare with later outcomes.
- Report errors separately for demand, capacity, project timing, and margin.

## Phase 11 — Research package (`PENDING`)

- Write methodology, data dictionary, limitations, and a source inventory.
- Publish data-quality, demand-backtest, capacity-ledger, scenario, and
  historical-backtest reports with machine-readable JSON/CSV companions.
- Produce four reproducible figures: observed/forecast peaks, capacity waterfall,
  year-by-scenario margin heatmap, and sensitivity chart.
- State clearly that V3 is an ISO-NE scenario analysis, not an operational forecast.

## Phase 12 — Release gate (`PENDING`)

- Run all tests offline; CI must not download data or need an API key.
- Provide exactly one full acquisition command and one offline build/report
  command; the second command must regenerate every tracked table and figure.
- Run CI on the declared Python versions using small tracked fixtures, validate
  report schemas, and verify deterministic outputs/checksums.
- Verify complete snapshot, regeneration commands, licenses, README, and clean
  clone instructions.
- Check source terms/licensing, secret scanning, commit attribution, and that no
  raw data or credentials are tracked.
- Pin the repository only after the first complete V3 run and results exist.
