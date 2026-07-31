#!/usr/bin/env python3
"""Summarize BEP compliance (read-only, 4 layers)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class LayerSpec:
    key: str
    script: str
    weight: float


LAYER_SPECS: list[LayerSpec] = [
    LayerSpec(key="folder_structure", script="scripts/check_folder_structure_by_rules.py", weight=0.15),
    LayerSpec(key="naming_standard", script="scripts/check_naming_conformance.py", weight=0.25),
    LayerSpec(key="file_metadata", script="scripts/check_file_metadata.py", weight=0.25),
    LayerSpec(key="model_element_properties", script="scripts/check_model_element_properties.py", weight=0.35),
]


def _run_layer_script(*, script_path: Path, args: list[str]) -> dict[str, Any]:
    cmd = [sys.executable, str(script_path), *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Layer script failed: {script_path.name} (exit={proc.returncode})\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    try:
        return json.loads(proc.stdout)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Layer script did not output JSON: {script_path}\n{exc}\nOUTPUT:\n{proc.stdout}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Summarize BEP compliance checks (read-only)")
    parser.add_argument("--hub-id", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--rules-yaml", required=True)
    parser.add_argument("--mount", default="Project Files")
    parser.add_argument("--top-issues", type=int, default=20)
    parser.add_argument("--max-items", type=int, default=2000)
    parser.add_argument("--max-element-groups", type=int, default=50)
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    rules_path = Path(args.rules_yaml).expanduser().resolve()

    layer_outputs: dict[str, dict[str, Any]] = {}
    checked_weights: list[float] = []
    score_sum = 0.0

    for spec in LAYER_SPECS:
        layer_script = repo_root / spec.script
        layer_args = [
            "--hub-id",
            args.hub_id,
            "--project-id",
            args.project_id,
            "--rules-yaml",
            str(rules_path),
        ]
        # Only some layers accept --mount; Layer4 AECDM checks are independent of Docs mount.
        if spec.key != "model_element_properties":
            layer_args += ["--mount", args.mount]
        if "naming_conformance.py" in spec.script:
            layer_args += ["--max-items", str(args.max_items), "--top-issues", str(args.top_issues)]
        if "file_metadata.py" in spec.script:
            layer_args += ["--max-items", str(args.max_items), "--top-issues", str(args.top_issues)]
        if "model_element_properties.py" in spec.script:
            layer_args += ["--max-element-groups", str(args.max_element_groups), "--top-issues", str(args.top_issues)]

        out = _run_layer_script(script_path=layer_script, args=layer_args)
        layer_outputs[spec.key] = out

        if out.get("checked"):
            checked_weights.append(spec.weight)
            score_sum += float(out.get("score") or 0) * spec.weight

    weight_total = sum(checked_weights) if checked_weights else 0.0
    overall_score = int(round(score_sum / weight_total)) if weight_total > 0 else None

    # Build grouped issues and an overall top issues list.
    grouped_issues: dict[str, list[dict[str, Any]]] = {}
    for spec in LAYER_SPECS:
        layer_key = spec.key
        out = layer_outputs.get(layer_key) or {}
        grouped_issues[layer_key] = out.get("issues") or []

    overall_order = [
        "model_element_properties",
        "file_metadata",
        "naming_standard",
        "folder_structure",
    ]
    overall_issues: list[dict[str, Any]] = []
    for lk in overall_order:
        for issue in grouped_issues.get(lk) or []:
            if len(overall_issues) >= args.top_issues:
                break
            overall_issues.append({"layer": lk, **issue})
        if len(overall_issues) >= args.top_issues:
            break

    payload = {
        "overall_score": overall_score,
        "layers": layer_outputs,
        "top_issues": overall_issues,
        "top_issues_grouped": grouped_issues,
    }

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

