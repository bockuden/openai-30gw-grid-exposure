"""EIA-860 and EIA-860M generator-workbook acquisition and normalization.

The EIA workbooks change column order and occasionally sheet labels.  This
adapter finds header names rather than relying on column positions, stores the
immutable source workbook locally, and emits canonical generator vintages.
"""

from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from time import sleep
from typing import Any, Callable, Iterable, Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from openpyxl import load_workbook

from grid_stress_test.contracts.enums import GeneratorStatus, PjmMembership, Technology
from grid_stress_test.contracts.models import GeneratorRecord, SourceManifest
from grid_stress_test.contracts.validation import validate_generator_record, validate_source_manifest

EIA860M_PAGE_URL = "https://www.eia.gov/electricity/data/eia860m/"
PJM_BA_CODE = "PJM"
ZIP_MAGIC = b"PK\x03\x04"
Transport = Callable[[str, float], bytes]


class Eia860Error(RuntimeError):
    """Base error for EIA-860/EIA-860M acquisition and parsing."""


class Eia860DownloadError(Eia860Error):
    """Raised when a workbook download is invalid or unavailable."""


class Eia860NormalizationError(Eia860Error):
    """Raised when a workbook cannot be converted safely to canonical rows."""


@dataclass(frozen=True, slots=True)
class Eia860MappingDiagnostics:
    total_records: int
    included_records: int
    excluded_records: int
    unresolved_records: int
    included_nameplate_mw: float
    excluded_nameplate_mw: float
    unresolved_nameplate_mw: float
    missing_generator_id_count: int
    missing_capacity_count: int
    sheets_seen: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Eia860IngestionResult:
    raw_path: Path
    manifest_path: Path
    diagnostics_path: Path
    manifest: SourceManifest
    records: tuple[GeneratorRecord, ...]
    diagnostics: Eia860MappingDiagnostics


def _default_transport(url: str, timeout_seconds: float) -> bytes:
    request = Request(url, headers={"User-Agent": "us-grid-ai-load-stress-test/0.1"})
    with urlopen(request, timeout=timeout_seconds) as response:  # nosec B310: caller provides HTTPS EIA URL
        return response.read()


def download_eia860_workbook(
    url: str, *, timeout_seconds: float = 60.0, max_attempts: int = 3, transport: Transport | None = None
) -> bytes:
    """Download an EIA workbook and reject HTML/error payloads immediately."""

    if not url.startswith("https://"):
        raise Eia860DownloadError("EIA workbook URL must use HTTPS")
    transport = transport or _default_transport
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            content = transport(url, timeout_seconds)
            if not content.startswith(ZIP_MAGIC):
                raise Eia860DownloadError(
                    "download is not an .xlsx workbook (expected ZIP signature); source may have returned HTML"
                )
            return content
        except (HTTPError, URLError, TimeoutError, Eia860DownloadError) as error:
            last_error = error
            if attempt < max_attempts:
                sleep(0.5 * attempt)
    raise Eia860DownloadError(f"EIA workbook request failed after {max_attempts} attempts: {last_error}") from last_error


