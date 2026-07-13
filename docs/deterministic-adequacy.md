# Deterministic Adequacy Engine

This stage reconciles declared demand and capacity components. It is a scenario
calculator, not a blackout forecast, production reliability model, or a
substitute for PJM and NERC studies.

## Calculation

```text
projected_peak_demand_mw = baseline_peak_mw
                          + other_load_growth_mw
                          + data_center_increment_mw

firm_capacity_mw = existing_firm_capacity_mw
                 + planned_firm_capacity_mw
                 - retirements_firm_mw
                 + import_support_mw

reserve_margin = (firm_capacity_mw - projected_peak_demand_mw)
                 / projected_peak_demand_mw

shortage_mw = max(0, projected_peak_demand_mw * (1 + target) - firm_capacity_mw)
```

`shortage_mw` means the additional firm MW required to reach the selected
reserve-margin target. It does **not** estimate unserved energy or blackouts.
`risk_flag` is true only when the declared target is missed; the target is an
input and is never treated as a universal reliability standard.

## Reproducible fixture

Run the checked-in illustrative fixture:

```powershell
.\.venv\Scripts\python -m grid_stress_test.cli deterministic `
  --config configs/deterministic_adequacy_illustrative.json `
  --output-dir reports/tables
```

It produces stable JSON and CSV tables. The fixture exists to test the data
contract and component accounting. Its capacity and baseline-demand MW values
are explicitly synthetic; the resulting rows must not be cited as a PJM
assessment.

## Auditability rules

- Each capacity component carries an input basis, capacity class, source URL,
  vintage, delivery year, scope, and notes.
- Generator capacity requires an explicit capacity credit. Imports are explicit
  MW and cannot silently inherit a generator credit.
- Negative capacity, negative demand components, missing scenarios, unsupported
  config versions, and invalid targets fail fast.
- Scenario paths are supplied from the prior data-center scenario stage. A
  source-backed, vintage-aware system-capacity ledger is the prerequisite for
  publishing substantive adequacy results.
