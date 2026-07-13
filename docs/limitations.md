# Limitations

## System scope

This is a system-wide resource-adequacy screen. It cannot determine whether
power reaches a specific load pocket, data-center campus, or customer. It does
not model transmission constraints, nodal prices, congestion, unit commitment,
reserves, fuel deliverability, weather-correlated outages, or cascading failures.

## Boundary mismatch

Hourly EIA-930 data are reported by balancing authorities. PJM market, planning,
load-zone, generator, and state boundaries are related but not interchangeable.
The MVP uses EIA-930 `PJM` for hourly demand and treats generator membership as
a separately evidenced mapping. Results are not exact state-level or zonal totals.

## Source quality and revisions

EIA-930 favors timely publication. Individual BA values can be revised, and
daylight-saving timestamps can be reported incorrectly. Metering, pseudo-ties,
dynamic scheduling, and timing issues can affect demand, generation, and
interchange. The project stores vintages and validates data but cannot recover
information that was not reported or independently verify every correction.

## Generator and accreditation uncertainty

The preserved May 2024 and May 2026 EIA-860M vintages support a leakage-safe
project-realization backtest, but do not supply dated PJM system accredited/firm
capacity. Consequently the historical reserve-margin backtest is explicitly
`not_assessable`; the project does not substitute EIA nameplate MW or later
capacity information to produce a numeric result.

EIA-860 and EIA-860M provide generator attributes and status, but planned units
can be delayed, canceled, reconfigured, or reported with revised dates. An
inventory is not a capacity commitment. PJM's production accreditation uses
detailed resource-adequacy and ELCC methods that this portfolio MVP will not
fully reproduce. A proxy is labeled as a proxy or sensitivity, never as PJM's
official capacity rating.

## Data-center uncertainty

Public lists of announced data-center projects can overlap, be speculative, or
be delayed/canceled. National energy-use estimates do not directly identify PJM
coincident peak load. Scenario results are therefore sensitive to realization,
timing, load factor, and coincidence assumptions.

## Imports and backtests

Historical interchange does not prove firm import support during a future system
stress event. Any import support is an explicit scenario assumption. Historical
backtests assess the framework using preserved vintages; they do not validate all
future structural changes, and later corrected archives must not be treated as
information available at an earlier cutoff.

## Interpretation rule

The project may report that a configuration falls below its configured screening
threshold. It may not claim that PJM will experience a blackout, quantify a
real-world outage probability without a calibrated probabilistic model, or
attribute a reliability event to a single factor.
