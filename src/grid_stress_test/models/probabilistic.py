"""Fixed-seed Monte Carlo resource-adequacy stress-test calculations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from random import Random
from statistics import mean


@dataclass(frozen=True, slots=True)
class TriangularInput:
    minimum: float
    mode: float
    maximum: float

    def __post_init__(self) -> None:
        if not self.minimum <= self.mode <= self.maximum:
            raise ValueError("triangular input requires minimum <= mode <= maximum")

    def sample(self, rng: Random) -> float:
        return rng.triangular(self.minimum, self.maximum, self.mode)


@dataclass(frozen=True, slots=True)
class ProbabilisticAdequacyInput:
    baseline_peak_mw: float
    other_load_growth_mw: float
    data_center_increment_mw: TriangularInput
    existing_firm_capacity_mw: float
    existing_capacity_availability: TriangularInput
    planned_additions_firm_mw: float
    planned_additions_realization: TriangularInput
    retirements_firm_mw: float
    retirement_multiplier: TriangularInput
    import_support_mw: TriangularInput
    reserve_margin_target: float


@dataclass(frozen=True, slots=True)
class ProbabilisticAdequacySummary:
    iterations: int
    seed: int
    probability_below_target: float
    probability_of_shortfall: float
    expected_shortfall_mw: float
    p95_shortfall_mw: float
    mean_reserve_margin_pct: float
    convergence_max_batch_delta: float

    def as_dict(self) -> dict[str, float | int]:
        return asdict(self)


def simulate(input: ProbabilisticAdequacyInput, *, iterations: int, seed: int) -> tuple[ProbabilisticAdequacySummary, list[float]]:
    """Run deterministic pseudo-random trials and return target shortfalls."""

    if iterations < 100:
        raise ValueError("iterations must be at least 100")
    if not 0 <= input.reserve_margin_target < 1:
        raise ValueError("reserve_margin_target must be in [0, 1)")
    if any(value < 0 for value in (input.baseline_peak_mw, input.other_load_growth_mw, input.existing_firm_capacity_mw, input.planned_additions_firm_mw, input.retirements_firm_mw)):
        raise ValueError("fixed MW inputs must be non-negative")

    rng = Random(seed)
    shortfalls: list[float] = []
    margins: list[float] = []
    below_target = 0
    physical_shortfall = 0
    target_flags: list[int] = []
    for _ in range(iterations):
        demand = input.baseline_peak_mw + input.other_load_growth_mw + input.data_center_increment_mw.sample(rng)
        capacity = (
            input.existing_firm_capacity_mw * input.existing_capacity_availability.sample(rng)
            + input.planned_additions_firm_mw * input.planned_additions_realization.sample(rng)
            - input.retirements_firm_mw * input.retirement_multiplier.sample(rng)
            + input.import_support_mw.sample(rng)
        )
        margin = (capacity - demand) / demand
        target_shortfall = max(0.0, demand * (1 + input.reserve_margin_target) - capacity)
        flag = int(margin < input.reserve_margin_target)
        below_target += flag
        physical_shortfall += int(capacity < demand)
        target_flags.append(flag)
        shortfalls.append(target_shortfall)
        margins.append(margin)

    batch_size = max(100, iterations // 10)
    batch_rates = [mean(target_flags[index:index + batch_size]) for index in range(0, iterations, batch_size)]
    summary = ProbabilisticAdequacySummary(
        iterations=iterations, seed=seed,
        probability_below_target=below_target / iterations,
        probability_of_shortfall=physical_shortfall / iterations,
        expected_shortfall_mw=mean(shortfalls),
        p95_shortfall_mw=_percentile(shortfalls, 0.95),
        mean_reserve_margin_pct=mean(margins) * 100,
        convergence_max_batch_delta=max(batch_rates) - min(batch_rates),
    )
    return summary, shortfalls


def _percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower, upper = int(position), min(int(position) + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction
