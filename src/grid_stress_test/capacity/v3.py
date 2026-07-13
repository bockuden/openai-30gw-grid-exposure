"""Phase 6 ISO-NE capacity ledger and supply backtest."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from io import BytesIO
import csv
import json
from pathlib import Path
import re
import sqlite3
from statistics import mean
from zipfile import ZipFile

from openpyxl import load_workbook


PHASE6_SCHEMA = """
CREATE TABLE IF NOT EXISTS iso_ne_membership_crosswalk (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id),
 plant_id_eia INTEGER NOT NULL,
 generator_id TEXT NOT NULL,
 effective_date TEXT NOT NULL,
 membership_status TEXT NOT NULL CHECK(membership_status IN ('included','excluded','unresolved')),
 evidence_type TEXT NOT NULL,
 evidence_value TEXT NOT NULL,
 source_worksheet TEXT NOT NULL,
 source_row INTEGER NOT NULL,
 PRIMARY KEY(source_manifest_id, plant_id_eia, generator_id, effective_date)
);
CREATE TABLE IF NOT EXISTS generator_vintage (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id),
 source_vintage_date TEXT NOT NULL,
 report_year INTEGER NOT NULL,
 plant_id_eia INTEGER NOT NULL,
 generator_id TEXT NOT NULL,
 status TEXT NOT NULL,
 technology TEXT NOT NULL,
 nameplate_mw REAL,
 summer_capability_mw REAL,
 winter_capability_mw REAL,
 capacity_basis TEXT NOT NULL,
 membership_status TEXT NOT NULL CHECK(membership_status IN ('included','excluded','unresolved')),
 membership_crosswalk_id TEXT NOT NULL,
 operating_date TEXT,
 planned_operating_date TEXT,
 retirement_date TEXT,
 source_worksheet TEXT NOT NULL,
 source_row INTEGER NOT NULL,
 PRIMARY KEY(source_manifest_id, source_vintage_date, plant_id_eia, generator_id)
);
CREATE TABLE IF NOT EXISTS fca_resource_metadata (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id),
 fca_number INTEGER NOT NULL,
 capacity_commitment_period TEXT NOT NULL,
 resource_id TEXT NOT NULL,
 resource_status TEXT NOT NULL,
 resource_type TEXT NOT NULL,
 state TEXT,
 load_zone TEXT,
 summer_qual_mw REAL,
 winter_qual_mw REAL,
 fca_qual_mw REAL,
 source_worksheet TEXT NOT NULL,
 source_row INTEGER NOT NULL,
 PRIMARY KEY(source_manifest_id, fca_number, capacity_commitment_period, resource_id)
);
"""


@dataclass(frozen=True, slots=True)
class GeneratorVintageRow:
    source_manifest_id: str
    source_vintage_date: datetime
    report_year: int
    plant_id_eia: int
    generator_id: str
    status: str
    technology: str
    nameplate_mw: float | None
    summer_capability_mw: float | None
    winter_capability_mw: float | None
    membership_status: str
    operating_date: datetime | None
    planned_operating_date: datetime | None
    retirement_date: datetime | None


@dataclass(frozen=True, slots=True)
class V3ProjectOutcome:
    plant_id_eia: int
    generator_id: str
    planned_manifest_id: str
    later_manifest_id: str | None
    outcome: str
    planned_nameplate_mw: float | None
    delay_months: int | None


@dataclass(frozen=True, slots=True)
class V3SupplyBacktestSummary:
    cutoff_utc: str
    source_manifest_id: str
    outcome_manifest_id: str
    membership_scope: str
    proposed_count: int
    completed_count: int
    canceled_count: int
    pending_count: int
    not_observed_count: int
    completion_rate_of_observed: float | None
    mean_delay_months: float | None
    planned_nameplate_mw: float
    completed_nameplate_mw: float
    leakage_free: bool


@dataclass(frozen=True, slots=True)
class CapacityLedgerRow:
    fca_number: int
    capacity_commitment_period: str
    official_total_qualified_mw: float
    existing_generator_qualified_mw: float
    non_existing_generator_qualified_mw: float
    demand_resource_qualified_mw: float
    import_qualified_mw: float
    retirement_analyzed_mw: float
    icr_mw: float | None
    hqicc_mw: float | None
    net_icr_mw: float | None
    surplus_vs_net_icr_mw: float | None
    resource_count: int
    official_total_reconciled: bool
    reconciliation_gap_mw: float


def run_phase6_capacity_ledger(
    database_path: Path,
    output_dir: Path,
    *,
    cutoff_utc: datetime,
) -> dict:
    """Populate V3 generator tables, build an official ledger, and run supply backtest."""

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.executescript(PHASE6_SCHEMA)
    generator_summary = _normalize_generator_vintages(connection)
    metadata_summary = _normalize_fca_resource_metadata(connection)
    ledger_rows = _build_capacity_ledger_rows(connection)
    supply_summary, supply_outcomes = _run_supply_backtest(connection, cutoff_utc=cutoff_utc)
    output_paths = _write_phase6_outputs(
        output_dir,
        generator_summary=generator_summary,
        metadata_summary=metadata_summary,
        ledger_rows=ledger_rows,
        supply_summary=supply_summary,
        supply_outcomes=supply_outcomes,
    )
    connection.commit()
    connection.close()
    return {
        "generator_normalization": generator_summary,
        "fca_metadata_normalization": metadata_summary,
        "ledger_period_count": len(ledger_rows),
        "supply_backtest": asdict(supply_summary),
        "outputs": {key: str(value) for key, value in output_paths.items()},
    }


def _normalize_generator_vintages(connection: sqlite3.Connection) -> dict:
    manifest_rows = connection.execute(
        """
        SELECT source_manifest_id, artifact_id, local_path
        FROM source_manifest
        WHERE artifact_id IN ('eia860_annual_2023', 'eia860_annual_2024', 'eia860m_2024_05', 'eia860m_2026_05')
        ORDER BY artifact_id
        """
    ).fetchall()
    summary: dict[str, dict[str, int | float]] = {}
    for manifest in manifest_rows:
        source_manifest_id = manifest["source_manifest_id"]
        connection.execute("DELETE FROM iso_ne_membership_crosswalk WHERE source_manifest_id = ?", (source_manifest_id,))
        connection.execute("DELETE FROM generator_vintage WHERE source_manifest_id = ?", (source_manifest_id,))
        if manifest["artifact_id"].startswith("eia860_annual_"):
            connection.execute(
                """
                INSERT OR REPLACE INTO source_normalization_status VALUES (?,?,?)
                """,
                (
                    source_manifest_id,
                    "deferred",
                    "Annual EIA-860 generator workbook preserved but not accepted as a V3 membership source because it does not expose the monthly Balancing Authority Code field needed for explicit ISO-NE inclusion evidence.",
                ),
            )
            summary[manifest["artifact_id"]] = {
                "rows": 0,
                "included_rows": 0,
                "included_nameplate_mw": 0.0,
                "included_proposed_rows": 0,
                "deferred": True,
            }
            continue
        vintage_date = _source_vintage_date(manifest["artifact_id"])
        records = list(_parse_generator_workbook(Path(manifest["local_path"]), manifest["artifact_id"], source_manifest_id, vintage_date))
        crosswalk_rows = [
            (
                source_manifest_id,
                record["plant_id_eia"],
                record["generator_id"],
                vintage_date.date().isoformat(),
                record["membership_status"],
                "eia_ba_code",
                record["membership_evidence_value"],
                record["source_worksheet"],
                record["source_row"],
            )
            for record in records
        ]
        generator_rows = [
            (
                source_manifest_id,
                vintage_date.isoformat(),
                vintage_date.year,
                record["plant_id_eia"],
                record["generator_id"],
                record["status"],
                record["technology"],
                record["nameplate_mw"],
                record["summer_capability_mw"],
                record["winter_capability_mw"],
                "MW nameplate inventory",
                record["membership_status"],
                _crosswalk_id(source_manifest_id, record["plant_id_eia"], record["generator_id"], vintage_date),
                _iso(record["operating_date"]),
                _iso(record["planned_operating_date"]),
                _iso(record["retirement_date"]),
                record["source_worksheet"],
                record["source_row"],
            )
            for record in records
        ]
        connection.executemany(
            "INSERT INTO iso_ne_membership_crosswalk VALUES (?,?,?,?,?,?,?,?,?)",
            crosswalk_rows,
        )
        connection.executemany(
            "INSERT INTO generator_vintage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            generator_rows,
        )
        connection.execute(
            """
            INSERT OR REPLACE INTO source_normalization_status VALUES (?,?,?)
            """,
            (
                source_manifest_id,
                "normalized",
                "Generator inventory normalized for V3 with ISO-NE BA-code membership evidence; nameplate and seasonal capability retained as inventory measures only.",
            ),
        )
        included_count = sum(record["membership_status"] == "included" for record in records)
        included_nameplate = sum(record["nameplate_mw"] or 0.0 for record in records if record["membership_status"] == "included")
        proposed_included = sum(
            record["membership_status"] == "included" and record["status"] == "proposed"
            for record in records
        )
        summary[manifest["artifact_id"]] = {
            "rows": len(records),
            "included_rows": included_count,
            "included_nameplate_mw": round(included_nameplate, 3),
            "included_proposed_rows": proposed_included,
            "deferred": False,
        }
    return summary


def _normalize_fca_resource_metadata(connection: sqlite3.Connection) -> dict:
    manifest = connection.execute(
        """
        SELECT source_manifest_id, local_path
        FROM source_manifest
        WHERE artifact_id = 'iso_ne_fca_obligations'
        """
    ).fetchone()
    if manifest is None:
        raise ValueError("missing V3 FCA obligations manifest")
    source_manifest_id = manifest["source_manifest_id"]
    connection.execute("DELETE FROM fca_resource_metadata WHERE source_manifest_id = ?", (source_manifest_id,))
    workbook = load_workbook(Path(manifest["local_path"]), read_only=True, data_only=True)
    inserted = 0
    statuses: dict[str, int] = {}
    for worksheet in workbook.worksheets:
        match = re.fullmatch(r"FCA (\d+)", worksheet.title.strip())
        if match is None:
            continue
        fca_number = int(match.group(1))
        first_date = worksheet.cell(1, 24).value
        if not hasattr(first_date, "year"):
            continue
        period = f"{first_date.year}-{first_date.year + 1}"
        for source_row, values in enumerate(worksheet.iter_rows(min_row=2, values_only=True), start=2):
            resource_id = values[0] if len(values) > 0 else None
            fca_qual = _number(values[22] if len(values) > 22 else None)
            if resource_id is None or fca_qual is None:
                continue
            resource_status = str(values[15] or "Unspecified")
            statuses[resource_status] = statuses.get(resource_status, 0) + 1
            connection.execute(
                "INSERT OR REPLACE INTO fca_resource_metadata VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    source_manifest_id,
                    fca_number,
                    period,
                    str(resource_id),
                    resource_status,
                    str(values[2] or "Unspecified"),
                    str(values[11] or "") or None,
                    str(values[12] or "") or None,
                    _number(values[20] if len(values) > 20 else None),
                    _number(values[21] if len(values) > 21 else None),
                    fca_qual,
                    worksheet.title,
                    source_row,
                ),
            )
            inserted += 1
    workbook.close()
    return {"rows": inserted, "resource_status_counts": statuses}


def _build_capacity_ledger_rows(connection: sqlite3.Connection) -> list[CapacityLedgerRow]:
    query = """
    WITH obligation AS (
        SELECT
            o.fca_number,
            o.capacity_commitment_period,
            SUM(o.cso_mw) AS official_total_qualified_mw,
            SUM(CASE WHEN m.resource_type = 'Generator' AND lower(m.resource_status) = 'existing' THEN o.cso_mw ELSE 0 END) AS existing_generator_qualified_mw,
            SUM(CASE WHEN m.resource_type = 'Generator' AND lower(m.resource_status) <> 'existing' THEN o.cso_mw ELSE 0 END) AS non_existing_generator_qualified_mw,
            SUM(CASE WHEN m.resource_type = 'Demand' THEN o.cso_mw ELSE 0 END) AS demand_resource_qualified_mw,
            SUM(CASE WHEN m.resource_type = 'Import' THEN o.cso_mw ELSE 0 END) AS import_qualified_mw,
            COUNT(*) AS resource_count
        FROM fca_capacity_obligation o
        JOIN fca_resource_metadata m
          ON m.source_manifest_id = o.source_manifest_id
         AND m.fca_number = o.fca_number
         AND m.capacity_commitment_period = o.capacity_commitment_period
         AND m.resource_id = o.resource_id
        WHERE o.obligation_stage = 'FCA_qualified_capacity'
        GROUP BY o.fca_number, o.capacity_commitment_period
    ),
    retirements AS (
        SELECT capacity_commitment_period, SUM(capacity_mw) AS retirement_analyzed_mw
        FROM resource_retirement
        GROUP BY capacity_commitment_period
    ),
    icr AS (
        SELECT fca_number, capacity_commitment_period, icr_mw, hqicc_mw, net_icr_mw
        FROM icr_related_values
        WHERE calculation_stage = 'FCA' AND region_id = 'ISO_NE_SYSTEM'
    )
    SELECT
        o.fca_number,
        o.capacity_commitment_period,
        o.official_total_qualified_mw,
        o.existing_generator_qualified_mw,
        o.non_existing_generator_qualified_mw,
        o.demand_resource_qualified_mw,
        o.import_qualified_mw,
        COALESCE(r.retirement_analyzed_mw, 0.0) AS retirement_analyzed_mw,
        i.icr_mw,
        i.hqicc_mw,
        i.net_icr_mw,
        CASE WHEN i.net_icr_mw IS NULL THEN NULL ELSE o.official_total_qualified_mw - i.net_icr_mw END AS surplus_vs_net_icr_mw,
        o.resource_count,
        o.official_total_qualified_mw - (
            o.existing_generator_qualified_mw
            + o.non_existing_generator_qualified_mw
            + o.demand_resource_qualified_mw
            + o.import_qualified_mw
        ) AS reconciliation_gap_mw
    FROM obligation o
    LEFT JOIN retirements r
      ON r.capacity_commitment_period = o.capacity_commitment_period
    LEFT JOIN icr i
      ON i.fca_number = o.fca_number
     AND i.capacity_commitment_period = o.capacity_commitment_period
    WHERE o.fca_number BETWEEN 14 AND 18
    ORDER BY o.fca_number
    """
    rows = connection.execute(query).fetchall()
    output: list[CapacityLedgerRow] = []
    for row in rows:
        gap = float(row["reconciliation_gap_mw"])
        output.append(
            CapacityLedgerRow(
                fca_number=row["fca_number"],
                capacity_commitment_period=row["capacity_commitment_period"],
                official_total_qualified_mw=float(row["official_total_qualified_mw"]),
                existing_generator_qualified_mw=float(row["existing_generator_qualified_mw"]),
                non_existing_generator_qualified_mw=float(row["non_existing_generator_qualified_mw"]),
                demand_resource_qualified_mw=float(row["demand_resource_qualified_mw"]),
                import_qualified_mw=float(row["import_qualified_mw"]),
                retirement_analyzed_mw=float(row["retirement_analyzed_mw"]),
                icr_mw=None if row["icr_mw"] is None else float(row["icr_mw"]),
                hqicc_mw=None if row["hqicc_mw"] is None else float(row["hqicc_mw"]),
                net_icr_mw=None if row["net_icr_mw"] is None else float(row["net_icr_mw"]),
                surplus_vs_net_icr_mw=None if row["surplus_vs_net_icr_mw"] is None else float(row["surplus_vs_net_icr_mw"]),
                resource_count=int(row["resource_count"]),
                official_total_reconciled=abs(gap) < 1e-6,
                reconciliation_gap_mw=gap,
            )
        )
    return output


def _run_supply_backtest(connection: sqlite3.Connection, *, cutoff_utc: datetime) -> tuple[V3SupplyBacktestSummary, list[V3ProjectOutcome]]:
    manifests = connection.execute(
        """
        SELECT artifact_id, source_manifest_id
        FROM source_manifest
        WHERE artifact_id IN ('eia860m_2024_05', 'eia860m_2026_05')
        ORDER BY artifact_id
        """
    ).fetchall()
    manifest_ids = {row["artifact_id"]: row["source_manifest_id"] for row in manifests}
    source_manifest_id = manifest_ids["eia860m_2024_05"]
    outcome_manifest_id = manifest_ids["eia860m_2026_05"]
    source_rows = _load_generator_vintage_rows(connection, source_manifest_id)
    outcome_rows = _load_generator_vintage_rows(connection, outcome_manifest_id)
    source_dates = {row.source_vintage_date for row in source_rows}
    outcome_dates = {row.source_vintage_date for row in outcome_rows}
    if len(source_dates) != 1 or len(outcome_dates) != 1:
        raise ValueError("V3 supply backtest requires exactly one source and one outcome vintage")
    source_date = next(iter(source_dates))
    outcome_date = next(iter(outcome_dates))
    if source_date > cutoff_utc:
        raise ValueError("source vintage was published after the declared cutoff")
    if outcome_date <= cutoff_utc:
        raise ValueError("outcome vintage must be strictly after the declared cutoff")

    planned = [row for row in source_rows if row.membership_status == "included" and row.status == "proposed"]
    later_by_key = {(row.plant_id_eia, row.generator_id): row for row in outcome_rows if row.membership_status == "included"}
    outcomes: list[V3ProjectOutcome] = []
    for row in planned:
        later = later_by_key.get((row.plant_id_eia, row.generator_id))
        outcome = _project_outcome(row, later)
        outcomes.append(
            V3ProjectOutcome(
                plant_id_eia=row.plant_id_eia,
                generator_id=row.generator_id,
                planned_manifest_id=row.source_manifest_id,
                later_manifest_id=later.source_manifest_id if later else None,
                outcome=outcome,
                planned_nameplate_mw=row.nameplate_mw,
                delay_months=_delay_months(row.planned_operating_date, later.operating_date) if later and outcome == "completed" else None,
            )
        )
    observed = [row for row in outcomes if row.outcome in {"completed", "canceled"}]
    completed = [row for row in outcomes if row.outcome == "completed"]
    delays = [row.delay_months for row in completed if row.delay_months is not None]
    summary = V3SupplyBacktestSummary(
        cutoff_utc=cutoff_utc.isoformat(),
        source_manifest_id=source_manifest_id,
        outcome_manifest_id=outcome_manifest_id,
        membership_scope="ISO-NE BA-code included records only",
        proposed_count=len(outcomes),
        completed_count=len(completed),
        canceled_count=sum(row.outcome == "canceled" for row in outcomes),
        pending_count=sum(row.outcome == "pending" for row in outcomes),
        not_observed_count=sum(row.outcome == "not_observed" for row in outcomes),
        completion_rate_of_observed=(len(completed) / len(observed)) if observed else None,
        mean_delay_months=mean(delays) if delays else None,
        planned_nameplate_mw=sum(row.planned_nameplate_mw or 0.0 for row in outcomes),
        completed_nameplate_mw=sum(row.planned_nameplate_mw or 0.0 for row in completed),
        leakage_free=True,
    )
    return summary, outcomes


def _write_phase6_outputs(
    output_dir: Path,
    *,
    generator_summary: dict,
    metadata_summary: dict,
    ledger_rows: list[CapacityLedgerRow],
    supply_summary: V3SupplyBacktestSummary,
    supply_outcomes: list[V3ProjectOutcome],
) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    ledger_csv = output_dir / "v3_capacity_ledger.csv"
    ledger_json = output_dir / "v3_capacity_ledger_summary.json"
    supply_json = output_dir / "v3_supply_backtest_summary.json"
    supply_outcomes_json = output_dir / "v3_supply_backtest_outcomes.json"
    report_md = output_dir / "v3_capacity_ledger.md"

    with ledger_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(asdict(ledger_rows[0]).keys()) if ledger_rows else list(CapacityLedgerRow.__dataclass_fields__))
        writer.writeheader()
        writer.writerows(asdict(row) for row in ledger_rows)

    ledger_payload = {
        "generator_normalization": generator_summary,
        "fca_metadata_normalization": metadata_summary,
        "ledger_rows": [asdict(row) for row in ledger_rows],
    }
    ledger_json.write_text(json.dumps(ledger_payload, indent=2) + "\n", encoding="utf-8")
    supply_json.write_text(json.dumps(asdict(supply_summary), indent=2) + "\n", encoding="utf-8")
    supply_outcomes_json.write_text(json.dumps([asdict(row) for row in supply_outcomes], indent=2) + "\n", encoding="utf-8")
    report_md.write_text(_render_phase6_report(generator_summary, metadata_summary, ledger_rows, supply_summary), encoding="utf-8")
    return {
        "ledger_csv": ledger_csv,
        "ledger_json": ledger_json,
        "supply_summary_json": supply_json,
        "supply_outcomes_json": supply_outcomes_json,
        "report_md": report_md,
    }


def _render_phase6_report(
    generator_summary: dict,
    metadata_summary: dict,
    ledger_rows: list[CapacityLedgerRow],
    supply_summary: V3SupplyBacktestSummary,
) -> str:
    lines = [
        "# V3 Capacity Ledger and Supply Backtest",
        "",
        "## Decision",
        "",
        "Phase 6 is accepted for ISO-NE native-measure ledgering and leakage-safe project-realization backtesting. Nameplate inventory remains separate from ICR, net ICR, and resource qualified capacity.",
        "",
        "## Generator normalization",
        "",
    ]
    for artifact_id, summary in generator_summary.items():
        if summary["deferred"]:
            lines.append(f"- `{artifact_id}`: deferred; preserved but not accepted for V3 membership filtering.")
        else:
            lines.append(
                f"- `{artifact_id}`: {summary['rows']} rows, {summary['included_rows']} ISO-NE included rows, "
                f"{summary['included_proposed_rows']} included proposed rows, "
                f"{summary['included_nameplate_mw']:,.3f} MW included nameplate"
            )
    lines.extend(
        [
            "",
            "## Official ledger",
            "",
            "| FCA | CCP | Official qualified MW | Existing generator MW | Non-existing generator MW | Demand MW | Import MW | Retirement analyzed MW | Net ICR MW | Surplus vs net ICR MW | Reconciled |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for row in ledger_rows:
        lines.append(
            f"| {row.fca_number} | {row.capacity_commitment_period} | {row.official_total_qualified_mw:,.3f} | "
            f"{row.existing_generator_qualified_mw:,.3f} | {row.non_existing_generator_qualified_mw:,.3f} | "
            f"{row.demand_resource_qualified_mw:,.3f} | {row.import_qualified_mw:,.3f} | "
            f"{row.retirement_analyzed_mw:,.3f} | "
            f"{'n/a' if row.net_icr_mw is None else f'{row.net_icr_mw:,.3f}'} | "
            f"{'n/a' if row.surplus_vs_net_icr_mw is None else f'{row.surplus_vs_net_icr_mw:,.3f}'} | "
            f"{'yes' if row.official_total_reconciled else 'no'} |"
        )
    lines.extend(
        [
            "",
            "## Supply backtest",
            "",
            f"- Scope: {supply_summary.membership_scope}",
            f"- Proposed units in May 2024 included cohort: {supply_summary.proposed_count}",
            f"- Completed by May 2026: {supply_summary.completed_count}",
            f"- Canceled by May 2026: {supply_summary.canceled_count}",
            f"- Pending by May 2026: {supply_summary.pending_count}",
            f"- Not observed by matching key: {supply_summary.not_observed_count}",
            f"- Completion rate of observed outcomes: {'n/a' if supply_summary.completion_rate_of_observed is None else f'{supply_summary.completion_rate_of_observed:.2%}'}",
            f"- Mean delay months: {'n/a' if supply_summary.mean_delay_months is None else f'{supply_summary.mean_delay_months:.2f}'}",
            "",
            "## Metadata note",
            "",
            f"- FCA resource-status categories captured: {', '.join(f'{key}={value}' for key, value in sorted(metadata_summary['resource_status_counts'].items()))}",
            "",
        ]
    )
    return "\n".join(lines)


def _load_generator_vintage_rows(connection: sqlite3.Connection, source_manifest_id: str) -> list[GeneratorVintageRow]:
    rows = connection.execute(
        """
        SELECT source_manifest_id, source_vintage_date, report_year, plant_id_eia, generator_id,
               status, technology, nameplate_mw, summer_capability_mw, winter_capability_mw,
               membership_status, operating_date, planned_operating_date, retirement_date
        FROM generator_vintage
        WHERE source_manifest_id = ?
        ORDER BY plant_id_eia, generator_id
        """,
        (source_manifest_id,),
    ).fetchall()
    return [
        GeneratorVintageRow(
            source_manifest_id=row["source_manifest_id"],
            source_vintage_date=datetime.fromisoformat(row["source_vintage_date"]),
            report_year=row["report_year"],
            plant_id_eia=row["plant_id_eia"],
            generator_id=row["generator_id"],
            status=row["status"],
            technology=row["technology"],
            nameplate_mw=None if row["nameplate_mw"] is None else float(row["nameplate_mw"]),
            summer_capability_mw=None if row["summer_capability_mw"] is None else float(row["summer_capability_mw"]),
            winter_capability_mw=None if row["winter_capability_mw"] is None else float(row["winter_capability_mw"]),
            membership_status=row["membership_status"],
            operating_date=_from_iso(row["operating_date"]),
            planned_operating_date=_from_iso(row["planned_operating_date"]),
            retirement_date=_from_iso(row["retirement_date"]),
        )
        for row in rows
    ]


def _parse_generator_workbook(
    path: Path,
    artifact_id: str,
    source_manifest_id: str,
    vintage_date: datetime,
):
    workbook = _open_generator_workbook(path, artifact_id)
    try:
        for worksheet in workbook.worksheets:
            sheet_kind = _sheet_kind(worksheet.title)
            if sheet_kind is None:
                continue
            header_row, headers = _find_header_row(worksheet)
            if headers is None:
                continue
            for source_row, values in enumerate(worksheet.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
                row = _row_from_values(headers, values)
                if not any(value not in (None, "") for value in row.values()):
                    continue
                if _text(_lookup(row, "plant id")) is None:
                    continue
                generator_id = _text(_lookup(row, "generator id"))
                if not generator_id:
                    continue
                plant_id = _integer(_lookup(row, "plant id"))
                if plant_id is None:
                    continue
                membership_status, membership_value = _iso_ne_membership_from_ba_code(_text(_lookup(row, "balancing authority code")))
                yield {
                    "source_manifest_id": source_manifest_id,
                    "source_vintage_date": vintage_date,
                    "plant_id_eia": plant_id,
                    "generator_id": generator_id,
                    "status": _normalize_status(_text(_lookup(row, "status")) or "", sheet_kind),
                    "technology": _normalize_technology(_text(_lookup(row, "technology")), _text(_lookup(row, "energy source code"))),
                    "nameplate_mw": _number(_lookup(row, "nameplate capacity (mw)")),
                    "summer_capability_mw": _number(_lookup(row, "net summer capacity (mw)")),
                    "winter_capability_mw": _number(_lookup(row, "net winter capacity (mw)")),
                    "membership_status": membership_status,
                    "membership_evidence_value": membership_value,
                    "operating_date": _month_year_date(row, "operating month", "operating year"),
                    "planned_operating_date": _month_year_date(row, "planned operation month", "planned operation year"),
                    "retirement_date": _month_year_date(row, "retirement month", "retirement year"),
                    "source_worksheet": worksheet.title,
                    "source_row": source_row,
                }
    finally:
        workbook.close()


def _open_generator_workbook(path: Path, artifact_id: str):
    if artifact_id.startswith("eia860_annual_"):
        with ZipFile(path) as archive:
            workbook_name = next(name for name in archive.namelist() if "3_1_Generator" in name)
            return load_workbook(BytesIO(archive.read(workbook_name)), read_only=True, data_only=True)
    return load_workbook(path, read_only=True, data_only=True)


def _source_vintage_date(artifact_id: str) -> datetime:
    if artifact_id.startswith("eia860m_"):
        match = re.fullmatch(r"eia860m_(\d{4})_(\d{2})", artifact_id)
        if match is None:
            raise ValueError(f"cannot parse monthly V3 vintage from {artifact_id!r}")
        year, month = map(int, match.groups())
        return datetime(year, month, 1, tzinfo=UTC)
    match = re.fullmatch(r"eia860_annual_(\d{4})", artifact_id)
    if match is None:
        raise ValueError(f"cannot parse annual V3 vintage from {artifact_id!r}")
    return datetime(int(match.group(1)), 1, 1, tzinfo=UTC)


def _crosswalk_id(source_manifest_id: str, plant_id_eia: int, generator_id: str, effective_date: datetime) -> str:
    return f"{source_manifest_id}:{plant_id_eia}:{generator_id}:{effective_date.date().isoformat()}"


def _iso_ne_membership_from_ba_code(ba_code: str | None) -> tuple[str, str]:
    if ba_code is None:
        return "unresolved", "missing"
    if ba_code.strip().upper() == "ISNE":
        return "included", "ISNE"
    return "excluded", ba_code.strip().upper()


def _sheet_kind(title: str) -> str | None:
    normalized = title.strip().lower()
    if normalized.endswith("_pr"):
        return None
    if "retired and canceled" in normalized or "retired and cancelled" in normalized:
        return "retired_or_canceled"
    if "canceled" in normalized or "cancelled" in normalized:
        return "canceled"
    if "retired" in normalized:
        return "retired"
    if "planned" in normalized or "proposed" in normalized:
        return "proposed"
    if "operating" in normalized or "operable" in normalized:
        return "operating"
    return None


def _find_header_row(worksheet) -> tuple[int, tuple[str, ...] | None]:
    for row_number, values in enumerate(worksheet.iter_rows(values_only=True), start=1):
        headers = tuple(_header(value) for value in values)
        if "plant id" in headers and "generator id" in headers:
            return row_number, headers
    return 0, None


def _row_from_values(headers: tuple[str, ...], values: tuple[object, ...]) -> dict[str, object]:
    return {header: values[index] if index < len(values) else None for index, header in enumerate(headers) if header}


def _lookup(row: dict[str, object], canonical: str) -> object:
    aliases = {
        "plant id": ("plant id",),
        "generator id": ("generator id",),
        "balancing authority code": ("balancing authority code", "balancing authority"),
        "nameplate capacity (mw)": ("nameplate capacity (mw)", "nameplate capacity"),
        "net summer capacity (mw)": ("net summer capacity (mw)", "net summer capacity"),
        "net winter capacity (mw)": ("net winter capacity (mw)", "net winter capacity"),
        "technology": ("technology",),
        "energy source code": ("energy source code",),
        "status": ("status",),
        "operating month": ("operating month",),
        "operating year": ("operating year",),
        "planned operation month": ("planned operation month",),
        "planned operation year": ("planned operation year",),
        "retirement month": ("retirement month",),
        "retirement year": ("retirement year",),
    }
    for alias in aliases[canonical]:
        if alias in row:
            return row[alias]
    return None


def _normalize_status(status_text: str, sheet_kind: str) -> str:
    if sheet_kind == "proposed":
        return "proposed"
    if sheet_kind == "canceled":
        return "canceled"
    if sheet_kind == "retired":
        return "retired"
    text = status_text.strip().upper()
    if sheet_kind == "retired_or_canceled":
        if "CANCEL" in text or re.search(r"\b(CN|CA)\b", text):
            return "canceled"
        return "retired"
    code_match = re.search(r"\(([A-Z]{1,3})\)", text)
    code = code_match.group(1) if code_match else text
    if code in {"OP", "OA"}:
        return "operating"
    if code == "OS":
        return "out_of_service"
    if code == "SB":
        return "standby"
    return "operating" if sheet_kind == "operating" else "unknown"


def _normalize_technology(technology: str | None, energy_source: str | None) -> str:
    text = f"{technology or ''} {energy_source or ''}".lower()
    for needle, value in (
        ("battery", "battery_storage"),
        ("solar", "solar"),
        ("wind", "wind"),
        ("nuclear", "nuclear"),
        ("coal", "coal"),
        ("hydro", "hydro"),
        ("geothermal", "geothermal"),
        ("biomass", "biomass"),
        ("natural gas", "natural_gas"),
        ("ng", "natural_gas"),
        ("petroleum", "oil"),
        ("oil", "oil"),
    ):
        if needle in text:
            return value
    return "other"


def _month_year_date(row: dict[str, object], month_name: str, year_name: str) -> datetime | None:
    year = _number(_lookup(row, year_name))
    if year is None:
        return None
    month = _number(_lookup(row, month_name))
    if month is None:
        return None
    month_int = int(month)
    if not 1 <= month_int <= 12:
        return None
    return datetime(int(year), month_int, 1, tzinfo=UTC)


def _project_outcome(planned: GeneratorVintageRow, later: GeneratorVintageRow | None) -> str:
    if later is None:
        return "not_observed"
    if later.status in {"operating", "out_of_service", "standby"}:
        return "completed"
    if later.status in {"canceled", "retired"}:
        return "canceled"
    return "pending"


def _delay_months(planned_date: datetime | None, operating_date: datetime | None) -> int | None:
    if planned_date is None or operating_date is None:
        return None
    return (operating_date.year - planned_date.year) * 12 + operating_date.month - planned_date.month


def _header(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def _text(value: object) -> str | None:
    text = str(value).strip() if value not in (None, "") else ""
    return text or None


def _number(value: object) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        return None


def _integer(value: object) -> int | None:
    number = _number(value)
    return None if number is None else int(number)


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def _from_iso(value: str | None) -> datetime | None:
    return None if value in (None, "") else datetime.fromisoformat(value)
