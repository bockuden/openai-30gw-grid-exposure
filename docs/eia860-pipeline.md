# EIA-860 and EIA-860M Generator Pipeline

## Purpose

This adapter converts one versioned EIA annual EIA-860 or monthly preliminary
EIA-860M workbook into `generator_vintage` records. It preserves the workbook
locally, computes its checksum, writes a source manifest, and produces mapping
diagnostics before any capacity model consumes the data.

The monthly workbook is preliminary inventory data, not a commitment that each
planned project will be built. Planned capacity is never treated as operating
or firm capacity by this adapter.

## Source and scope

- EIA publishes the annual [Form EIA-860 generator data](https://www.eia.gov/electricity/data/eia860/)
  and the preliminary monthly [EIA-860M generator inventory](https://www.eia.gov/electricity/data/eia860m/).
- Current EIA-860M workbooks contain `Operating`, `Planned`, `Retired`, and
  `Canceled or Postponed` sheets. Annual workbook labels differ, so the parser
  recognizes `Operating`/`Operable`, `Planned`/`Proposed`, `Retired`, and
  `Canceled` labels rather than fixed sheet names.
- The parser searches for the `Plant ID` and `Generator ID` header names. It
  does not depend on a fixed header row or column positions.

## PJM membership rule

The demand source uses the `PJM` balancing authority. For the generator
inventory, this stage applies a deliberately conservative source-based rule:

| Source `Balancing Authority Code` | Canonical membership | Evidence |
|---|---|---|
| `PJM` | `included` | `eia_ba_code:PJM` |
| another non-empty code | `excluded` | `eia_ba_code:<CODE>` |
| blank or missing | `unresolved` | `eia_ba_code:missing` |

State, county, plant name, and geographic proximity must not be used as a
shortcut for PJM membership. The mapping diagnostics report both record counts
and nameplate MW for all three groups. Later stages may add an explicitly
versioned PJM market-area crosswalk, but must retain the original evidence.

## Local setup

Create and activate the project environment, then install the package:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

`openpyxl` is a declared project dependency used only to read `.xlsx`
workbooks. `.venv/`, raw workbooks, manifests, and diagnostics are ignored by
Git.

## Run one vintage

Choose a direct HTTPS workbook URL from the official EIA-860M page. Record the
source vintage as the publication/inventory month, not the local download day.

```powershell
python -m grid_stress_test.ingestion.eia860 `
  "https://www.eia.gov/electricity/data/eia860m/xls/may_generator2026.xlsx" `
  --vintage 2026-05-01T00:00:00+00:00 `
  --report-year 2026
```

The adapter rejects a response that does not begin with the `.xlsx` ZIP
signature. This protects the cache from saving an HTML error page under an
Excel filename.

## Outputs

For a workbook with digest prefix `<hash>`, the ignored local outputs are:

```text
data/raw/eia860/eia860m-YYYYMMDD-<hash>.xlsx
data/raw/manifests/eia860m-YYYYMMDD-<hash>.json
data/raw/quality/eia860m-YYYYMMDD-<hash>.json
```

The manifest records URL, source-vintage date, retrieval timestamp, checksum,
scope, units, and raw path. The diagnostics report included, excluded, and
unresolved unit counts and nameplate MW, missing identifiers/capacity, and the
recognized sheets. Pass `--database-path data/processed/grid_stress_test.sqlite`
to materialize normalized records in local SQLite. Queries name an explicit
source manifest ID, so later workbooks cannot silently replace an earlier
vintage.

## Status normalization

- `Operating`/`Operable` sheets: operating, out-of-service (`OS`), and standby
  (`SB`) are kept distinct where EIA reports status.
- `Planned`/`Proposed`: `proposed` even when construction is advanced.
- `Canceled or Postponed`: `canceled`.
- `Retired`: `retired` and requires a valid retirement month/year.

For operation dates, unknown or invalid source months are represented as null
rather than invented dates. Proposed and retired rows require the date needed
by their canonical contract and therefore fail loudly if it is absent.

## Reproducibility and limitations

The workbook is immutable once cached by SHA-256. Re-running against the same
content creates the same source ID and normalized records. A future stage will
compare old planned-vintage records with later operating, canceled, and retired
outcomes to estimate realization and delays. It must not infer those outcomes
from a single current workbook.
