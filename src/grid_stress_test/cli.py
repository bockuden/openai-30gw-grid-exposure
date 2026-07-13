"""Command-line entry points for reproducible project workflows."""

from __future__ import annotations

from argparse import ArgumentParser
import csv
import json
from pathlib import Path

from grid_stress_test.scenarios.runner import run_deterministic_study


def main() -> None:
    parser = ArgumentParser(description="US grid AI load stress test")
    commands = parser.add_subparsers(dest="command", required=True)
    deterministic = commands.add_parser("deterministic", help="run the deterministic adequacy study")
    deterministic.add_argument("--config", type=Path, required=True)
    deterministic.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "deterministic":
        results = run_deterministic_study(args.config)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        rows = [result.as_dict() for result in results]
        (args.output_dir / "deterministic_adequacy_results.json").write_text(
            json.dumps(rows, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        with (args.output_dir / "deterministic_adequacy_results.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
