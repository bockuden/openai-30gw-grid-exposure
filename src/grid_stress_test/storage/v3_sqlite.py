"""Offline, lineage-preserving normalization for the frozen ISO-NE V3 snapshot.

This module deliberately has a separate database from the legacy PJM prototype.
It never makes network requests and it does not turn EIA generator nameplate data
into an ISO-NE capacity-market measure.
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sqlite3
import re

from openpyxl import load_workbook

# EIA-930's `period` series includes a spring-forward 02:00 label. It therefore
# cannot be interpreted as an IANA civil-time sequence; treat the source label
# as its reported fixed EST clock and retain that interpretation in every row.
EIA930_REPORTED_TZ = timezone(timedelta(hours=-5), name="EST")

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE source_manifest (
 source_manifest_id TEXT PRIMARY KEY, snapshot_id TEXT NOT NULL, artifact_id TEXT NOT NULL,
 member_id TEXT NOT NULL, local_path TEXT NOT NULL, sha256 TEXT NOT NULL, registered_url TEXT,
 final_url TEXT, retrieved_at TEXT, media_type TEXT, format TEXT, scope TEXT, period TEXT, units_json TEXT,
 availability TEXT NOT NULL
);
CREATE TABLE source_normalization_status (
 source_manifest_id TEXT PRIMARY KEY REFERENCES source_manifest(source_manifest_id),
 status TEXT NOT NULL CHECK(status IN ('normalized','deferred')), reason TEXT NOT NULL
);
CREATE TABLE hourly_system_demand (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), respondent TEXT NOT NULL CHECK(respondent='ISNE'),
 interval_end_local TEXT NOT NULL, interval_end_utc TEXT NOT NULL, reporting_timezone TEXT NOT NULL,
 demand_mw REAL NOT NULL, revision_id TEXT NOT NULL, source_row INTEGER NOT NULL,
 PRIMARY KEY(source_manifest_id, respondent, interval_end_utc, revision_id)
);
CREATE TABLE celt_peak_forecast (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), forecast_vintage TEXT NOT NULL,
 region_id TEXT NOT NULL, season TEXT NOT NULL CHECK(season IN ('summer','winter')), target_year INTEGER NOT NULL,
 forecast_case TEXT NOT NULL, peak_mw REAL NOT NULL, peak_definition TEXT NOT NULL,
 source_worksheet TEXT NOT NULL, source_cells TEXT NOT NULL,
 PRIMARY KEY(source_manifest_id, forecast_vintage, region_id, season, target_year, forecast_case)
);
CREATE TABLE celt_energy_forecast (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), forecast_vintage TEXT NOT NULL,
 region_id TEXT NOT NULL, target_year INTEGER NOT NULL, forecast_case TEXT NOT NULL, energy_gwh REAL NOT NULL,
 energy_definition TEXT NOT NULL, source_worksheet TEXT NOT NULL, source_cells TEXT NOT NULL,
 PRIMARY KEY(source_manifest_id, forecast_vintage, region_id, target_year, forecast_case)
);
CREATE TABLE capacity_period_map (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), fca_number INTEGER NOT NULL,
 capacity_commitment_period TEXT NOT NULL, ccp_start_year INTEGER NOT NULL, ccp_end_year INTEGER NOT NULL,
 effective_start_date TEXT NOT NULL, effective_end_date TEXT NOT NULL, source_worksheet TEXT NOT NULL, source_cells TEXT NOT NULL,
 PRIMARY KEY(source_manifest_id, fca_number, ccp_start_year, ccp_end_year)
);
CREATE TABLE icr_related_values (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), fca_number INTEGER NOT NULL,
 capacity_commitment_period TEXT NOT NULL, calculation_stage TEXT NOT NULL, region_id TEXT NOT NULL,
 icr_mw REAL, hqicc_mw REAL, net_icr_mw REAL, representative_net_icr_mw REAL,
 value_status TEXT NOT NULL, source_worksheet TEXT NOT NULL, source_cells TEXT NOT NULL,
 PRIMARY KEY(source_manifest_id, fca_number, capacity_commitment_period, calculation_stage, region_id)
);
CREATE TABLE fca_capacity_obligation (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), fca_number INTEGER NOT NULL,
 capacity_commitment_period TEXT NOT NULL, resource_id TEXT NOT NULL, resource_name TEXT NOT NULL,
 capacity_zone TEXT NOT NULL, resource_type TEXT NOT NULL, obligation_stage TEXT NOT NULL, cso_mw REAL NOT NULL,
 source_worksheet TEXT NOT NULL, source_row INTEGER NOT NULL,
 PRIMARY KEY(source_manifest_id, fca_number, capacity_commitment_period, resource_id, obligation_stage)
);
CREATE TABLE resource_retirement (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id), resource_id TEXT NOT NULL,
 request_or_bid_type TEXT NOT NULL, capacity_commitment_period TEXT NOT NULL, status TEXT NOT NULL,
 capacity_mw REAL NOT NULL, capacity_basis TEXT NOT NULL, effective_date TEXT, source_worksheet TEXT NOT NULL, source_row INTEGER NOT NULL,
 PRIMARY KEY(source_manifest_id, resource_id, request_or_bid_type, capacity_commitment_period)
);
CREATE TABLE analysis_snapshot (
 analysis_snapshot_id TEXT PRIMARY KEY, v3_acquisition_snapshot_id TEXT NOT NULL,
 accepted_source_manifest_ids TEXT NOT NULL, source_cutoff TEXT NOT NULL,
 scope_contract_id TEXT NOT NULL, data_contract_id TEXT NOT NULL,
 reconciliation_status TEXT NOT NULL, exclusions TEXT NOT NULL, created_at TEXT NOT NULL
);
"""