def ingest_eia860_workbook(
    *,
    source_url: str,
    source_vintage_date: datetime,
    report_year: int | None = None,
    source_id_prefix: str = "eia860m",
    cache_root: Path = Path("data/raw/eia860"),
    workbook_bytes: bytes | None = None,
    transport: Transport | None = None,
    database_path: Path | None = None,
) -> Eia860IngestionResult:
    """Cache, manifest, parse, and diagnose a single annual or monthly vintage."""

    if source_vintage_date.tzinfo is None:
        raise Eia860NormalizationError("source_vintage_date must be timezone-aware")
    workbook_bytes = workbook_bytes or download_eia860_workbook(source_url, transport=transport)
    if not workbook_bytes.startswith(ZIP_MAGIC):
        raise Eia860DownloadError("workbook_bytes is not an .xlsx ZIP payload")

    digest = sha256(workbook_bytes).hexdigest()
    vintage = source_vintage_date.astimezone(UTC)
    source_id = f"{source_id_prefix}-{vintage:%Y%m%d}-{digest[:12]}"
    raw_path = Path(cache_root) / f"{source_id}.xlsx"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    if not raw_path.exists():
        raw_path.write_bytes(workbook_bytes)

    records, sheets_seen, missing_generator_ids, missing_capacity = parse_eia860_workbook(
        raw_path,
        source_manifest_id=source_id,
        source_vintage_date=vintage,
        report_year=report_year or vintage.year,
    )
    manifest = SourceManifest(
        source_id=source_id,
        source_url=source_url,
        published_at=vintage,
        retrieved_at=datetime.now(UTC),
        sha256=digest,
        geographic_scope="United States generator inventory; PJM membership resolved per generator",
        temporal_coverage_start=None,
        temporal_coverage_end=None,
        units="mixed; capacities reported in MW and dates at month precision",
        local_path=str(raw_path).replace("\\", "/"),
        notes="EIA-860/EIA-860M workbook; sheet headers are parsed by name, not position.",
    )
    validate_source_manifest(manifest)
    manifest_path = raw_path.parent.parent / "manifests" / f"{source_id}.json"
    _write_json(manifest_path, _manifest_to_json(manifest))

    diagnostics = assess_mapping_diagnostics(
        records,
        sheets_seen=sheets_seen,
        missing_generator_id_count=missing_generator_ids,
        missing_capacity_count=missing_capacity,
    )
    diagnostics_path = raw_path.parent.parent / "quality" / f"{source_id}.json"
    _write_json(diagnostics_path, diagnostics.to_dict())
    result = Eia860IngestionResult(raw_path, manifest_path, diagnostics_path, manifest, tuple(records), diagnostics)
    if database_path is not None:
        from grid_stress_test.storage.sqlite import store_generator_vintage

        store_generator_vintage(manifest, records, path=database_path)
    return result


def parse_eia860_workbook(
    path: Path,
    *,
    source_manifest_id: str,
    source_vintage_date: datetime,
    report_year: int,
) -> tuple[list[GeneratorRecord], tuple[str, ...], int, int]:
    """Parse relevant sheets from a local EIA .xlsx workbook."""

    workbook = load_workbook(path, read_only=True, data_only=True)
    records: list[GeneratorRecord] = []
    sheets_seen: list[str] = []
    missing_generator_ids = 0
    missing_capacity = 0
    for worksheet in workbook.worksheets:
        sheet_kind = _sheet_kind(worksheet.title)
        if sheet_kind is None:
            continue
        header_index, headers = _find_header_row(worksheet.iter_rows(values_only=True))
        if headers is None:
            continue
        sheets_seen.append(worksheet.title)
        for values in worksheet.iter_rows(min_row=header_index + 1, values_only=True):
            row = _row_from_values(headers, values)
            if not any(value not in (None, "") for value in row.values()):
                continue
            if _text(_lookup(row, "plant id")) is None:
                continue
            try:
                record = normalize_eia860_row(
                    row,
                    sheet_kind=sheet_kind,
                    source_manifest_id=source_manifest_id,
                    source_vintage_date=source_vintage_date,
                    report_year=report_year,
                )
            except Eia860NormalizationError as error:
                if "generator id" in str(error):
                    missing_generator_ids += 1
                    continue
                raise
            if record.nameplate_mw is None:
                missing_capacity += 1
            records.append(record)
    if not sheets_seen:
        raise Eia860NormalizationError("no recognized EIA generator inventory sheet with headers was found")
    return records, tuple(sheets_seen), missing_generator_ids, missing_capacity


