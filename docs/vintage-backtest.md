# Vintage-Aware Backtest

## Historical cutoff

The implemented supply backtest fixes its information set at **2024-06-01 UTC**.
It uses the preserved May 2024 EIA-860M generator vintage as the source-side
project inventory and the May 2026 vintage only as later outcome truth. The
runner rejects a source vintage dated after the cutoff and an outcome vintage
dated on or before it.

```powershell
.\.venv\Scripts\python -m grid_stress_test.cli supply-backtest `
  --database-path data\processed\grid_stress_test.sqlite `
  --source-manifest-id eia860m-20240501-8086aaefdff5 `
  --outcome-manifest-id eia860m-20260501-46ff71d90723 `
  --cutoff-utc 2024-06-01T00:00:00Z `
  --output-dir reports\tables
```

## Observed project outcomes

For EIA records explicitly included in the PJM source-BA scope, the May 2024
vintage contained 241 proposed units. By the May 2026 vintage, 98 were
operating, 34 were canceled or retired, 107 remained pending, and 2 were not
observed under the matching key. Among outcomes observed as completed or
canceled, the descriptive completion rate was 74.24%; the mean delay for the
completed units was 3.62 months.

The tracked [summary table](../reports/tables/supply_vintage_backtest_summary.json)
and row-level outcomes retain both immutable manifest IDs. These are observed
**nameplate-vintage** outcomes, not firm-capacity estimates.

## What is and is not complete

The project now has one complete, leakage-safe historical **supply realization**
backtest. A complete reserve-margin backtest remains deliberately
`not_assessable` for this historical pair because the inputs do not contain
source-versioned PJM accredited/firm system capacity for either the cutoff or
the outcome date. The model will not substitute EIA nameplate MW for those
values.

The full-model assessment contract returns demand error, firm-capacity error,
reserve-margin error, and risk-flag agreement only when all predicted and
actual MW inputs are present. Missing values are named in the result instead of
being filled from later data. This is a limitation of the available vintages,
not a zero or benign-risk finding.

## Remaining vintage gaps

- No preserved PJM accredited/firm capacity ledger for the 2024 cutoff and
  target period.
- No matched historical PJM planning load-forecast vintage in the local store.
- EIA generator membership is source-BA-based and does not by itself recreate
  the complete PJM capacity-market boundary.

Future substantive reserve-margin backtests require all three gaps to be
resolved with dated source artifacts.
