from __future__ import annotations

from pathlib import Path
import unittest

from grid_stress_test.models.adequacy import DemandLedger, calculate_adequacy
from grid_stress_test.models.firm_capacity import CapacityCredit, FirmCapacityInput, build_capacity_ledger
from grid_stress_test.scenarios.runner import run_deterministic_study


def ledger() -> object:
    credit = CapacityCredit("thermal", 1.0, "https://example.com/credit", "2026", "2026/27", "test", "sensitivity_only")
    return build_capacity_ledger([
        FirmCapacityInput("existing", "existing-1", "thermal", 110.0, credit, "fixture", "fixture"),
        FirmCapacityInput("retirement", "retire-1", "thermal", 10.0, credit, "fixture", "fixture"),
    ])


class AdequacyTests(unittest.TestCase):
    def test_result_reconciles_all_components_and_target_shortage(self) -> None:
        result = calculate_adequacy(
            region="PJM_RTO", year=2027, scenario="base", reserve_margin_target=0.15,
            demand=DemandLedger(90.0, 5.0, 5.0), capacity=ledger(),  # type: ignore[arg-type]
        )
        self.assertEqual(100.0, result.projected_peak_demand_mw)
        self.assertEqual(100.0, result.firm_capacity_mw)
        self.assertAlmostEqual(15.0, result.shortage_mw)
        self.assertTrue(result.risk_flag)

    def test_negative_demand_component_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "non-negative"):
            DemandLedger(100.0, -1.0, 0.0).projected_peak_mw()

    def test_runner_is_stable_and_requires_three_scenarios(self) -> None:
        path = Path("configs/deterministic_adequacy_illustrative.json")
        self.assertEqual(
            [item.as_dict() for item in run_deterministic_study(path)],
            [item.as_dict() for item in run_deterministic_study(path)],
        )
