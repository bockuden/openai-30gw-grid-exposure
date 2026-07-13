# V2 Full-Data Acquisition

Phase 2 is the project's only network-enabled full-study phase. It preserves
source bytes and provenance; it does not parse, normalize, or model them.

## Command

Create `.env` from `.env.example`, add a free EIA API key, and run:

```powershell
python -m grid_stress_test.cli acquire --all --snapshot-id v2-YYYY-MM-DD
```

`--all` is mandatory. The CLI intentionally has no command that can create a
partial snapshot while labeling it complete.

The machine-readable inputs are:

- `configs/v2_source_registry.json`: research purpose, scope, units, period,
  publication state, and downstream use;
- `configs/v2_acquisition_targets.json`: exact downloadable members, formats,
and carefully checksummed local candidates that can be reused.

## Public-source fallbacks

The downloader validates received bytes rather than trusting an HTTP status or
filename. An HTML access page presented as a PDF/XLSX is a download failure.
NERC uses its public `prod.nerc.com` delivery endpoint first and retains the
public `www.nerc.com` endpoint as a fallback.

Some public sites, including PJM and eScholarship/LBNL, can require JavaScript
or reject non-browser clients. The project does not bypass those controls. A
reproducible browser fallback is supported instead:

```powershell
python -m grid_stress_test.cli acquisition-manual-plan > manual-acquisition-plan.json
```

For each affected row, open `source_page_url` in a normal browser, download the
public file, and save it exactly at `staging_path` from that JSON (create parent
folders if needed). Then rerun the standard command:

```powershell
python -m grid_stress_test.cli acquire --all --snapshot-id v2-YYYY-MM-DD
```

The staged files are ignored by Git, checked for PDF/XLSX signatures, copied
into the checksummed immutable snapshot, and recorded as
`manual_staged_source`. They are never silently treated as downloaded data.

## Snapshot layout

```text
data/raw/snapshots/v2-YYYY-MM-DD/
├── artifacts/
│   └── <artifact-id>/
│       └── <member-id>.<extension>
├── manifests/
│   └── <artifact-id>--<member-id>.json
└── snapshot-index.json
```

Each member manifest records the registered and final URL, publication and
retrieval dates, SHA-256, byte length, media type, format, scope, period, units,
and local path. Multi-file capacity-market artifacts retain a separate manifest
for every report and spreadsheet.

The final index is written only after every registry artifact is either:

- downloaded and validated; or
- explicitly registered as `not_yet_published`.

An HTTP or validation failure is not an unavailable research state.

## Cache, interruption, and immutability

Downloaded content is stored by SHA-256 under `data/cache/v2_acquisition`.
Interrupted runs use `data/raw/snapshots/.<snapshot-id>.partial` and write an
actionable `acquisition-failure.json`. Rerunning the same command verifies and
reuses completed partial members before making another request.

Once `snapshot-index.json` exists in the final directory, the same command does
not download or overwrite anything. It verifies byte lengths and SHA-256 values
and returns the existing index. A changed or missing file is a hard error.

Explicit offline verification is available with:

```powershell
python -m grid_stress_test.cli verify-snapshot `
  data/raw/snapshots/v2-YYYY-MM-DD/snapshot-index.json
```

## Credentials

The EIA key is read from `EIA_API_KEY` or the local `.env`. It is removed from
the API response metadata before persistence. Acquisition rejects any source
bytes containing the current credential value, removes query strings from final
manifest URLs, and redacts credentials from failure reports.

`.env`, raw data, partial snapshots, and the content cache are ignored by Git.

## Current execution state

The 2026-07-13 run has verified all six EIA artifacts, including the 2020–2025
EIA-930 payload, three annual EIA-860 archives, and May 2024/May 2026 EIA-860M
vintages. It remains a partial local run because `www.pjm.com` did not resolve
from the execution environment and LBNL/eScholarship returned HTTP 403. The
NERC delivery endpoint has been switched to its public `prod.nerc.com` host.
These are download failures, not permission to fabricate data or mark sources absent.

Phase 2 remains `IN PROGRESS` until a retry creates the complete immutable
snapshot index. Phases 3–12 must not consume the partial directory.
