# V3 acquisition run: `v3-2026-07-13`

## Accepted local snapshot

The first complete V3 source snapshot was created on 2026-07-13 at
`2026-07-13T15:16:15.180602+00:00` UTC.

| Property | Value |
|---|---:|
| Snapshot ID | `v3-2026-07-13` |
| Frozen registry artifacts | 19 |
| Downloaded members | 19 |
| Required artifacts | 18 |
| Explicitly unavailable artifacts | 0 |
| Verified raw bytes | 142,266,830 |

The local index is
`data/raw/snapshots/v3-2026-07-13/snapshot-index.json`. It was verified offline
after acquisition: every member matched its SHA-256 and byte count, and the
EIA-930 raw member was checked to contain only respondent `ISNE`.

The NERC LTRA 2025 member SHA-256 is:

```text
a3217a96b26f6d3e0dffa08c1151abedadc31a9a3d9a8be325afc0fc518369ca
```

Raw artifacts, manifests, indexes, and caches remain deliberately ignored by
Git. A clean clone recreates the same source set by using the frozen registry
and the command in [V3 acquisition](v3-acquisition.md); a later retrieval may
produce a different immutable snapshot if a public rolling source changes.

## Transport compatibility note

NERC serves this direct PDF as a JSON `contentLink` wrapper when a client
advertises `application/json` in its `Accept` header. The binary transport now
requests only binary formats, so it receives and verifies the PDF bytes. EIA
uses a separate JSON API client and is unaffected.

## Scope of this result

This phase only acquired and verified raw sources. It does not parse worksheets,
reconcile ISO-NE boundaries, populate SQLite, or make any adequacy conclusion.
