# V3 Demand Backtest

## Decision

Leakage-safe demand backtest is complete for preserved CELT vintages against EIA-930 seasonal proxy outcomes. It is not yet an adequacy-grade official-vs-official validation.

## Coverage

- Forecast vintages: 2023, 2024
- Eligible official targets: 8
- Completed proxy targets: 8
- Proxy coverage ratio: 100.00%
- Pre-cutoff excluded targets: 4
- Post-observation-window excluded targets: 32
- Missing proxy outcomes: 0
- Baseline unavailable rows: 0

## Metrics

| Evaluator | Season | N | MAE MW | RMSE MW | MAPE | Bias MW | Mean timing error hours |
|---|---|---:|---:|---:|---:|---:|---:|
| linear_trend | summer | 5 | 2,245.0 | 2,647.0 | 9.04% | -1,471.8 | 316.8 |
| linear_trend | winter | 3 | 1,164.7 | 1,236.2 | 6.16% | 543.7 | 184.0 |
| naive_last_season | summer | 5 | 1,846.6 | 2,171.5 | 7.48% | -1,065.4 | 316.8 |
| naive_last_season | winter | 3 | 870.0 | 1,028.9 | 4.59% | -63.3 | 272.0 |
| official_celt | summer | 5 | 2,079.2 | 2,455.1 | 8.80% | 2,079.2 | n/a |
| official_celt | winter | 3 | 3,019.0 | 3,072.3 | 15.88% | 3,019.0 | n/a |
| seasonal_mean | summer | 5 | 1,207.5 | 1,466.9 | 4.99% | -79.9 | 316.8 |
| seasonal_mean | winter | 3 | 620.0 | 683.4 | 3.29% | 46.7 | 184.0 |

## Limitations

- Official CELT seasonal peaks and EIA-930 seasonal proxy outcomes remain different published measures.
- Cutoffs use registry published_on dates at end-of-day UTC because the frozen registry records dates, not intraday publication timestamps.
- Targets without a full post-cutoff EIA proxy outcome remain missing rather than imputed.
