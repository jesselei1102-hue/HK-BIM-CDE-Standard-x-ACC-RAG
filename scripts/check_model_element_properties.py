#!/usr/bin/env python3
"""Layer 4: Model element properties compliance check (read-only).

Rules:
- project_rules.model_element_properties.required_by_category:
    { CategoryName: [PropertyName, ...], ... }

Implementation (MVP, best-effort):
- List AECDM element groups (best-effort GraphQL schema parse).
- For each element group and category, query elementsByElementGroup with
  the filter described in your BEP doc.
- For each returned element, check required property names exist in the
  `properties.results[].name`.
- Score: conforming_elements / total_elements.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
import sys as _sys
if str(PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(PROJECT_ROOT))

from acc_ops.aecd_graphql import AECDMGraphqlClient
from acc_ops.auth import ApsAuthConfig, ApsThreeLeggedAuth


def _load_rules(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("rules_yaml must be a YAML object")
    return data


def _required_by_category(rules: dict[str, Any]) -> dict[str, list[str]]:
    project_rules = rules.get("project_rules") or {}
    model = project_rules.get("model_element_properties") or {}
    required_by_category = model.get("required_by_category") or {}
    if not required_by_category:
        return {}
    if not isinstance(required_by_category, dict):
        raise ValueError("project_rules.model_element_properties.required_by_category must be a dict")
    out: dict[str, list[str]] = {}
    for k, v in required_by_category.items():
        if not isinstance(k, str):
            continue
        if isinstance(v, list) and all(isinstance(x, str) for x in v):
            props = [x.strip() for x in v if x.strip()]
            if props:
                out[k.strip()] = props
    return out


def _set_ext_properties(elements: list[dict[str, Any]]) -> None:
    # Normalize properties shape for easier access.
    # Add a helper mapping:
    # - element["_properties_by_name"] = {propertyName: propertyValue}
    for el in elements:
        props_root = el.get("properties") or {}
        if not isinstance(props_root, dict):
            continue
        results = props_root.get("results") or []
        if isinstance(results, list):
            mapping: dict[str, Any] = {}
            for r in results:
                if not isinstance(r, dict):
                    continue
                n = r.get("name")
                if not isinstance(n, str) or not n:
                    continue
                mapping[n] = r.get("value")
            el["_properties_by_name"] = mapping


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check model element properties compliance (Layer 4)")
    parser.add_argument("--hub-id", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--rules-yaml", required=True)
    parser.add_argument("--max-element-groups", type=int, default=50)
    parser.add_argument("--max-elements-per-query", type=int, default=500)
    parser.add_argument("--top-issues", type=int, default=20)
    args = parser.parse_args(argv)

    rules_path = Path(args.rules_yaml).expanduser().resolve()
    rules = _load_rules(rules_path)

    required = _required_by_category(rules)
    checked = bool(required)
    if not checked:
        print(json.dumps({"layer": "model_element_properties", "checked": False, "score": None, "issues": []}, ensure_ascii=False, indent=2))
        return 0

    auth_config = ApsAuthConfig.from_env()
    auth = ApsThreeLeggedAuth(auth_config)

    # For AECDM GraphQL, we only need a valid token. Project id/hub id mainly ensures access scope.
    # We keep the args for future strategy (SSA) and to keep skill interface consistent.
    client = AECDMGraphqlClient(token_provider=auth)

    element_groups = client.list_element_groups()
    element_groups = element_groups[: max(1, args.max_element_groups)]

    conforming = 0
    total = 0
    issues: list[dict[str, Any]] = []
    errors: list[str] = []

    name_only_keys = {"ANY", "__NAME_ONLY__", "*", "__ALL__"}

    for eg in element_groups:
        eg_id = eg.get("id")
        if not isinstance(eg_id, str) or not eg_id.strip():
            continue
        for category, required_props in required.items():
            category_key = str(category).strip().upper()
            try:
                if category_key in name_only_keys:
                    elements = client.elements_by_element_group_unfiltered(
                        element_group_id=str(eg_id)
                    )
                else:
                    elements = client.elements_by_element_group(
                        element_group_id=str(eg_id), category=category
                    )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"GraphQL failed (elementGroup={eg_id}, category={category}): {exc}")
                continue

            if not isinstance(elements, list):
                continue

            elements = elements[: max(1, args.max_elements_per_query)]
            _set_ext_properties(elements)

            for el in elements:
                total += 1
                el_id = str(el.get("id") or "")
                el_name = str(el.get("name") or "")
                props_by_name = el.get("_properties_by_name") or {}
                if not isinstance(props_by_name, dict):
                    props_by_name = {}

                def _has_non_empty_value(prop_name: str) -> bool:
                    if prop_name not in props_by_name:
                        return False
                    v = props_by_name.get(prop_name)
                    if v is None:
                        return False
                    s = str(v).strip()
                    return s != ""

                def _has_required_prop(prop_spec: str) -> bool:
                    spec = str(prop_spec or "")
                    if spec.upper().startswith("CONTAINS:"):
                        needle = spec.split(":", 1)[1]
                        needle_norm = str(needle).strip().lower()
                        if not needle_norm:
                            return False
                        for prop_name, value in props_by_name.items():
                            if not isinstance(prop_name, str):
                                continue
                            if needle_norm in prop_name.lower():
                                if value is None:
                                    continue
                                if str(value).strip():
                                    return True
                        return False

                    # Exact match by property.name
                    return _has_non_empty_value(spec)

                missing = [str(rp) for rp in required_props if not _has_required_prop(str(rp))]
                if not missing:
                    conforming += 1
                elif len(issues) < args.top_issues:
                    issues.append(
                        {
                            "element_group_id": str(eg_id),
                            "element_group_name": eg.get("name") or "",
                            "category": category,
                            "element_id": el_id,
                            "element_name": el_name,
                            "missing_properties": missing[:50],
                        }
                    )

    score = int(round((conforming / total) * 100)) if total else 0
    payload = {
        "layer": "model_element_properties",
        "checked": True,
        "score": score,
        "counts": {"elements_total": total, "conforming": conforming, "categories": list(required.keys())},
        "issues": issues,
    }
    if errors:
        payload["errors"] = errors[:10]

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

