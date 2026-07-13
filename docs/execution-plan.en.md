# US Grid AI Load Stress Test — Execution Plan V2

## 1. Why this plan replaces V1

V1 mixed downloading, normalization, and modeling across several phases. That
made full reproduction difficult and allowed a late modeling phase to discover
that another source still had to be downloaded. V2 has one network-enabled data
acquisition checkpoint. Every later phase operates only on the frozen local
snapshot created there.

Existing code and artifacts are retained as prototype work, but no V2 phase is
accepted merely because similar V1 code exists. We will walk through every
phase again, revalidate it against this plan, and commit each accepted phase.

## 2. Status vocabulary

- `NEXT`: the next phase to execute.
- `PENDING`: not yet accepted under V2.
- `IN PROGRESS`: currently being implemented or validated.
- `DONE`: implemented, documented, tested, and accepted under V2.
- `BLOCKED`: cannot proceed without a named external artifact or decision.

## 3. Non-negotiable research rules

1. This is resource-adequacy scenario analysis, not a blackout forecast.
2. PJM RTO is the only MVP system boundary.
3. No national TWh value is converted directly into PJM coincident peak MW.
4. Nameplate, ICAP, UCAP, accredited capacity, and firm capacity are distinct.
5. Every substantive number has a source artifact, publication date, retrieval
   timestamp, checksum, geographic scope, delivery period, and unit definition.
6. Every historical backtest uses only artifacts published by its cutoff.
7. Missing historical truth stays missing; later data cannot fill an old cutoff.
8. Illustrative fixtures test software but cannot support portfolio conclusions.
9. After Phase 2, all analysis phases are offline-only.
10. If a later phase discovers a missing source, work stops, the source registry
    is revised, and Phase 2 is rerun as a new immutable acquisition snapshot.

## 4. Reproduction boundary

The project will expose two workflows:

- **Full study:** one acquisition command with network access, followed by one
  offline build command.
- **CI/sample study:** tracked small fixtures only; no network and no API key.

Large raw files, the SQLite database, and credentials remain Git-ignored. Source
manifests and small representative samples are tracked.

## 5. V2 phase plan

### Phase 0 — Scope, claims, and acceptance contract (`DONE`)

#### Work

- Freeze the PJM RTO boundary and 2026–2030 forward horizon.
- Define the historical cutoff/target pairs required for backtesting.
- Define every output and the claims it may and may not support.
- Map existing V1 code to V2 phases without treating it as already accepted.
- Create a V2 acceptance checklist and decision log.

#### Acceptance

- Research question, units, temporal rules, and prohibited claims are explicit.
- Every later phase has inputs, outputs, and failure conditions.
- README describes the V2 restart honestly.

#### Completion note (2026-07-13)

- Added a machine-readable V2 scope contract, research/claim contract,
  acceptance checklist, decision log, explicit historical evaluation pairs,
  and V1-to-V2 component map.
- Separated peak MW, ICAP/nameplate, UCAP, and requirement UCAP comparisons.
- Defined substantive-result gates and `not_assessable`/`BLOCKED` conditions.

### Phase 1 — Complete source registry and data contracts (`DONE`)

This phase identifies every artifact before any full-study download begins.

#### Required source families

- EIA-930 hourly PJM demand, forecast demand, generation, and interchange.
- EIA-860 annual and EIA-860M monthly generator inventories for all selected
  source and outcome vintages.
- PJM current and historical Load Forecast Reports plus machine-readable tables.
- PJM RPM/BRA Planning Parameters for selected delivery years: forecast peak,
  IRM, FPR, pool-wide accredited UCAP factor, reliability requirement, and FRR.
- PJM BRA and incremental-auction result reports: cleared UCAP, FRR commitments,
  resource mix, new generation/uprates, and stated shortfalls.
- PJM ELCC/accreditation class-rating documents for matching delivery years.
- PJM generator deactivation/retirement and interconnection-pipeline artifacts
  needed by the capacity ledger.
- NERC Long-Term Reliability Assessments for contextual cross-checks.
- PJM large-load/data-center adjustment documents and LBNL national context.

#### Work

- Register exact URLs, expected publication dates, formats, units, scopes, and
  extraction tables/fields.
- Mark each artifact as required, optional context, or unavailable historical.
- Define canonical demand, generator, capacity-market, scenario, and manifest
  schemas before acquisition.
- Define matching rules between delivery years, calendar years, and source
  vintages.

#### Acceptance

- No model input is expected from an unregistered source.
- UCAP and ICAP quantities cannot enter a peak-demand formula interchangeably.
- Required historical gaps are visible before downloading starts.