def _cell(ws, row: int, col: int) -> str:
    return f"{ws.cell(row, col).coordinate}"

def _number(value):
    if value is None or value == "": return None
    if isinstance(value, (int, float)): return float(value)
    try: return float(str(value).replace(",", ""))
    except ValueError: return None

def _manifest(index: dict, artifact_id: str) -> dict:
    for artifact in index["artifacts"]:
        if artifact["artifact_id"] == artifact_id:
            return artifact["members"][0]
    raise ValueError(f"Missing required V3 artifact: {artifact_id}")

def _insert_manifest(conn: sqlite3.Connection, snapshot_root: Path, member: dict) -> None:
    conn.execute("INSERT INTO source_manifest VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        member["source_manifest_id"], member["snapshot_id"], member["artifact_id"], member["member_id"],
        str(snapshot_root / member["local_path"]), member["sha256"], member.get("registered_url"), member.get("final_url"),
        member.get("retrieved_at"), member.get("media_type"), member.get("format"), member.get("scope"), member.get("period"),
        json.dumps(member.get("units", [])), member.get("availability", "downloaded") ))

def _normalize_eia_demand(conn, root: Path, member: dict) -> int:
    rows = json.loads((root / member["local_path"]).read_text(encoding="utf-8"))["response"]["data"]
    records=[]
    for row_no, row in enumerate(rows, 1):
        if row.get("respondent") != "ISNE" or row.get("type") != "D": continue
        if row.get("value-units") != "megawatthours": raise ValueError("EIA-930 demand must be hourly megawatthours")
        if row.get("value") is None: continue
        local = datetime.strptime(row["period"], "%Y-%m-%dT%H").replace(tzinfo=EIA930_REPORTED_TZ)
        records.append((member["source_manifest_id"], "ISNE", local.isoformat(), local.astimezone(timezone.utc).isoformat(),
                        "EIA-reported EST (UTC-05:00)", float(row["value"]), f"source-row-{row_no}", row_no))
    conn.executemany("INSERT INTO hourly_system_demand VALUES (?,?,?,?,?,?,?,?)", records)
    return len(records)

def _forecast_vintage(member: dict) -> str:
    return member["artifact_id"].rsplit("_", 1)[-1]

