"""Registry-driven immutable acquisition snapshots.

Phase 2 is the only full-study workflow allowed to use the network.  This
module deliberately stores source bytes before any parsing or normalization.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import socket
from time import sleep
from typing import Any, Callable, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import Request, urlopen


USER_AGENT = "us-grid-ai-load-stress-test/0.2 (+https://github.com/bockuden)"
SNAPSHOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
ZIP_MAGIC = b"PK\x03\x04"


class AcquisitionError(RuntimeError):
    """Base error for the V2 acquisition workflow."""


class SnapshotIntegrityError(AcquisitionError):
    """Raised when immutable snapshot contents do not match their manifests."""


class SnapshotIncompleteError(AcquisitionError):
    """Raised when a registry artifact has no executable acquisition target."""


class DownloadError(AcquisitionError):
    """Raised when an official artifact cannot be downloaded and validated."""


@dataclass(frozen=True, slots=True)
class DownloadResponse:
    content: bytes
    final_url: str
    media_type: str | None = None


Transport = Callable[[str, float], DownloadResponse]


def _default_transport(url: str, timeout_seconds: float) -> DownloadResponse:
    if not url.startswith("https://"):
        raise DownloadError(f"source URL must use HTTPS: {url}")
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/pdf, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/zip, */*",
        },
    )
    with urlopen(request, timeout=timeout_seconds) as response:  # nosec B310: HTTPS checked above
        media_type = response.headers.get_content_type()
        return DownloadResponse(response.read(), response.geturl(), media_type)


def acquire_snapshot(
    snapshot_id: str,
    *,
    registry_path: Path = Path("configs/v2_source_registry.json"),
    targets_path: Path = Path("configs/v2_acquisition_targets.json"),
    output_root: Path = Path("data/raw/snapshots"),
    cache_root: Path = Path("data/cache/v2_acquisition"),
    transport: Transport | None = None,
    timeout_seconds: float = 90.0,
    max_attempts: int = 4,
) -> dict[str, Any]:
    """Acquire the complete registry into one immutable, checksummed snapshot.

    An accepted snapshot is never modified. Repeating the same command verifies
    and returns it. Failed runs leave only an ignored ``.partial`` directory;
    successfully downloaded content remains reusable in the content cache.
    """

    if not SNAPSHOT_ID_RE.fullmatch(snapshot_id):
        raise AcquisitionError("snapshot_id must contain only letters, digits, dot, underscore, or hyphen")
    registry_path = Path(registry_path)
    targets_path = Path(targets_path)
    output_root = Path(output_root)
    cache_root = Path(cache_root)
    final_dir = output_root / snapshot_id
    final_index = final_dir / "snapshot-index.json"
    if final_index.is_file():
        return verify_snapshot(final_index)
    if final_dir.exists():
        raise SnapshotIntegrityError(f"snapshot directory exists without a final index: {final_dir}")

    registry_bytes = registry_path.read_bytes()
    targets_bytes = targets_path.read_bytes()
    registry = json.loads(registry_bytes)
    target_config = json.loads(targets_bytes)
    if target_config.get("registry_id") != registry.get("registry_id"):
        raise SnapshotIncompleteError("acquisition targets do not match the source registry id")
    if str(registry.get("registry_id", "")).startswith("v3-"):
        from grid_stress_test.contracts.v3 import validate_v3_registry_and_targets

        validate_v3_registry_and_targets(
            registry,
            target_config,
            snapshot_id=snapshot_id,
        )
    if str(registry.get("registry_id", "")).startswith("v4-"):
        from grid_stress_test.contracts.v4 import validate_v4_registry_and_targets

        validate_v4_registry_and_targets(registry, target_config, snapshot_id=snapshot_id)
    target_by_id = target_config.get("artifacts", {})
    _validate_target_coverage(registry, target_by_id)

    partial_dir = output_root / f".{snapshot_id}.partial"
    partial_dir.mkdir(parents=True, exist_ok=True)
    (partial_dir / "manifests").mkdir(exist_ok=True)
    retrieved_at = datetime.now(UTC).isoformat()
    secret_values = tuple(value for value in (_read_secret("EIA_API_KEY"),) if value)
    transport = transport or _default_transport
    artifact_entries: list[dict[str, Any]] = []
    run_failures: list[dict[str, str]] = []
    failed_hosts: set[str] = set()

    try:
        is_v4_registry = str(registry.get("registry_id", "")).startswith("v4-")
        for artifact in registry["artifacts"]:
            artifact_id = artifact["id"]
            if is_v4_registry and artifact.get("requirement") != "required":
                artifact_entries.append(_excluded_entry(snapshot_id, artifact, retrieved_at))
                continue
            if artifact["availability"] == "not_yet_published":
                artifact_entries.append(_unavailable_entry(snapshot_id, artifact, retrieved_at))
                continue
            try:
                specification = target_by_id.get(artifact_id)
                targets = _materialize_targets(artifact, specification)
                members: list[dict[str, Any]] = []
                for target in targets:
                    reused_member = _reuse_partial_member(partial_dir, artifact["id"], target)
                    if reused_member is not None:
                        members.append(reused_member)
                        continue
                    host = urlsplit(target["url"]).hostname or ""
                    if host in failed_hosts:
                        raise DownloadError(f"host skipped after an earlier network failure: {host}")
                    try:
                        response, provenance = _obtain_target(
                            target,
                            artifact=artifact,
                            transport=transport,
                            timeout_seconds=timeout_seconds,
                            max_attempts=max_attempts,
                        )
                    except (DownloadError, HTTPError, URLError, TimeoutError, OSError) as error:
                        if _is_dns_failure(error):
                            failed_hosts.add(host)
                        raise
                    _reject_secrets(response.content, secret_values)
                    expected_format = target.get("format") or artifact["format"]
                    _validate_content(response.content, expected_format, response.media_type)
                    member = _persist_member(
                        snapshot_id=snapshot_id,
                        artifact=artifact,
                        target=target,
                        response=response,
                        provenance=provenance,
                        retrieved_at=retrieved_at,
                        partial_dir=partial_dir,
                        cache_root=cache_root,
                    )
                    members.append(member)
                artifact_entries.append(
                    {
                        "artifact_id": artifact_id,
                        "availability": "downloaded",
                        "requirement": artifact["requirement"],
                        "member_count": len(members),
                        "members": members,
                    }
                )
            except SnapshotIntegrityError:
                raise
            except Exception as error:
                run_failures.append(
                    {
                        "artifact_id": artifact_id,
                        "requirement": artifact["requirement"],
                        "error_type": type(error).__name__,
                        "message": _redact(str(error), secret_values),
                    }
                )

        if run_failures:
            raise SnapshotIncompleteError(
                f"{len(run_failures)} registry artifacts could not be acquired; see acquisition-failure.json"
            )

        index = _build_index(
            snapshot_id=snapshot_id,
            registry=registry,
            registry_bytes=registry_bytes,
            targets_bytes=targets_bytes,
            retrieved_at=retrieved_at,
            artifacts=artifact_entries,
        )
        failure_path = partial_dir / "acquisition-failure.json"
        if failure_path.exists():
            failure_path.unlink()
        _write_json(partial_dir / "snapshot-index.json", index)
        output_root.mkdir(parents=True, exist_ok=True)
        partial_dir.replace(final_dir)
        return verify_snapshot(final_dir / "snapshot-index.json")
    except BaseException as error:
        _write_failure_record(
            partial_dir=partial_dir,
            snapshot_id=snapshot_id,
            error=error,
            artifact_entries=artifact_entries,
            run_failures=run_failures,
            secret_values=secret_values,
        )
        raise


def verify_snapshot(index_path: Path, *, secret_values: Iterable[str] = ()) -> dict[str, Any]:
    """Verify every immutable member hash, size, and required registry state."""

    index_path = Path(index_path)
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if index.get("state") != "complete":
        raise SnapshotIntegrityError("snapshot index is not complete")
    root = index_path.parent
    member_total = 0
    for artifact in index.get("artifacts", []):
        availability = artifact.get("availability")
        if availability == "excluded":
            if artifact.get("requirement") == "required":
                raise SnapshotIntegrityError(f"required artifact cannot be excluded: {artifact.get('artifact_id')}")
            continue
        if availability == "unavailable":
            if artifact.get("registered_state") != "not_yet_published":
                raise SnapshotIntegrityError(f"unregistered unavailable state for {artifact.get('artifact_id')}")
            continue
        if availability != "downloaded" or not artifact.get("members"):
            raise SnapshotIntegrityError(f"artifact is neither downloaded nor explicitly unavailable: {artifact}")
        for member in artifact["members"]:
            path = root / member["local_path"]
            if not path.is_file():
                raise SnapshotIntegrityError(f"missing snapshot member: {path}")
            content = path.read_bytes()
            if len(content) != member["content_length"]:
                raise SnapshotIntegrityError(f"content length mismatch: {path}")
            if sha256(content).hexdigest() != member["sha256"]:
                raise SnapshotIntegrityError(f"SHA-256 mismatch: {path}")
            _reject_secrets(content, tuple(secret_values))
            member_total += 1
    if member_total != index.get("summary", {}).get("downloaded_members"):
        raise SnapshotIntegrityError("snapshot member count does not match summary")
    if str(index.get("registry_id", "")).startswith("v3-"):
        from grid_stress_test.contracts.v3 import validate_v3_snapshot_index

        validate_v3_snapshot_index(index, snapshot_root=root)
    if str(index.get("registry_id", "")).startswith("v4-"):
        from grid_stress_test.contracts.v4 import validate_v4_snapshot_index

        validate_v4_snapshot_index(index)
    return index


def _validate_target_coverage(registry: dict[str, Any], target_by_id: dict[str, Any]) -> None:
    missing: list[str] = []
    is_v4_registry = str(registry.get("registry_id", "")).startswith("v4-")
    for artifact in registry["artifacts"]:
        if is_v4_registry and artifact.get("requirement") != "required":
            continue
        if artifact["availability"] == "not_yet_published":
            continue
        if artifact.get("format") == "json_api":
            if artifact["id"] not in target_by_id:
                missing.append(artifact["id"])
            continue
        if artifact.get("artifact_url") and artifact.get("format") != "artifact_bundle":
            continue
        if artifact["id"] not in target_by_id:
            missing.append(artifact["id"])
    if missing:
        raise SnapshotIncompleteError("missing executable acquisition targets: " + ", ".join(missing))


def _materialize_targets(artifact: dict[str, Any], specification: dict[str, Any] | None) -> list[dict[str, Any]]:
    if specification:
        targets = specification.get("targets", [])
        if targets:
            return [expanded for target in targets for expanded in _expand_partitioned_target(target)]
    url = artifact.get("artifact_url")
    if url and artifact.get("format") != "artifact_bundle":
        return [{"member_id": artifact["id"], "url": url, "format": artifact["format"]}]
    raise SnapshotIncompleteError(f"artifact {artifact['id']} has no acquisition targets")


def _expand_partitioned_target(target: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn a compact monthly EIA definition into independently resumable members."""
    if target.get("partition") != "monthly":
        return [target]
    try:
        start = datetime.strptime(target["start_month"], "%Y-%m")
        end = datetime.strptime(target["end_month"], "%Y-%m")
    except (KeyError, ValueError) as error:
        raise SnapshotIncompleteError("monthly target requires YYYY-MM start_month and end_month") from error
    if start > end:
        raise SnapshotIncompleteError("monthly target start_month must not be after end_month")
    prefix = str(target.get("member_id_prefix", "")).strip()
    if not prefix:
        raise SnapshotIncompleteError("monthly target requires member_id_prefix")
    expanded: list[dict[str, Any]] = []
    current = start
    while current <= end:
        next_month = datetime(current.year + (current.month == 12), 1 if current.month == 12 else current.month + 1, 1)
        row = {key: value for key, value in target.items() if key not in {"partition", "start_month", "end_month", "member_id_prefix"}}
        row["member_id"] = f"{prefix}_{current:%Y_%m}"
        row["start"] = f"{current:%Y-%m-01T00}"
        row["end"] = f"{next_month - datetime.resolution:%Y-%m-%dT%H}"
        expanded.append(row)
        current = next_month
    return expanded


