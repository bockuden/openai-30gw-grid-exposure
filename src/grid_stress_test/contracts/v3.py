"""Machine-enforced V3 ISO-NE boundary and migration quarantine."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any, Iterable
from urllib.parse import urlsplit


DEFAULT_REGISTRY_PATH = Path("configs/v3_source_registry.json")
DEFAULT_TARGETS_PATH = Path("configs/v3_acquisition_targets.json")
DEFAULT_SCOPE_PATH = Path("configs/v3_scope.json")
DEFAULT_DATA_CONTRACTS_PATH = Path("configs/v3_data_contracts.json")
DEFAULT_QUARANTINE_PATH = Path("configs/v3_quarantine.json")
DEFAULT_COMPONENT_MAP_PATH = Path("configs/v3_component_map.json")


class V3ContractError(ValueError):
    """Raised before a legacy or boundary-incompatible input enters V3."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise V3ContractError(message)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _contains_token(value: str, token: str) -> bool:
    lowered = value.lower()
    token = token.lower()
    if token.endswith("_"):
        return token in lowered
    return re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", lowered) is not None


def _reject_tokens(values: Iterable[str], tokens: Iterable[str], field_name: str) -> None:
    for value in values:
        for token in tokens:
            _require(
                not _contains_token(str(value), str(token)),
                f"{field_name} contains quarantined token {token!r}: {value!r}",
            )


def _host_is_listed(host: str, listed: Iterable[str]) -> bool:
    host = host.lower()
    return any(host == item.lower() or host.endswith("." + item.lower()) for item in listed)


def _validate_url(url: str, quarantine: dict[str, Any], field_name: str) -> None:
    parsed = urlsplit(url)
    _require(parsed.scheme == "https", f"{field_name} must use HTTPS: {url}")
    host = parsed.hostname or ""
    _require(host, f"{field_name} must contain a host: {url}")
    _require(
        not _host_is_listed(host, quarantine["forbidden_source_hosts"]),
        f"{field_name} uses a quarantined source host: {host}",
    )
    _require(
        _host_is_listed(host, quarantine["permitted_source_hosts"]),
        f"{field_name} uses a host outside the V3 allowlist: {host}",
    )


def validate_v3_registry_and_targets(
    registry: dict[str, Any],
    targets: dict[str, Any],
    *,
    quarantine: dict[str, Any] | None = None,
    snapshot_id: str | None = None,
) -> None:
    """Reject legacy sources, units, members, and snapshot names before network I/O."""

    quarantine = quarantine or _load(DEFAULT_QUARANTINE_PATH)
    registry_id = registry.get("registry_id")
    _require(registry_id == quarantine["active_registry_id"], "V3 registry_id is not the active frozen registry")
    _require(targets.get("registry_id") == registry_id, "V3 acquisition targets do not match registry_id")
    _require("ISO New England" in registry.get("study_boundary", ""), "V3 study boundary must be ISO New England")

    if snapshot_id is not None:
        _require(
            re.fullmatch(quarantine["v3_snapshot_id_pattern"], snapshot_id) is not None,
            f"V3 snapshot_id does not match {quarantine['v3_snapshot_id_pattern']}: {snapshot_id}",
        )

    artifacts = registry.get("artifacts", [])
    _require(bool(artifacts), "V3 registry must contain artifacts")
    artifact_ids = [str(artifact.get("id", "")) for artifact in artifacts]
    _require(len(artifact_ids) == len(set(artifact_ids)), "V3 artifact IDs must be unique")
    _reject_tokens(artifact_ids, quarantine["forbidden_artifact_terms"], "artifact_id")
    _require(set(targets.get("artifacts", {})) == set(artifact_ids), "V3 target coverage must exactly match registry artifacts")

    for artifact in artifacts:
        artifact_id = artifact["id"]
        _require(artifact.get("availability") == "published", f"V3 artifact is not preflight-published: {artifact_id}")
        _validate_url(artifact["artifact_url"], quarantine, f"{artifact_id}.artifact_url")
        _validate_url(artifact["source_page_url"], quarantine, f"{artifact_id}.source_page_url")
        _reject_tokens(
            [artifact.get("scope", ""), artifact.get("organization", "")],
            ["PJM", "ERCOT", "PJM_RTO"],
            f"{artifact_id} boundary metadata",
        )
        _reject_tokens(
            [str(unit) for unit in artifact.get("units", [])],
            quarantine["forbidden_capacity_tokens"],
            f"{artifact_id}.units",
        )

        specification = targets["artifacts"][artifact_id]
        configured_targets = specification.get("targets", [])
        _require(bool(configured_targets), f"V3 artifact has no executable target: {artifact_id}")
        member_ids = [str(target.get("member_id", "")) for target in configured_targets]
        _require(len(member_ids) == len(set(member_ids)), f"duplicate V3 member_id: {artifact_id}")
        for target in configured_targets:
            _validate_url(target["url"], quarantine, f"{artifact_id}.{target.get('member_id')}.url")
            _require(
                target.get("format") == artifact.get("format"),
                f"V3 target format does not match registry: {artifact_id}",
            )
            _reject_tokens(
                [str(target.get("member_id", ""))],
                quarantine["forbidden_artifact_terms"],
                f"{artifact_id}.member_id",
            )
            if target.get("mode") == "eia930_api":
                _require(
                    target.get("respondent") == quarantine["required_eia930_respondent"],
                    "V3 EIA-930 target must explicitly use respondent ISNE",
                )
        _require(
            len(configured_targets) == 1 and configured_targets[0].get("url") == artifact["artifact_url"],
            f"V3 executable target must exactly match the preflight-frozen artifact URL: {artifact_id}",
        )


