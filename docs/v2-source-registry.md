# V2 Source Registry

The canonical machine-readable registry is
[`configs/v2_source_registry.json`](../configs/v2_source_registry.json). It was
frozen before Phase 2 so the full acquisition run has a complete, auditable
target list.

## Coverage

The registry includes:

- EIA-930 PJM hourly operations for 2020–2025;
- EIA-860 annual 2022–2024 and EIA-860M May 2024/May 2026 vintages;
- PJM load-forecast vintages needed by the demand backtests and the current 2026
  report/tables;
- PJM capacity-market bundles for delivery years 2025/26 through 2028/29;
- PJM ELCC/accreditation documents, generator deactivation notices, large-load
  adjustments, and forecast-accuracy material;
- NERC 2024/2025 LTRA reports and LBNL national context.

PJM's capacity-market page is itself a versioned artifact directory. For entries
marked `published_dynamic_link`, Phase 2 resolves the exact link label specified
by `link_locator`, follows it, and stores the final response URL in the immutable
manifest. This avoids inventing filename patterns while still making link
selection deterministic.

## Known gaps discovered before acquisition

1. The 2028/29 BRA outcome is not yet published. Planning parameters exist, but
   procured UCAP does not. That delivery year cannot have a substantive
   procured-versus-required result in the first V2 snapshot.
2. Official procurement outcomes for 2029/30 and 2030/31 do not yet exist. NERC
   and preliminary PJM projections may support scenarios, but cannot be called
   committed capacity.
3. Resource-level PJM UCAP is commercially sensitive and not public. The model
   uses official aggregate auction totals and never reconstructs unit UCAP from
   EIA nameplate.
4. A public machine-readable 2025 NERC LTRA workbook was not located. PDF values
   must be extracted with explicit table/chart provenance and reconciled; silent
   chart digitization is prohibited.

These gaps are model states, not reasons to fabricate values. The downstream
policy is `not_assessable` or a clearly labeled projection/sensitivity result.

## Data contracts

[`configs/v2_data_contracts.json`](../configs/v2_data_contracts.json) defines
canonical manifest, load forecast, capacity requirement, procurement,
accreditation, generator, retirement, large-load, and NERC projection tables.

The core compatibility rules are:

- procured UCAP is compared with requirement UCAP only for the same RTO scope
  and delivery year;
- NERC on-peak capacity is not RPM UCAP;
- peak definitions remain explicit;
- nameplate/capability never populates a UCAP field;
- every row retains one immutable source manifest.

## Phase 2 handoff

Phase 2 must create one top-level snapshot index containing every `required`
registry entry. Each entry must resolve to either:

- a downloaded artifact with final URL and checksum; or
- an explicit unavailable record matching a registered known gap.

No unregistered full-study artifact may be added during normalization or
modeling. A newly discovered requirement forces a registry revision and a new
Phase 2 snapshot ID.
