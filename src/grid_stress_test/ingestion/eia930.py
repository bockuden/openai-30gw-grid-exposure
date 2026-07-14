"""EIA-930 PJM acquisition, normalization, and data-quality checks.

The adapter keeps raw API payloads immutable in an ignored local cache and
creates a source manifest for every content hash. It deliberately has no third
party runtime dependency.
"""

from __future__ import annotations

from argparse import ArgumentParser
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta, timezone
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
from statistics import median
from time import sleep
from typing import Any, Callable, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from grid_stress_test.contracts.models import HourlyDemandRecord, SourceManifest
from grid_stress_test.contracts.validation import validate_hourly_demand_records, validate_source_manifest

API_ROUTE = "https://api.eia.gov/v2/electricity/rto/region-data/data/"
PJM_BA_CODE = "PJM"
PJM_TIMEZONE = "America/New_York"
VALUE_UNITS = "megawatthours"
TYPE_TO_FIELD = {
    "D": "demand_mw",
    "DF": "demand_forecast_mw",
    "NG": "net_generation_mw",
    "TI": "total_interchange_mw",
}


class Eia930Error(RuntimeError):
    """Base error for EIA-930 acquisition and normalization."""


class Eia930ApiError(Eia930Error):
    """Raised when the EIA API cannot return a valid response."""


class Eia930NormalizationError(Eia930Error):
    """Raised when raw EIA data cannot be safely converted to canonical rows."""


@dataclass(frozen=True, slots=True)
class Eia930QualityReport:
    raw_row_count: int
    normalized_hour_count: int
    first_interval_end_utc: str | None
    last_interval_end_utc: str | None
    missing_interval_count: int
    missing_intervals_utc: tuple[str, ...]
    duplicate_local_period_count: int
    prior_revision_count: int
    missing_demand_value_count: int
    zero_demand_count: int
    negative_demand_count: int
    outlier_interval_count: int
    outlier_intervals_utc: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Eia930IngestionResult:
    raw_path: Path
    manifest_path: Path
    quality_report_path: Path
    manifest: SourceManifest
    records: tuple[HourlyDemandRecord, ...]
    quality_report: Eia930QualityReport


Transport = Callable[[str, float], bytes]


def _default_transport(url: str, timeout_seconds: float) -> bytes:
    request = Request(url, headers={"User-Agent": "us-grid-ai-load-stress-test/0.1"})
    with urlopen(request, timeout=timeout_seconds) as response:  # nosec B310: fixed HTTPS API route
        return response.read()


