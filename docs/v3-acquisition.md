# V3 complete acquisition snapshot

Phase 2 is the only full-study workflow that downloads data. It preserves raw
source bytes and provenance; parsing, SQLite normalization, and modeling remain
offline work for later phases.

## One command

Create the ignored `.env` file from `.env.example`, add `EIA_API_KEY`, and run
with normal internet access:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli acquire --all `
  --snapshot-id v3-2026-07-13
```

`--all` and the `v3-YYYY-MM-DD` snapshot ID are mandatory. The CLI defaults to
the frozen V3 registry and targets. It rejects legacy sources before network
access and cannot label a partial directory as complete.

## Sources and validation

The command reads the exact 19 members in:

- [`configs/v3_source_registry.json`](../configs/v3_source_registry.json)
- [`configs/v3_acquisition_targets.json`](../configs/v3_acquisition_targets.json)

It obtains EIA-930 with respondent `ISNE`, checks PDF/XLSX/ZIP signatures,
rejects HTML block pages, strips query credentials from final URLs, rejects
source content containing the EIA key, and stores every source by SHA-256.

## Layout and immutability

```text
data/raw/snapshots/v3-2026-07-13/
├── artifacts/<artifact-id>/<member-id>.<extension>
├── manifests/<artifact-id>--<member-id>.json
└── snapshot-index.json
```

Each manifest contains the artifact/member identity, registered and final URL,
publication-status declaration, retrieval time, SHA-256, byte count, media type,
format, scope, period, units, and local path. The final index is created only
after all 19 frozen members are downloaded and verified.

Interrupted work remains in `.v3-YYYY-MM-DD.partial`; rerunning the identical
command reuses only members whose bytes still match their manifest. Once an
index exists, the command verifies rather than overwrites it.

Verify a complete local snapshot without network access:

```powershell
.\.venv\Scripts\python.exe -m grid_stress_test.cli verify-snapshot `
  data/raw/snapshots/v3-2026-07-13/snapshot-index.json
```

Raw files, the cache, `.env`, and partial snapshots are ignored by Git. A clean
clone recreates them by running the acquisition command; later phases consume
only the verified snapshot index.

## Accepted first run

The first complete local snapshot is `v3-2026-07-13`: 19 of 19 members,
142,266,830 verified bytes, and no unavailable artifacts. The immutable run
record is in [V3 acquisition run](v3-acquisition-run.md).
