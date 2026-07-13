"""Config-driven probabilistic study and one-at-a-time sensitivity analysis."""

from __future__ import annotations

import json
from pathlib import Path

from grid_stress_test.models.probabilistic import ProbabilisticAdequacyInput, TriangularInput, simulate


def run_probabilistic_study(config_path: Path) -> tuple[dict[str, object], list[dict[str, object]]]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("schema_version") != 1 or config.get("study_status") != "illustrative_fixture_not_pjm_forecast":
        raise ValueError("probabilistic config must be schema version 1 and explicitly illustrative")
    model = _input_from_config(config["model"])
    iterations, seed = int(config["iterations"]), int(config["seed"])
    summary, _ = simulate(model, iterations=iterations, seed=seed)
    sensitivity = _sensitivity(config["model"], iterations=iterations, seed=seed, base_probability=summary.probability_below_target)
    return summary.as_dict(), sensitivity


def _input_from_config(model: dict[str, object]) -> ProbabilisticAdequacyInput:
    def tri(name: str) -> TriangularInput:
        values = model[name]
        if not isinstance(values, dict):
            raise ValueError(f"{name} must be a triangular-input object")
        return TriangularInput(float(values["minimum"]), float(values["mode"]), float(values["maximum"]))
    return ProbabilisticAdequacyInput(
        baseline_peak_mw=float(model["baseline_peak_mw"]), other_load_growth_mw=float(model["other_load_growth_mw"]),
        data_center_increment_mw=tri("data_center_increment_mw"), existing_firm_capacity_mw=float(model["existing_firm_capacity_mw"]),
        existing_capacity_availability=tri("existing_capacity_availability"), planned_additions_firm_mw=float(model["planned_additions_firm_mw"]),
        planned_additions_realization=tri("planned_additions_realization"), retirements_firm_mw=float(model["retirements_firm_mw"]),
        retirement_multiplier=tri("retirement_multiplier"), import_support_mw=tri("import_support_mw"),
        reserve_margin_target=float(model["reserve_margin_target"]),
    )


def _sensitivity(model: dict[str, object], *, iterations: int, seed: int, base_probability: float) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for name in ("data_center_increment_mw", "existing_capacity_availability", "planned_additions_realization", "retirement_multiplier", "import_support_mw"):
        source = model[name]
        assert isinstance(source, dict)
        for bound in ("minimum", "maximum"):
            variant = json.loads(json.dumps(model))
            variant[name] = {"minimum": source[bound], "mode": source[bound], "maximum": source[bound]}
            probability = simulate(_input_from_config(variant), iterations=iterations, seed=seed)[0].probability_below_target
            results.append({"parameter": name, "bound": bound, "probability_below_target": probability, "delta_from_base": probability - base_probability})
    return sorted(results, key=lambda row: abs(float(row["delta_from_base"])), reverse=True)


def write_tornado_chart(sensitivity: list[dict[str, object]], *, path: Path) -> Path:
    """Render a dependency-free SVG ranking one-at-a-time risk deltas."""

    rows = sensitivity[:10]
    width, height, center = 820, 70 + len(rows) * 34, 410
    maximum = max((abs(float(row["delta_from_base"])) for row in rows), default=1.0) or 1.0
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text{font-family:Arial,sans-serif;fill:#263238}.title{font-size:18px;font-weight:bold}.label{font-size:12px}.value{font-size:11px}</style>',
        '<rect width="100%" height="100%" fill="#ffffff"/><text x="24" y="30" class="title">Illustrative sensitivity: probability below reserve-margin target</text>',
        f'<line x1="{center}" y1="48" x2="{center}" y2="{height - 12}" stroke="#455a64"/>',
    ]
    for index, row in enumerate(rows):
        delta = float(row["delta_from_base"])
        bar = abs(delta) / maximum * 300
        y = 58 + index * 34
        x = center if delta >= 0 else center - bar
        color = "#c62828" if delta >= 0 else "#1565c0"
        label = f'{row["parameter"]} ({row["bound"]})'
        lines.append(f'<text x="24" y="{y + 14}" class="label">{label}</text>')
        lines.append(f'<rect x="{x:.1f}" y="{y}" width="{bar:.1f}" height="20" fill="{color}"/>')
        lines.append(f'<text x="{x + (bar + 5 if delta >= 0 else -52):.1f}" y="{y + 14}" class="value">{delta:+.3f}</text>')
    lines.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
