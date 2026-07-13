"""Configuration-driven runner for the deterministic adequacy study."""

from __future__ import annotations

import json
from pathlib import Path

from grid_stress_test.models.adequacy import AdequacyResult, DemandLedger, calculate_study
from grid_stress_test.models.firm_capacity import CapacityCredit, FirmCapacityInput, build_capacity_ledger


def run_deterministic_study(config_path: Path) -> list[AdequacyResult]:
    """Load a versioned JSON study config and return deterministic results."""

    payload = json.loads(config_path.read_text(encoding="utf-8"))
    _validate_config(payload)
    target = float(payload["reserve_margin_target"])
    region = payload["region"]
    cases = []
    for year_entry in payload["years"]:
        year = int(year_entry["year"])
        for scenario, increment in year_entry["data_center_increment_mw"].items():
            demand = DemandLedger(
                baseline_peak_mw=float(year_entry["baseline_peak_mw"]),
                other_load_growth_mw=float(year_entry["other_load_growth_mw"]),
                data_center_increment_mw=float(increment),
            )
            ledger = build_capacity_ledger(_capacity_entries(year_entry["capacity_components"]))
            cases.append((region, year, scenario, target, demand, ledger))
    return calculate_study(cases)


def _capacity_entries(components: list[dict[str, object]]) -> list[FirmCapacityInput]:
    entries = []
    for component in components:
        component_name = str(component["component"])
        credit_value = component.get("credit_fraction")
        credit = None
        if component_name != "import_support":
            if credit_value is None:
                raise ValueError(f"{component_name} requires credit_fraction")
            credit = CapacityCredit(
                capacity_class=str(component["capacity_class"]),
                accredited_ucap_fraction=float(credit_value),
                source_url=str(component["source_url"]),
                source_vintage=str(component["source_vintage"]),
                delivery_year=str(component["delivery_year"]),
                scope=str(component["scope"]),
                classification=str(component["classification"]),  # type: ignore[arg-type]
            )
        entries.append(FirmCapacityInput(
            component=component_name,  # type: ignore[arg-type]
            resource_id=str(component["resource_id"]),
            capacity_class=str(component["capacity_class"]),
            capacity_basis_mw=float(component["capacity_basis_mw"]),
            credit=credit,
            source_manifest_id=component.get("source_manifest_id"),
            notes=str(component["notes"]),
        ))
    return entries


def _validate_config(payload: dict[str, object]) -> None:
    required = {"schema_version", "region", "reserve_margin_target", "years"}
    missing = required.difference(payload)
    if missing:
        raise ValueError(f"deterministic study config missing: {', '.join(sorted(missing))}")
    if payload["schema_version"] != 1:
        raise ValueError("unsupported deterministic study schema_version")
    if not isinstance(payload["years"], list) or not payload["years"]:
        raise ValueError("years must be a non-empty list")
    for entry in payload["years"]:
        if not isinstance(entry, dict):
            raise ValueError("each years entry must be an object")
        fields = {"year", "baseline_peak_mw", "other_load_growth_mw", "data_center_increment_mw", "capacity_components"}
        missing_fields = fields.difference(entry)
        if missing_fields:
            raise ValueError(f"year entry missing: {', '.join(sorted(missing_fields))}")
        increments = entry["data_center_increment_mw"]
        if not isinstance(increments, dict) or set(increments) != {"low", "base", "high"}:
            raise ValueError("data_center_increment_mw must contain exactly low, base, high")
