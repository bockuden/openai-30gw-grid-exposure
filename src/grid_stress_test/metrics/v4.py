"""Baseline BA exposure metrics for V4."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import csv
import json
from pathlib import Path
import sqlite3
from typing import Any


ELIGIBLE_STATUSES = {"accepted_for_historical_screening", "accepted_with_exclusions"}


@dataclass(frozen=True, slots=True)
class V4BaselineBaYearRow:
    ba_code: str
    year: int
    quality_status: str
    quality_rationale: str
    annual_peak_demand_mw: float
    summer_peak_demand_mw: float | None
    winter_peak_demand_mw: float | None
    annual_average_demand_mw: float
    peak_demand_growth_pct: float | None
    trailing_3y_peak_growth_pct: float | None
    annual_avg_net_generation_to_demand_ratio: float | None
    peak_hour_net_generation_to_demand_ratio: float | None
    annual_average_absolute_interchange_mw: float | None
    annual_p95_absolute_interchange_mw: float | None
    peak_period_net_import_share_pct: float | None
    annual_net_import_hour_share_pct: float | None
    planned_additions_nameplate_mw_current_vintage: float
    planned_retirements_nameplate_mw_current_vintage: float

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def run_v4_baseline_metrics(database_path: Path, eligibility_path: Path, output_dir: Path) -> dict[str, object]:
    """Build descriptive BA-year baseline metrics from the audited V4 database."""

    eligibility_rows = json.loads(Path(eligibility_path).read_text(encoding="utf-8"))
    eligible = [row for row in eligibility_rows if row["status"] in ELIGIBLE_STATUSES]
    if not eligible:
        raise ValueError("No eligible BA-year rows were found; run quality-control-v4 first")

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    aggregates = _annual_aggregates(connection)
    peak_rows = _peak_rows(connection)
    seasonal_peaks = _seasonal_peaks(connection)
    planned_additions = _planned_nameplate_by_year(connection)
    planned_retirements = _retired_nameplate_by_year(connection)

    rows: list[V4BaselineBaYearRow] = []
    by_ba: dict[str, list[V4BaselineBaYearRow]] = {}
    for eligible_row in sorted(eligible, key=lambda row: (row["ba_code"], row["year"])):
        key = (eligible_row["ba_code"], int(eligible_row["year"]))
        aggregate = aggregates.get(key)
        peak = peak_rows.get(key)
        if aggregate is None or peak is None:
            continue
        row = V4BaselineBaYearRow(
            ba_code=key[0],
            year=key[1],
            quality_status=str(eligible_row["status"]),
            quality_rationale=str(eligible_row["rationale"]),
            annual_peak_demand_mw=float(aggregate["annual_peak_demand_mw"]),
            summer_peak_demand_mw=_optional_float(seasonal_peaks.get((key[0], key[1], "summer"))),
            winter_peak_demand_mw=_optional_float(seasonal_peaks.get((key[0], key[1], "winter"))),
            annual_average_demand_mw=float(aggregate["annual_average_demand_mw"]),
            peak_demand_growth_pct=None,
            trailing_3y_peak_growth_pct=None,
            annual_avg_net_generation_to_demand_ratio=_ratio_or_none(aggregate["annual_average_net_generation_mw"], aggregate["annual_average_demand_mw"]),
            peak_hour_net_generation_to_demand_ratio=_ratio_or_none(peak["peak_hour_net_generation_mw"], peak["annual_peak_demand_mw"]),
            annual_average_absolute_interchange_mw=_optional_float(aggregate["annual_average_absolute_interchange_mw"]),
            annual_p95_absolute_interchange_mw=_optional_float(aggregate["annual_p95_absolute_interchange_mw"]),
            peak_period_net_import_share_pct=_ratio_or_none(max(float(peak["annual_peak_demand_mw"]) - float(peak["peak_hour_net_generation_mw"] or 0.0), 0.0), peak["annual_peak_demand_mw"], scale=100.0)
            if peak["peak_hour_net_generation_mw"] is not None
            else None,
            annual_net_import_hour_share_pct=_ratio_or_none(aggregate["net_import_hours"], aggregate["net_generation_present_hours"], scale=100.0),
            planned_additions_nameplate_mw_current_vintage=float(planned_additions.get(key, 0.0)),
            planned_retirements_nameplate_mw_current_vintage=float(planned_retirements.get(key, 0.0)),
        )
        rows.append(row)
        by_ba.setdefault(row.ba_code, []).append(row)

    rows = _apply_growth_metrics(rows, by_ba)
    generator_timeline = _generator_timeline(connection)
    connection.close()

    output_dir.mkdir(parents=True, exist_ok=True)
    baseline_json = output_dir / "v4_baseline_ba_metrics.json"
    baseline_csv = output_dir / "v4_baseline_ba_metrics.csv"
    timeline_json = output_dir / "v4_generator_nameplate_timeline.json"
    timeline_csv = output_dir / "v4_generator_nameplate_timeline.csv"
    report_md = output_dir / "v4_baseline_metrics.md"

    payload = [row.as_dict() for row in rows]
    baseline_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    with baseline_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(payload[0]))
        writer.writeheader()
        writer.writerows(payload)

    timeline_json.write_text(json.dumps(generator_timeline, indent=2) + "\n", encoding="utf-8")
    with timeline_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(generator_timeline[0]))
        writer.writeheader()
        writer.writerows(generator_timeline)

    report_md.write_text(_render_markdown_report(rows), encoding="utf-8")

    return {
        "database": str(database_path),
        "eligible_ba_year_rows": len(rows),
        "baseline_metrics_json": str(baseline_json),
        "baseline_metrics_csv": str(baseline_csv),
        "generator_timeline_json": str(timeline_json),
        "generator_timeline_csv": str(timeline_csv),
        "report_md": str(report_md),
        "quality_status_counts": _status_counts(rows),
    }


def _annual_aggregates(connection: sqlite3.Connection) -> dict[tuple[str, int], sqlite3.Row]:
    rows = connection.execute(
        """
        WITH annual AS (
          SELECT
            ba_code,
            CAST(substr(interval_end_local, 1, 4) AS INTEGER) AS year,
            MAX(demand_mw) AS annual_peak_demand_mw,
            AVG(demand_mw) AS annual_average_demand_mw,
            AVG(net_generation_mw) AS annual_average_net_generation_mw,
            AVG(ABS(total_interchange_mw)) AS annual_average_absolute_interchange_mw,
            SUM(CASE WHEN net_generation_mw IS NOT NULL THEN 1 ELSE 0 END) AS net_generation_present_hours,
            SUM(CASE WHEN net_generation_mw IS NOT NULL AND demand_mw > net_generation_mw THEN 1 ELSE 0 END) AS net_import_hours
          FROM ba_hourly_balance
          GROUP BY ba_code, year
        ),
        ranked_interchange AS (
          SELECT
            ba_code,
            CAST(substr(interval_end_local, 1, 4) AS INTEGER) AS year,
            ABS(total_interchange_mw) AS abs_interchange,
            ROW_NUMBER() OVER (
              PARTITION BY ba_code, CAST(substr(interval_end_local, 1, 4) AS INTEGER)
              ORDER BY ABS(total_interchange_mw)
            ) AS row_num,
            COUNT(*) OVER (
              PARTITION BY ba_code, CAST(substr(interval_end_local, 1, 4) AS INTEGER)
            ) AS row_count
          FROM ba_hourly_balance
          WHERE total_interchange_mw IS NOT NULL
        ),
        interchange_p95 AS (
          SELECT ba_code, year, MAX(abs_interchange) AS annual_p95_absolute_interchange_mw
          FROM ranked_interchange
          WHERE row_num >= CAST(row_count * 0.95 AS INTEGER)
          GROUP BY ba_code, year
        )
        SELECT annual.*, interchange_p95.annual_p95_absolute_interchange_mw
        FROM annual
        LEFT JOIN interchange_p95 USING (ba_code, year)
        """
    ).fetchall()
    return {(str(row["ba_code"]), int(row["year"])): row for row in rows}


def _peak_rows(connection: sqlite3.Connection) -> dict[tuple[str, int], sqlite3.Row]:
    rows = connection.execute(
        """
        WITH ranked AS (
          SELECT
            ba_code,
            CAST(substr(interval_end_local, 1, 4) AS INTEGER) AS year,
            demand_mw AS annual_peak_demand_mw,
            net_generation_mw AS peak_hour_net_generation_mw,
            total_interchange_mw AS peak_hour_total_interchange_mw,
            interval_end_utc,
            ROW_NUMBER() OVER (
              PARTITION BY ba_code, CAST(substr(interval_end_local, 1, 4) AS INTEGER)
              ORDER BY demand_mw DESC, interval_end_utc ASC
            ) AS row_num
          FROM ba_hourly_balance
        )
        SELECT * FROM ranked WHERE row_num = 1
        """
    ).fetchall()
    return {(str(row["ba_code"]), int(row["year"])): row for row in rows}


def _seasonal_peaks(connection: sqlite3.Connection) -> dict[tuple[str, int, str], float]:
    rows = connection.execute(
        """
        SELECT
          ba_code,
          CAST(substr(interval_end_local, 1, 4) AS INTEGER) AS year,
          CASE
            WHEN CAST(substr(interval_end_local, 6, 2) AS INTEGER) IN (6, 7, 8) THEN 'summer'
            WHEN CAST(substr(interval_end_local, 6, 2) AS INTEGER) IN (12, 1, 2) THEN 'winter'
            ELSE NULL
          END AS season,
          MAX(demand_mw) AS peak_demand_mw
        FROM ba_hourly_balance
        GROUP BY ba_code, year, season
        HAVING season IS NOT NULL
        """
    ).fetchall()
    return {(str(row["ba_code"]), int(row["year"]), str(row["season"])): float(row["peak_demand_mw"]) for row in rows}


def _planned_nameplate_by_year(connection: sqlite3.Connection) -> dict[tuple[str, int], float]:
    rows = connection.execute(
        """
        SELECT
          ba_code,
          CAST(substr(planned_operating_date, 1, 4) AS INTEGER) AS year,
          SUM(COALESCE(nameplate_mw, 0.0)) AS nameplate_mw
        FROM generator_vintage
        WHERE source_vintage = '2026-05'
          AND generator_status = 'proposed'
          AND ba_code IS NOT NULL
          AND planned_operating_date IS NOT NULL
        GROUP BY ba_code, year
        """
    ).fetchall()
    return {(str(row["ba_code"]), int(row["year"])): float(row["nameplate_mw"]) for row in rows}


def _retired_nameplate_by_year(connection: sqlite3.Connection) -> dict[tuple[str, int], float]:
    rows = connection.execute(
        """
        SELECT
          ba_code,
          CAST(substr(retirement_date, 1, 4) AS INTEGER) AS year,
          SUM(COALESCE(nameplate_mw, 0.0)) AS nameplate_mw
        FROM generator_vintage
        WHERE source_vintage = '2026-05'
          AND generator_status = 'retired'
          AND ba_code IS NOT NULL
          AND retirement_date IS NOT NULL
        GROUP BY ba_code, year
        """
    ).fetchall()
    return {(str(row["ba_code"]), int(row["year"])): float(row["nameplate_mw"]) for row in rows}


def _generator_timeline(connection: sqlite3.Connection) -> list[dict[str, object]]:
    rows = connection.execute(
        """
        SELECT
          source_vintage,
          ba_code,
          CAST(substr(planned_operating_date, 1, 4) AS INTEGER) AS event_year,
          'planned_addition' AS change_type,
          technology,
          SUM(COALESCE(nameplate_mw, 0.0)) AS nameplate_mw
        FROM generator_vintage
        WHERE generator_status = 'proposed'
          AND ba_code IS NOT NULL
          AND planned_operating_date IS NOT NULL
        GROUP BY source_vintage, ba_code, event_year, technology
        UNION ALL
        SELECT
          source_vintage,
          ba_code,
          CAST(substr(retirement_date, 1, 4) AS INTEGER) AS event_year,
          'retirement' AS change_type,
          technology,
          SUM(COALESCE(nameplate_mw, 0.0)) AS nameplate_mw
        FROM generator_vintage
        WHERE generator_status = 'retired'
          AND ba_code IS NOT NULL
          AND retirement_date IS NOT NULL
        GROUP BY source_vintage, ba_code, event_year, technology
        ORDER BY source_vintage, ba_code, event_year, change_type, technology
        """
    ).fetchall()
    return [
        {
            "source_vintage": str(row["source_vintage"]),
            "ba_code": str(row["ba_code"]),
            "event_year": int(row["event_year"]),
            "change_type": str(row["change_type"]),
            "technology": str(row["technology"]),
            "nameplate_mw": float(row["nameplate_mw"]),
        }
        for row in rows
        if row["event_year"] is not None
    ]


def _apply_growth_metrics(rows: list[V4BaselineBaYearRow], by_ba: dict[str, list[V4BaselineBaYearRow]]) -> list[V4BaselineBaYearRow]:
    updated: list[V4BaselineBaYearRow] = []
    rows_by_key = {(row.ba_code, row.year): row for row in rows}
    for ba_code, ba_rows in by_ba.items():
        ordered = sorted(ba_rows, key=lambda row: row.year)
        for index, row in enumerate(ordered):
            peak_growth = None
            trailing_growth = None
            if index > 0:
                previous = ordered[index - 1]
                peak_growth = _ratio_or_none(row.annual_peak_demand_mw - previous.annual_peak_demand_mw, previous.annual_peak_demand_mw, scale=100.0)
            if index >= 3:
                previous = ordered[index - 3]
                trailing_growth = _ratio_or_none(row.annual_peak_demand_mw - previous.annual_peak_demand_mw, previous.annual_peak_demand_mw, scale=100.0)
            updated.append(
                V4BaselineBaYearRow(
                    ba_code=row.ba_code,
                    year=row.year,
                    quality_status=row.quality_status,
                    quality_rationale=row.quality_rationale,
                    annual_peak_demand_mw=row.annual_peak_demand_mw,
                    summer_peak_demand_mw=row.summer_peak_demand_mw,
                    winter_peak_demand_mw=row.winter_peak_demand_mw,
                    annual_average_demand_mw=row.annual_average_demand_mw,
                    peak_demand_growth_pct=peak_growth,
                    trailing_3y_peak_growth_pct=trailing_growth,
                    annual_avg_net_generation_to_demand_ratio=row.annual_avg_net_generation_to_demand_ratio,
                    peak_hour_net_generation_to_demand_ratio=row.peak_hour_net_generation_to_demand_ratio,
                    annual_average_absolute_interchange_mw=row.annual_average_absolute_interchange_mw,
                    annual_p95_absolute_interchange_mw=row.annual_p95_absolute_interchange_mw,
                    peak_period_net_import_share_pct=row.peak_period_net_import_share_pct,
                    annual_net_import_hour_share_pct=row.annual_net_import_hour_share_pct,
                    planned_additions_nameplate_mw_current_vintage=row.planned_additions_nameplate_mw_current_vintage,
                    planned_retirements_nameplate_mw_current_vintage=row.planned_retirements_nameplate_mw_current_vintage,
                )
            )
    return sorted(updated, key=lambda row: (row.ba_code, row.year))


def _ratio_or_none(numerator: float | None, denominator: float | None, *, scale: float = 1.0) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return float(numerator) / float(denominator) * scale


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)


def _status_counts(rows: list[V4BaselineBaYearRow]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.quality_status] = counts.get(row.quality_status, 0) + 1
    return counts


def _render_markdown_report(rows: list[V4BaselineBaYearRow]) -> str:
    quality_counts = _status_counts(rows)
    top_peaks = sorted(rows, key=lambda row: row.annual_peak_demand_mw, reverse=True)[:10]
    lines = [
        "# V4 Baseline BA Exposure Metrics",
        "",
        "These rows are descriptive historical exposure metrics only. They are not reserve margin, firm capacity, transfer capability, or adequacy results.",
        "",
        "## Summary",
        "",
        f"- Eligible BA-year rows: {len(rows)}",
        f"- Accepted for historical screening: {quality_counts.get('accepted_for_historical_screening', 0)}",
        f"- Accepted with exclusions: {quality_counts.get('accepted_with_exclusions', 0)}",
        "",
        "## Top Annual Peaks",
        "",
    ]
    lines.extend(
        f"- {row.ba_code} {row.year}: annual peak demand {row.annual_peak_demand_mw:,.0f} MW"
        for row in top_peaks
    )
    return "\n".join(lines) + "\n"
