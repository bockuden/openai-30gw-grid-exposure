# V3 migration decision: ISO New England

## Decision

V3 changes the research boundary from PJM to ISO New England (ISO-NE).
The change is driven by reproducibility, not by a change in the research
question: public PJM artifacts returned DNS failures/HTTP 403 from multiple
networks, and ERCOT's public CDR registry and reports also returned HTTP 403.
Neither source can support a portfolio repository that another user can run.

## Verified public access (2026-07-13)

The Phase 0 gate froze and tested 19 acquisition members from the normal local
network, outside the execution sandbox. All 19 returned HTTP 200 plus the
expected JSON, ZIP/XLSX, or PDF signature.

Key endpoints include:

- CELT 2023-2026 workbooks, including current CELT 2026:
  `https://www.iso-ne.com/static-assets/documents/100035/2026_celt.xlsx`
- Forecast Data 2023-2026 workbooks, including current 2026 data:
  `https://www.iso-ne.com/static-assets/documents/100035/forecast_data_2026.xlsx`
- Historical ICR values:
  `https://www.iso-ne.com/static-assets/documents/2016/12/summary_of_historical_icr_values.xlsx`
- FCA capacity obligations:
  `https://www.iso-ne.com/static-assets/documents/2018/02/fca_obligations.xlsx`
- Retirement tracker and 2026 large-load material.
- EIA-930 respondent `ISNE`, EIA-860/860M vintages, and NERC LTRA 2025.
- CELT reports catalogue: `https://www.iso-ne.com/system-planning/system-plans-studies/celt/`
- Installed Capacity Requirement catalogue: `https://www.iso-ne.com/system-planning/system-plans-studies/installed-capacity-requirement`
- ISO Express hourly-data catalogue: `https://www.iso-ne.com/isoexpress/web/reports/pricing/-/tree/zone-info`

The exact frozen inventory, executable URLs, and evidence are in
`configs/v3_source_registry.json`, `configs/v3_acquisition_targets.json`, and
`docs/v3-source-access-report.md`.

## V3 scope

- Boundary: ISO-NE control area / Forward Capacity Market scope.
- Horizon: 2026–2030.
- Historical forecasts: CELT 2023, 2024, 2025, and 2026 workbooks.
- Observed hourly demand: EIA-930 ISO-NE respondent and ISO-NE public hourly
  reports, with boundary reconciliation documented before use.
- Capacity: ISO-NE Installed Capacity Requirement (ICR), Forward Capacity
  Market capacity supply obligations, and published operating-capacity reports.
- Large loads: ISO-NE CELT large-load treatment where published; otherwise
  sensitivity-only paths, never a claim about data-center demand specifically.

## Migration rules

1. V2 PJM artifacts and partial snapshots are retained only as historical
   development evidence and are never model inputs.
2. A new V3 registry will list exact direct URLs and each will receive a fresh
   HTTP/status and file-signature preflight before acquisition code is pointed
   at it.
3. PJM-specific units and names (UCAP, BRA, FRR) are not relabeled as ISO-NE
   values. V3 uses the native ISO-NE ICR/CSO terminology.
4. No model conclusion is published until a complete V3 immutable snapshot
   exists.

## Phase 1 quarantine

The migration boundary is now executable rather than documentary only:

- `configs/v3_quarantine.json` declares active V3 inputs and archived legacy
  configs, outputs, and snapshot path patterns.
- `configs/v3_scope.json` and `configs/v3_data_contracts.json` define the
  permitted ISO-NE measures, periods, tables, and joins.
- The runtime V3 guard runs before acquisition and after snapshot verification;
  it rejects legacy snapshot IDs/members, PJM/ERCOT hosts and terms, unknown
  artifacts, legacy capacity units, and non-`ISNE` EIA payloads.
- Reusable code is not pre-approved: every component has an explicit status and
  required change in `configs/v3_component_map.json`.