def _normalize_celt(conn, root: Path, member: dict) -> int:
    wb=load_workbook(root/member["local_path"], read_only=True, data_only=True); count=0
    for season, title in (("summer", "1.1 Summer Peak"),("winter","1.2 Winter Peak")):
        if title not in wb.sheetnames: continue
        ws=wb[title]; header_row=None
        for r in range(1, 25):
            if any((isinstance(ws.cell(r,c).value, (int,float)) and 2020 <= ws.cell(r,c).value <= 2045)
                   or (isinstance(ws.cell(r,c).value, str) and ws.cell(r,c).value[:4].isdigit() and 2020 <= int(ws.cell(r,c).value[:4]) <= 2045)
                   for c in range(1,40)):
                header_row=r; break
        if not header_row: continue
        net_row=None
        for r in range(header_row+1, min(header_row+10, ws.max_row+1)):
            label=str(ws.cell(r,2).value or "").lower()
            if "net" in label and "reduction" in label: net_row=r; break
        if not net_row: continue
        for c in range(1, min(ws.max_column,40)+1):
            year=ws.cell(header_row,c).value; val=_number(ws.cell(net_row,c).value)
            year_valid=(isinstance(year,(int,float)) and 2020 <= year <= 2045) or (isinstance(year,str) and year[:4].isdigit() and 2020 <= int(year[:4]) <= 2045)
            if year_valid and val is not None:
                target_year=int(year) if isinstance(year,(int,float)) else int(year[:4])
                conn.execute("INSERT OR REPLACE INTO celt_peak_forecast VALUES (?,?,?,?,?,?,?,?,?,?)", (member["source_manifest_id"],_forecast_vintage(member),"ISO_NE_SYSTEM",season,target_year,"net_peak",val,"net coincident system peak",ws.title,f"{_cell(ws,header_row,c)}:{_cell(ws,net_row,c)}")); count+=1
    title="1.5.2 Energy"
    if title in wb.sheetnames:
        ws=wb[title]
        for r in range(1,ws.max_row+1):
            if "annual net energy" not in str(ws.cell(r,2).value or "").lower(): continue
            net_row=r+2
            for c in range(1,ws.max_column+1):
                year=ws.cell(r,c).value; val=_number(ws.cell(net_row,c).value)
                if isinstance(year,(int,float)) and 2020 <= year <= 2045 and val is not None:
                    conn.execute("INSERT OR REPLACE INTO celt_energy_forecast VALUES (?,?,?,?,?,?,?,?,?)",(member["source_manifest_id"],_forecast_vintage(member),"ISO_NE_SYSTEM",int(year),"net_energy",val,"net annual energy; source-labelled GWh",ws.title,f"{_cell(ws,r,c)}:{_cell(ws,net_row,c)}")); count+=1
    wb.close(); return count

def _defer(conn, member: dict, reason: str):
    conn.execute("INSERT INTO source_normalization_status VALUES (?,?,?)",(member["source_manifest_id"],"deferred",reason))

def _normalize_icr(conn, root: Path, member: dict) -> int:
    wb=load_workbook(root/member["local_path"],read_only=True,data_only=True); count=0
    for ws in wb.worksheets:
        for r in range(1, ws.max_row+1):
            label=str(ws.cell(r,2).value or "")
            match=re.fullmatch(r"(\d{4}) FCA(\d+)",label.strip())
            if not match: continue
            year, fca=map(int,match.groups()); icr=_number(ws.cell(r,3).value); net=_number(ws.cell(r,4).value)
            if icr is None or net is None: continue
            ccp=f"{year}-{year+1}"; cells=f"{_cell(ws,r,2)}:{_cell(ws,r,4)}"
            conn.execute("INSERT OR REPLACE INTO capacity_period_map VALUES (?,?,?,?,?,?,?,?,?)",(member["source_manifest_id"],fca,ccp,year,year+1,f"{year}-06-01",f"{year+1}-05-31",ws.title,_cell(ws,r,2)))
            conn.execute("INSERT OR REPLACE INTO icr_related_values VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",(member["source_manifest_id"],fca,ccp,"FCA","ISO_NE_SYSTEM",icr,icr-net,net,None,"actual",ws.title,cells)); count+=1
    wb.close(); return count

def _normalize_fca(conn, root: Path, member: dict) -> int:
    wb=load_workbook(root/member["local_path"],read_only=True,data_only=True); count=0
    for ws in wb.worksheets:
        match=re.fullmatch(r"FCA (\d+)",ws.title.strip())
        if not match: continue
        fca=int(match.group(1)); first_date=ws.cell(1,24).value
        if not hasattr(first_date,"year"): continue
        ccp=f"{first_date.year}-{first_date.year+1}"
        for r, values in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
            rid=values[0] if len(values) else None; cso=_number(values[22] if len(values)>22 else None)
            if rid is None or cso is None: continue
            conn.execute("INSERT OR REPLACE INTO fca_capacity_obligation VALUES (?,?,?,?,?,?,?,?,?,?,?)",(member["source_manifest_id"],fca,ccp,str(rid),str(values[1] or ""),str(values[8] or "Unspecified"),str(values[2] or "Unspecified"),"FCA_qualified_capacity",cso,ws.title,r)); count+=1
    wb.close(); return count

