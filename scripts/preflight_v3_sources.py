"""Probe every frozen V3 source without performing bulk acquisition.

Run this command with normal network access. It reads only enough bytes to
validate direct file signatures; the EIA API probe requests four hourly demand
rows and never writes or prints the API key.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from grid_stress_test.ingestion.eia930 import Eia930Client


SIGNATURES = {
    "pdf": b"%PDF",
    "xlsx": b"PK",
    "zip_xlsx": b"PK",
    "zip": b"PK",
}
CONTENT_TYPES = {
    "pdf": {"application/pdf", "application/octet-stream"},
    "xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
        "application/octet-stream",
    },
    "zip_xlsx": {
        "application/zip",
        "application/x-zip-compressed",
        "application/octet-stream",
    },
    "zip": {
        "application/zip",
        "application/x-zip-compressed",
        "application/octet-stream",
    },
}


def _probe_direct(url: str, expected_format: str, timeout: float) -> dict[str, Any]:
    request = Request(url, headers={"User-Agent": "us-grid-ai-load-stress-test/0.1 source-preflight"})
    with urlopen(request, timeout=timeout) as response:  # nosec B310: registry permits HTTPS only
        prefix = response.read(8)
        status = int(response.status)
        content_type = response.headers.get_content_type()
        content_length = response.headers.get("Content-Length")
        final_url = response.geturl()

    expected = SIGNATURES[expected_format]
    if status != 200:
        raise RuntimeError(f"expected HTTP 200, received {status}")
    if content_type not in CONTENT_TYPES[expected_format]:
        raise RuntimeError(
            f"unexpected content type {content_type!r} for {expected_format}"
        )
    if not prefix.startswith(expected):
        raise RuntimeError(
            f"expected {expected!r} signature for {expected_format}, received {prefix!r}"
        )
    return {
        "status": "passed",
        "http_status": status,
        "content_type": content_type,
        "content_length": int(content_length) if content_length else None,
        "signature": expected.decode("ascii"),
        "final_url": final_url,
    }


def _probe_eia930(target: dict[str, Any]) -> dict[str, Any]:
    respondent = target["respondent"]
    payload = Eia930Client(page_length=100).fetch_region_data(
        start="2025-01-01T00",
        end="2025-01-01T03",
        respondent=respondent,
        data_types=("D",),
    )
    rows = payload["response"]["data"]
    observed = sorted({str(row.get("respondent")) for row in rows})
    if not rows or observed != [respondent]:
        raise RuntimeError(
            f"EIA respondent probe expected {[respondent]!r}, received {observed!r}"
        )
    return {
        "status": "passed",
        "http_status": 200,
        "content_type": "application/json",
        "content_length": None,
        "signature": "JSON",
        "final_url": target["url"],
        "probe_period": "2025-01-01T00 through 2025-01-01T03",
        "row_count": len(rows),
        "respondents": observed,
    }


def run_preflight(targets_path: Path, timeout: float) -> dict[str, Any]:
    config = json.loads(targets_path.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []
    for artifact_id, definition in config["artifacts"].items():
        for target in definition["targets"]:
            base = {
                "artifact_id": artifact_id,
                "member_id": target["member_id"],
                "url": target["url"],
                "expected_format": target["format"],
            }
            try:
                if target.get("mode") == "eia930_api":
                    detail = _probe_eia930(target)
                else:
                    detail = _probe_direct(target["url"], target["format"], timeout)
                results.append({**base, **detail})
            except Exception as error:  # one failed source must not hide the remaining probes
                results.append({**base, "status": "failed", "error": str(error)})

    failures = [row for row in results if row["status"] != "passed"]
    return {
        "schema_version": 1,
        "registry_id": config["registry_id"],
        "checked_at": datetime.now(UTC).isoformat(),
        "probe_policy": "Direct files: HTTP 200 plus first-byte signature. EIA-930: four-row ISNE API sample.",
        "passed": not failures,
        "checked_members": len(results),
        "failed_members": len(failures),
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--targets",
        type=Path,
        default=Path("configs/v3_acquisition_targets.json"),
    )
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    report = run_preflight(args.targets, args.timeout)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
