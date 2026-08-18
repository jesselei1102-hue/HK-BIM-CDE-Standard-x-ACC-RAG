#!/usr/bin/env python3
"""Layer 2: Naming conformance compliance check (read-only).

This layer checks items under required folders for:
- naming standard application status
- conformingStatus (CONFORMING / NON_CONFORMING / NONE)

BEP-driven config:
- rules_yaml.project_rules.naming_standard.require_conforming

MVP notes:
- We make best-effort assumptions about payload shape.
- If the required folders (from Layer 1 rules) are missing, we record them as issues.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
import sys as _sys
if str(PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(PROJECT_ROOT))

from acc_ops.auth import ApsAuthConfig, ApsThreeLeggedAuth
from acc_ops.client import ApsDataClient, encode_folder_id, resource_name
from acc_ops.folders import get_hub, read_folder_tree


def _build_client(hub_id: str) -> ApsDataClient:
    config = ApsAuthConfig.from_env()
    auth = ApsThreeLeggedAuth(config)
    client = ApsDataClient(auth)
    hub = get_hub(client, hub_id)
    client.set_region(hub.region)
    return client


def _load_rules(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("rules_yaml must be a YAML object")
    return data


def _get_required_paths(rules: dict[str, Any]) -> list[str]:
    project_rules = rules.get("project_rules") or {}
    folder_structure = project_rules.get("folder_structure") or {}
    required_paths = folder_structure.get("required_paths") or []
    if not isinstance(required_paths, list):
        return []
    out: list[str] = []
    for p in required_paths:
        if not isinstance(p, str):
            continue
        p2 = p.strip().strip("/")
        if p2:
            out.append(p2)
    return out


def _classify_conforming_status(ext_data: dict[str, Any]) -> str:
    raw = ext_data.get("conformingStatus")
    if raw is None:
        return "NONE"
    s = str(raw).strip().upper()
    if "CONFORMING" in s and "NON" not in s:
        return "CONFORMING"
    if "NON" in s and "CONFORM" in s:
        return "NON_CONFORMING"
    # Fallback: treat unknown as NONE to avoid false positives.
    return "NONE"


@dataclass
class ItemRef:
    item_id: str
    item_name: str
    path_hint: str


def _list_folder_contents(
    client: ApsDataClient, *, project_id: str, folder_id: str
) -> list[dict[str, Any]]:
    return client.paginate(
        f"/data/v1/projects/{project_id}/folders/{encode_folder_id(folder_id)}/contents"
    )


def _traverse_items_under_folder(
    client: ApsDataClient,
    *,
    project_id: str,
    folder_id: str,
    start_path: str,
    max_items: int,
) -> list[ItemRef]:
    items: list[ItemRef] = []
    stack: list[tuple[str, str]] = [(folder_id, start_path)]

    while stack and len(items) < max_items:
        current_folder_id, current_path = stack.pop()
        resources = _list_folder_contents(
            client, project_id=project_id, folder_id=current_folder_id
        )
        for r in resources:
            r_type = r.get("type")
            rid = str(r.get("id", "")).strip()
            rname = resource_name(r) or ""
            if not rid:
                continue
            # Existing folder listing uses `resource.get("type") == "folders"`.
            if r_type == "folders":
                if rname:
                    stack.append((rid, f"{current_path}/{rname}"))
            else:
                # Best-effort: treat everything else as items/files.
                if r_type in {"items", "Item", "files", "documents"} or "item" in str(
                    r_type
                ).lower():
                    items.append(
                        ItemRef(
                            item_id=rid,
                            item_name=rname,
                            path_hint=current_path,
                        )
                    )
                else:
                    # Unknown content type: ignore.
                    continue

    return items


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check naming conformance (Layer 2)")
    parser.add_argument("--hub-id", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--rules-yaml", required=True)
    parser.add_argument("--mount", default="Project Files")
    parser.add_argument("--max-items", type=int, default=2000)
    parser.add_argument("--top-issues", type=int, default=20)
    args = parser.parse_args(argv)

    rules_path = Path(args.rules_yaml).expanduser().resolve()
    rules = _load_rules(rules_path)

    project_rules = rules.get("project_rules") or {}
    naming_rules = project_rules.get("naming_standard") or {}
    checked = "naming_standard" in project_rules
    if not naming_rules:
        checked = False

    required_paths = _get_required_paths(rules)

    if not checked:
        print(
            json.dumps(
                {
                    "layer": "naming_standard",
                    "checked": False,
                    "score": None,
                    "counts": {},
                    "issues": [],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    client = _build_client(args.hub_id)
    tree = read_folder_tree(
        client,
        hub_id=args.hub_id,
        project_id=args.project_id,
        mount_name=args.mount,
    )

    missing_folders = [p for p in required_paths if p not in tree.paths]

    all_items: list[ItemRef] = []
    for p in required_paths:
        if p not in tree.paths:
            continue
        folder_id = tree.paths[p]
        all_items.extend(
            _traverse_items_under_folder(
                client,
                project_id=args.project_id,
                folder_id=folder_id,
                start_path=p,
                max_items=max(0, args.max_items - len(all_items)),
            )
        )
        if len(all_items) >= args.max_items:
            break

    conforming = 0
    non_conforming = 0
    none = 0
    issues: list[dict[str, Any]] = []

    for item in all_items:
        item_resp = client.get_json(
            f"/data/v1/projects/{args.project_id}/items/{item.item_id}"
        )
        ext_data = (
            (item_resp.get("attributes") or {})
            .get("extension")  # may be dict
            or {}
        )
        ext_inner = ext_data.get("data") if isinstance(ext_data, dict) else None
        ext_inner = ext_inner if isinstance(ext_inner, dict) else {}
        status = _classify_conforming_status(ext_inner)
        if status == "CONFORMING":
            conforming += 1
        elif status == "NON_CONFORMING":
            non_conforming += 1
        else:
            none += 1

        if status != "CONFORMING" and len(issues) < args.top_issues:
            issues.append(
                {
                    "item_id": item.item_id,
                    "item_name": item.item_name,
                    "folder_path_hint": item.path_hint,
                    "naming_conforming_status": ext_inner.get("conformingStatus"),
                    "naming_standard_ids": ext_inner.get("namingStandardIds"),
                    "status": status,
                }
            )

    total = conforming + non_conforming + none
    if total == 0:
        score = 0
    else:
        # MVP scoring: only conforming counts as full points.
        score = int(round((conforming / total) * 100))

    if missing_folders:
        for p in missing_folders[: args.top_issues - len(issues)]:
            issues.append(
                {
                    "folder_path": p,
                    "issue": "missing_required_folder_for_naming_check",
                }
            )

    payload = {
        "layer": "naming_standard",
        "checked": True,
        "score": score,
        "counts": {
            "items_total": total,
            "conforming": conforming,
            "non_conforming": non_conforming,
            "none": none,
        },
        "issues": issues,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