def validate_v3_contract_files(
    *,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    targets_path: Path = DEFAULT_TARGETS_PATH,
    scope_path: Path = DEFAULT_SCOPE_PATH,
    data_contracts_path: Path = DEFAULT_DATA_CONTRACTS_PATH,
    quarantine_path: Path = DEFAULT_QUARANTINE_PATH,
    component_map_path: Path = DEFAULT_COMPONENT_MAP_PATH,
) -> None:
    """Validate the complete Phase 1 contract bundle."""

    registry = _load(registry_path)
    targets = _load(targets_path)
    scope = _load(scope_path)
    data_contracts = _load(data_contracts_path)
    quarantine = _load(quarantine_path)
    component_map = _load(component_map_path)
    validate_v3_registry_and_targets(registry, targets, quarantine=quarantine)

    _require(scope.get("region", {}).get("id") == "ISO_NE_SYSTEM", "V3 region must be ISO_NE_SYSTEM")
    _require(scope["region"].get("eia930_respondent") == "ISNE", "V3 scope must use respondent ISNE")
    _require(scope.get("forward_horizon", {}).get("unsupported_year_policy") == "not_assessable", "unsupported V3 years must be not_assessable")
    _require(
        {"summer_season", "winter_season", "capacity_commitment_period"}
        <= set(scope.get("time_contract", {})),
        "V3 time contract is incomplete",
    )
    required_measures = {
        "coincident_peak_demand_mw",
        "nameplate_mw",
        "seasonal_capability_mw",
        "icr_mw",
        "hqicc_mw",
        "net_icr_mw",
        "representative_net_icr_mw",
        "cso_mw",
    }
    _require(required_measures <= set(scope.get("measure_contracts", {})), "V3 measure contract is incomplete")
    _reject_tokens(scope["measure_contracts"].keys(), quarantine["forbidden_capacity_tokens"], "V3 measure key")
    _require(bool(scope.get("claim_policy", {}).get("prohibited")), "V3 prohibited claim policy is required")
    _require(bool(scope.get("failure_conditions")), "V3 failure conditions are required")

    required_tables = {
        "source_manifest",
        "hourly_system_demand",
        "celt_peak_forecast",
        "capacity_period_map",
        "icr_related_values",
        "fca_capacity_obligation",
        "iso_ne_membership_crosswalk",
        "generator_vintage",
        "resource_retirement",
        "large_load_assumption",
        "analysis_snapshot",
    }
    _require(required_tables <= set(data_contracts.get("contracts", {})), "V3 normalized table contracts are incomplete")
    _reject_tokens(data_contracts["contracts"].keys(), ["PJM", "ERCOT", "v2_"], "V3 table name")
    _require(bool(data_contracts.get("permitted_joins")), "V3 permitted joins are required")
    _require(bool(data_contracts.get("prohibited_joins")), "V3 prohibited joins are required")

    root = Path.cwd()
    for relative in quarantine["active_input_paths"]:
        _require((root / relative).is_file(), f"declared active V3 input path is missing: {relative}")
    for relative in quarantine["archived_non_input_paths"]:
        _require((root / relative).exists(), f"declared archived path is missing: {relative}")

    allowed_statuses = set(component_map["allowed_statuses"])
    components = component_map.get("components", [])
    _require(bool(components), "V3 component map is empty")
    component_ids = [row.get("id") for row in components]
    _require(len(component_ids) == len(set(component_ids)), "V3 component IDs must be unique")
    for component in components:
        _require(component.get("status") in allowed_statuses, f"invalid V3 component status: {component}")
        _require(bool(component.get("required_change")), f"component lacks required_change: {component.get('id')}")
        _require(bool(component.get("paths")), f"component lacks paths: {component.get('id')}")
        for relative in component["paths"]:
            _require((root / relative).exists(), f"mapped component path is missing: {relative}")