#### Completion note (2026-07-13)

- Added a machine-readable registry covering every current model-input family,
  exact direct URLs or deterministic page/link locators, formats, periods,
  scopes, units, extraction fields, and downstream phases.
- Added canonical data contracts and compatibility rules for PJM forecasts,
  requirements, procurement, accreditation, generator vintages, deactivations,
  large loads, and NERC projections.
- Registered unavailable 2028/29–2030/31 procurement outcomes and non-public
  resource-level UCAP before acquisition; downstream policy is explicit.

### Phase 2 — Single full-data acquisition and immutable snapshot (`IN PROGRESS`)

**This is the only phase that downloads full-study data.**

#### Work

- Implement one command, conceptually `acquire --all --snapshot-id <id>`.
- Download every required Phase 1 artifact in one acquisition run.
- Sanitize secrets, preserve raw bytes, and never overwrite an existing hash.
- Write one manifest per artifact and a top-level snapshot index.
- Record URL, publication/retrieval timestamps, SHA-256, content length, media
  type, source vintage, delivery period, scope, units, and local path.
- Add retry, caching, checksum verification, and actionable failure messages.
- Extract small license-safe samples for offline tests.

#### Acceptance

- The snapshot inventory reports every required artifact as present or explicitly
  unavailable; silent omissions are impossible.
- Repeating acquisition reuses identical cached artifacts.
- API keys never appear in raw files, logs, manifests, or Git.
- After acceptance, Phases 3–12 require no network access.

#### Progress note (2026-07-13)

- Implemented `acquire --all --snapshot-id`, exact executable target lists for
  multi-file PJM bundles, per-member manifests, content-addressed caching,
  retries, partial-run resume, secret rejection, and offline verification.
- Added aggregate failure reporting: a run continues with independent hosts but
  can never publish a final index while any registered artifact failed.
  - The first run preserved and checksummed all six EIA artifacts. A follow-up
    source-access revision added the verified public `prod.nerc.com` endpoint,
    official URL fallbacks, byte-level HTML rejection, and a documented browser
    staging path for JavaScript/anti-bot-protected public files. PJM DNS and
    LBNL/eScholarship access still require a later successful retry or staged
    public downloads.
- Phase 2 is not accepted until the same snapshot ID finishes with every
  required artifact downloaded or explicitly registered as unavailable.

### Phase 3 — Offline normalization and unified local database (`PENDING`)

#### Work

- Parse only files referenced by the frozen Phase 2 snapshot index.
- Normalize timestamps, DST, units, statuses, technologies, and PJM membership.
- Load immutable source vintages and normalized tables into SQLite.
- Add tables for PJM load forecasts, capacity planning parameters, auction
  commitments, accreditation ratings, retirements, and large-load assumptions.
- Preserve lineage from every normalized row to source manifest and source field.

#### Acceptance

- A fresh database is recreated offline from the snapshot.
- Row counts, primary keys, units, and source lineage reconcile.
- Parser fixtures cover all source families and known schema variants.

### Phase 4 — Data quality, reconciliation, and analysis-snapshot freeze (`PENDING`)

#### Work

- Check missing hours, duplicates, DST, revisions, outliers, and coverage.
- Reconcile PJM demand vintages and EIA observations without mixing boundaries.
- Reconcile auction-cleared UCAP plus FRR against stated reliability requirements.
- Reconcile generator status changes across EIA vintages.
- Publish unresolved mappings and material source discrepancies.
- Freeze the normalized analysis snapshot used by every model phase.

#### Acceptance

- All material discrepancies are explained or block downstream use.
- A data-quality report identifies usable years and cutoffs.
- Later phases select the analysis snapshot explicitly.

### Phase 5 — Demand baseline and leakage-safe backtest (`PENDING`)

#### Work

- Revalidate naive, seasonal-mean, and trend baselines.
- Use expanding-window cutoffs and preserved PJM forecast vintages.
- Compare predicted and observed summer/winter peaks.
- Report MAE, RMSE, MAPE, bias, timing error, and coverage.

#### Acceptance

- Each prediction records training cutoff, source manifests, and target period.
- No observation after cutoff enters a feature.
- Weak performance and anomalous years remain visible.

### Phase 6 — Source-backed PJM capacity ledger and supply backtest (`PENDING`)

#### Work

- Build delivery-year ledgers from PJM planning parameters, auction results,
  FRR commitments, accreditation documents, retirements, and dated additions.
