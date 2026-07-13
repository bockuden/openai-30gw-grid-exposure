"""Rolling-origin evaluation for seasonal PJM peak-demand baselines."""

from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import asdict, dataclass
from datetime import timedelta
from pathlib import Path
import csv
import json
from statistics import mean
from typing import Iterable, Sequence

from grid_stress_test.models.peak_demand import PeakForecast, SeasonName, SeasonPeak, error_metrics, extract_season_peaks, forecast_peak
from grid_stress_test.contracts.models import HourlyDemandRecord

MODEL_IDS = ("naive_last_season", "seasonal_mean", "linear_trend")


@dataclass(frozen=True, slots=True)
class DemandBacktestPrediction:
    model_id: str
    season: SeasonName
    target_season_year: int
    source_manifest_id: str
    training_cutoff_utc: str
    target_start_utc: str
    target_end_utc: str
    predicted_peak_mw: float
    actual_peak_mw: float
    error_mw: float
    absolute_error_mw: float
    predicted_peak_interval_end_utc: str
    actual_peak_interval_end_utc: str
    peak_timing_error_hours: float
    training_observation_count: int


def run_demand_backtest(
    records: Iterable[HourlyDemandRecord], *,
    model_ids: Sequence[str] = MODEL_IDS,
    min_coverage_ratio: float = 0.98,
) -> list[DemandBacktestPrediction]:
    """Evaluate each target season using a cutoff immediately before it begins."""

    records = tuple(records)
    source_ids = {record.source_manifest_id for record in records}
    if len(source_ids) != 1:
        raise ValueError("backtest records must come from exactly one immutable source manifest")
    source_id = next(iter(source_ids))
    peaks = extract_season_peaks(records, min_coverage_ratio=min_coverage_ratio)
    predictions: list[DemandBacktestPrediction] = []
    for actual in peaks:
        cutoff = actual.start_utc - timedelta(hours=1)
        for model_id in model_ids:
            try:
                forecast = forecast_peak(
                    model_id, season=actual.season, target_season_year=actual.season_year,
                    history=peaks, training_cutoff_utc=cutoff,
                )
            except ValueError:
                continue
            predictions.append(_prediction_row(forecast, actual, source_id))
    return predictions


def summarize_backtest(predictions: Iterable[DemandBacktestPrediction]) -> list[dict[str, float | int | str]]:
    groups: dict[tuple[str, SeasonName], list[DemandBacktestPrediction]] = {}
    for prediction in predictions:
        groups.setdefault((prediction.model_id, prediction.season), []).append(prediction)
    result: list[dict[str, float | int | str]] = []
    for (model_id, season), rows in sorted(groups.items()):
        metrics = error_metrics((row.actual_peak_mw for row in rows), (row.predicted_peak_mw for row in rows))
        result.append({
            "model_id": model_id, "season": season, "prediction_count": len(rows), **metrics,
            "mean_peak_timing_error_hours": mean(row.peak_timing_error_hours for row in rows),
        })
    return result


def write_backtest_outputs(
    predictions: Iterable[DemandBacktestPrediction], *, output_dir: Path = Path("reports/tables")
) -> tuple[Path, Path]:
    """Write transparent machine-readable prediction and metric tables."""

    rows = list(predictions)
    output_dir.mkdir(parents=True, exist_ok=True)
    prediction_path = output_dir / "demand_peak_backtest_predictions.csv"
    metric_path = output_dir / "demand_peak_backtest_metrics.json"
    with prediction_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(asdict(rows[0]).keys()) if rows else list(DemandBacktestPrediction.__dataclass_fields__))
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)
    metric_path.write_text(json.dumps(summarize_backtest(rows), indent=2) + "\n", encoding="utf-8")
    return prediction_path, metric_path


def write_mae_chart(metrics: Iterable[dict[str, float | int | str]], *, path: Path = Path("reports/figures/demand_peak_backtest_mae.svg")) -> Path:
    """Write a dependency-free SVG comparison of out-of-sample MAE by model/season."""

    rows = list(metrics)
    if not rows:
        raise ValueError("cannot chart an empty metric table")
    path.parent.mkdir(parents=True, exist_ok=True)
    maximum = max(float(row["mae_mw"]) for row in rows)
    width, left, row_height = 900, 270, 42
    height = 70 + row_height * len(rows)
    colors = {"summer": "#e07a5f", "winter": "#457b9d"}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text{font-family:Arial,sans-serif;fill:#263238}.title{font-size:18px;font-weight:bold}.label{font-size:13px}.value{font-size:12px}</style>',
        '<rect width="100%" height="100%" fill="#ffffff"/><text x="24" y="30" class="title">PJM seasonal peak-demand backtest: MAE</text>',
    ]
    for index, row in enumerate(rows):
        y = 52 + index * row_height
        mae = float(row["mae_mw"])
        bar_width = 0 if maximum == 0 else 570 * mae / maximum
        label = f'{row["season"]} · {row["model_id"]}'
        parts.extend((
            f'<text x="24" y="{y + 16}" class="label">{label}</text>',
            f'<rect x="{left}" y="{y}" width="570" height="22" fill="#edf1f2"/>',
            f'<rect x="{left}" y="{y}" width="{bar_width:.1f}" height="22" fill="{colors[str(row["season"])]}"/>',
            f'<text x="{left + 580}" y="{y + 16}" class="value">{mae:,.0f} MW</text>',
        ))
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return path


def _prediction_row(forecast: PeakForecast, actual: SeasonPeak, source_id: str) -> DemandBacktestPrediction:
    error = forecast.predicted_peak_mw - actual.peak_demand_mw
    return DemandBacktestPrediction(
        model_id=forecast.model_id, season=forecast.season, target_season_year=forecast.target_season_year,
        source_manifest_id=source_id, training_cutoff_utc=forecast.training_cutoff_utc.isoformat(),
        target_start_utc=forecast.target_start_utc.isoformat(), target_end_utc=forecast.target_end_utc.isoformat(),
        predicted_peak_mw=forecast.predicted_peak_mw, actual_peak_mw=actual.peak_demand_mw,
        error_mw=error, absolute_error_mw=abs(error),
        predicted_peak_interval_end_utc=forecast.predicted_peak_interval_end_utc.isoformat(),
        actual_peak_interval_end_utc=actual.peak_interval_end_utc.isoformat(),
        peak_timing_error_hours=abs((forecast.predicted_peak_interval_end_utc - actual.peak_interval_end_utc).total_seconds()) / 3600,
        training_observation_count=forecast.training_observation_count,
    )


def main() -> None:
    parser = ArgumentParser(description="Run leakage-safe PJM seasonal peak-demand backtests from local SQLite")
    parser.add_argument("--source-manifest-id", required=True)
    parser.add_argument("--database-path", type=Path, default=Path("data/processed/grid_stress_test.sqlite"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    args = parser.parse_args()
    from grid_stress_test.storage.sqlite import load_hourly_demand_records

    predictions = run_demand_backtest(
        load_hourly_demand_records(source_manifest_id=args.source_manifest_id, path=args.database_path)
    )
    prediction_path, metric_path = write_backtest_outputs(predictions, output_dir=args.output_dir)
    chart_path = write_mae_chart(summarize_backtest(predictions), path=args.output_dir.parent / "figures" / "demand_peak_backtest_mae.svg")
    print(json.dumps({"predictions": len(predictions), "prediction_path": str(prediction_path), "metric_path": str(metric_path), "chart_path": str(chart_path)}, indent=2))


if __name__ == "__main__":
    main()
