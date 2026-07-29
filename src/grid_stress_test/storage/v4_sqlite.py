"""Offline, lineage-preserving normalization for the frozen V4 snapshot.

Phase 3 consumes the immutable V4 snapshot only. It creates a separate SQLite
database for BA-level historical operations, generator vintages, company-target
evidence, and artifact-level normalization status without making any network
requests.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterable, Mapping

from openpyxl import load_workbook

from grid_stress_test.contracts.v4 import (
    BaHourlyBalance,
    CompanyCapacityTarget,
    GeneratorVintage,
    validate_v4_snapshot_index,
)
from grid_stress_test.ingestion.eia860 import (
    _find_header_row,
    _header,
    _lookup,
    _month_year_date,
    _normalize_status,
    _normalize_technology,
    _number,
    _row_from_values,
    _text,
    Eia860NormalizationError,
)


EIA930_REPORTED_TZ = timezone(timedelta(hours=-5), name="EST")
TARGET_TEXT_RE = re.compile(r"(\d+)\s*GW", re.IGNORECASE)
DATE_TEXT_RE = re.compile(r"\b([A-Z][a-z]+ \d{1,2}, \d{4})\b")

# EIA publishes BA observations, 13 calculated regional aggregates, and the
# Lower-48 aggregate through the same region-data route.  The region codes are
# documented on the EIA Hourly Electric Grid Monitor "Data aggregations" page.
# They must never enter BA-level arithmetic because doing so double-counts the
# underlying BA observations.
EIA930_REGION_CODES = frozenset(
    {"CAL", "CAR", "CENT", "FLA", "MIDA", "MIDW", "NE", "NW", "NY", "SE", "SW", "TEN", "TEX"}
)
EIA930_US_AGGREGATE_CODES = frozenset({"US48"})
EIA930_ENTITY_CLASSIFICATION_SOURCE = "https://www.eia.gov/electricity/gridmonitor/about"

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE source_manifest (
 source_manifest_id TEXT PRIMARY KEY, snapshot_id TEXT NOT NULL, artifact_id TEXT NOT NULL,
 member_id TEXT NOT NULL, local_path TEXT NOT NULL, sha256 TEXT NOT NULL, registered_url TEXT,
 final_url TEXT, retrieved_at TEXT, media_type TEXT, format TEXT, scope TEXT, period TEXT, units_json TEXT,
 availability TEXT NOT NULL, requirement TEXT NOT NULL
);
CREATE TABLE snapshot_artifact_status (
 snapshot_id TEXT NOT NULL, artifact_id TEXT NOT NULL, requirement TEXT NOT NULL,
 availability TEXT NOT NULL, member_count INTEGER NOT NULL, PRIMARY KEY(snapshot_id, artifact_id)
);
CREATE TABLE source_normalization_status (
 source_manifest_id TEXT PRIMARY KEY REFERENCES source_manifest(source_manifest_id),
 status TEXT NOT NULL CHECK(status IN ('normalized','deferred')), reason TEXT NOT NULL
);
CREATE TABLE eia930_entity (
 entity_code TEXT PRIMARY KEY, entity_name TEXT NOT NULL,
 entity_type TEXT NOT NULL CHECK(entity_type IN ('balancing_authority','region_aggregate','us_aggregate')),
 classification_source_url TEXT NOT NULL
);
CREATE TABLE ba_hourly_balance (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), ba_code TEXT NOT NULL,
 interval_end_local TEXT NOT NULL, interval_end_utc TEXT NOT NULL, reporting_timezone TEXT NOT NULL,
 demand_mw REAL NOT NULL, net_generation_mw REAL, total_interchange_mw REAL,
 source_revision TEXT NOT NULL, source_period_label TEXT NOT NULL, source_row_count INTEGER NOT NULL,
 PRIMARY KEY(source_manifest_id, ba_code, interval_end_utc)
);
CREATE INDEX idx_ba_hourly_balance_ba_utc ON ba_hourly_balance(ba_code, interval_end_utc);
CREATE TABLE ba_hourly_balance_issue (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), ba_code TEXT NOT NULL,
 source_period_label TEXT NOT NULL, issue_type TEXT NOT NULL, raw_demand_mw REAL,
 raw_net_generation_mw REAL, raw_total_interchange_mw REAL, source_row_count INTEGER NOT NULL,
 PRIMARY KEY(source_manifest_id, ba_code, source_period_label, issue_type)
);
CREATE INDEX idx_ba_hourly_balance_issue_ba ON ba_hourly_balance_issue(ba_code, source_period_label);
CREATE TABLE generator_vintage (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), source_vintage TEXT NOT NULL,
 report_year INTEGER NOT NULL, source_sheet TEXT NOT NULL, source_row INTEGER NOT NULL,
 plant_id_eia INTEGER NOT NULL, generator_id TEXT NOT NULL, ba_code TEXT, state TEXT,
 generator_status TEXT NOT NULL, technology TEXT NOT NULL,
 nameplate_mw REAL, summer_capability_mw REAL, winter_capability_mw REAL,
 operating_date TEXT, planned_operating_date TEXT, retirement_date TEXT,
 PRIMARY KEY(source_manifest_id, source_sheet, source_row)
);
CREATE INDEX idx_generator_vintage_ba ON generator_vintage(ba_code);
CREATE TABLE company_capacity_target (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), company TEXT NOT NULL,
 target_year INTEGER NOT NULL, compute_mw REAL NOT NULL, scope TEXT NOT NULL,
 classification TEXT NOT NULL, source_confidence TEXT NOT NULL,
 source_url TEXT, statement_date TEXT, evidence_excerpt TEXT NOT NULL,
 PRIMARY KEY(source_manifest_id, target_year, compute_mw)
);
CREATE TABLE company_site (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), site_id TEXT NOT NULL,
 site_name TEXT NOT NULL, state TEXT, county TEXT, lifecycle_status TEXT NOT NULL,
 location_precision TEXT NOT NULL, ba_mapping_status TEXT NOT NULL, ba_code TEXT,
 ba_mapping_source_manifest_id TEXT,
 PRIMARY KEY(source_manifest_id, site_id)
);
"""


