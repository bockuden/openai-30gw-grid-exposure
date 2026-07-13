"""Auditable firm-capacity accounting and generator-project realization analysis."""

from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import asdict, dataclass
from datetime import datetime
import json
from pathlib import Path
from statistics import mean
from typing import Iterable, Literal

from grid_stress_test.contracts.enums import GeneratorStatus
from grid_stress_test.contracts.models import GeneratorRecord

CapacityComponent = Literal["existing", "planned_addition", "retirement", "import_support"]


@dataclass(frozen=True, slots=True)
class CapacityCredit:
    capacity_class: str
    accredited_ucap_fraction: float
    source_url: str
    source_vintage: str
    delivery_year: str
    scope: str
    classification: Literal["official", "observed", "derived", "sensitivity_only"]

    def __post_init__(self) -> None:
        if not 0 <= self.accredited_ucap_fraction <= 1:
            raise ValueError("accredited_ucap_fraction must be between 0 and 1")
        if self.classification != "sensitivity_only" and not self.source_url.startswith("https://"):
            raise ValueError("official/observed/derived credits require an HTTPS source_url")


@dataclass(frozen=True, slots=True)
class FirmCapacityInput:
    component: CapacityComponent
    resource_id: str
    capacity_class: str
    capacity_basis_mw: float
    credit: CapacityCredit | None
    source_manifest_id: str | None
    notes: str

    def firm_mw(self) -> float:
        """Return capacity only from an explicit accredited basis and credit."""

        if self.component == "import_support":
            if self.credit is not None:
                raise ValueError("import_support must be explicit MW and must not use a generator credit")
            return self.capacity_basis_mw
        if self.credit is None:
            raise ValueError("generator capacity requires an explicit CapacityCredit")
        if self.credit.capacity_class != self.capacity_class:
            raise ValueError("capacity credit class does not match input capacity_class")
        if self.capacity_basis_mw < 0:
            raise ValueError("capacity_basis_mw must be non-negative")
        return self.capacity_basis_mw * self.credit.accredited_ucap_fraction


@dataclass(frozen=True, slots=True)
class CapacityLedger:
    existing_firm_mw: float
    planned_additions_firm_mw: float
    retirements_firm_mw: float
    import_support_mw: float
    firm_capacity_mw: float
    entries: tuple[FirmCapacityInput, ...]


@dataclass(frozen=True, slots=True)
class ProjectOutcome:
    plant_id_eia: int
    generator_id: str
    planned_manifest_id: str
    later_manifest_id: str | None
    outcome: Literal["completed", "canceled", "pending", "not_observed"]
    planned_nameplate_mw: float | None
    delay_months: int | None


@dataclass(frozen=True, slots=True)
class ProjectRealizationSummary:
    proposed_count: int
    completed_count: int
    canceled_count: int
    pending_count: int
    not_observed_count: int
    completion_rate_of_observed: float | None
    mean_delay_months: float | None
    planned_nameplate_mw: float
    completed_nameplate_mw: float


def build_capacity_ledger(entries: Iterable[FirmCapacityInput]) -> CapacityLedger:
    """Reconcile signed firm-capacity components without nameplate shortcuts."""

    entries = tuple(entries)
    totals = {"existing": 0.0, "planned_addition": 0.0, "retirement": 0.0, "import_support": 0.0}
    for entry in entries:
        if not entry.resource_id.strip() or not entry.notes.strip():
            raise ValueError("every ledger input requires resource_id and notes")
        totals[entry.component] += entry.firm_mw()
    firm_capacity = totals["existing"] + totals["planned_addition"] - totals["retirement"] + totals["import_support"]
    if firm_capacity < 0:
        raise ValueError("firm capacity cannot be negative after reconciled components")
    return CapacityLedger(
        existing_firm_mw=totals["existing"], planned_additions_firm_mw=totals["planned_addition"],
        retirements_firm_mw=totals["retirement"], import_support_mw=totals["import_support"],
        firm_capacity_mw=firm_capacity, entries=entries,
    )