def _obtain_target(
    target: dict[str, Any],
    *,
    artifact: dict[str, Any],
    transport: Transport,
    timeout_seconds: float,
    max_attempts: int,
) -> tuple[DownloadResponse, str]:
    for candidate in _local_candidates(target, artifact):
        path = Path(candidate)
        if path.is_file():
            content = path.read_bytes()
            expected_sha256 = target.get("expected_sha256")
            if expected_sha256 and sha256(content).hexdigest() != expected_sha256:
                continue
            provenance = "local_verified_source" if expected_sha256 else "manual_staged_source"
            return DownloadResponse(content, target["url"], _guess_media_type(path.name)), provenance
    if target.get("mode") == "eia930_api":
        return _download_eia930(target), "network_api"
    last_error: Exception | None = None
    for candidate_url in _network_urls(target):
        for attempt in range(1, max_attempts + 1):
            try:
                response = transport(candidate_url, timeout_seconds)
                if not response.content:
                    raise DownloadError("received an empty response")
                return response, "network"
            except (HTTPError, URLError, TimeoutError, DownloadError, OSError) as error:
                last_error = error
                if attempt < max_attempts:
                    sleep(min(8.0, 0.75 * (2 ** (attempt - 1))))
    raise DownloadError(f"failed after {max_attempts} attempts across official URLs: {_network_urls(target)}: {last_error}") from last_error


