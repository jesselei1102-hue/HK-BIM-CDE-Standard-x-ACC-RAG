#!/usr/bin/env python3
"""Layer 3: File metadata compliance check (read-only).

Rules:
- project_rules.file_metadata.required_fields: list of required metadata field names

Implementation (MVP, best-effort):
- Traverse items under required folder paths (from Layer 1 rules).
- For each item, read its extension.data payload and check presence of required fields.
- If we can discover a current/latest version id from item relationships, optionally
  check the same required fields under that version endpoint.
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


def _get_required_fields(rules: dict[str, Any]) -> list[str]:
    project_rules = rules.get("project_rules") or {}
    file_metadata = project_rules.get("file_metadata") or {}
    required_fields = file_metadata.get("required_fields") or []
    if not required_fields:
        return []
    if not isinstance(required_fields, list) or not all(isinstance(x, str) for x in required_fields):
        raise ValueError("project_rules.file_metadata.required_fields must be a list of strings")
    return [x.strip() for x in required_fields if x.strip()]


def _find_version_id_from_item(item_resp: dict[str, Any]) -> str | None:
    # Best-effort heuristics: ACC payload shapes may vary.
    rel = item_resp.get("relationships") or {}
    if not isinstance(rel, dict):
        return None

    candidates = ["tip", "currentVersion", "latestVersion", "version", "activeVersion"]
    for key in candidates:
        node = rel.get(key)
        if not isinstance(node, dict):
            continue
        data = node.get("data")
        if isinstance(data, dict):
            vid = data.get("id")
            if isinstance(vid, str) and vid.strip():
                return vid.strip()

    # Sometimes relationships are flattened.
    for k, v in rel.items():
        if "version" in k.lower() and isinstance(v, dict):
            data = v.get("data")
            if isinstance(data, dict) and isinstance(data.get("id"), str):
                return str(data["id"])
    return None


def _extract_extension_data(entity_resp: dict[str, Any]) -> dict[str, Any]:
    attrs = entity_resp.get("attributes") or {}
    if not isinstance(attrs, dict):
        return {}
    ext = attrs.get("extension") or {}
    if not isinstance(ext, dict):
        return {}
    data = ext.get("data")
    if isinstance(data, dict):
        return data
    return {}


def _has_required_fields(ext_data: dict[str, Any], required_fields: list[str]) -> tuple[bool, list[str]]:
    # Try several likely nesting locations.
    candidates: list[dict[str, Any]] = [ext_data]
    for key in ["metadata", "fileMetadata", "properties"]:
        v = ext_data.get(key)
        if isinstance(v, dict):
            candidates.append(v)

    missing: list[str] = []
    for field in required_fields:
        ok = any(field in c for c in candidates)
        if not ok:
            missing.append(field)
    return (len(missing) == 0), missing


@dataclass
class ItemRef:
    item_id: str
    item_name: str
    path_hint: str


def _list_folder_contents(client: ApsDataClient, *, project_id: str, folder_id: str) -> list[dict[str, Any]]:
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
            if r_type == "folders":
                if rname:
                    stack.append((rid, f"{current_path}/{rname}"))
            else:
                if r_type in {"items", "Item", "files", "documents"} or "item" in str(r_type).lower():
                    items.append(ItemRef(item_id=rid, item_name=rname, path_hint=current_path))
                else:
                    continue
    return items


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check file metadata compliance (Layer 3)")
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
    checked = "file_metadata" in project_rules
    required_fields = _get_required_fields(rules)
    if not required_fields:
        checked = False

    required_paths = _get_required_paths(rules)

    if not checked:
        print(
            json.dumps(
                {
                    "layer": "file_metadata",
                    "checked": False,
                    "score": None,
                    "items_total": 0,
                    "issues": [],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    client = _build_client(args.hub_id)
    tree = read_folder_tree(
        client, hub_id=args.hub_id, project_id=args.project_id, mount_name=args.mount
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

    satisfied = 0
    total = 0
    issues: list[dict[str, Any]] = []

    for item in all_items:
        item_resp = client.get_json(
            f"/data/v1/projects/{args.project_id}/items/{item.item_id}"
        )
        ext_data = _extract_extension_data(item_resp)
        ok, missing = _has_required_fields(ext_data, required_fields)

        # Optional version check if we can locate a version id.
        vid = _find_version_id_from_item(item_resp)
        if vid:
            version_resp = client.get_json(
                f"/data/v1/projects/{args.project_id}/versions/{vid}"
            )
            v_ext = _extract_extension_data(version_resp)
            ok_v, missing_v = _has_required_fields(v_ext, required_fields)
            # If either item or version has all required fields, treat as satisfied.
            ok = ok or ok_v
            if not ok and missing_v:
                missing = missing_v

        total += 1
        if ok:
            satisfied += 1
        else:
            if len(issues) < args.top_issues:
                issues.append(
                    {
                        "item_id": item.item_id,
                        "item_name": item.item_name,
                        "folder_path_hint": item.path_hint,
                        "missing_fields": missing[:50],
                    }
                )

    score = int(round((satisfied / total) * 100)) if total else 0

    # Add missing folder issues if naming requires a present folder.
    if missing_folders and len(issues) < args.top_issues:
        for p in missing_folders[: args.top_issues - len(issues)]:
            issues.append(
                {
                    "folder_path": p,
                    "issue": "missing_required_folder_for_metadata_check",
                }
            )

    payload = {
        "layer": "file_metadata",
        "checked": True,
        "score": score,
        "counts": {"items_total": total, "satisfied": satisfied, "required_fields": required_fields},
        "issues": issues,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

