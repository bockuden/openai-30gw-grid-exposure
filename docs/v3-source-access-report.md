# V3 source-access report

## Result

**Gate passed on 2026-07-13:** all 19 frozen V3 acquisition members returned
HTTP 200 with the expected file or API signature when probed from the normal
local network, outside the execution sandbox.

The exact artifact metadata is frozen in
[`configs/v3_source_registry.json`](../configs/v3_source_registry.json), and the
exact executable URLs are frozen in
[`configs/v3_acquisition_targets.json`](../configs/v3_acquisition_targets.json).
No bulk study data was retained during this gate.

## Probe summary

| Source family | Members | Result | Validation |
|---|---:|---|---|
| EIA-930 ISO-NE | 1 | Passed | HTTP 200 JSON; four hourly rows returned respondent `ISNE` |
| EIA-860 annual | 2 | Passed | HTTP 200; ZIP `PK` signature |
| EIA-860M vintages | 2 | Passed | HTTP 200; XLSX `PK` signature |
| ISO-NE CELT 2023-2026 | 4 | Passed | HTTP 200; XLSX `PK` signature |
| ISO-NE Forecast Data 2023-2026 | 4 | Passed | HTTP 200; XLSX `PK` signature |
| ISO-NE ICR / representative ICR | 2 | Passed | HTTP 200; XLSX `PK` signature |
| ISO-NE FCA obligations | 1 | Passed | HTTP 200; XLSX `PK` signature |
| ISO-NE retirement tracker | 1 | Passed | HTTP 200; XLSX `PK` signature |
| ISO-NE 2026 large-load material | 1 | Passed | HTTP 200; PDF `%PDF` signature |
| NERC LTRA 2025 | 1 | Passed | HTTP 200; PDF `%PDF` signature |

The ICR workbook exposes FCA 14-18 material, and the FCA-obligations workbook
contains matching FCA 14-18 worksheets. This supplies the required common
capacity-market periods for later reconciliation. The four accessible CELT
workbooks provide three historical/current comparison vintages plus the current
2026 vintage, exceeding the minimum gate of two historical and one current
vintage.

## Reproduce the gate

Set `EIA_API_KEY` in the ignored `.env` file, then run this command with normal
internet access:

```powershell
.\.venv\Scripts\python.exe scripts\preflight_v3_sources.py `
  --output reports\local\v3-source-preflight.json
```

The command reads only the first eight bytes of each direct file, checks its
HTTP status and final URL, and makes a four-row EIA-930 request. It does not
download the full research dataset. Bulk acquisition belongs exclusively to
Phase 2.

The generated JSON report is local and ignored because access checks are
time-dependent. This document records the accepted gate; rerunning the probe is
required before creating a new immutable acquisition snapshot.

## Interpretation limits

- Access does not prove that every worksheet field is semantically compatible;
  Phases 3 and 4 perform parsing and boundary reconciliation.
- EIA generator records are not accepted as ISO-NE members merely because they
  are located in a New England state.
- Representative net ICR is a projection, not a procured CSO.
- NERC quantities are context and cannot be relabeled as ISO-NE ICR or CSO.
