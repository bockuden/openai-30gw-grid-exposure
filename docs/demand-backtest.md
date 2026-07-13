# V3 ISO-NE Demand Backtest

## Scope and reproducibility

This is the active V3 demand backtest. It evaluates preserved ISO-NE CELT
forecast vintages against post-cutoff EIA-930 seasonal proxy outcomes from the
local V3 SQLite database.

Run it offline after Phases 2-4:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli demand-backtest-v3 `
  --database-path data/processed/v3_iso_ne.sqlite `
  --output-dir reports/tables
```

Outputs:

- `reports/tables/v3_demand_backtest_rows.csv`
- `reports/tables/v3_demand_backtest_summary.json`
- `reports/tables/v3_demand_backtest.md`
- `reports/figures/v3_demand_backtest_mae.svg`

## Leakage control

- Official forecast inputs come only from preserved CELT vintages `2023` and
  `2024`.
- Cutoffs are taken from the frozen registry's `published_on` date and applied
  as end-of-day UTC because the registry stores publication dates, not intraday
  publication timestamps.
- A target season is eligible only if it starts after the vintage cutoff and its
  season end is fully inside the observed EIA-930 window.
- Baseline models use only completed same-season proxy outcomes whose season end
  is at or before the cutoff.
- No later CELT workbook, later EIA revision, or future target enters a feature.

Summer is June-August of year `Y`. Winter is December `Y` through February
`Y+1`, represented internally as season year `Y`.

## Outcome bridge

Phase 5 documents a limited, explicit bridge:

- CELT remains the official forecast measure.
- EIA-930 seasonal maxima are used only as `proxy_only_eia930_seasonal_peak`
  outcomes for leakage-safe backtesting.
- No claim is made that EIA-930 seasonal maxima are identical to ISO-NE's CELT
  published net coincident system peak definition.

This is enough for benchmark evaluation and leakage control. It is not yet
enough for adequacy arithmetic or official-vs-official historical validation.

## Results

Coverage:

- Eligible official targets inside the observed outcome window: `8`
- Completed proxy targets: `8`
- Proxy coverage ratio: `100%`
- Pre-cutoff excluded targets: `4`
- Post-observation-window excluded targets: `32`
- Missing proxy outcomes inside the observed window: `0`

Metrics:

| Evaluator | Season | N | MAE MW | RMSE MW | MAPE | Bias MW | Mean timing error hours |
|---|---|---:|---:|---:|---:|---:|---:|
| `linear_trend` | summer | 5 | 2,245.0 | 2,647.0 | 9.04% | -1,471.8 | 316.8 |
| `linear_trend` | winter | 3 | 1,164.7 | 1,236.2 | 6.16% | 543.7 | 184.0 |
| `naive_last_season` | summer | 5 | 1,846.6 | 2,171.5 | 7.48% | -1,065.4 | 316.8 |
| `naive_last_season` | winter | 3 | 870.0 | 1,028.9 | 4.59% | -63.3 | 272.0 |
| `official_celt` | summer | 5 | 2,079.2 | 2,455.1 | 8.80% | 2,079.2 | n/a |
| `official_celt` | winter | 3 | 3,019.0 | 3,072.3 | 15.88% | 3,019.0 | n/a |
| `seasonal_mean` | summer | 5 | 1,207.5 | 1,466.9 | 4.99% | -79.9 | 316.8 |
| `seasonal_mean` | winter | 3 | 620.0 | 683.4 | 3.29% | 46.7 | 184.0 |

![V3 demand backtest MAE](../reports/figures/v3_demand_backtest_mae.svg)

## Decision

The leakage-safe demand backtest is complete and accepted with proxy-only
exclusions. In this observed window, the simple `seasonal_mean` baseline beats
the preserved official CELT vintages on the proxy outcome metric for both
summer and winter. That does not mean `seasonal_mean` is the forward planning
model; it means the current official-to-proxy gap is large enough that we
should not treat preserved CELT values as a validated adequacy demand input
without a stronger official outcome bridge.

The next acceptable step is Phase 6, where capacity quantities and the demand
side remain separated until a source-backed full historical bridge exists.
