import unittest

from grid_stress_test.scenarios.data_center import DataCenterPeakScenario, ScenarioValidationError, derived_incremental_path, validate_data_center_scenarios


YEARS = (2026, 2027, 2028, 2029, 2030)


def scenario(identifier, values, classification="derived"):
    return DataCenterPeakScenario(identifier, dict(zip(YEARS, values, strict=True)), classification, "https://example.test/source" if classification != "sensitivity_only" else None, "fixture", "fixture rationale", True)


class DataCenterScenarioTests(unittest.TestCase):
    def test_validates_ordered_monotonic_paths(self) -> None:
        validate_data_center_scenarios([
            scenario("low", [0, 1, 2, 3, 4], "sensitivity_only"),
            scenario("base", [0, 2, 4, 6, 8]),
            scenario("high", [0, 3, 6, 9, 12]),
        ])

    def test_rejects_crossing_paths(self) -> None:
        with self.assertRaisesRegex(ScenarioValidationError, "low <= base <= high"):
            validate_data_center_scenarios([
                scenario("low", [0, 3, 4, 5, 6], "sensitivity_only"),
                scenario("base", [0, 2, 4, 6, 8]),
                scenario("high", [0, 4, 6, 9, 12]),
            ])

    def test_derives_increment_relative_to_explicit_anchor(self) -> None:
        self.assertEqual({2026: 0.0, 2027: 5.0}, derived_incremental_path({2026: 10.0, 2027: 15.0}, anchor_year=2026))


if __name__ == "__main__":
    unittest.main()
