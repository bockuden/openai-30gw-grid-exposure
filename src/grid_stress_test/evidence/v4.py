"""OpenAI evidence ledger and location-mapping audit for V4."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3


def run_v4_openai_evidence_ledger(database_path: Path, output_dir: Path) -> dict[str, object]:
    """Publish the OpenAI target ledger and the current site-mapping boundary."""

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    targets = connection.execute(
        """
        SELECT company, target_year, compute_mw, scope, classification, source_confidence,
               source_url, statement_date, evidence_excerpt
        FROM company_capacity_target
        ORDER BY target_year
        """
    ).fetchall()
    site_rows = connection.execute(
        """
        SELECT site_id, site_name, state, county, lifecycle_status, location_precision,
               ba_mapping_status, ba_code, ba_mapping_source_manifest_id
        FROM company_site
        ORDER BY site_id
        """
    ).fetchall()
    stargate_artifact = connection.execute(
        """
        SELECT artifact_id, requirement, availability
        FROM snapshot_artifact_status
        WHERE artifact_id = 'openai_stargate_named_sites'
        """
    ).fetchone()
    connection.close()

    if not targets:
        raise ValueError("No V4 company target rows; run normalize-v4 first")

    ledger = [
        {
            "company": str(row["company"]),
            "target_year": int(row["target_year"]),
            "compute_mw": float(row["compute_mw"]),
            "scope": str(row["scope"]),
            "classification": str(row["classification"]),
            "source_confidence": str(row["source_confidence"]),
            "source_url": str(row["source_url"]) if row["source_url"] else None,
            "statement_date": str(row["statement_date"]) if row["statement_date"] else None,
            "evidence_excerpt": str(row["evidence_excerpt"]),
        }
        for row in targets
    ]

    total_2030_mw = next((row["compute_mw"] for row in ledger if row["target_year"] == 2030), None)
    if total_2030_mw is None:
        raise ValueError("The 2030 30-GW target was not found in company_capacity_target")

    mapping_audit = {
        "named_site_evidence_artifact_id": "openai_stargate_named_sites",
        "named_site_evidence_requirement": str(stargate_artifact["requirement"]) if stargate_artifact else "unknown",
        "named_site_evidence_availability": str(stargate_artifact["availability"]) if stargate_artifact else "unknown",
        "known_sites_floor_status": "not_assessable",
        "mapped_site_count": sum(row["ba_mapping_status"] == "mapped" for row in site_rows),
        "unresolved_site_count": sum(row["ba_mapping_status"] != "mapped" for row in site_rows),
        "reported_site_rows": len(site_rows),
        "mapped_target_mw_2030": 0.0,
        "unallocated_or_geographically_unknown_mw_2030": float(total_2030_mw),
        "policy_note": (
            "The automatic V4 core preserves the full 30,000 MW as geographically unknown until a stable "
            "official named-site artifact is registered and reproducibly mapped to balancing authorities."
        ),
    }

    payload = {"company_target_ledger": ledger, "site_mapping_audit": mapping_audit, "company_site_rows": [
        {
            "site_id": str(row["site_id"]),
            "site_name": str(row["site_name"]),
            "state": str(row["state"]) if row["state"] is not None else None,
            "county": str(row["county"]) if row["county"] is not None else None,
            "lifecycle_status": str(row["lifecycle_status"]),
            "location_precision": str(row["location_precision"]),
            "ba_mapping_status": str(row["ba_mapping_status"]),
            "ba_code": str(row["ba_code"]) if row["ba_code"] is not None else None,
            "ba_mapping_source_manifest_id": str(row["ba_mapping_source_manifest_id"]) if row["ba_mapping_source_manifest_id"] is not None else None,
        }
        for row in site_rows
    ]}

    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "v4_openai_evidence_ledger.json"
    md_path = output_dir / "v4_openai_evidence_ledger.md"
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(_render_markdown(payload), encoding="utf-8")
    return {
        "database": str(database_path),
        "ledger_json": str(json_path),
        "ledger_md": str(md_path),
        "company_target_rows": len(ledger),
        "reported_site_rows": len(site_rows),
        "known_sites_floor_status": mapping_audit["known_sites_floor_status"],
        "unallocated_or_geographically_unknown_mw_2030": mapping_audit["unallocated_or_geographically_unknown_mw_2030"],
    }


def _render_markdown(payload: dict[str, object]) -> str:
    targets = payload["company_target_ledger"]
    audit = payload["site_mapping_audit"]
    lines = [
        "# V4 OpenAI Evidence Ledger and Site-Mapping Audit",
        "",
        "## Company Target Ledger",
        "",
    ]
    lines.extend(
        f"- {row['target_year']}: {row['compute_mw']:,.0f} MW (`{row['source_confidence']}`)"
        for row in targets
    )
    lines.extend(
        [
            "",
            "## Site-Mapping Boundary",
            "",
            f"- Named-site evidence availability: `{audit['named_site_evidence_availability']}`",
            f"- Known-sites-floor status: `{audit['known_sites_floor_status']}`",
            f"- Reported site rows: {audit['reported_site_rows']}",
            f"- Mapped target MW for 2030: {audit['mapped_target_mw_2030']:,.0f}",
            f"- Unallocated or geographically unknown MW for 2030: {audit['unallocated_or_geographically_unknown_mw_2030']:,.0f}",
            "",
            audit["policy_note"],
            "",
        ]
    )
    return "\n".join(lines)
