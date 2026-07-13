# Probabilistic and Sensitivity Layer

The Monte Carlo layer propagates explicitly declared uncertainty in data-center
peak load, existing capacity availability, planned-addition realization,
retirements, and import support. It reports probability below the selected
reserve-margin target, probability of physical capacity shortfall, expected
target-relative shortfall, p95 shortfall, and a batch-rate convergence check.

Run the reproducible fixture:

```powershell
.\.venv\Scripts\python -m grid_stress_test.cli probabilistic `
  --config configs\probabilistic_illustrative.json `
  --output-dir reports\tables
```

The config has a fixed seed (`20260713`) and 10,000 trials, so identical code
and config produce identical outputs. Sensitivity runs vary one parameter at a
time by fixing it to its declared minimum or maximum and rank the resulting
change in probability below target.

## Important limitation

This is an **illustrative stress-test fixture**, not a calibrated PJM risk
forecast. System-level firm-capacity and availability ranges are sensitivity
inputs because dated historical PJM accredited-capacity ledgers are not yet in
the source store. The observed 2024-to-2026 EIA project completion rate is
context for one input only; it is not a forecast of PJM-wide project outcomes.

The probability fields mean probability under these declared model assumptions,
not probability of a blackout or unserved energy in the real PJM system.