class Eia930Client:
    """Small paginated client for EIA's hourly region-data route."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout_seconds: float = 30.0,
        max_attempts: int = 3,
        page_length: int = 5_000,
        transport: Transport | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("EIA_API_KEY") or _read_dotenv_value("EIA_API_KEY")
        if not self.api_key:
            raise Eia930ApiError("EIA API key is required; set EIA_API_KEY or pass api_key")
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.page_length = page_length
        self.transport = transport or _default_transport

    def fetch_region_data(
        self,
        *,
        start: str,
        end: str,
        respondent: str | None = PJM_BA_CODE,
        data_types: tuple[str, ...] = ("D", "DF", "NG", "TI"),
    ) -> dict[str, Any]:
        """Fetch and combine every API page for one BA/time range.

        API responses are sanitized before they can be persisted: the echoed API
        key is removed from the response request metadata.
        """

        offset = 0
        all_rows: list[dict[str, Any]] = []
        expected_total: int | None = None
        first_response: dict[str, Any] | None = None

        while expected_total is None or offset < expected_total:
            params: list[tuple[str, str]] = [
                ("api_key", self.api_key),
                ("frequency", "hourly"),
                ("data[]", "value"),
                ("start", start),
                ("end", end),
                ("sort[0][column]", "period"),
                ("sort[0][direction]", "asc"),
                ("length", str(self.page_length)),
                ("offset", str(offset)),
            ]
            if respondent:
                params.append(("facets[respondent][]", respondent))
            params.extend(("facets[type][]", data_type) for data_type in data_types)
            payload = self._get_json(f"{API_ROUTE}?{urlencode(params)}")
            response = payload.get("response")
            if not isinstance(response, dict) or not isinstance(response.get("data"), list):
                raise Eia930ApiError("EIA response did not contain response.data")
            if first_response is None:
                first_response = payload
                try:
                    expected_total = int(response["total"])
                except (KeyError, TypeError, ValueError) as error:
                    raise Eia930ApiError("EIA response did not contain a valid response.total") from error
            rows = response["data"]
            all_rows.extend(rows)
            offset += len(rows)
            if not rows:
                break

        if first_response is None:
            raise Eia930ApiError("EIA API returned no response pages")
        if expected_total is not None and len(all_rows) != expected_total:
            raise Eia930ApiError(
                f"EIA pagination mismatch: expected {expected_total} rows, received {len(all_rows)}"
            )

        sanitized = _sanitize_payload(first_response)
        sanitized["response"]["data"] = all_rows
        return sanitized

    def _get_json(self, url: str) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                return json.loads(self.transport(url, self.timeout_seconds).decode("utf-8"))
            except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
                last_error = error
                if attempt < self.max_attempts:
                    sleep(0.5 * attempt)
        raise Eia930ApiError(f"EIA API request failed after {self.max_attempts} attempts") from last_error


def ingest_pjm_eia930(
    *,
    start: str,
    end: str,
    cache_root: Path = Path("data/raw/eia930"),
    api_key: str | None = None,
    force: bool = False,
    client: Eia930Client | None = None,
    data_types: tuple[str, ...] = ("D", "DF", "NG", "TI"),
    database_path: Path | None = None,
) -> Eia930IngestionResult:
    """Fetch, cache, manifest, normalize, and assess a PJM EIA-930 slice."""

    client = client or Eia930Client(api_key)
    cache_root = Path(cache_root)
    if "D" not in data_types:
        raise Eia930NormalizationError("data_types must include required demand series D")
    payload = _sanitize_payload(client.fetch_region_data(start=start, end=end, data_types=data_types))
    payload_bytes = _canonical_json_bytes(payload)
    digest = sha256(payload_bytes).hexdigest()
    raw_path = cache_root / f"pjm_{_safe_period(start)}_{_safe_period(end)}_{digest[:12]}.json"
    prior_revisions = [
        path
        for path in raw_path.parent.glob(f"pjm_{_safe_period(start)}_{_safe_period(end)}_*.json")
        if path != raw_path
    ] if raw_path.parent.exists() else []
    if force or not raw_path.exists():
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(payload_bytes)

    retrieved_at = datetime.now(UTC)
    source_id = f"eia930-pjm-{_safe_period(start)}-{_safe_period(end)}-{digest[:12]}"
    records = tuple(normalize_eia930_payload(payload, source_manifest_id=source_id))
    validate_hourly_demand_records(records)

    manifest = SourceManifest(
        source_id=source_id,
        source_url=API_ROUTE,
        published_at=None,
        retrieved_at=retrieved_at,
        sha256=digest,
        geographic_scope="PJM balancing authority",
        temporal_coverage_start=records[0].interval_end_utc if records else None,
        temporal_coverage_end=records[-1].interval_end_utc if records else None,
        units="megawatthours per hour converted explicitly to MW-average",
        local_path=str(raw_path).replace("\\", "/"),
        notes="Form EIA-930 region-data endpoint; raw payload sanitized to remove API key.",
    )
    validate_source_manifest(manifest)
    manifest_path = cache_root.parent / "manifests" / f"{source_id}.json"
    _write_json(manifest_path, _manifest_to_json(manifest))

    quality_report = assess_eia930_quality(
        payload["response"]["data"], records, prior_revision_count=len(prior_revisions)
    )
    quality_report_path = cache_root.parent / "quality" / f"{source_id}.json"
    _write_json(quality_report_path, quality_report.to_dict())

    result = Eia930IngestionResult(
        raw_path=raw_path,
        manifest_path=manifest_path,
        quality_report_path=quality_report_path,
        manifest=manifest,
        records=records,
        quality_report=quality_report,
    )
    if database_path is not None:
        from grid_stress_test.storage.sqlite import store_hourly_demand_vintage

        store_hourly_demand_vintage(manifest, records, path=database_path)
    return result


def normalize_eia930_payload(
    payload: dict[str, Any], *, source_manifest_id: str
) -> list[HourlyDemandRecord]:
    response = payload.get("response", {})
    rows = response.get("data")
    if not isinstance(rows, list):
        raise Eia930NormalizationError("payload.response.data must be a list")
    return normalize_eia930_rows(rows, source_manifest_id=source_manifest_id)


def normalize_eia930_rows(
    rows: Iterable[dict[str, Any]], *, source_manifest_id: str
) -> list[HourlyDemandRecord]:
    """Normalize API rows, including explicit fall-DST duplicate-hour handling."""

    by_period: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.get("respondent") != PJM_BA_CODE:
            raise Eia930NormalizationError("all MVP EIA-930 rows must have respondent=PJM")
        period = row.get("period")
        data_type = row.get("type")
        if not isinstance(period, str) or not isinstance(data_type, str):
            raise Eia930NormalizationError("EIA row requires string period and type")
        if data_type in TYPE_TO_FIELD:
            by_period[period][data_type].append(row)

    output: list[HourlyDemandRecord] = []
    for period, typed_rows in sorted(by_period.items()):
        demand_rows = typed_rows.get("D", [])
        if not demand_rows or all(row.get("value") in (None, "", "NA") for row in demand_rows):
            continue
        occurrences = len(demand_rows)
        for data_type, values in typed_rows.items():
            if len(values) not in (1, occurrences):
                raise Eia930NormalizationError(
                    f"period {period} has {len(values)} {data_type} rows but {occurrences} demand rows"
                )
        utc_candidates = _resolve_period_occurrences(period, occurrences)
        for occurrence_index, interval_end_utc in enumerate(utc_candidates):
            values: dict[str, float | None] = {}
            for data_type, field_name in TYPE_TO_FIELD.items():
                candidates = typed_rows.get(data_type, [])
                if not candidates:
                    values[field_name] = None
                    continue
                row = candidates[occurrence_index if len(candidates) == occurrences else 0]
                values[field_name] = _value_to_mw(row, period=period, data_type=data_type)
            # EIA-930 period labels use an uninterrupted Eastern Standard Time
            # clock. A duplicate fall hour, if present in a source vintage, is
            # retained as actual DST occurrences; ordinary rows use UTC-05:00.
            local_offset = timedelta(hours=-5) if occurrences == 1 else _pjm_utc_offset(interval_end_utc)
            output.append(
                HourlyDemandRecord(
                    ba_code=PJM_BA_CODE,
                    interval_end_local=(interval_end_utc + local_offset).replace(tzinfo=timezone(local_offset)),
                    interval_end_utc=interval_end_utc,
                    reporting_timezone=PJM_TIMEZONE,
                    demand_mw=_required_value(values["demand_mw"], period, "D"),
                    demand_forecast_mw=values["demand_forecast_mw"],
                    net_generation_mw=values["net_generation_mw"],
                    total_interchange_mw=values["total_interchange_mw"],
                    source_manifest_id=source_manifest_id,
                )
            )
    return sorted(output, key=lambda record: record.interval_end_utc)


def assess_eia930_quality(
    raw_rows: Iterable[dict[str, Any]],
    records: Iterable[HourlyDemandRecord],
    *,
    prior_revision_count: int = 0,
) -> Eia930QualityReport:
    raw_rows = list(raw_rows)
    records = sorted(records, key=lambda record: record.interval_end_utc)
    demand_period_counts: dict[str, int] = defaultdict(int)
    missing_demand_value_count = 0
    zero_count = 0
    negative_count = 0
    for row in raw_rows:
        if row.get("type") != "D":
            continue
        period = row.get("period")
        if isinstance(period, str):
            demand_period_counts[period] += 1
        if row.get("value") in (None, "", "NA"):
            missing_demand_value_count += 1
            continue
        value = _parse_float(row.get("value"), field_name="raw demand value")
        if value == 0:
            zero_count += 1
        if value < 0:
            negative_count += 1

    missing: list[str] = []
    if len(records) > 1:
        current = records[0].interval_end_utc
        for record in records[1:]:
            current += timedelta(hours=1)
            while current < record.interval_end_utc:
                missing.append(current.isoformat())
                current += timedelta(hours=1)
            current = record.interval_end_utc

    outliers = _robust_outliers(records)
    return Eia930QualityReport(
        raw_row_count=len(raw_rows),
        normalized_hour_count=len(records),
        first_interval_end_utc=records[0].interval_end_utc.isoformat() if records else None,
        last_interval_end_utc=records[-1].interval_end_utc.isoformat() if records else None,
        missing_interval_count=len(missing),
        missing_intervals_utc=tuple(missing),
        duplicate_local_period_count=sum(count - 1 for count in demand_period_counts.values() if count > 1),
        prior_revision_count=prior_revision_count,
        missing_demand_value_count=missing_demand_value_count,
        zero_demand_count=zero_count,
        negative_demand_count=negative_count,
        outlier_interval_count=len(outliers),
        outlier_intervals_utc=tuple(outliers),
    )


def _resolve_period_occurrences(period: str, occurrences: int) -> list[datetime]:
    local_wall_time = _parse_eia_period(period)
    if occurrences == 1:
        return [(local_wall_time + timedelta(hours=5)).replace(tzinfo=UTC)]
    candidates: list[datetime] = []
    for offset in (timedelta(hours=-4), timedelta(hours=-5)):
        candidate = (local_wall_time - offset).replace(tzinfo=UTC)
        if _pjm_utc_offset(candidate) == offset:
            candidates.append(candidate)
    candidates = sorted(set(candidates))
    if not candidates:
        raise Eia930NormalizationError(f"period {period} is not a valid PJM local hour")
    if occurrences != 2:
        raise Eia930NormalizationError(f"ambiguous fall-DST period {period} must occur exactly twice")
    return candidates


def _parse_eia_period(period: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(period)
    except ValueError as error:
        raise Eia930NormalizationError(f"invalid EIA period {period!r}") from error
    if parsed.tzinfo is not None:
        raise Eia930NormalizationError("EIA hourly period must be a local timestamp without offset")
    return parsed


def _value_to_mw(row: dict[str, Any], *, period: str, data_type: str) -> float | None:
    units = str(row.get("value-units", "")).strip().lower()
    if units != VALUE_UNITS:
        raise Eia930NormalizationError(
            f"period {period} type {data_type} has unsupported units {units!r}; expected megawatthours"
        )
    if row.get("value") in (None, "", "NA"):
        return None
    value = _parse_float(row.get("value"), field_name=f"period {period} type {data_type}")
    # EIA's value is energy integrated over exactly one hour. Divide by one hour
    # explicitly to obtain the canonical hourly-average MW measure.
    return value / 1.0


def _required_value(value: float | None, period: str, data_type: str) -> float:
    if value is None:
        raise Eia930NormalizationError(f"period {period} is missing required {data_type} value")
    return value


def _parse_float(value: Any, *, field_name: str) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as error:
        raise Eia930NormalizationError(f"{field_name} is not numeric") from error
    if not isfinite(parsed):
        raise Eia930NormalizationError(f"{field_name} must be finite")
    return parsed


def _robust_outliers(records: Iterable[HourlyDemandRecord]) -> list[str]:
    records = list(records)
    if len(records) < 5:
        return []
    values = [record.demand_mw for record in records]
    center = median(values)
    deviations = [abs(value - center) for value in values]
    mad = median(deviations)
    if mad == 0:
        return []
    scale = 1.4826 * mad
    return [
        record.interval_end_utc.isoformat()
        for record in records
        if abs(record.demand_mw - center) > 6 * scale
    ]


def _pjm_utc_offset(instant_utc: datetime) -> timedelta:
    year = instant_utc.astimezone(UTC).year
    march_first = datetime(year, 3, 1)
    march_sunday_offset = (6 - march_first.weekday()) % 7
    second_sunday_march = 1 + march_sunday_offset + 7
    november_first = datetime(year, 11, 1)
    november_sunday_offset = (6 - november_first.weekday()) % 7
    first_sunday_november = 1 + november_sunday_offset
    dst_start_utc = datetime(year, 3, second_sunday_march, 7, tzinfo=UTC)
    dst_end_utc = datetime(year, 11, first_sunday_november, 6, tzinfo=UTC)
    return timedelta(hours=-4 if dst_start_utc <= instant_utc.astimezone(UTC) < dst_end_utc else -5)


def _sanitize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    sanitized = json.loads(json.dumps(payload))
    params = sanitized.get("request", {}).get("params")
    if isinstance(params, dict):
        params.pop("api_key", None)
    return sanitized


def _read_dotenv_value(name: str, path: Path = Path(".env")) -> str | None:
    """Read one simple KEY=VALUE entry from a local, Git-ignored .env file."""

    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        if key.strip() == name:
            return value.strip().strip('"').strip("'") or None
    return None


def _canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _safe_period(period: str) -> str:
    return period.replace("-", "").replace(":", "").replace("T", "_")


def _manifest_to_json(manifest: SourceManifest) -> dict[str, Any]:
    result = asdict(manifest)
    for key, value in list(result.items()):
        if isinstance(value, datetime):
            result[key] = value.isoformat()
    return result


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="Download and normalize EIA-930 PJM region-data")
    parser.add_argument("--start", required=True, help="EIA local start, e.g. 2025-01-01T00")
    parser.add_argument("--end", required=True, help="EIA local end, e.g. 2025-01-31T23")
    parser.add_argument("--api-key", help="EIA API key; defaults to EIA_API_KEY")
    parser.add_argument("--cache-root", default="data/raw/eia930")
    parser.add_argument("--database-path", type=Path, help="Optional local SQLite database for normalized records")
    parser.add_argument("--force", action="store_true", help="Write raw payload even if its content hash exists")
    parser.add_argument(
        "--data-types",
        nargs="+",
        default=("D", "DF", "NG", "TI"),
        choices=tuple(TYPE_TO_FIELD),
        help="EIA series to retrieve; demand D is required",
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    result = ingest_pjm_eia930(
        start=args.start,
        end=args.end,
        cache_root=Path(args.cache_root),
        api_key=args.api_key,
        force=args.force,
        data_types=tuple(args.data_types),
        database_path=args.database_path,
    )
    print(json.dumps({
        "raw_path": str(result.raw_path),
        "manifest_path": str(result.manifest_path),
        "quality_report_path": str(result.quality_report_path),
        "normalized_hour_count": len(result.records),
    }, indent=2))


if __name__ == "__main__":
    main()
