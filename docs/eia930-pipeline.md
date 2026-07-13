# EIA-930 PJM Pipeline

## API scope

The adapter uses the EIA API v2 `electricity/rto/region-data/data/` route with
respondent `PJM`.

| EIA type | Canonical field | Role |
|---|---|---|
| `D` | `demand_mw` | Required demand |
| `DF` | `demand_forecast_mw` | Optional forecast |
| `NG` | `net_generation_mw` | Optional generation |
| `TI` | `total_interchange_mw` | Optional interchange |

The API returns `value-units: megawatthours` for each one-hour value. The
adapter explicitly divides by one hour to produce canonical hourly-average MW.
Unexpected units fail rather than being guessed.

## API key and run

Register for a free API key at
[EIA Open Data registration](https://www.eia.gov/opendata/register.php). Keep
the key outside Git. The loader checks `EIA_API_KEY` in the environment first,
then the local repository-root `.env` file.

Create the local file from the tracked template:

```powershell
Copy-Item .env.example .env
```

Then add your key to `.env`:

```text
EIA_API_KEY=your-key
```

Alternatively, set it only for the current PowerShell session:

```powershell
$env:EIA_API_KEY = "your-key"
$env:PYTHONPATH = "src"
py -3 -m grid_stress_test.ingestion.eia930 `
  --start 2025-01-01T00 `
  --end 2025-01-31T23
```

`start` and `end` are PJM local hour-ending timestamps. Before raw JSON is
written, the adapter removes any echoed `api_key` from API request metadata.

## Artifacts

The following local paths are Git-ignored:

```text
data/raw/eia930/      Sanitized immutable API payloads
data/raw/manifests/   Provenance records with SHA-256 hashes
data/raw/quality/     Machine-readable quality reports
data/processed/       Local SQLite database of normalized immutable vintages
```

Raw filenames include requested period and payload hash. Revised source content
creates a new hash and remains separately preserved.

## Time and quality policy

Canonical records retain both the source-local label and a chronological UTC
instant. In the 2020-2025 PJM API extract, EIA's `period` labels form an
uninterrupted 24-hour source clock across daylight-saving transitions (a spring
`02:00` label exists and a fall `01:00` label occurs once). The adapter
preserves that source clock with UTC-05:00 for ordinary rows rather than
silently deleting or inventing an hour. If a vintage contains two fall `01:00`
rows, both are retained as distinct chronological instants.

Quality output records raw/normalized row counts, missing demand values and
internal UTC hours, duplicate local periods, zero/negative raw demand, and
robust-MAD outlier flags. A source `NA` demand value is not converted to zero:
its hour is omitted from the canonical table and remains explicitly counted in
the quality report. It also records `prior_revision_count` when the same
requested period already exists locally under a different payload hash.

## Local SQLite cache

Pass `--database-path` during acquisition to store normalized records under the
immutable `source_manifest_id`. Raw payloads and every manifest remain
separate; querying a backtest requires an explicit source ID, so a new download
cannot silently change an old result.

```powershell
python -m grid_stress_test.ingestion.eia930 `
  --start 2020-01-01T00 --end 2025-12-31T23 `
  --data-types D `
  --database-path data/processed/grid_stress_test.sqlite
```

## Verify

```powershell
$env:PYTHONPATH = "src"
py -3 -m unittest discover -s tests -v
```

## References

- [EIA-930 documentation](https://www.eia.gov/electricity/gridmonitor/about)
- [EIA API technical documentation](https://www.eia.gov/opendata/documentation.php)
