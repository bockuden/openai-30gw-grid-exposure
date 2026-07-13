# PJM Data-Center Peak-Load Scenarios

## What the scenarios measure

The scenario output is **incremental coincident peak MW** relative to a 2026
anchor. It is neither annual electricity consumption nor a list of committed
data-center projects. In particular, LBNL's national data-center energy
scenarios in TWh are retained only as context and are not converted or allocated
to PJM peak MW.

The current paths are in
[`configs/scenarios.yaml`](../configs/scenarios.yaml) and the compact table is
[`reports/tables/data_center_peak_scenarios.csv`](../reports/tables/data_center_peak_scenarios.csv).

| Scenario | 2026 | 2027 | 2028 | 2029 | 2030 | Meaning |
|---|---:|---:|---:|---:|---:|---|
| Low | 0 | 2,194 | 4,906 | 7,946 | 13,668 | 50% downside sensitivity of base |
| Base | 0 | 4,387 | 9,811 | 15,892 | 27,336 | Derived RTO large-load-adjustment increment |
| High | 0 | 7,500 | 15,000 | 22,500 | 30,000 | Prior PJM data-center upper path |

All values are MW. They are cumulative, non-negative, and satisfy
`low <= base <= high` in every year.

## Source hierarchy and derivations

### Base: 2026 PJM forecast, treated as a large-load proxy

PJM's published 2026 Load Forecast reports RTO total summer large-load
adjustments of 11,479 MW (2026), 15,866 MW (2027), 21,290 MW (2028), 27,371 MW
(2029), and 38,815 MW (2030). The published total includes existing 2025 and
forecasted adjustments. The base path subtracts the 2026 value from every year:

```text
incremental_2030 = 38,815 - 11,479 = 27,336 MW
```

PJM states that the 2026 adjustment process includes data-center growth along
with a small number of other large-load effects. Consequently the base is named
`large_load_proxy_for_data_center_dominated_growth`, not a direct measurement
of data-center-only demand. The anchor avoids double counting if a future
demand baseline already includes the 2026 PJM forecast.

### High: published PJM data-center upper estimate

PJM's 2025 large-load-adjustment materials support data-center growth of up to
approximately 30 GW between 2025 and 2030. The high path linearly interpolates
from a zero 2026 anchor to 30,000 MW in 2030. The endpoint is sourced; annual
timing is an explicitly derived sensitivity schedule, not a project commitment.

### Low: explicit realization sensitivity

The low path is 50% of the base increment. It is intentionally classified as
`sensitivity_only`: it represents slower realization, cancellation, or
deduplication and is not presented as a PJM official low forecast.

## Realization, timing, and duplication controls

PJM's large-load review used several safeguards that guide, but do not directly
parameterize, this project: a minimum 36-month data-center ramp, 70%
utilization unless otherwise supported, firm versus non-firm distinctions, and
additional reductions of non-firm requests. Near-term forecasts require firm
commitments such as ESO/Construction Commitment; longer-dated requests are
derated. The scenarios do not add individual company announcements on top of
PJM's aggregate paths, avoiding double counting.

## Validation and limits

`DataCenterPeakScenario` validation rejects negative or declining paths,
crossing low/base/high paths, missing years, absent rationales, and nonsourced
non-sensitivity scenarios. It also defines a separate unit boundary: only MW
paths are accepted by the adequacy engine; TWh needs an independent coincidence
method before it can influence a peak.

No current scenario claims to estimate an hourly load shape, a particular
company's commissioning date, or a probability of blackout. The 2026 PJM
forecast revised near-term large-load estimates after stronger vetting, which is
why the former 30-GW figure is used only as an upside path.

## References

- [PJM 2026 forecast and large-load review process](https://insidelines.pjm.com/pjms-updated-20-year-forecast-continues-to-see-significant-long-term-load-growth/)
- [PJM 2025 large-load adjustment summary](https://www.pjm.com/-/media/DotCom/committees-groups/subcommittees/las/2025/20251124/20251124-item-03---large-load-adjustment-requests-summary.pdf)
- [PJM state report reproducing 2026 RTO large-load adjustment values](https://www.pjm.com/-/media/DotCom/library/reports-notices/state-specific-reports/2025/maryland-dc.pdf)
- [LBNL 2024 U.S. Data Center Energy Usage Report](https://eta.lbl.gov/publications/2024-lbnl-data-center-energy-usage-report)
