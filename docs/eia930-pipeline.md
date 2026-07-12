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
```

Raw filenames include requested period and payload hash. Revised source content
creates a new hash and remains separately preserved.

## Time and quality policy

Canonical records retain both local PJM and UTC hour endings. A normal local
hour maps to one UTC instant. A nonexistent spring hour fails. A fall-back hour
must occur exactly twice and maps to two chronological UTC instants.

Quality output records raw/normalized row counts, missing internal UTC hours,
duplicate local periods, zero/negative raw demand, and robust-MAD outlier flags.
It also records `prior_revision_count` when the same requested period already
exists locally under a different payload hash.
The pipeline never imputes, edits, or drops values automatically.

## Verify

```powershell
$env:PYTHONPATH = "src"
py -3 -m unittest discover -s tests -v
```

## References

- [EIA-930 documentation](https://www.eia.gov/electricity/gridmonitor/about)
- [EIA API technical documentation](https://www.eia.gov/opendata/documentation.php)