def _normalize_retirements(conn, root: Path, member: dict) -> int:
    wb=load_workbook(root/member["local_path"],read_only=True,data_only=True); count=0
    for ws in wb.worksheets:
        header=None
        for r in range(1,min(ws.max_row,15)+1):
            if str(ws.cell(r,3).value or "").strip()=="Resource ID": header=r; break
        if not header: continue
        for r, values in enumerate(ws.iter_rows(min_row=header+1, values_only=True), header+1):
            ccp=values[0] if values else None; rid=values[2] if len(values)>2 else None; mw=_number(values[10] if len(values)>10 else None)
            if not ccp or rid is None or mw is None: continue
            conn.execute("INSERT OR REPLACE INTO resource_retirement VALUES (?,?,?,?,?,?,?,?,?,?)",(member["source_manifest_id"],str(rid),str(values[1] or "Unspecified"),str(ccp),str(values[13] if len(values)>13 else "reported"),mw,"Analyzed MW Quantity",str(values[12] if len(values)>12 else ""),ws.title,r)); count+=1
    wb.close(); return count

def normalize_v3_snapshot(index_path: Path, database_path: Path) -> dict:
    """Build a fresh offline V3 SQLite database from a verified snapshot-index."""
    index_path=Path(index_path); root=index_path.parent
    index=json.loads(index_path.read_text(encoding="utf-8"))
    if not str(index.get("snapshot_id","")).startswith("v3-"): raise ValueError("Only V3 ISO-NE snapshots are permitted")
    database_path.parent.mkdir(parents=True,exist_ok=True)
    if database_path.exists(): database_path.unlink()
    conn=sqlite3.connect(database_path); conn.executescript(SCHEMA)
    members=[m for a in index["artifacts"] for m in a["members"]]
    for m in members: _insert_manifest(conn,root,m)
    eia=_manifest(index,"eia930_isne_hourly_2020_2025"); hourly=_normalize_eia_demand(conn,root,eia)
    conn.execute("INSERT INTO source_normalization_status VALUES (?,?,?)",(eia["source_manifest_id"],"normalized","Demand type D normalized from one-hour MWh to MW-average."))
    celt_rows=0
    for m in members:
        if m["artifact_id"].startswith("iso_ne_celt_"):
            celt_rows+=_normalize_celt(conn,root,m); conn.execute("INSERT INTO source_normalization_status VALUES (?,?,?)",(m["source_manifest_id"],"normalized","System net seasonal peaks normalized with worksheet/cell lineage."))
        elif m["artifact_id"] != eia["artifact_id"]:
            if m["artifact_id"] == "iso_ne_historical_icr_values":
                _normalize_icr(conn,root,m); conn.execute("INSERT INTO source_normalization_status VALUES (?,?,?)",(m["source_manifest_id"],"normalized","Actual FCA ICR, net ICR, and derived HQICC; source cells retained."))
            elif m["artifact_id"] == "iso_ne_fca_obligations":
                _normalize_fca(conn,root,m); conn.execute("INSERT INTO source_normalization_status VALUES (?,?,?)",(m["source_manifest_id"],"normalized","Resource FCA Qual values retained as source-labelled qualified capacity, not nameplate."))
            elif m["artifact_id"] == "iso_ne_retirement_tracker":
                _normalize_retirements(conn,root,m); conn.execute("INSERT INTO source_normalization_status VALUES (?,?,?)",(m["source_manifest_id"],"normalized","Retirement tracker analyzed-MW quantities retained with their source capacity basis."))
            else: _defer(conn,m,"Preserved in source_manifest; structured extraction is intentionally deferred to its dedicated V3 phase. No capacity basis is inferred.")
    conn.commit(); deferred=conn.execute("SELECT count(*) FROM source_normalization_status WHERE status='deferred'").fetchone()[0]
    summary={"database":str(database_path),"source_members":len(members),"hourly_system_demand":hourly,"celt_peak_forecast":celt_rows,"deferred_members":deferred}
    conn.close(); return summary