def normalize_eia860_row(
    row: Mapping[str, Any],
    *,
    sheet_kind: str,
    source_manifest_id: str,
    source_vintage_date: datetime,
    report_year: int,
) -> GeneratorRecord:
    """Convert one header-addressed EIA row into the canonical generator record."""

    row = {_header(key): value for key, value in row.items()}
    plant_id = _integer(_lookup(row, "plant id"), "plant id")
    generator_id = _text(_lookup(row, "generator id"))
    if not generator_id:
        raise Eia860NormalizationError("generator id is required")
    status_text = _text(_lookup(row, "status")) or ""
    status = _normalize_status(status_text, sheet_kind)
    membership, evidence = pjm_membership_from_ba_code(_text(_lookup(row, "balancing authority code")))
    record = GeneratorRecord(
        source_manifest_id=source_manifest_id,
        source_vintage_date=source_vintage_date.astimezone(UTC),
        report_year=report_year,
        plant_id_eia=plant_id,
        generator_id=generator_id,
        generator_status=status,
        technology=_normalize_technology(_text(_lookup(row, "technology")), _text(_lookup(row, "energy source code"))),
        nameplate_mw=_number(_lookup(row, "nameplate capacity (mw)")),
        summer_capability_mw=_number(_lookup(row, "net summer capacity (mw)")),
        winter_capability_mw=_number(_lookup(row, "net winter capacity (mw)")),
        pjm_membership=membership,
        membership_evidence=evidence,
        operating_date=_month_year_date(row, "operating month", "operating year"),
        planned_operating_date=_month_year_date(row, "planned operation month", "planned operation year"),
        retirement_date=_month_year_date(row, "retirement month", "retirement year"),
    )
    validate_generator_record(record)
    return record


def pjm_membership_from_ba_code(ba_code: str | None) -> tuple[PjmMembership, str]:
    """Use source-reported BA only; state/county never imply PJM membership."""

    if ba_code is None:
        return PjmMembership.UNRESOLVED, "eia_ba_code:missing"
    if ba_code.strip().upper() == PJM_BA_CODE:
        return PjmMembership.INCLUDED, "eia_ba_code:PJM"
    return PjmMembership.EXCLUDED, f"eia_ba_code:{ba_code.strip().upper()}"


def assess_mapping_diagnostics(
    records: Iterable[GeneratorRecord],
    *,
    sheets_seen: tuple[str, ...] = (),
    missing_generator_id_count: int = 0,
    missing_capacity_count: int = 0,
) -> Eia860MappingDiagnostics:
    rows = list(records)
    by_membership = {membership: [row for row in rows if row.pjm_membership == membership] for membership in PjmMembership}
    total_mw = lambda items: sum(item.nameplate_mw or 0.0 for item in items)
    return Eia860MappingDiagnostics(
        total_records=len(rows),
        included_records=len(by_membership[PjmMembership.INCLUDED]),
        excluded_records=len(by_membership[PjmMembership.EXCLUDED]),
        unresolved_records=len(by_membership[PjmMembership.UNRESOLVED]),
        included_nameplate_mw=total_mw(by_membership[PjmMembership.INCLUDED]),
        excluded_nameplate_mw=total_mw(by_membership[PjmMembership.EXCLUDED]),
        unresolved_nameplate_mw=total_mw(by_membership[PjmMembership.UNRESOLVED]),
        missing_generator_id_count=missing_generator_id_count,
        missing_capacity_count=missing_capacity_count,
        sheets_seen=sheets_seen,
    )


def _sheet_kind(title: str) -> str | None:
    normalized = title.strip().lower()
    if normalized.endswith("_pr"):
        return None
    if "canceled" in normalized or "cancelled" in normalized:
        return "canceled"
    if "retired" in normalized:
        return "retired"
    if "planned" in normalized or "proposed" in normalized:
        return "proposed"
    if "operating" in normalized or "operable" in normalized:
        return "operating"
    return None


def _find_header_row(rows: Iterable[tuple[Any, ...]]) -> tuple[int, tuple[str, ...] | None]:
    for row_number, values in enumerate(rows, start=1):
        headers = tuple(_header(value) for value in values)
        if "plant id" in headers and "generator id" in headers:
            return row_number, headers
    return 0, None


def _row_from_values(headers: tuple[str, ...], values: tuple[Any, ...]) -> dict[str, Any]:
    return {header: values[index] if index < len(values) else None for index, header in enumerate(headers) if header}


