#!/usr/bin/env python3
"""Layer 1: Folder structure compliance check (read-only).

Input:
- rules_yaml with: project_rules.folder_structure.required_paths
Output:
- missing required folder paths under mount folder (default: Project Files)
- folder_score: based on missing count ratio
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from acc_ops.auth import ApsAuthConfig, ApsThreeLeggedAuth
from acc_ops.client import ApsDataClient
from acc_ops.folders import compute_dry_run, get_hub, read_folder_tree


def _build_client(hub_id: str) -> ApsDataClient:
    config = ApsAuthConfig.from_env()
    auth = ApsThreeLeggedAuth(config)
    client = ApsDataClient(auth)
    hub = get_hub(client, hub_id)
    client.set_region(hub.region)
    return client


def _load_rules(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("rules_yaml must be a YAML object")
    return data


def _required_paths_from_rules(rules: dict) -> list[str]:
    project_rules = rules.get("project_rules") or {}
    folder_structure = project_rules.get("folder_structure") or {}
    required_paths = folder_structure.get("required_paths")
    if required_paths is None:
        return []
    if not isinstance(required_paths, list) or not all(
        isinstance(x, str) for x in required_paths
    ):
        raise ValueError("project_rules.folder_structure.required_paths must be a list of strings")
    # Normalize: remove leading/trailing slashes.
    return [str(x).strip().strip("/") for x in required_paths if str(x).strip().strip("/")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check folder structure compliance (Layer 1)")
    parser.add_argument("--hub-id", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--rules-yaml", required=True, help="Path to rules_yaml")
    parser.add_argument("--mount", default="Project Files")
    args = parser.parse_args(argv)

    rules_path = Path(args.rules_yaml).expanduser().resolve()
    rules = _load_rules(rules_path)
    required_paths = _required_paths_from_rules(rules)

    if not required_paths:
        payload = {
            "layer": "folder_structure",
            "checked": False,
            "score": None,
            "missing": [],
            "required_paths_count": 0,
            "blocking_errors": [],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    client = _build_client(args.hub_id)
    tree = read_folder_tree(
        client,
        hub_id=args.hub_id,
        project_id=args.project_id,
        mount_name=args.mount,
    )
    dry = compute_dry_run(required_paths, tree, mount_name=args.mount)

    missing = dry.would_create
    required_count = len(required_paths)
    score = int(round(((required_count - len(missing)) / required_count) * 100))

    payload = {
        "layer": "folder_structure",
        "checked": True,
        "score": score,
        "required_paths_count": required_count,
        "missing": missing[:200],  # keep payload bounded
        "blocking_errors": dry.blocking_errors,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

