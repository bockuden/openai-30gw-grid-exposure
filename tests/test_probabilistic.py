from __future__ import annotations

from pathlib import Path
import unittest

from grid_stress_test.models.probabilistic import ProbabilisticAdequacyInput, TriangularInput, simulate
from grid_stress_test.scenarios.probabilistic_runner import run_probabilistic_study


def model() -> ProbabilisticAdequacyInput:
    return ProbabilisticAdequacyInput(
        baseline_peak_mw=100.0, other_load_growth_mw=0.0, data_center_increment_mw=TriangularInput(0.0, 10.0, 20.0),
        existing_firm_capacity_mw=120.0, existing_capacity_availability=TriangularInput(1.0, 1.0, 1.0),
        planned_additions_firm_mw=0.0, planned_additions_realization=TriangularInput(0.0, 0.0, 0.0),
        retirements_firm_mw=0.0, retirement_multiplier=TriangularInput(1.0, 1.0, 1.0),
        import_support_mw=TriangularInput(0.0, 0.0, 0.0), reserve_margin_target=0.15,
    )


class ProbabilisticTests(unittest.TestCase):
    def test_fixed_seed_is_reproducible_and_probabilities_are_bounded(self) -> None:
        first, _ = simulate(model(), iterations=1000, seed=17)
        second, _ = simulate(model(), iterations=1000, seed=17)
        self.assertEqual(first, second)
        self.assertTrue(0 <= first.probability_below_target <= 1)
        self.assertTrue(0 <= first.probability_of_shortfall <= 1)

    def test_config_runner_produces_ranked_sensitivity(self) -> None:
        summary, sensitivity = run_probabilistic_study(Path("configs/probabilistic_illustrative.json"))
        self.assertEqual(10000, summary["iterations"])
        self.assertEqual(10, len(sensitivity))
        self.assertGreaterEqual(abs(float(sensitivity[0]["delta_from_base"])), abs(float(sensitivity[-1]["delta_from_base"])))

    def test_invalid_triangular_bounds_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            TriangularInput(1.0, 0.0, 2.0)
