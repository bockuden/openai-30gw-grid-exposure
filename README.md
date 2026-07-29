# OpenAI 30 GW U.S. Grid Exposure Screen

**Independent research; not affiliated with OpenAI.**

A reproducible balancing-authority-level sensitivity study for transparent
hypothetical allocations of OpenAI's publicly stated 30 GW compute ambition by
2030.

> This project is an exposure screen. It is not a forecast of OpenAI site
> locations, a power-flow study, a transfer-capability assessment, a
> resource-adequacy determination, or a blackout forecast.

## Key findings

- A proportional allocation of 30,000 MW across 54 eligible balancing
  authorities adds **3.60%** to their combined latest historical peak of
  834,130 MW. National dispersion is material, but it is not an implausibly
  large national load shock by itself.
- Location dominates the result. In the Texas-concentrated stress scenario,
  which assigns 60% of the target to Texas-connected systems, incremental load
  equals **20.93%** of historical peak for both ERCO and EPE. This is a
  sensitivity result, not a siting forecast.
- Only **49.82%** of the 1,634 projects in the May 2024 proposed-generator
  cohort appeared as completed by May 2026. A large proposed nameplate pipeline
  therefore cannot be treated as firm or available capacity.
- The accepted public evidence does not provide a reproducible BA-level map of
  the 30 GW target. The evidence-led case consequently leaves all **30,000 MW
  geographically unknown**; the geographic allocations are explicitly derived
  scenarios or stress tests.
- Exposure rankings are directionally useful, not immutable: average top-10
  overlap is 63% across historical weather years and 88% in missing-data
  sensitivity tests.

The defensible conclusion is not that 30 GW will or will not be available by
2030. It is that a dispersed target is modest relative to the combined national
BA peak, while concentrated deployment can create a much larger local load
shock. Siting, project realization, firm-capacity accreditation, and
transmission constraints remain decisive unknowns.

![Scenario exposure heatmap](reports/figures/v4_scenario_heatmap.svg)

![Top balancing-authority exposure](reports/figures/v4_top_ba_exposure.svg)

![Generator-project realization and rank stability](reports/figures/v4_rank_stability.svg)

## Research question

If a 30,000 MW compute target is allocated across U.S. balancing authorities
under explicit scenarios, which systems show the largest relative peak-load
growth and historical import-dependence exposure, and how stable are those
rankings to weather years, missing data, and generator-project realization?

The published 30 GW statement does not provide a complete U.S. site allocation
or a conversion from compute capacity to site-metered electrical demand.
Consequently, the model preserves an explicit geographically unknown bucket and
labels every non-source allocation as `derived` or `sensitivity_only`.

## Current V4 result boundary

- EIA-930 balancing-authority observations are separated from EIA's 13 regional
  aggregates and the `US48` aggregate before any BA-level calculation.
- Every scenario reconciles `allocated_mw + geographically_unknown_mw` to
  exactly 30,000 MW.
- The neutral scenario allocates in proportion to latest eligible historical
  BA peak demand. Equal-MW-per-BA allocation is retained only as a stress test.
- Proposed generator additions are cumulative from the May 2026 source cutoff
  through 2030. Future retirements remain `not_assessable` when the accepted
  source does not publish them.
- Generator nameplate is never treated as firm capacity, and historical
  interchange is never presented as future transfer capability.

See the [methodology](docs/v4-methodology.md),
[limitations](docs/v4-limitations.md), and
[V4 execution plan](docs/execution-plan-v4.en.md).

## Reproduce the study

Requirements: Python 3.11 or newer and PowerShell for the resumable acquisition
helper.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Create a free EIA API key at the
[official EIA Open Data registration page](https://www.eia.gov/opendata/register.php)
and put it in the ignored `.env` file:

```dotenv
EIA_API_KEY=your-key
```

Network-enabled, resumable acquisition:

```powershell
.\scripts\acquire_v4_api.ps1 -SnapshotId v4-YYYY-MM-DD
```

After acquisition, rebuild every database, table, document, and figure with one
offline command:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli build-v4 `
  data\raw\snapshots\v4-YYYY-MM-DD\snapshot-index.json
```

The verified clean rebuild took about eight minutes on the release workstation;
the command prints its summary only after all phases finish.

Run the API-key-free test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

## Main outputs

- [Research package](docs/v4-research-package.md)
- [Evidence ledger](reports/tables/v4_openai_evidence_ledger.md)
- [Quality and BA-boundary audit](reports/tables/v4_quality_control.md)
- [Allocation scenarios](reports/tables/v4_allocation_scenarios.md)
- [Deterministic exposure screen](reports/tables/v4_deterministic_exposure.md)
- [Robustness checks](reports/tables/v4_robustness_checks.md)
- [Offline build manifest](reports/tables/v4_offline_build_manifest.json)
- [Release checklist](docs/v4-release-checklist.md)

Generated charts are in [`reports/figures`](reports/figures), while JSON and CSV
tables are in [`reports/tables`](reports/tables).

## Data sources

- [EIA-930](https://www.eia.gov/electricity/gridmonitor/about): hourly demand,
  net generation, and interchange for 2019-2025.
- [EIA-860M](https://www.eia.gov/electricity/data/eia860m/): May 2024 and May
  2026 generator-inventory vintages.
- A preserved platform capture of the official OpenAI Newsroom 10 GW and 30 GW
  statement.

Raw files, the processed SQLite database, credentials, and acquisition cache are
not committed. The immutable local snapshot stores source URLs, retrieval time,
units, byte lengths, and SHA-256 hashes.

## Repository history

V3 is retained as an ISO New England research branch and V4 is the national
BA-level allocation-sensitivity branch. Version-specific CLI names, databases,
reports, and documentation remain separate so the migration history is visible
without mixing model inputs.

### What changed during the research

- The original single-region approach was preserved as V3 after source-access
  and scope limitations made it unsuitable for answering the national 30 GW
  question. V4 reformulated the question as a reproducible national BA-level
  exposure screen using automatically accessible EIA sources.
- An entity audit found that the EIA-930 route combines actual balancing
  authorities with 13 calculated regional aggregates and `US48`. The pipeline
  now classifies respondents first and excludes 2,576,190 aggregate rows before
  every BA-level calculation, preventing double counting.
- The ingestion layer was hardened against EIA-860M schema drift, including the
  `Plant State` to `State` field change, and the release tests preserve this
  behavior.
- Proposed generation was initially too easy to read as future availability.
  The final model adds a two-vintage realization check, keeps future
  retirements `not_assessable`, and never converts nameplate MW into firm
  capacity without supporting evidence.

These corrections are part of the result: the repository records how data
quality checks changed the model rather than presenting a frictionless final
chart without an audit trail.

## License

Code and original documentation are released under the [MIT License](LICENSE).
External datasets and publications remain subject to their providers' terms.
