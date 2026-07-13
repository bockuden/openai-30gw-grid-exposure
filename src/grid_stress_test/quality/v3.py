"""Offline quality control and reconciliation evidence for V3."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


def run_v3_quality_control(database_path: Path, output_dir: Path, *, analysis_snapshot_id: str) -> dict:
    """Audit a normalized V3 database without contacting external services.

    EIA-930 and CELT are retained as separate measures. The report is explicit
    about their observed peak difference; it does not 'correct' either series.
    """
    db=sqlite3.connect(database_path); db.row_factory=sqlite3.Row
    scope=json.loads(Path("configs/v3_scope.json").read_text(encoding="utf-8"))
    data_contract=json.loads(Path("configs/v3_data_contracts.json").read_text(encoding="utf-8"))
    hourly=db.execute("SELECT interval_end_local, interval_end_utc, demand_mw FROM hourly_system_demand ORDER BY interval_end_utc").fetchall()
    if not hourly: raise ValueError("No V3 hourly demand rows; run normalize-v3 first")
    utc=[r["interval_end_utc"] for r in hourly]
    duplicate_utc=len(utc)-len(set(utc))
    # Periods are available in the source as local hourly labels. Missing hours are
    # assessed on UTC elapsed hours, avoiding false positives on DST transitions.
    parsed=[datetime.fromisoformat(x.replace("Z","+00:00")) for x in utc]
    gaps=sum(1 for left,right in zip(parsed,parsed[1:]) if (right-left).total_seconds()!=3600)
    values=[r["demand_mw"] for r in hourly]
    mean=sum(values)/len(values); variance=sum((v-mean)**2 for v in values)/len(values); sd=variance**0.5
    outliers=sum(1 for v in values if abs(v-mean)>6*sd)
    dst_local_duplicates=db.execute("""SELECT interval_end_local, count(*) n FROM hourly_system_demand
        GROUP BY interval_end_local HAVING n>1""").fetchall()
    annual=db.execute("""SELECT substr(interval_end_local,1,4) year, max(demand_mw) peak_mw
        FROM hourly_system_demand GROUP BY year ORDER BY year""").fetchall()
    celt_2025=db.execute("""SELECT peak_mw FROM celt_peak_forecast
        WHERE forecast_vintage='2026' AND season='summer' AND target_year=2025 AND forecast_case='net_peak'""").fetchone()
    eia_2025=next((r["peak_mw"] for r in annual if r["year"]=="2025"),None)
    comparison=None
    if celt_2025 and eia_2025:
        diff=eia_2025-celt_2025[0]
        comparison={"year":2025,"eia930_calendar_max_mw":eia_2025,"celt_published_summer_peak_mw":celt_2025[0],"difference_mw":diff,"difference_fraction_of_celt":diff/celt_2025[0],"treatment":"Not joined or substituted: calendar maximum and CELT seasonal peak use different published definitions. Phase 5 documents a proxy-only bridge for backtesting, not an official outcome substitution."}
    sources=[r[0] for r in db.execute("SELECT source_manifest_id FROM source_manifest ORDER BY source_manifest_id")]
    exclusions=["EIA-930 demand is accepted for interval-quality checks and later observed outcomes only; it is not substituted for CELT seasonal coincident peak.","Deferred source members cannot enter substantive capacity or load calculations.","No CSO-versus-net-ICR arithmetic is accepted until Phase 6 documents matching FCA, CCP, scope, and HQICC treatment."]
    report={"analysis_snapshot_id":analysis_snapshot_id,"v3_acquisition_snapshot_id":"v3-2026-07-13","created_at":datetime.now(timezone.utc).isoformat(),"checks":{"hourly_rows":len(hourly),"duplicate_utc_intervals":duplicate_utc,"utc_gap_count":gaps,"dst_repeated_local_labels":len(dst_local_duplicates),"six_sigma_outliers":outliers,"annual_eia930_calendar_maxima_mw":[dict(r) for r in annual]},"boundary_reconciliation":comparison,"capacity_scope":{"icr_rows":db.execute("SELECT count(*) FROM icr_related_values").fetchone()[0],"fca_resource_rows":db.execute("SELECT count(*) FROM fca_capacity_obligation").fetchone()[0],"treatment":"Measures are stored separately; no adequacy arithmetic has been performed."},"reconciliation_status":"accepted_with_exclusions","accepted_source_manifest_ids":sources,"exclusions":exclusions,"scope_contract_id":scope["contract_id"],"data_contract_id":data_contract["contract_id"]}
    db.execute("INSERT OR REPLACE INTO analysis_snapshot VALUES (?,?,?,?,?,?,?,?,?)",(analysis_snapshot_id,report["v3_acquisition_snapshot_id"],json.dumps(sources),"2026-07-13T15:16:15+00:00",report["scope_contract_id"],report["data_contract_id"],report["reconciliation_status"],json.dumps(exclusions),report["created_at"])); db.commit(); db.close()
    output_dir.mkdir(parents=True,exist_ok=True)
    (output_dir/"v3_quality_control.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    lines=["# V3 Quality Control and Boundary Reconciliation", "", f"Analysis snapshot: `{analysis_snapshot_id}`", "", "## Decision", "", "Accepted with exclusions for downstream data-quality and backtest work. It is **not** an accepted adequacy result snapshot.", "", "## Checks", "", f"- Hourly ISNE rows: {len(hourly):,}", f"- Duplicate UTC intervals: {duplicate_utc}", f"- UTC gaps: {gaps}", f"- Repeated local labels (DST evidence): {len(dst_local_duplicates)}", f"- Six-sigma outliers: {outliers}", "", "## Boundary reconciliation", "", "EIA-930 calendar maximum and CELT published seasonal peak are retained as distinct measures. For 2025 the difference is documented in the JSON report; no silent correction or join is made.", "", "## Exclusions", ""]+[f"- {x}" for x in exclusions]
    (output_dir/"v3_quality_control.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    return report