def assess_project_realization(
    planned_vintage: Iterable[GeneratorRecord], later_vintage: Iterable[GeneratorRecord]
) -> tuple[list[ProjectOutcome], ProjectRealizationSummary]:
    """Match older proposed units to a later source vintage by EIA plant/generator ID."""

    planned = [record for record in planned_vintage if record.generator_status == GeneratorStatus.PROPOSED]
    later_by_key = {(record.plant_id_eia, record.generator_id): record for record in later_vintage}
    outcomes: list[ProjectOutcome] = []
    for record in planned:
        later = later_by_key.get((record.plant_id_eia, record.generator_id))
        outcome = _project_outcome(record, later)
        outcomes.append(ProjectOutcome(
            plant_id_eia=record.plant_id_eia, generator_id=record.generator_id,
            planned_manifest_id=record.source_manifest_id, later_manifest_id=later.source_manifest_id if later else None,
            outcome=outcome, planned_nameplate_mw=record.nameplate_mw,
            delay_months=_delay_months(record.planned_operating_date, later.operating_date) if later and outcome == "completed" else None,
        ))
    observed = [row for row in outcomes if row.outcome in {"completed", "canceled"}]
    completed = [row for row in outcomes if row.outcome == "completed"]
    delays = [row.delay_months for row in completed if row.delay_months is not None]
    summary = ProjectRealizationSummary(
        proposed_count=len(outcomes), completed_count=len(completed), canceled_count=sum(row.outcome == "canceled" for row in outcomes),
        pending_count=sum(row.outcome == "pending" for row in outcomes), not_observed_count=sum(row.outcome == "not_observed" for row in outcomes),
        completion_rate_of_observed=(len(completed) / len(observed)) if observed else None,
        mean_delay_months=mean(delays) if delays else None,
        planned_nameplate_mw=sum(row.planned_nameplate_mw or 0.0 for row in outcomes),
        completed_nameplate_mw=sum(row.planned_nameplate_mw or 0.0 for row in completed),
    )
    return outcomes, summary


def write_project_realization_report(
    outcomes: Iterable[ProjectOutcome], summary: ProjectRealizationSummary, *, path: Path
) -> Path:
    """Persist derived outcome metrics; raw source workbooks remain local."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"summary": asdict(summary), "outcomes": [asdict(outcome) for outcome in outcomes]}, indent=2) + "\n", encoding="utf-8")
    return path


def _project_outcome(planned: GeneratorRecord, later: GeneratorRecord | None) -> Literal["completed", "canceled", "pending", "not_observed"]:
    if later is None:
        return "not_observed"
    if later.generator_status in {GeneratorStatus.OPERATING, GeneratorStatus.OUT_OF_SERVICE, GeneratorStatus.STANDBY}:
        return "completed"
    if later.generator_status in {GeneratorStatus.CANCELED, GeneratorStatus.RETIRED}:
        return "canceled"
    return "pending"


def _delay_months(planned_date: datetime | None, operating_date: datetime | None) -> int | None:
    if planned_date is None or operating_date is None:
        return None
    return (operating_date.year - planned_date.year) * 12 + operating_date.month - planned_date.month


def main() -> None:
    parser = ArgumentParser(description="Compare two EIA-860M generator vintages from local SQLite")
    parser.add_argument("--planned-manifest-id", required=True)
    parser.add_argument("--later-manifest-id", required=True)
    parser.add_argument("--database-path", type=Path, default=Path("data/processed/grid_stress_test.sqlite"))
    parser.add_argument("--output-path", type=Path, default=Path("reports/tables/pjm_project_realization.json"))
    args = parser.parse_args()
    from grid_stress_test.contracts.enums import PjmMembership
    from grid_stress_test.storage.sqlite import load_generator_records

    planned = [
        row for row in load_generator_records(source_manifest_id=args.planned_manifest_id, path=args.database_path)
        if row.pjm_membership == PjmMembership.INCLUDED
    ]
    later = load_generator_records(source_manifest_id=args.later_manifest_id, path=args.database_path)
    outcomes, summary = assess_project_realization(planned, later)
    write_project_realization_report(outcomes, summary, path=args.output_path)
    print(json.dumps({"output_path": str(args.output_path), "summary": asdict(summary)}, indent=2))


if __name__ == "__main__":
    main()