def manual_source_path(artifact: dict[str, Any], target: dict[str, Any]) -> Path:
    """Stable ignored staging path for a public file saved through a browser."""

    expected_format = target.get("format") or artifact["format"]
    extension = _extension(target["url"], expected_format)
    return Path("data/raw/manual_sources") / artifact["id"] / f"{_safe_name(target['member_id'])}{extension}"


def manual_acquisition_plan(
    *,
    registry_path: Path = Path("configs/v2_source_registry.json"),
    targets_path: Path = Path("configs/v2_acquisition_targets.json"),
) -> list[dict[str, str]]:
    """List browser-staging locations for every published registry member."""

    registry = json.loads(Path(registry_path).read_text(encoding="utf-8"))
    target_config = json.loads(Path(targets_path).read_text(encoding="utf-8"))
    if target_config.get("registry_id") != registry.get("registry_id"):
        raise SnapshotIncompleteError("acquisition targets do not match the source registry id")
    if str(registry.get("registry_id", "")).startswith("v3-"):
        from grid_stress_test.contracts.v3 import validate_v3_registry_and_targets

        validate_v3_registry_and_targets(registry, target_config)
    target_by_id = target_config.get("artifacts", {})
    _validate_target_coverage(registry, target_by_id)
    rows: list[dict[str, str]] = []
    for artifact in registry["artifacts"]:
        if artifact["availability"] == "not_yet_published":
            continue
        for target in _materialize_targets(artifact, target_by_id.get(artifact["id"])):
            rows.append(
                {
                    "artifact_id": artifact["id"],
                    "member_id": target["member_id"],
                    "format": target.get("format") or artifact["format"],
                    "source_page_url": artifact["source_page_url"],
                    "download_url": target["url"],
                    "staging_path": manual_source_path(artifact, target).as_posix(),
                }
            )
    return rows