def _manifest(index: dict[str, Any], artifact_id: str) -> dict[str, Any]:
    for artifact in index["artifacts"]:
        if artifact["artifact_id"] == artifact_id:
            members = artifact.get("members", [])
            if len(members) != 1:
                raise ValueError(f"expected one member for {artifact_id}, found {len(members)}")
            return members[0]
    raise ValueError(f"missing V4 artifact {artifact_id}")


def _members(index: dict[str, Any], artifact_id: str) -> list[dict[str, Any]]:
    for artifact in index["artifacts"]:
        if artifact["artifact_id"] == artifact_id:
            return list(artifact.get("members", []))
    raise ValueError(f"missing V4 artifact {artifact_id}")


def _insert_manifest(conn: sqlite3.Connection, snapshot_root: Path, member: dict[str, Any], requirement: str) -> None:
    conn.execute(
        "INSERT INTO source_manifest VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            member["source_manifest_id"],
            member["snapshot_id"],
            member["artifact_id"],
            member["member_id"],
            str(snapshot_root / member["local_path"]),
            member["sha256"],
            member.get("registered_url"),
            member.get("final_url"),
            member.get("retrieved_at"),
            member.get("media_type"),
            member.get("format"),
            member.get("scope"),
            member.get("period"),
            json.dumps(member.get("units", [])),
            member.get("availability", "downloaded"),
            requirement,
        ),
    )


def _insert_artifact_status(conn: sqlite3.Connection, snapshot_id: str, artifact: dict[str, Any]) -> None:
    conn.execute(
        "INSERT INTO snapshot_artifact_status VALUES (?,?,?,?,?)",
        (
            snapshot_id,
            artifact["artifact_id"],
            artifact["requirement"],
            artifact["availability"],
            int(artifact.get("member_count", len(artifact.get("members", [])))),
        ),
    )