- Store cleared/procured UCAP, reliability-requirement UCAP, IRM/FPR, and peak
  forecast as separate audited fields.
- Never infer system firm capacity from EIA nameplate totals.
- Revalidate generator completion, cancellation, and delay behavior across
  preserved EIA-860M vintages.
- Quantify known versus uncertain additions and retirements for 2026–2030.

#### Acceptance

- At least one official delivery year reconciles end to end against PJM totals.
- Existing, additions, retirements, imports/FRR, and requirement quantities have
  compatible units or are kept in separate ledgers.
- The illustrative capacity fixture is no longer the default substantive input.

### Phase 7 — Data-center and other large-load scenarios (`PENDING`)

#### Work

- Revalidate low/base/high coincident-peak paths from frozen PJM artifacts.
- Separate total large-load adjustments from data-center-only claims.
- Model realization and timing without allocating national LBNL TWh to PJM.
- Attach sources, vintages, units, scope, and rationale to every parameter.

#### Acceptance

- Scenario paths are monotonic where required and unit-safe.
- Official, derived, observed, and sensitivity-only inputs are distinguishable.

### Phase 8 — Source-backed deterministic adequacy study (`PENDING`)

#### Work

- Combine the accepted demand paths and capacity ledgers by compatible delivery
  year and capacity basis.
- Calculate reserve/requirement surplus, target-relative shortfall, and audit
  components without mixing UCAP with peak MW.
- Run 2026–2030 scenarios only for years supported by dated supply inputs;
  unsupported years remain `not_assessable`.

#### Acceptance

- Every substantive result decomposes into source-backed components.
- Illustrative results are physically separated and labeled as software demos.
- Missing capacity data cannot silently become zero or a fabricated projection.

### Phase 9 — Full vintage-aware historical backtest (`PENDING`)

#### Work

- Reproduce at least one historical cutoff end to end using only its information.
- Compare demand, project realization, procured/accredited capacity, requirement,
  and margin/shortfall with later observed artifacts.
- Report demand error, completion calibration, delay error, and capacity-margin
  error where compatible truth exists.

#### Acceptance

- Cutoff enforcement is tested.
- Missing historical vintages are disclosed, never backfilled from later truth.
- At least one full backtest is complete, or the phase is explicitly `BLOCKED`
  with the exact unavailable official artifact named.

### Phase 10 — Probabilistic and sensitivity analysis (`PENDING`)

#### Work

- Calibrate distributions from accepted backtests where evidence exists.
- Keep subjective ranges explicitly sensitivity-only.
- Run fixed-seed Monte Carlo and convergence checks.
- Report probability below target, probability of physical shortfall, expected
  shortfall, p95 shortfall, and one-at-a-time sensitivity.

#### Acceptance

- Default probabilistic inputs are source-backed or empirically calibrated.
- Probabilities are described as conditional model results, never blackout odds.
- Fixed-seed regression and mathematical invariant tests pass.

### Phase 11 — Reports and decision-useful visualizations (`PENDING`)

#### Work

- Publish baseline results, data-quality report, capacity-ledger report,
  historical backtest, forward scenarios, and limitations.
- Generate peak-demand chart, UCAP requirement/procurement waterfall, scenario
  heatmap, and sensitivity tornado chart.
- Place source cutoff and config version next to every table and figure.

#### Acceptance

- README claims are supported by tracked artifacts.
- Source-backed findings and illustrative demonstrations are visually distinct.
- Limitations are adjacent to results, not hidden at the end.

### Phase 12 — Reproducibility, CI, and portfolio release (`PENDING`)

#### Work

- Add one full acquisition command and one offline build/report command.
- Add an offline fixture workflow for GitHub Actions.
- Run tests on supported Python versions and validate tracked report schemas.
- Review licensing, repository topics, description, pinned-project readiness,
  commit attribution, and public secret history.

#### Acceptance

- A new user can reproduce the full study following the README.
- CI requires no API key or network data download.
- The repository is pinned only after source-backed outputs and limitations are
  complete and the public GitHub Actions run is green.

## 6. V1-to-V2 migration rule

V1 implementations are starting material:

- EIA ingestion, SQLite storage, demand backtest, generator-vintage comparison,
  scenarios, deterministic engine, and Monte Carlo code already exist.
- Their current tests remain useful regression protection.
- Illustrative deterministic and probabilistic configs remain software fixtures.
- Each component becomes V2 `DONE` only when it consumes the unified Phase 2
  snapshot and meets the corresponding V2 acceptance criteria.

## 7. Immediate next action

Execute Phase 2: acquire the complete registry into one immutable snapshot.
