"""SQLite persistence for immutable source manifests and normalized EIA-930 data."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
from typing import Iterable

from grid_stress_test.contracts.models import HourlyDemandRecord, SourceManifest

SCHEMA_VERSION = 1


def initialize_database(path: Path = Path("data/processed/grid_stress_test.sqlite")) -> Path:
    """Create the local database and its idempotent schema if necessary."""

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("CREATE TABLE IF NOT EXISTS schema_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute("INSERT OR REPLACE INTO schema_metadata(key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        connection.execute(
            """CREATE TABLE IF NOT EXISTS source_manifest (
                source_id TEXT PRIMARY KEY,
                source_url TEXT NOT NULL,
                published_at TEXT,
                retrieved_at TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                geographic_scope TEXT NOT NULL,
                temporal_coverage_start TEXT,
                temporal_coverage_end TEXT,
                units TEXT NOT NULL,
                local_path TEXT NOT NULL,
                notes TEXT
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS hourly_demand (
                source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_id),
                ba_code TEXT NOT NULL,
                interval_end_utc TEXT NOT NULL,
                interval_end_local TEXT NOT NULL,
                reporting_timezone TEXT NOT NULL,
                demand_mw REAL NOT NULL,
                demand_forecast_mw REAL,
                net_generation_mw REAL,
                total_interchange_mw REAL,
                PRIMARY KEY (source_manifest_id, ba_code, interval_end_utc)
            )"""
        )
        connection.execute("CREATE INDEX IF NOT EXISTS idx_hourly_demand_utc ON hourly_demand(interval_end_utc)")
        connection.commit()
    return path


def store_hourly_demand_vintage(
    manifest: SourceManifest,
    records: Iterable[HourlyDemandRecord],
    *,
    path: Path = Path("data/processed/grid_stress_test.sqlite"),
) -> Path:
    """Persist an immutable source manifest and its rows in one transaction."""

    records = tuple(records)
    if any(record.source_manifest_id != manifest.source_id for record in records):
        raise ValueError("every hourly record must reference the stored manifest source_id")
    path = initialize_database(path)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            """INSERT INTO source_manifest VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id) DO UPDATE SET
                source_url=excluded.source_url, published_at=excluded.published_at,
                retrieved_at=excluded.retrieved_at, sha256=excluded.sha256,
                geographic_scope=excluded.geographic_scope,
                temporal_coverage_start=excluded.temporal_coverage_start,
                temporal_coverage_end=excluded.temporal_coverage_end,
                units=excluded.units, local_path=excluded.local_path, notes=excluded.notes""",
            _manifest_values(manifest),
        )
        connection.executemany(
            """INSERT OR REPLACE INTO hourly_demand VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [_hourly_values(record) for record in records],
        )
        connection.commit()
    return path


def load_hourly_demand_records(
    *,
    source_manifest_id: str,
    path: Path = Path("data/processed/grid_stress_test.sqlite"),
    start_utc: datetime | None = None,
    end_utc: datetime | None = None,
) -> list[HourlyDemandRecord]:
    """Load one immutable vintage; callers must choose it explicitly."""

    query = """SELECT ba_code, interval_end_local, interval_end_utc, reporting_timezone,
                      demand_mw, demand_forecast_mw, net_generation_mw, total_interchange_mw,
                      source_manifest_id
               FROM hourly_demand WHERE source_manifest_id = ?"""
    parameters: list[str] = [source_manifest_id]
    if start_utc is not None:
        query += " AND interval_end_utc >= ?"
        parameters.append(_iso(start_utc))
    if end_utc is not None:
        query += " AND interval_end_utc <= ?"
        parameters.append(_iso(end_utc))
    query += " ORDER BY interval_end_utc"
    with closing(sqlite3.connect(path)) as connection:
        rows = connection.execute(query, parameters).fetchall()
    return [
        HourlyDemandRecord(
            ba_code=row[0], interval_end_local=datetime.fromisoformat(row[1]), interval_end_utc=datetime.fromisoformat(row[2]),
            reporting_timezone=row[3], demand_mw=row[4], demand_forecast_mw=row[5], net_generation_mw=row[6],
            total_interchange_mw=row[7], source_manifest_id=row[8],
        )
        for row in rows
    ]


def _manifest_values(manifest: SourceManifest) -> tuple[str | None, ...]:
    return (
        manifest.source_id, manifest.source_url, _iso_or_none(manifest.published_at), _iso(manifest.retrieved_at),
        manifest.sha256, manifest.geographic_scope, _iso_or_none(manifest.temporal_coverage_start),
        _iso_or_none(manifest.temporal_coverage_end), manifest.units, manifest.local_path, manifest.notes,
    )


def _hourly_values(record: HourlyDemandRecord) -> tuple[str | float | None, ...]:
    return (
        record.source_manifest_id, record.ba_code, _iso(record.interval_end_utc), _iso(record.interval_end_local),
        record.reporting_timezone, record.demand_mw, record.demand_forecast_mw, record.net_generation_mw,
        record.total_interchange_mw,
    )


def _iso(value: datetime) -> str:
    return value.isoformat()


def _iso_or_none(value: datetime | None) -> str | None:
    return _iso(value) if value is not None else None
