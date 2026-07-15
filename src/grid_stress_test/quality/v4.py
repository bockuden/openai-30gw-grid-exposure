"""Offline historical quality control and BA boundary audit for V4."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
import csv
import json
from pathlib import Path
import sqlite3
from typing import Iterable


RAW_COVERAGE_ACCEPTED = 0.99
USABLE_COVERAGE_ACCEPTED = 0.99
RAW_COVERAGE_EXCLUSION = 0.95
USABLE_COVERAGE_EXCLUSION = 0.95
MAX_GAPS_EXCLUSION = 24


@dataclass(frozen=True, slots=True)
class V4BaYearEligibilityRow:
    ba_code: str
    year: int
    expected_hours: int
    raw_rows_present: int
    usable_rows_present: int
    raw_coverage_ratio: float
    usable_coverage_ratio: float
    duplicate_local_labels: int
    gap_count: int
    negative_demand_issue_count: int
    peak_demand_mw: float | None
    peak_net_generation_mw: float | None
    peak_net_import_mw: float | None
    status: str
    rationale: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def run_v4_quality_control(database_path: Path, output_dir: Path, *, audit_id: str) -> dict[str, object]:
    """Audit the normalized V4 database and freeze BA-year eligibility outputs."""

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    source_manifest_exists = connection.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='source_manifest'"
    ).fetchone()[0]
    reproducible_created_at = None
    if source_manifest_exists:
        reproducible_created_at = connection.execute("SELECT MAX(retrieved_at) FROM source_manifest").fetchone()[0]
    hourly_rows = connection.execute(
        "SELECT ba_code, interval_end_local, interval_end_utc, demand_mw, net_generation_mw, total_interchange_mw "
        "FROM ba_hourly_balance ORDER BY ba_code, interval_end_utc"
    ).fetchall()
    if not hourly_rows:
        raise ValueError("No V4 hourly balance rows; run normalize-v4 first")

    issue_rows = connection.execute(
        "SELECT ba_code, source_period_label, issue_type, raw_demand_mw, raw_net_generation_mw, raw_total_interchange_mw "
        "FROM ba_hourly_balance_issue ORDER BY ba_code, source_period_label"
    ).fetchall()
    entity_table_exists = connection.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='eia930_entity'"
    ).fetchone()[0]
    entity_counts: dict[str, int] = {}
    aggregate_rows_in_ba_table = 0
    if entity_table_exists:
        entity_counts = {
            str(row["entity_type"]): int(row["entity_count"])
            for row in connection.execute(
                "SELECT entity_type, COUNT(*) AS entity_count FROM eia930_entity GROUP BY entity_type"
            ).fetchall()
        }
        aggregate_rows_in_ba_table = int(
            connection.execute(
                """
                SELECT COUNT(*)
                FROM ba_hourly_balance h
                JOIN eia930_entity e ON e.entity_code = h.ba_code
                WHERE e.entity_type <> 'balancing_authority'
                """
            ).fetchone()[0]
        )
        if aggregate_rows_in_ba_table:
            raise ValueError("EIA regional or US aggregate rows entered ba_hourly_balance")

    good_by_key: dict[tuple[str, int], list[sqlite3.Row]] = defaultdict(list)
    raw_periods: dict[tuple[str, int], set[str]] = defaultdict(set)
    issue_count_by_key: dict[tuple[str, int], int] = defaultdict(int)
    raw_duplicate_count_by_key: dict[tuple[str, int], int] = defaultdict(int)

    for row in hourly_rows:
        local_label = str(row["interval_end_local"])
        year = int(local_label[:4])
        key = (str(row["ba_code"]), year)
        good_by_key[key].append(row)
        if local_label in raw_periods[key]:
            raw_duplicate_count_by_key[key] += 1
        raw_periods[key].add(local_label)

    for row in issue_rows:
        period = str(row["source_period_label"])
        year = int(period[:4])
        key = (str(row["ba_code"]), year)
        if period in raw_periods[key]:
            raw_duplicate_count_by_key[key] += 1
        raw_periods[key].add(period)
        if row["issue_type"] == "negative_demand_mw":
            issue_count_by_key[key] += 1

    eligibility_rows: list[V4BaYearEligibilityRow] = []
    for key in sorted(raw_periods):
        ba_code, year = key
        records = sorted(good_by_key.get(key, []), key=lambda record: record["interval_end_local"])
        expected_hours = _hours_in_year(year)
        usable_rows = len(records)
        raw_rows_present = len(raw_periods[key])
        raw_coverage = raw_rows_present / expected_hours
        usable_coverage = usable_rows / expected_hours
        duplicate_count = raw_duplicate_count_by_key.get(key, 0)
        gap_count = _count_gaps(raw_periods[key], year)
        issue_count = issue_count_by_key.get(key, 0)
        peak_demand = max((float(record["demand_mw"]) for record in records), default=None)
        peak_generation = max((float(record["net_generation_mw"]) for record in records if record["net_generation_mw"] is not None), default=None)
        peak_import = max(
            (
                float(record["demand_mw"]) - float(record["net_generation_mw"])
                for record in records
                if record["net_generation_mw"] is not None
            ),
            default=None,
        )
        status, rationale = _eligibility_decision(
            raw_coverage=raw_coverage,
            usable_coverage=usable_coverage,
            duplicate_count=duplicate_count,
            gap_count=gap_count,
            negative_demand_issue_count=issue_count,
        )
        eligibility_rows.append(
            V4BaYearEligibilityRow(
                ba_code=ba_code,
                year=year,
                expected_hours=expected_hours,
                raw_rows_present=raw_rows_present,
                usable_rows_present=usable_rows,
                raw_coverage_ratio=raw_coverage,
                usable_coverage_ratio=usable_coverage,
                duplicate_local_labels=duplicate_count,
                gap_count=gap_count,
                negative_demand_issue_count=issue_count,
                peak_demand_mw=peak_demand,
                peak_net_generation_mw=peak_generation,
                peak_net_import_mw=peak_import,
                status=status,
                rationale=rationale,
            )
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    eligibility_json_path = output_dir / "v4_ba_year_eligibility.json"
    eligibility_csv_path = output_dir / "v4_ba_year_eligibility.csv"
    report_json_path = output_dir / "v4_quality_control.json"
    report_md_path = output_dir / "v4_quality_control.md"

    eligibility_payload = [row.as_dict() for row in eligibility_rows]
    eligibility_json_path.write_text(json.dumps(eligibility_payload, indent=2) + "\n", encoding="utf-8")
    with eligibility_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(eligibility_payload[0]))
        writer.writeheader()
        writer.writerows(eligibility_payload)

    status_counts = defaultdict(int)
    for row in eligibility_rows:
        status_counts[row.status] += 1

    report = {
        "audit_id": audit_id,
        "database": str(database_path),
        "created_at": reproducible_created_at or f"deterministic-audit:{audit_id}",
        "checks": {
            "ba_count": len({row.ba_code for row in eligibility_rows}),
            "ba_year_rows": len(eligibility_rows),
            "hourly_balance_rows": len(hourly_rows),
            "issue_rows": len(issue_rows),
            "eia930_entity_type_counts": entity_counts,
            "aggregate_rows_in_ba_table": aggregate_rows_in_ba_table,
            "status_counts": dict(status_counts),
            "min_year": min(row.year for row in eligibility_rows),
            "max_year": max(row.year for row in eligibility_rows),
        },
        "thresholds": {
            "accepted_for_historical_screening": {
                "raw_coverage_ratio": RAW_COVERAGE_ACCEPTED,
                "usable_coverage_ratio": USABLE_COVERAGE_ACCEPTED,
                "duplicate_local_labels": 0,
                "gap_count": 0,
                "negative_demand_issue_count": 0,
            },
            "accepted_with_exclusions": {
                "raw_coverage_ratio": RAW_COVERAGE_EXCLUSION,
                "usable_coverage_ratio": USABLE_COVERAGE_EXCLUSION,
                "max_gap_count": MAX_GAPS_EXCLUSION,
                "duplicate_local_labels": 0,
            },
        },
        "eligibility_paths": {
            "json": str(eligibility_json_path),
            "csv": str(eligibility_csv_path),
        },
        "notes": [
            "Negative-demand EIA-930 rows remain preserved separately in ba_hourly_balance_issue and are treated as machine-readable exclusions rather than coerced values.",
            "Coverage and gaps are assessed on source-reported fixed-EST local labels so the audit follows preserved EIA-930 timestamp semantics.",
            "Accepted_for_historical_screening means the BA-year can enter descriptive historical screening only; it is not a reliability or adequacy approval.",
            "EIA-calculated regional and US48 aggregates are classified in eia930_entity and excluded from BA-level arithmetic.",
        ],
    }
    report_json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report_md_path.write_text(_render_markdown_report(report, eligibility_rows), encoding="utf-8")
    connection.close()
    return report


def _hours_in_year(year: int) -> int:
    start = datetime(year, 1, 1)
    end = datetime(year + 1, 1, 1)
    return int((end - start).total_seconds() // 3600)


def _count_gaps(local_labels: Iterable[str], year: int) -> int:
    expected = {
        (datetime(year, 1, 1) + timedelta(hours=offset)).strftime("%Y-%m-%dT%H")
        for offset in range(_hours_in_year(year))
    }
    observed = set()
    for label in local_labels:
        observed.add(str(label)[:13])
    return len(expected - observed)


def _eligibility_decision(
    *,
    raw_coverage: float,
    usable_coverage: float,
    duplicate_count: int,
    gap_count: int,
    negative_demand_issue_count: int,
) -> tuple[str, str]:
    if (
        raw_coverage >= RAW_COVERAGE_ACCEPTED
        and usable_coverage >= USABLE_COVERAGE_ACCEPTED
        and duplicate_count == 0
        and gap_count == 0
        and negative_demand_issue_count == 0
    ):
        return "accepted_for_historical_screening", "Coverage is complete and no machine-readable exclusions were triggered."
    if (
        raw_coverage >= RAW_COVERAGE_EXCLUSION
        and usable_coverage >= USABLE_COVERAGE_EXCLUSION
        and duplicate_count == 0
        and gap_count <= MAX_GAPS_EXCLUSION
    ):
        reasons: list[str] = []
        if negative_demand_issue_count:
            reasons.append(f"{negative_demand_issue_count} negative-demand rows preserved as exclusions")
        if gap_count:
            reasons.append(f"{gap_count} missing local-hour labels")
        if usable_coverage < RAW_COVERAGE_ACCEPTED or raw_coverage < RAW_COVERAGE_ACCEPTED:
            reasons.append("coverage below the accepted-without-exclusions threshold")
        return "accepted_with_exclusions", "; ".join(reasons) or "Minor exclusions were recorded."
    reasons = []
    if raw_coverage < RAW_COVERAGE_EXCLUSION:
        reasons.append("raw coverage below minimum threshold")
    if usable_coverage < USABLE_COVERAGE_EXCLUSION:
        reasons.append("usable coverage below minimum threshold")
    if duplicate_count:
        reasons.append(f"{duplicate_count} duplicate local labels")
    if gap_count > MAX_GAPS_EXCLUSION:
        reasons.append(f"{gap_count} missing local-hour labels")
    return "not_assessable", "; ".join(reasons) or "Quality thresholds were not met."


def _render_markdown_report(report: dict[str, object], eligibility_rows: list[V4BaYearEligibilityRow]) -> str:
    accepted = sum(row.status == "accepted_for_historical_screening" for row in eligibility_rows)
    excluded = sum(row.status == "accepted_with_exclusions" for row in eligibility_rows)
    blocked = sum(row.status == "not_assessable" for row in eligibility_rows)
    lines = [
        "# V4 Historical Quality and BA Boundary Audit",
        "",
        f"Audit id: `{report['audit_id']}`",
        "",
        "## Decision",
        "",
        "This audit classifies BA-years for descriptive historical screening only. It does not authorize any transmission or adequacy claim.",
        "",
        "## Summary",
        "",
        f"- BA count: {report['checks']['ba_count']}",
        f"- BA-year rows: {report['checks']['ba_year_rows']}",
        f"- Hourly balance rows: {report['checks']['hourly_balance_rows']:,}",
        f"- Issue rows: {report['checks']['issue_rows']:,}",
        f"- Accepted for historical screening: {accepted}",
        f"- Accepted with exclusions: {excluded}",
        f"- Not assessable: {blocked}",
        "",
        "## Notes",
        "",
    ]
    lines.extend(f"- {note}" for note in report["notes"])
    return "\n".join(lines) + "\n"
