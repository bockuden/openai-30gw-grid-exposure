"""Leakage-safe seasonal peak-demand baseline models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import sqrt
from statistics import mean, median
from typing import Iterable, Literal

from grid_stress_test.contracts.models import HourlyDemandRecord

SeasonName = Literal["summer", "winter"]


@dataclass(frozen=True, slots=True)
class SeasonPeak:
    season: SeasonName
    season_year: int
    start_utc: datetime
    end_utc: datetime
    peak_demand_mw: float
    peak_interval_end_utc: datetime
    hours_observed: int
    expected_hours: int

    @property
    def coverage_ratio(self) -> float:
        return self.hours_observed / self.expected_hours


@dataclass(frozen=True, slots=True)
class PeakForecast:
    model_id: str
    season: SeasonName
    target_season_year: int
    target_start_utc: datetime
    target_end_utc: datetime
    training_cutoff_utc: datetime
    predicted_peak_mw: float
    predicted_peak_interval_end_utc: datetime
    training_observation_count: int


def season_bounds(season: SeasonName, season_year: int) -> tuple[datetime, datetime]:
    """Return EIA-930 standard-time season bounds, inclusive at the end."""

    if season == "summer":
        start = datetime(season_year, 6, 1, 5, tzinfo=UTC)
        end = datetime(season_year, 9, 1, 4, tzinfo=UTC) - timedelta(hours=1)
    elif season == "winter":
        start = datetime(season_year, 12, 1, 5, tzinfo=UTC)
        end = datetime(season_year + 1, 3, 1, 5, tzinfo=UTC) - timedelta(hours=1)
    else:
        raise ValueError(f"unsupported season {season!r}")
    return start, end


def season_for_record(record: HourlyDemandRecord) -> tuple[SeasonName, int] | None:
    """Classify using the source's preserved standard-time local timestamp."""

    local = record.interval_end_local
    if local.month in (6, 7, 8):
        return "summer", local.year
    if local.month == 12:
        return "winter", local.year
    if local.month in (1, 2):
        return "winter", local.year - 1
    return None


def extract_season_peaks(
    records: Iterable[HourlyDemandRecord], *, min_coverage_ratio: float = 0.98
) -> list[SeasonPeak]:
    """Build observed seasonal maxima and exclude under-covered seasons."""

    grouped: dict[tuple[SeasonName, int], list[HourlyDemandRecord]] = {}
    for record in records:
        key = season_for_record(record)
        if key is not None:
            grouped.setdefault(key, []).append(record)
    output: list[SeasonPeak] = []
    for (season, year), group in sorted(grouped.items()):
        start, end = season_bounds(season, year)
        expected = int((end - start).total_seconds() // 3600) + 1
        peak = max(group, key=lambda record: (record.demand_mw, -record.interval_end_utc.timestamp()))
        result = SeasonPeak(
            season=season, season_year=year, start_utc=start, end_utc=end,
            peak_demand_mw=peak.demand_mw, peak_interval_end_utc=peak.interval_end_utc,
            hours_observed=len(group), expected_hours=expected,
        )
        if result.coverage_ratio >= min_coverage_ratio:
            output.append(result)
    return output


def forecast_peak(
    model_id: str,
    *,
    season: SeasonName,
    target_season_year: int,
    history: Iterable[SeasonPeak],
    training_cutoff_utc: datetime,
) -> PeakForecast:
    """Forecast one future seasonal peak using only completed pre-cutoff seasons."""

    start, end = season_bounds(season, target_season_year)
    eligible = sorted(
        (peak for peak in history if peak.season == season and peak.end_utc <= training_cutoff_utc),
        key=lambda peak: peak.season_year,
    )
    if not eligible:
        raise ValueError("no completed historical seasons are available before training cutoff")
    if model_id == "naive_last_season":
        chosen = eligible[-1]
        predicted_mw = chosen.peak_demand_mw
        predicted_time = _translate_peak_time(chosen, target_season_year)
    elif model_id == "seasonal_mean":
        predicted_mw = mean(peak.peak_demand_mw for peak in eligible)
        predicted_time = _median_peak_time(eligible, start)
    elif model_id == "linear_trend":
        if len(eligible) < 2:
            raise ValueError("linear_trend requires at least two completed historical seasons")
        predicted_mw = _linear_trend(eligible, target_season_year)
        predicted_time = _median_peak_time(eligible, start)
    else:
        raise ValueError(f"unknown peak baseline model {model_id!r}")
    return PeakForecast(
        model_id=model_id, season=season, target_season_year=target_season_year,
        target_start_utc=start, target_end_utc=end, training_cutoff_utc=training_cutoff_utc,
        predicted_peak_mw=predicted_mw, predicted_peak_interval_end_utc=predicted_time,
        training_observation_count=len(eligible),
    )


def error_metrics(actual: Iterable[float], predicted: Iterable[float]) -> dict[str, float]:
    """Return MAE, RMSE, MAPE, and signed bias for paired nonzero observations."""

    pairs = list(zip(actual, predicted, strict=True))
    if not pairs:
        raise ValueError("metrics require at least one paired observation")
    errors = [prediction - observation for observation, prediction in pairs]
    return {
        "mae_mw": mean(abs(error) for error in errors),
        "rmse_mw": sqrt(mean(error ** 2 for error in errors)),
        "mape_pct": mean(abs(error) / observation for (observation, _), error in zip(pairs, errors, strict=True) if observation != 0) * 100,
        "bias_mw": mean(errors),
    }


def _linear_trend(peaks: list[SeasonPeak], target_year: int) -> float:
    x_values = [float(peak.season_year) for peak in peaks]
    y_values = [peak.peak_demand_mw for peak in peaks]
    x_mean = mean(x_values)
    denominator = sum((x - x_mean) ** 2 for x in x_values)
    if denominator == 0:
        raise ValueError("linear_trend requires distinct season years")
    slope = sum((x - x_mean) * (y - mean(y_values)) for x, y in zip(x_values, y_values, strict=True)) / denominator
    return mean(y_values) + slope * (target_year - x_mean)


def _translate_peak_time(peak: SeasonPeak, target_year: int) -> datetime:
    source_start, _ = season_bounds(peak.season, peak.season_year)
    target_start, target_end = season_bounds(peak.season, target_year)
    offset_hours = int((peak.peak_interval_end_utc - source_start).total_seconds() // 3600)
    return min(target_start + timedelta(hours=offset_hours), target_end)


def _median_peak_time(peaks: list[SeasonPeak], target_start: datetime) -> datetime:
    offsets = [int((peak.peak_interval_end_utc - peak.start_utc).total_seconds() // 3600) for peak in peaks]
    return target_start + timedelta(hours=round(median(offsets)))