def _local_candidates(target: dict[str, Any], artifact: dict[str, Any]) -> list[str]:
    configured = [str(path) for path in target.get("local_candidates", [])]
    manual = manual_source_path(artifact, target).as_posix()
    return configured if manual in configured else [*configured, manual]


def _network_urls(target: dict[str, Any]) -> list[str]:
    """Deduplicate the primary and documented official fallback endpoints."""

    return list(dict.fromkeys([target["url"], *target.get("fallback_urls", [])]))


def _download_eia930(target: dict[str, Any]) -> DownloadResponse:
    from grid_stress_test.ingestion.eia930 import API_ROUTE, Eia930Client

    client = Eia930Client(page_length=int(target.get("page_length", 5_000)))
    payload = client.fetch_region_data(
        start=target["start"],
        end=target["end"],
        respondent=target.get("respondent"),
        data_types=tuple(target.get("data_types", ["D", "DF", "NG", "TI"])),
    )
    content = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    return DownloadResponse(content, API_ROUTE, "application/json")


def _persist_member(
    *,
    snapshot_id: str,
    artifact: dict[str, Any],
    target: dict[str, Any],
    response: DownloadResponse,
    provenance: str,
    retrieved_at: str,
    partial_dir: Path,
    cache_root: Path,
) -> dict[str, Any]:
    digest = sha256(response.content).hexdigest()
    extension = _extension(response.final_url, target.get("format") or artifact["format"])
    cache_path = cache_root / digest[:2] / f"{digest}{extension}"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path.exists():
        if sha256(cache_path.read_bytes()).hexdigest() != digest:
            raise SnapshotIntegrityError(f"content-addressed cache corruption: {cache_path}")
    else:
        cache_path.write_bytes(response.content)

    member_id = target["member_id"]
    relative_path = Path("artifacts") / artifact["id"] / f"{_safe_name(member_id)}{extension}"
    destination = partial_dir / relative_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if sha256(destination.read_bytes()).hexdigest() != digest:
            raise SnapshotIntegrityError(f"partial member changed content: {destination}")
    else:
        try:
            os.link(cache_path, destination)
        except OSError:
            shutil.copy2(cache_path, destination)

    media_type = response.media_type or _guess_media_type(destination.name)
    manifest = {
        "schema_version": 1,
        "snapshot_id": snapshot_id,
        "source_manifest_id": f"{snapshot_id}:{artifact['id']}:{member_id}:{digest[:12]}",
        "artifact_id": artifact["id"],
        "member_id": member_id,
        "organization": artifact["organization"],
        "family": artifact["family"],
        "requirement": artifact["requirement"],
        "registered_url": target["url"],
        "final_url": _strip_query_secrets(response.final_url),
        "published_at": artifact.get("published_on"),
        "publication_date_status": (
            "registered"
            if artifact.get("published_on")
            else artifact.get("publication_date_status", "not_provided_by_source_registry")
        ),
        "retrieved_at": retrieved_at,
        "sha256": digest,
        "content_length": len(response.content),
        "media_type": media_type,
        "format": target.get("format") or artifact["format"],
        "scope": artifact["scope"],
        "period": artifact.get("period", artifact.get("scope", "not_declared")),
        "units": artifact["units"],
        "local_path": relative_path.as_posix(),
        "acquisition_provenance": provenance,
    }
    manifest_path = partial_dir / "manifests" / f"{artifact['id']}--{_safe_name(member_id)}.json"
    _write_json(manifest_path, manifest)
    return manifest