def _normalize_v4_eia930(conn: sqlite3.Connection, root: Path, members: Iterable[dict[str, Any]]) -> tuple[int, int, int]:
    inserted = 0
    issue_rows = 0
    excluded_aggregate_rows = 0
    for member in members:
        payload = json.loads((root / member["local_path"]).read_text(encoding="utf-8"))
        rows = payload["response"]["data"]
        grouped: dict[tuple[str, str], dict[str, Any]] = {}
        member_entities: dict[str, tuple[str, str, str, str]] = {}
        for row_no, row in enumerate(rows, start=1):
            respondent = _text(row.get("respondent"))
            respondent_name = _text(row.get("respondent-name"))
            period = _text(row.get("period"))
            data_type = _text(row.get("type"))
            if not respondent or not period or data_type not in {"D", "NG", "TI"}:
                continue
            entity_type = _eia930_entity_type(respondent)
            member_entities[respondent] = (
                respondent,
                respondent_name or respondent,
                entity_type,
                EIA930_ENTITY_CLASSIFICATION_SOURCE,
            )
            if entity_type != "balancing_authority":
                excluded_aggregate_rows += 1
                continue
            bucket = grouped.setdefault(
                (respondent, period),
                {
                    "demand_mw": None,
                    "net_generation_mw": None,
                    "total_interchange_mw": None,
                    "row_count": 0,
                },
            )
            bucket["row_count"] += 1
            value = _normalize_eia930_value(row, respondent=respondent, period=period, data_type=data_type)
            if data_type == "D":
                bucket["demand_mw"] = value
            elif data_type == "NG":
                bucket["net_generation_mw"] = value
            elif data_type == "TI":
                bucket["total_interchange_mw"] = value

        conn.executemany(
            "INSERT OR IGNORE INTO eia930_entity VALUES (?,?,?,?)",
            sorted(member_entities.values()),
        )

        batch: list[tuple[Any, ...]] = []
        issues: list[tuple[Any, ...]] = []
        for (respondent, period), values in sorted(grouped.items()):
            if values["demand_mw"] is None:
                continue
            if float(values["demand_mw"]) < 0:
                issues.append(
                    (
                        member["source_manifest_id"],
                        respondent,
                        period,
                        "negative_demand_mw",
                        float(values["demand_mw"]),
                        _finite_optional(values["net_generation_mw"]),
                        _finite_optional(values["total_interchange_mw"]),
                        int(values["row_count"]),
                    )
                )
                continue
            local = datetime.strptime(period, "%Y-%m-%dT%H").replace(tzinfo=EIA930_REPORTED_TZ)
            record = BaHourlyBalance(
                ba_code=respondent,
                interval_end=local,
                reporting_timezone="EIA-reported EST (UTC-05:00)",
                demand_mw=float(values["demand_mw"]),
                net_generation_mw=_finite_optional(values["net_generation_mw"]),
                total_interchange_mw=_finite_optional(values["total_interchange_mw"]),
                source_manifest_id=member["source_manifest_id"],
                source_revision=member["sha256"][:12],
            )
            batch.append(
                (
                    record.source_manifest_id,
                    record.ba_code,
                    record.interval_end.isoformat(),
                    record.interval_end.astimezone(UTC).isoformat(),
                    record.reporting_timezone,
                    record.demand_mw,
                    record.net_generation_mw,
                    record.total_interchange_mw,
                    record.source_revision,
                    period,
                    int(values["row_count"]),
                )
            )
        conn.executemany("INSERT INTO ba_hourly_balance VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
        conn.executemany("INSERT INTO ba_hourly_balance_issue VALUES (?,?,?,?,?,?,?,?)", issues)
        conn.execute(
            "INSERT INTO source_normalization_status VALUES (?,?,?)",
            (
                member["source_manifest_id"],
                "normalized",
                "EIA-930 rows normalized to BA-level hourly demand, net generation, and total interchange using reported fixed-EST timestamps; EIA regional/US aggregates were classified and excluded from BA arithmetic; negative-demand rows were preserved separately in ba_hourly_balance_issue.",
            ),
        )
        inserted += len(batch)
        issue_rows += len(issues)
    return inserted, issue_rows, excluded_aggregate_rows


def _eia930_entity_type(code: str) -> str:
    if code in EIA930_US_AGGREGATE_CODES:
        return "us_aggregate"
    if code in EIA930_REGION_CODES:
        return "region_aggregate"
    return "balancing_authority"


def _normalize_eia930_value(row: Mapping[str, Any], *, respondent: str, period: str, data_type: str) -> float | None:
    units = str(row.get("value-units", "")).strip().lower()
    if units != "megawatthours":
        raise ValueError(f"EIA-930 {respondent} {period} {data_type} units must be megawatthours")
    value = row.get("value")
    if value in (None, "", "NA"):
        return None
    parsed = float(value)
    return parsed / 1.0


def _normalize_v4_eia860(conn: sqlite3.Connection, root: Path, member: dict[str, Any]) -> int:
    workbook = load_workbook(root / member["local_path"], read_only=True, data_only=True)
    report_year_match = re.search(r"(\d{4})_(\d{2})$", member["artifact_id"])
    if not report_year_match:
        raise ValueError(f"cannot derive report year from {member['artifact_id']}")
    report_year = int(report_year_match.group(1))
    vintage = f"{report_year_match.group(1)}-{report_year_match.group(2)}"
    rows_to_insert: list[tuple[Any, ...]] = []
    for worksheet in workbook.worksheets:
        sheet_kind = _sheet_kind_v4(worksheet.title)
        if sheet_kind is None:
            continue
        header_index, headers = _find_header_row(worksheet.iter_rows(values_only=True))
        if headers is None:
            continue
        for row_number, values in enumerate(worksheet.iter_rows(min_row=header_index + 1, values_only=True), start=header_index + 1):
            row = _row_from_values(headers, values)
            if not any(value not in (None, "") for value in row.values()):
                continue
            if _text(_lookup(row, "plant id")) is None:
                continue
            try:
                normalized, operating_date = _normalize_v4_generator_row(
                    row,
                    member["source_manifest_id"],
                    sheet_kind=sheet_kind,
                    report_year=report_year,
                    source_vintage=vintage,
                )
            except Eia860NormalizationError:
                continue
            rows_to_insert.append(
                (
                    member["source_manifest_id"],
                    vintage,
                    report_year,
                    worksheet.title,
                    row_number,
                    normalized.plant_id_eia,
                    normalized.generator_id,
                    normalized.ba_code,
                    normalized.state,
                    normalized.generator_status,
                    str(
                        _normalize_technology(
                            _text(_lookup({_header(k): v for k, v in row.items()}, "technology")),
                            _text(_lookup({_header(k): v for k, v in row.items()}, "energy source code")),
                        )
                    ),
                    normalized.nameplate_mw,
                    normalized.summer_capability_mw,
                    normalized.winter_capability_mw,
                    operating_date.isoformat() if operating_date else None,
                    normalized.planned_operating_date.isoformat() if normalized.planned_operating_date else None,
                    normalized.retirement_date.isoformat() if normalized.retirement_date else None,
                )
            )
    workbook.close()
    conn.executemany("INSERT INTO generator_vintage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows_to_insert)
    conn.execute(
        "INSERT INTO source_normalization_status VALUES (?,?,?)",
        (
            member["source_manifest_id"],
            "normalized",
            "EIA-860M operating, planned, retired, and canceled sheets normalized with reported BA code, state, status, technology, and capacity fields.",
        ),
    )
    return len(rows_to_insert)


def _normalize_v4_generator_row(
    row: Mapping[str, Any],
    source_manifest_id: str,
    *,
    sheet_kind: str,
    report_year: int,
    source_vintage: str,
) -> tuple[GeneratorVintage, datetime | None]:
    normalized = {_header(key): value for key, value in row.items()}
    plant_id = int(float(_lookup(normalized, "plant id")))
    generator_id = _text(_lookup(normalized, "generator id"))
    if not generator_id:
        raise Eia860NormalizationError("generator id is required")
    ba_code = _text(_lookup(normalized, "balancing authority code"))
    if ba_code is not None:
        ba_code = ba_code.upper()
    status = _normalize_status(_text(_lookup(normalized, "status")) or "", sheet_kind).value
    operating_date = _month_year_date(normalized, "operating month", "operating year")
    planned_date = _month_year_date(normalized, "planned operation month", "planned operation year")
    retirement_date = _month_year_date(normalized, "retirement month", "retirement year")
    record = GeneratorVintage(
        plant_id_eia=plant_id,
        generator_id=generator_id,
        ba_code=ba_code,
        state=_text(normalized.get("plant state")) or _text(normalized.get("state")),
        generator_status=str(status),
        nameplate_mw=_number(_lookup(normalized, "nameplate capacity (mw)")),
        source_manifest_id=source_manifest_id,
        source_vintage=source_vintage,
        planned_operating_date=planned_date,
        retirement_date=retirement_date,
        summer_capability_mw=_number(_lookup(normalized, "net summer capacity (mw)")),
        winter_capability_mw=_number(_lookup(normalized, "net winter capacity (mw)")),
    )
    return record, operating_date


def _sheet_kind_v4(title: str) -> str | None:
    normalized = title.strip().lower()
    if normalized.endswith("_pr"):
        return None
    if "canceled" in normalized or "cancelled" in normalized or "postponed" in normalized:
        return "canceled"
    if "retired" in normalized:
        return "retired"
    if "planned" in normalized or "proposed" in normalized:
        return "proposed"
    if "operating" in normalized or "operable" in normalized:
        return "operating"
    return None


def _normalize_openai_target(conn: sqlite3.Connection, root: Path, member: dict[str, Any]) -> int:
    payload = json.loads((root / member["local_path"]).read_text(encoding="utf-8"))
    html_text = html.unescape(str(payload.get("html", "")))
    author_name = str(payload.get("author_name", "")).strip()
    source_url = str(payload.get("url", "")).strip() or member.get("final_url")
    if author_name != "OpenAI Newsroom":
        raise ValueError("unexpected OpenAI evidence author")
    gw_values = [int(match.group(1)) for match in TARGET_TEXT_RE.finditer(html_text)]
    if 10 not in gw_values or 30 not in gw_values:
        raise ValueError("OpenAI capture did not contain both 10 GW and 30 GW statements")
    date_match = DATE_TEXT_RE.search(html_text)
    statement_date = None
    if date_match:
        statement_date = datetime.strptime(date_match.group(1), "%B %d, %Y").date().isoformat()
    rows: list[CompanyCapacityTarget] = [
        CompanyCapacityTarget(
            company="OpenAI",
            target_year=2029,
            compute_mw=10_000.0,
            scope="Initial U.S. Stargate compute goal stated in the captured company-account post.",
            classification="company_target",
            source_manifest_id=member["source_manifest_id"],
            source_confidence="platform_capture_of_official_company_account",
        ),
        CompanyCapacityTarget(
            company="OpenAI",
            target_year=2030,
            compute_mw=30_000.0,
            scope="Planned compute ambition by 2030 stated in the captured company-account post.",
            classification="company_target",
            source_manifest_id=member["source_manifest_id"],
            source_confidence="platform_capture_of_official_company_account",
        ),
    ]
    excerpt = _collapse_whitespace(_strip_tags(html_text))
    conn.executemany(
        "INSERT INTO company_capacity_target VALUES (?,?,?,?,?,?,?,?,?,?)",
        [
            (
                row.source_manifest_id,
                row.company,
                row.target_year,
                row.compute_mw,
                row.scope,
                row.classification,
                row.source_confidence,
                source_url,
                statement_date,
                excerpt,
            )
            for row in rows
        ],
    )
    conn.execute(
        "INSERT INTO source_normalization_status VALUES (?,?,?)",
        (
            member["source_manifest_id"],
            "normalized",
            "The platform capture of the official OpenAI Newsroom account was normalized into 2029 10-GW and 2030 30-GW company target rows.",
        ),
    )
    return len(rows)


def _strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text)


def _collapse_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _finite_optional(value: float | None) -> float | None:
    if value is None:
        return None
    return float(value)


def normalize_v4_snapshot(index_path: Path, database_path: Path) -> dict[str, Any]:
    """Build a fresh offline V4 SQLite database from a verified snapshot."""
    index_path = Path(index_path)
    root = index_path.parent
    index = json.loads(index_path.read_text(encoding="utf-8"))
    validate_v4_snapshot_index(index)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    if database_path.exists():
        database_path.unlink()

    conn = sqlite3.connect(database_path)
    conn.executescript(SCHEMA)

    for artifact in index["artifacts"]:
        _insert_artifact_status(conn, index["snapshot_id"], artifact)
        for member in artifact.get("members", []):
            _insert_manifest(conn, root, member, artifact["requirement"])

    hourly_rows, hourly_issue_rows, excluded_aggregate_rows = _normalize_v4_eia930(
        conn, root, _members(index, "eia930_ba_hourly_2019_2025")
    )
    generator_rows = 0
    for artifact_id in ("eia860m_2024_05", "eia860m_2026_05"):
        generator_rows += _normalize_v4_eia860(conn, root, _manifest(index, artifact_id))
    company_target_rows = _normalize_openai_target(conn, root, _manifest(index, "openai_30gw_2030_official_account_capture"))

    conn.commit()
    summary = {
        "database": str(database_path),
        "snapshot_id": index["snapshot_id"],
        "source_members": conn.execute("SELECT count(*) FROM source_manifest").fetchone()[0],
        "artifact_status_rows": conn.execute("SELECT count(*) FROM snapshot_artifact_status").fetchone()[0],
        "ba_hourly_balance": hourly_rows,
        "ba_hourly_balance_issue": hourly_issue_rows,
        "eia930_entities": conn.execute("SELECT count(*) FROM eia930_entity").fetchone()[0],
        "eia930_balancing_authorities": conn.execute(
            "SELECT count(*) FROM eia930_entity WHERE entity_type='balancing_authority'"
        ).fetchone()[0],
        "excluded_eia930_aggregate_source_rows": excluded_aggregate_rows,
        "generator_vintage": generator_rows,
        "company_capacity_target": company_target_rows,
        "company_site": conn.execute("SELECT count(*) FROM company_site").fetchone()[0],
        "normalized_members": conn.execute("SELECT count(*) FROM source_normalization_status WHERE status='normalized'").fetchone()[0],
        "deferred_members": conn.execute("SELECT count(*) FROM source_normalization_status WHERE status='deferred'").fetchone()[0],
    }
    conn.close()
    return summary
