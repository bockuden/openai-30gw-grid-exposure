# V3 ISO-NE research and acceptance contract

## Research question

Under documented ISO New England load-growth, resource-availability, and
project-realization scenarios, when does the planning-capacity margin fall below
a declared threshold between 2026 and 2030?

This is a resource-adequacy scenario analysis. It is not a blackout forecast,
an operational reliability study, a transmission-security model, or a
replacement for ISO-NE, NERC, utility, or regulator work.

The machine-readable authority for this document is
[`configs/v3_scope.json`](../configs/v3_scope.json). Normalized table and join
contracts are in
[`configs/v3_data_contracts.json`](../configs/v3_data_contracts.json).

## System boundary

The only V3 system boundary is `ISO_NE_SYSTEM`:

- Demand is coincident ISO-NE control-area system demand. EIA-930 respondent
  `ISNE` is a candidate observed series, not automatic proof of an identical
  boundary; Phase 4 must reconcile it to an ISO-NE published series.
- Capacity is the ISO-NE Forward Capacity Market system scope for one named
  Forward Capacity Auction (FCA) and capacity commitment period (CCP).
- A generator enters the system ledger only with explicit membership evidence.
  Its state is not sufficient evidence.
- State totals, zones, and subareas may support diagnostics but cannot silently
  replace the system boundary.
- PJM, ERCOT, and every V1/V2 snapshot member are prohibited V3 inputs.

## Time and period contract

V3 keeps five different time keys separate:

| Key | Example | Meaning |
|---|---|---|
| Forecast vintage | `2024 CELT` | Information available in one published forecast workbook |
| Summer season | `summer-2027` | Summer peak assigned to calendar year 2027 |
| Winter season | `winter-2027-2028` | Winter starting in 2027 and ending in 2028 |
| FCA | `FCA 18` | Auction identifier |
| CCP | `CCP 2027-2028` | June 1, 2027 through May 31, 2028 |

A target calendar year is not automatically an FCA or CCP. Every join uses the
source-backed `capacity_period_map` table. Source definitions of summer, winter,
gross/net demand, and weather normalization are retained rather than replaced by
project shorthand.

## Capacity and unit contract

The project keeps these measures distinct:

| Measure | Valid role | Invalid substitution |
|---|---|---|
| Peak demand MW | Observed/forecast coincident peak | ICR or CSO |
| Nameplate MW | Generator inventory | Planning capacity, ICR, net ICR, or CSO |
| Seasonal capability MW | Generator capability under the source definition | CSO |
| ICR MW | Installed Capacity Requirement for one FCA/CCP | Raw demand peak |
| HQICC MW | Matching interconnection capability credit | Generic imports |
| Net ICR MW | ICR minus matching HQICC under the published definition | Representative net ICR |
| Representative net ICR MW | Planning projection | Actual requirement or procured capacity |
| CSO MW | Capacity supply obligation for one resource/FCA/CCP | Nameplate capacity |

Only after Phase 4 accepts scope, FCA/CCP, stage, and HQICC/import treatment may
the study calculate a system CSO-versus-net-ICR surplus or shortfall. Raw peak MW
is never subtracted directly from ICR, net ICR, or CSO MW.

NERC on-peak resources and reserve margins remain context unless a separate
bridge contract proves compatibility. Legacy PJM capacity terms such as UCAP,
BRA, FRR, and RPM are rejected by the V3 guard.

## Historical evaluation contract

- CELT 2023 and CELT 2024 are forecast vintages for leakage-safe seasonal peak
  backtests. Later observations are outcomes only.
- EIA-860M May 2024 to May 2026 is the declared project-realization pair, but
  only units with explicit ISO-NE membership evidence may enter the cohort.
- The historical end-to-end test begins as `not_assessable_pending_vintage_audit`.
  A rolling ICR or CSO workbook retrieved later is not silently treated as a
  preserved pre-cutoff artifact.

## Output and claim contract

Every substantive result carries a V3 acquisition snapshot ID, analysis
snapshot ID, source-manifest IDs, source cutoff, config versions, system scope,
season/FCA/CCP keys, units, assumption classification, and accepted
reconciliation status.

The project may report a conditional threshold miss, reconciled official
CSO-versus-net-ICR difference, historical error, or `not_assessable` outcome. It
may not claim that ISO-NE will have a blackout, equate screening-target
probability with blackout probability, assign a reliability event to one load
class, or call a generic large-load sensitivity a data-center forecast.

## Failure behavior

The affected result is `not_assessable` when a required artifact, historical
vintage, compatible unit, period mapping, scope bridge, or material membership
record is missing. Missing data never means zero, safe, or no risk. No report or
CLI option may override this gate.

## Migration quarantine

[`configs/v3_quarantine.json`](../configs/v3_quarantine.json) declares active
V3 paths, archived legacy paths, source-host allowlists, prohibited market terms,
and V3 snapshot naming. The runtime guard validates a V3 registry before network
access and validates a V3 snapshot before it can be consumed.
