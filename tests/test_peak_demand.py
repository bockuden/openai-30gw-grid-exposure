from datetime import UTC, datetime
import unittest

from grid_stress_test.models.peak_demand import SeasonPeak, error_metrics, forecast_peak, season_bounds


def peak(year: int, value: float) -> SeasonPeak:
    start, end = season_bounds("summer", year)
    return SeasonPeak(
        season="summer", season_year=year, start_utc=start, end_utc=end,
        peak_demand_mw=value, peak_interval_end_utc=start, hours_observed=2208, expected_hours=2208,
    )


class PeakDemandModelTests(unittest.TestCase):
    def test_naive_forecast_uses_only_completed_pre_cutoff_seasons(self) -> None:
        history = [peak(2020, 100.0), peak(2021, 110.0), peak(2022, 999.0)]
        forecast = forecast_peak(
            "naive_last_season", season="summer", target_season_year=2022,
            history=history, training_cutoff_utc=datetime(2022, 5, 31, 23, tzinfo=UTC),
        )
        self.assertEqual(110.0, forecast.predicted_peak_mw)
        self.assertEqual(2, forecast.training_observation_count)

    def test_linear_trend_requires_two_historical_seasons(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least two"):
            forecast_peak(
                "linear_trend", season="summer", target_season_year=2021,
                history=[peak(2020, 100.0)], training_cutoff_utc=datetime(2021, 5, 31, 23, tzinfo=UTC),
            )

    def test_metrics_include_signed_bias(self) -> None:
        metrics = error_metrics([100.0, 200.0], [110.0, 180.0])
        self.assertEqual(15.0, metrics["mae_mw"])
        self.assertEqual(-5.0, metrics["bias_mw"])


if __name__ == "__main__":
    unittest.main()