def _reuse_partial_member(partial_dir: Path, artifact_id: str, target: dict[str, Any]) -> dict[str, Any] | None:
    """Reuse an already verified member after a prior interrupted acquisition."""

    manifest_path = partial_dir / "manifests" / f"{artifact_id}--{_safe_name(target['member_id'])}.json"
    if not manifest_path.is_file():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("artifact_id") != artifact_id or manifest.get("registered_url") != target["url"]:
        return None
    path = partial_dir / manifest.get("local_path", "")
    if not path.is_file():
        return None
    content = path.read_bytes()
    if len(content) != manifest.get("content_length"):
        raise SnapshotIntegrityError(f"partial content length mismatch: {path}")
    if sha256(content).hexdigest() != manifest.get("sha256"):
        raise SnapshotIntegrityError(f"partial SHA-256 mismatch: {path}")
    return manifest


def _unavailable_entry(snapshot_id: str, artifact: dict[str, Any], retrieved_at: str) -> dict[str, Any]:
    return {
        "snapshot_id": snapshot_id,
        "artifact_id": artifact["id"],
        "availability": "unavailable",
        "registered_state": artifact["availability"],
        "requirement": artifact["requirement"],
        "checked_at": retrieved_at,
        "source_page_url": artifact["source_page_url"],
        "period": artifact["period"],
        "policy": artifact.get("notes", "Downstream output must remain not_assessable."),
    }


def _excluded_entry(snapshot_id: str, artifact: dict[str, Any], retrieved_at: str) -> dict[str, Any]:
    """Record an intentional non-network source boundary in the snapshot index."""
    return {
        "snapshot_id": snapshot_id,
        "artifact_id": artifact["id"],
        "availability": "excluded",
        "requirement": artifact["requirement"],
        "checked_at": retrieved_at,
        "source_page_url": artifact["source_page_url"],
        "reason": artifact.get("policy") or artifact.get("classification") or "not a required automatic artifact",
    }


def _write_failure_record(
    *,
    partial_dir: Path,
    snapshot_id: str,
    error: BaseException,
    artifact_entries: list[dict[str, Any]],
    run_failures: list[dict[str, str]],
    secret_values: Iterable[str],
) -> None:
    message = str(error).strip() or ("interrupted by user" if isinstance(error, KeyboardInterrupt) else type(error).__name__)
    _write_json(
        partial_dir / "acquisition-failure.json",
        {
            "snapshot_id": snapshot_id,
            "failed_at": datetime.now(UTC).isoformat(),
            "error_type": type(error).__name__,
            "message": _redact(message, secret_values),
            "completed_artifacts": [entry["artifact_id"] for entry in artifact_entries],
            "failures": run_failures,
        },
    )