def validate_v3_snapshot_index(
    index: dict[str, Any],
    *,
    registry: dict[str, Any] | None = None,
    targets: dict[str, Any] | None = None,
    quarantine: dict[str, Any] | None = None,
    snapshot_root: Path | None = None,
) -> None:
    """Reject a complete-looking snapshot that contains any quarantined member."""

    registry = registry or _load(DEFAULT_REGISTRY_PATH)
    targets = targets or _load(DEFAULT_TARGETS_PATH)
    quarantine = quarantine or _load(DEFAULT_QUARANTINE_PATH)
    snapshot_id = str(index.get("snapshot_id", ""))
    _require(index.get("state") == "complete", "V3 snapshot must be complete")
    _require(
        re.fullmatch(quarantine["v3_snapshot_id_pattern"], snapshot_id) is not None,
        f"V3 snapshot_id does not match {quarantine['v3_snapshot_id_pattern']}: {snapshot_id}",
    )
    _require(index.get("registry_id") == registry.get("registry_id"), "V3 snapshot registry_id mismatch")

    expected_ids = {artifact["id"] for artifact in registry["artifacts"]}
    entries = index.get("artifacts", [])
    observed_ids = {entry.get("artifact_id") for entry in entries}
    _require(observed_ids == expected_ids, "V3 snapshot members do not exactly match the frozen registry")
    _reject_tokens((str(value) for value in observed_ids), quarantine["forbidden_artifact_terms"], "snapshot artifact_id")

    for entry in entries:
        artifact_id = entry["artifact_id"]
        _require(entry.get("availability") == "downloaded", f"published V3 artifact was not downloaded: {artifact_id}")
        _require(bool(entry.get("members")), f"V3 artifact has no snapshot members: {artifact_id}")
        expected_targets = {
            target["member_id"]: target
            for target in targets["artifacts"][artifact_id]["targets"]
        }
        observed_member_ids = {str(member.get("member_id", "")) for member in entry["members"]}
        _require(
            observed_member_ids == set(expected_targets),
            f"V3 snapshot member IDs do not match frozen targets: {artifact_id}",
        )
        for member in entry["members"]:
            expected_target = expected_targets[member["member_id"]]
            _require(member.get("artifact_id") == artifact_id, f"V3 member artifact mismatch: {artifact_id}")
            _require(
                str(member.get("source_manifest_id", "")).startswith(snapshot_id + ":"),
                f"V3 source manifest does not belong to snapshot {snapshot_id}",
            )
            _validate_url(member["registered_url"], quarantine, f"{artifact_id}.registered_url")
            _validate_url(member["final_url"], quarantine, f"{artifact_id}.final_url")
            _require(
                member["registered_url"] == expected_target["url"],
                f"V3 registered URL does not match frozen target: {artifact_id}",
            )
            _require(
                member.get("format") == expected_target["format"],
                f"V3 snapshot format does not match frozen target: {artifact_id}",
            )
            _reject_tokens(
                [str(unit) for unit in member.get("units", [])],
                quarantine["forbidden_capacity_tokens"],
                f"{artifact_id}.snapshot units",
            )
            local_path = str(member.get("local_path", ""))
            _reject_tokens([local_path], ["v1", "v2", "pjm", "ercot"], f"{artifact_id}.local_path")
            _require(artifact_id in Path(local_path).parts, f"snapshot path does not contain artifact_id: {local_path}")

            if snapshot_root is not None and member.get("format") == "json_api":
                payload_path = Path(snapshot_root) / local_path
                payload = json.loads(payload_path.read_text(encoding="utf-8"))
                rows = payload.get("response", {}).get("data", [])
                respondents = {str(row.get("respondent")) for row in rows}
                _require(bool(rows), f"V3 EIA-930 snapshot member is empty: {local_path}")
                _require(
                    respondents == {quarantine["required_eia930_respondent"]},
                    f"V3 EIA-930 member contains non-ISNE respondents: {sorted(respondents)}",
                )