def _header(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def _lookup(row: Mapping[str, Any], canonical: str) -> Any:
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


def _normalize_status(status_text: str, sheet_kind: str) -> GeneratorStatus:
    if sheet_kind == "proposed":
        return GeneratorStatus.PROPOSED
    if sheet_kind == "canceled":
        return GeneratorStatus.CANCELED
    if sheet_kind == "retired":
        return GeneratorStatus.RETIRED
    code_match = re.search(r"\(([A-Z]{1,3})\)", status_text.upper())
    code = code_match.group(1) if code_match else status_text.strip().upper()
    if code in {"OP", "OA"}:
        return GeneratorStatus.OPERATING
    if code in {"OS"}:
        return GeneratorStatus.OUT_OF_SERVICE
    if code in {"SB"}:
        return GeneratorStatus.STANDBY
    return GeneratorStatus.OPERATING if sheet_kind == "operating" else GeneratorStatus.UNKNOWN


def _normalize_technology(technology: str | None, energy_source: str | None) -> Technology:
    text = f"{technology or ''} {energy_source or ''}".lower()
    for needle, value in (
        ("battery", Technology.BATTERY_STORAGE), ("solar", Technology.SOLAR), ("wind", Technology.WIND),
        ("nuclear", Technology.NUCLEAR), ("coal", Technology.COAL), ("hydro", Technology.HYDRO),
        ("geothermal", Technology.GEOTHERMAL), ("biomass", Technology.BIOMASS), ("natural gas", Technology.NATURAL_GAS),
        ("ng", Technology.NATURAL_GAS), ("petroleum", Technology.OIL), ("oil", Technology.OIL),
    ):
        if needle in text:
            return value
    return Technology.OTHER


def _month_year_date(row: Mapping[str, Any], month_name: str, year_name: str) -> datetime | None:
    year = _number(_lookup(row, year_name))
    if year is None:
        return None
    month = _number(_lookup(row, month_name))
    if month is None or month == 0:
        return None
    if not 1 <= int(month) <= 12 and month_name == "operating month":
        return None
    if not 1 <= int(month) <= 12:
        raise Eia860NormalizationError(f"{month_name} must be in 1..12")
    return datetime(int(year), int(month), 1, tzinfo=UTC)


def _number(value: Any) -> float | None:
    if value is None or str(value).strip() in {"", "NA", "N/A"}:
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as error:
        raise Eia860NormalizationError(f"expected numeric value, received {value!r}") from error


def _integer(value: Any, field_name: str) -> int:
    number = _number(value)
    if number is None or int(number) != number:
        raise Eia860NormalizationError(f"{field_name} must be an integer")
    return int(number)


def _text(value: Any) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def _manifest_to_json(manifest: SourceManifest) -> dict[str, Any]:
    result = asdict(manifest)
    for field in ("published_at", "retrieved_at", "temporal_coverage_start", "temporal_coverage_end"):
        if result[field] is not None:
            result[field] = result[field].isoformat()
    return result


def _write_json(path: Path, content: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = ArgumentParser(description="Ingest one EIA-860/EIA-860M generator workbook")
    parser.add_argument("url", help="Direct HTTPS .xlsx URL from EIA")
    parser.add_argument("--vintage", required=True, help="Source vintage date in ISO-8601, e.g. 2026-05-01T00:00:00+00:00")
    parser.add_argument("--report-year", type=int)
    parser.add_argument("--cache-root", type=Path, default=Path("data/raw/eia860"))
    parser.add_argument("--database-path", type=Path, help="Optional local SQLite database for normalized generator records")
    args = parser.parse_args()
    vintage = datetime.fromisoformat(args.vintage.replace("Z", "+00:00"))
    result = ingest_eia860_workbook(source_url=args.url, source_vintage_date=vintage, report_year=args.report_year, cache_root=args.cache_root, database_path=args.database_path)
    print(json.dumps({"source_id": result.manifest.source_id, "records": len(result.records), "diagnostics": result.diagnostics.to_dict()}, indent=2))


if __name__ == "__main__":
    main()