def _build_index(
    *,
    snapshot_id: str,
    registry: dict[str, Any],
    registry_bytes: bytes,
    targets_bytes: bytes,
    retrieved_at: str,
    artifacts: list[dict[str, Any]],
) -> dict[str, Any]:
    downloaded = [row for row in artifacts if row["availability"] == "downloaded"]
    unavailable = [row for row in artifacts if row["availability"] == "unavailable"]
    excluded = [row for row in artifacts if row["availability"] == "excluded"]
    required = [row for row in artifacts if row["requirement"] == "required"]
    return {
        "schema_version": 1,
        "snapshot_id": snapshot_id,
        "state": "complete",
        "created_at": retrieved_at,
        "registry_id": registry["registry_id"],
        "registry_sha256": sha256(registry_bytes).hexdigest(),
        "acquisition_targets_sha256": sha256(targets_bytes).hexdigest(),
        "network_boundary": "Only this acquisition created network-backed full-study artifacts; downstream phases are offline-only.",
        "summary": {
            "registry_artifacts": len(artifacts),
            "required_artifacts": len(required),
            "downloaded_artifacts": len(downloaded),
            "downloaded_members": sum(row["member_count"] for row in downloaded),
            "explicitly_unavailable_artifacts": len(unavailable),
            "excluded_non_required_artifacts": len(excluded),
        },
        "artifacts": artifacts,
    }


def _validate_content(content: bytes, expected_format: str, media_type: str | None) -> None:
    if not content:
        raise DownloadError("artifact is empty")
    format_tokens = set(expected_format.split("_"))
    if "pdf" in format_tokens and len(format_tokens) == 1 and not content.startswith(b"%PDF"):
        raise DownloadError("expected PDF magic bytes")
    if expected_format in {"xlsx", "zip_xlsx", "zip"} and not content.startswith(ZIP_MAGIC):
        raise DownloadError("expected ZIP/XLSX magic bytes")
    if expected_format == "json_api":
        try:
            json.loads(content)
        except json.JSONDecodeError as error:
            raise DownloadError("expected valid JSON") from error
    if media_type == "text/html" and expected_format not in {"html", "html_xlsx_pdf"}:
        raise DownloadError("received HTML for a non-HTML artifact")


def _reject_secrets(content: bytes, secret_values: tuple[str, ...]) -> None:
    for secret in secret_values:
        if secret and secret.encode("utf-8") in content:
            raise SnapshotIntegrityError("credential value detected in snapshot content")


def _read_secret(name: str) -> str | None:
    value = os.environ.get(name)
    if value:
        return value
    path = Path(".env")
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and stripped.partition("=")[0].strip() == name:
            return stripped.partition("=")[2].strip().strip("\"'") or None
    return None


def _strip_query_secrets(url: str) -> str:
    parts = urlsplit(url)
    safe_query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not any(token in key.lower() for token in ("api_key", "token", "signature", "authorization"))
    ]
    return parts._replace(query=urlencode(safe_query), fragment="").geturl()


def _redact(message: str, secrets: Iterable[str]) -> str:
    for secret in secrets:
        if secret:
            message = message.replace(secret, "[REDACTED]")
    return message


def _is_dns_failure(error: BaseException | None) -> bool:
    """Return true only for host-wide DNS failures, not path-specific HTTP errors."""

    seen: set[int] = set()
    current = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, socket.gaierror):
            return True
        if isinstance(current, URLError) and isinstance(current.reason, socket.gaierror):
            return True
        current = current.__cause__ or current.__context__
    return False


def _extension(url: str, expected_format: str) -> str:
    suffix = Path(urlsplit(url).path).suffix.lower()
    if suffix in {".pdf", ".xlsx", ".xls", ".zip", ".json", ".html", ".htm"}:
        return suffix
    return {
        "pdf": ".pdf",
        "xlsx": ".xlsx",
        "zip_xlsx": ".zip",
        "json_api": ".json",
        "html": ".html",
    }.get(expected_format, ".bin")


def _guess_media_type(name: str) -> str:
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-.") or "artifact"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
