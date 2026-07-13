# PJM Seasonal Peak-Demand Backtest

## Scope and reproducibility

This is a baseline-model evaluation, not a 2026-2030 demand forecast. It uses
the immutable EIA-930 source vintage
`eia930-pjm-20200101_00-20251231_23-a23ecb100b88`, stored locally in the
Git-ignored SQLite database. The raw API payload, manifest, and quality report
are retained locally; only derived aggregate results are versioned here.

Run the same evaluation offline after the database has been populated:

```powershell
python -m grid_stress_test.backtest.demand `
  --source-manifest-id eia930-pjm-20200101_00-20251231_23-a23ecb100b88 `
  --database-path data/processed/grid_stress_test.sqlite
```

Outputs:

- `reports/tables/demand_peak_backtest_predictions.csv`
- `reports/tables/demand_peak_backtest_metrics.json`
- `reports/figures/demand_peak_backtest_mae.svg`

## Leakage control

Summer is June-August of year `Y`. Winter is December `Y` through February
`Y+1`. For each target season, the training cutoff is one hour before the
target season begins. Only completed seasons whose end precedes that cutoff are
eligible training observations. Each row in the predictions table records the
cutoff, target period, source manifest, and training-observation count.

Seasons with less than 98% demand-hour coverage are excluded. In the loaded
2020-2025 source vintage, the quality report records 115 source `NA` demand
values and 116 missing internal UTC intervals; they are not imputed.

## Baselines

| Model | Demand magnitude | Peak timing |
|---|---|---|
| `naive_last_season` | Previous completed same-season peak | Previous peak's offset from seasonal start, translated to target year |
| `seasonal_mean` | Mean of completed same-season peaks | Median historical seasonal offset |
| `linear_trend` | Ordinary least-squares trend over season year | Median historical seasonal offset |

The timing field is a deliberately simple baseline, measured as absolute hours
from the observed seasonal maximum. It is not a weather-event forecast.

## Results

| Season | Model | N | MAE MW | MAPE | Bias MW | Mean timing error hours |
|---|---|---:|---:|---:|---:|---:|
| Summer | naive last season | 5 | 25,600 | 17.03% | 20,418 | 515 |
| Summer | seasonal mean | 5 | 49,137 | 32.79% | 49,137 | 451 |
| Summer | linear trend | 4 | 75,989 | 50.24% | -75,989 | 377 |
| Winter | naive last season | 4 | 7,296 | 5.36% | -6,606 | 397 |
| Winter | seasonal mean | 4 | 11,155 | 8.17% | -11,155 | 286 |
| Winter | linear trend | 3 | 6,464 | 4.78% | 5,261 | 364 |

![Out-of-sample MAE by model and season](../reports/figures/demand_peak_backtest_mae.svg)

## Decision

No model is approved as the forward PJM demand model for the adequacy stress
test yet. `naive_last_season` is the strongest simple summer comparator and
`linear_trend` is the strongest winter comparator in this small sample, but
their peak-timing errors are large. The 2020 summer peak (262,651 MW) is also
inconsistent with later observations and materially affects multi-year mean and
trend baselines. It is retained, not silently filtered.

The next demand-model iteration must reconcile such source anomalies against
PJM-published peak data and add pre-cutoff weather or official forecast inputs.
Until then, these baselines serve as transparent benchmarks and a leakage test,
not as production planning assumptions.

## Source caveat

EIA describes Form EIA-930 as timely, preliminary operational data that may be
revised and may contain respondent anomalies. The pipeline preserves source
vintages and makes quality exceptions visible rather than correcting them
without evidence. See [EIA's EIA-930 documentation](https://www.eia.gov/electricity/gridmonitor/about).
