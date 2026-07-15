# OpenAI 30 GW U.S. Grid Exposure Screen

A reproducible balancing-authority-level sensitivity study for transparent
hypothetical allocations of OpenAI's publicly stated 30 GW compute ambition by
2030.

> This project is an exposure screen. It is not a forecast of OpenAI site
> locations, a power-flow study, a transfer-capability assessment, a
> resource-adequacy determination, or a blackout forecast.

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

## License

Code and original documentation are released under the [MIT License](LICENSE).
External datasets and publications remain subject to their providers' terms.
