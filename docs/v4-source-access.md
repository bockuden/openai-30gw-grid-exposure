# V4 Source-Access Gate

Date checked: 2026-07-14

## Decision

The automatic core of V4 is accepted for Phase 1 planning and Phase 2
implementation. It consists of EIA-930, two EIA-860M vintages, and a public X
oEmbed capture of the official OpenAI Newsroom 30-GW statement.

The source gate does **not** accept named OpenAI sites as an automatic model
input: the ordinary non-sandbox GET to the OpenAI Stargate Community page
returned HTTP 403. Consequently, the `known_sites_floor` scenario is
`not_assessable` until a stable official downloadable artifact is registered.
The automatic V4 core can still run `geographically_unknown` and explicitly
derived candidate-BA allocation scenarios.

## Non-sandbox checks

| Artifact | Method | Result | Interpretation |
|---|---|---|---|
| EIA-930 API sample | GET with configured API key | HTTP 200, JSON | Required automatic source accepted. |
| EIA-860M May 2024 | Full GET to `NUL` | HTTP 200, XLSX, 10,339,349 bytes | Required automatic source accepted. |
| EIA-860M May 2026 | Full GET to `NUL` | HTTP 200, XLSX, 13,797,847 bytes | Required automatic source accepted. |
| OpenAI Newsroom 30-GW post through X oEmbed | GET | HTTP 200, JSON, 1,082 bytes | Required company-target evidence accepted as a platform capture, not as a directly downloaded OpenAI document. |
| OpenAI Stargate Community page | GET | HTTP 403 | Manual exception; excluded from automatic arithmetic. |
| EIA Grid Monitor reference page | GET | HTTP 200, HTML | Context only; no stable direct EIA-930A artifact URL was registered in Phase 0. |
| NERC LTRA PDF | GET/HEAD in prior preflight | HTTP 403 | Context only; excluded from automatic V4 arithmetic. |

## Consequences

- The scenario budget is **30,000 MW compute**, with geographic and
  site-metered electrical scope explicitly unknown.
- Allocation must always reconcile allocated MW plus
  `unallocated_or_geographically_unknown_mw` to 30,000 MW.
- Historical EIA-930 interchange is an observed-flow feature only; it is not a
  transfer limit or an import-availability claim.
- EIA-860M planned and retired capacity stays a reported-nameplate measure; it
  is not firm capacity.
