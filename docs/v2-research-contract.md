# V2 Research and Acceptance Contract

## Research question

Under which source-backed demand, accredited-capacity, retirement, addition, and
large-load scenarios does PJM's system-wide resource-adequacy position meet or
miss the matching official delivery-year requirement between 2026 and 2030?

The project evaluates planning conditions. It does not forecast blackouts,
dispatch, nodal congestion, or the probability of unserved energy.

## System boundary

The only V2 MVP boundary is `PJM_RTO`:

- Demand means coincident PJM balancing-authority/RTO system demand.
- Capacity means PJM RTO accredited/procured capacity for a named delivery year.
- FRR is included only when the cited PJM total explicitly includes it.
- State aggregation, individual LDA adequacy, ERCOT, and CAISO are excluded.

The demand and capacity boundaries must be reconciled before a result is
published. A PJM source-BA flag in EIA-860 is not by itself a capacity-market
boundary.

## Time boundary

The forward horizon is 2026–2030. A result is produced only where a dated supply
artifact supports the relevant year/delivery year. Unsupported years return
`not_assessable`; they are not interpolated from nameplate inventory.

V2 historical evaluations are frozen in
[`configs/v2_scope.json`](../configs/v2_scope.json):

| ID | Cutoff | Target | Purpose |
|---|---|---|---|
| V2-DEMAND-01 | 2022-12-31 | Summer 2023; winter 2023/24 | Demand baseline evaluation |
| V2-DEMAND-02 | 2023-12-31 | Summer 2024; winter 2024/25 | Demand baseline evaluation |
| V2-SUPPLY-01 | 2024-06-01 | EIA-860M May 2026 outcome | Generator realization |
| V2-FULL-01 | 2024-12-31 | PJM delivery year 2025/26 | Full adequacy backtest |

The demand tests are retrospective observation tests: a later-retrieved EIA
archive may contain revisions. They cannot be called strict publication-vintage
backtests unless Phase 1 registers preserved pre-cutoff files. Supply and full
adequacy tests require strict source vintages.

## Unit contract

| Measure | Meaning | Permitted comparison |
|---|---|---|
| Peak MW | Coincident demand at system peak | Demand-to-demand only |
| Nameplate / ICAP MW | Installed maximum rating/basis | Inventory accounting |
| UCAP MW | PJM accredited/unforced capacity | Same-delivery-year UCAP |
| Requirement UCAP MW | PJM capacity requirement | Procured UCAP surplus/shortfall |

`procured_ucap - requirement_ucap` is valid for matching scope and delivery
year. `ucap - peak_demand` is not the project's reserve margin formula. EIA
nameplate cannot replace accredited capacity.

## Output contract

Substantive outputs may include:

- observed and forecast peak-demand error;
- project completion, cancellation, and delay observations;
- official procured-versus-required UCAP surplus or shortfall;
- source-backed scenario results for supported delivery years;
- conditional Monte Carlo and sensitivity results whose distributions are
  sourced, empirically calibrated, or explicitly sensitivity-only.

Every substantive output must carry source manifest IDs, source cutoff, config
version, system scope, delivery period, units, and assumption classification.

## Claim contract

The project may state that a named scenario misses a named screening target or
that official procured UCAP is above/below a matching official requirement. It
may report historical error and conditional sensitivity.

It may not:

- state that PJM will experience a blackout;
- interpret target-miss probability as blackout probability;
- assign causality to one factor;
- promote illustrative fixture results as PJM findings;
- treat missing data as zero, safety, or absence of risk.

## Failure conditions

An evaluation returns `not_assessable`, or its phase becomes `BLOCKED`, when:

- required source artifacts are absent;
- source publication date is after the historical cutoff;
- demand/capacity boundaries do not reconcile;
- delivery periods or units are incompatible;
- a material discrepancy remains unresolved;
- capacity remains illustrative rather than source-backed.

No downstream report may override these gates.
