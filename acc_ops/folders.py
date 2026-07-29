"""ACC folder listing, dry-run diff, creation, and verification."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from acc_ops.client import (
    ApsClientError,
    ApsDataClient,
    encode_folder_id,
    hub_region,
    matches_query,
    resource_name,
)

DEFAULT_MOUNT_FOLDER = "Project Files"
BIM360_FOLDER_EXTENSION = {
    "type": "folders:autodesk.bim360:Folder",
    "version": "1.0",
}


@dataclass(frozen=True)
class HubSummary:
    id: str
    name: str
    region: str


@dataclass(frozen=True)
class ProjectSummary:
    id: str
    name: str


@dataclass(frozen=True)
class ProjectMatch:
    hub: HubSummary
    project: ProjectSummary


@dataclass
class FolderTree:
    """Relative folder paths mapped to folder IDs under a mount folder."""

    mount_folder_id: str
    mount_folder_name: str
    paths: dict[str, str] = field(default_factory=dict)

    def has_path(self, path: str) -> bool:
        return path in self.paths

    def child_names(self, parent_path: str) -> set[str]:
        prefix = f"{parent_path}/" if parent_path else ""
        names: set[str] = set()
        for path in self.paths:
            if not path.startswith(prefix):
                continue
            remainder = path[len(prefix) :]
            if remainder and "/" not in remainder:
                names.add(remainder)
        return names


@dataclass(frozen=True)
class DryRunResult:
    mount_folder: str
    mount_folder_id: str
    would_create: list[str]
    would_skip: list[str]
    blocking_errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "mount_folder": self.mount_folder,
            "mount_folder_id": self.mount_folder_id,
            "would_create": self.would_create,
            "would_skip": self.would_skip,
            "blocking_errors": self.blocking_errors,
        }


@dataclass(frozen=True)
class CreateResult:
    created: list[str]
    skipped_existing: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "created": self.created,
            "skipped_existing": self.skipped_existing,
        }


@dataclass(frozen=True)
class VerifyResult:
    passed: bool
    missing_after_create: list[str]
    name_mismatches: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "missing_after_create": self.missing_after_create,
            "name_mismatches": self.name_mismatches,
        }


def load_folder_plan(path: Path) -> list[str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return normalize_plan_paths(payload)
    if isinstance(payload, dict):
        folders = payload.get("folders", [])
        paths = [
            item["path"]
            for item in folders
            if isinstance(item, dict) and isinstance(item.get("path"), str)
        ]
        return normalize_plan_paths(paths)
    raise ApsClientError("Folder plan must be a JSON object or array of paths")


def normalize_plan_paths(paths: list[Any]) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for entry in paths:
        if not isinstance(entry, str):
            raise ApsClientError("Folder plan paths must be strings")
        path = entry.strip().strip("/")
        if not path:
            continue
        if path in seen:
            continue
        seen.add(path)
        normalized.append(path)
    return sort_paths_parent_first(normalized)


def sort_paths_parent_first(paths: list[str]) -> list[str]:
    return sorted(paths, key=lambda path: (path.count("/"), path))


def parent_path(path: str) -> str:
    if "/" not in path:
        return ""
    return path.rsplit("/", 1)[0]


def folder_name(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def list_hubs(client: ApsDataClient, *, query: str | None = None) -> list[HubSummary]:
    payload = client.get_json("/project/v1/hubs")
    hubs: list[HubSummary] = []
    for hub in payload.get("data", []):
        name = resource_name(hub)
        if query and not matches_query(name, query):
            continue
        hubs.append(
            HubSummary(
                id=str(hub.get("id", "")),
                name=name,
                region=hub_region(hub),
            )
        )
    return hubs


def list_projects(
    client: ApsDataClient,
    hub_id: str,
    *,
    query: str | None = None,
) -> list[ProjectSummary]:
    resources = client.paginate(f"/project/v1/hubs/{hub_id}/projects")
    projects: list[ProjectSummary] = []
    for project in resources:
        name = resource_name(project)
        if query and not matches_query(name, query):
            continue
        projects.append(
            ProjectSummary(
                id=str(project.get("id", "")),
                name=name,
            )
        )
    return projects


def find_projects_across_hubs(
    client: ApsDataClient,
    query: str,
) -> list[ProjectMatch]:
    matches: list[ProjectMatch] = []
    for hub in list_hubs(client):
        client.set_region(hub.region)
        for project in list_projects(client, hub.id, query=query):
            matches.append(ProjectMatch(hub=hub, project=project))
    return matches


def get_hub(client: ApsDataClient, hub_id: str) -> HubSummary:
    payload = client.get_json(f"/project/v1/hubs/{hub_id}")
    hub = payload.get("data", {})
    return HubSummary(
        id=str(hub.get("id", "")),
        name=resource_name(hub),
        region=hub_region(hub),
    )


def list_top_folders(
    client: ApsDataClient,
    *,
    hub_id: str,
    project_id: str,
) -> list[dict[str, Any]]:
    return client.paginate(
        f"/project/v1/hubs/{hub_id}/projects/{project_id}/topFolders"
    )


def find_mount_folder(
    top_folders: list[dict[str, Any]],
    *,
    mount_name: str = DEFAULT_MOUNT_FOLDER,
) -> dict[str, Any]:
    for folder in top_folders:
        if resource_name(folder) == mount_name:
            return folder
    available = ", ".join(resource_name(folder) or "(unnamed)" for folder in top_folders)
    raise ApsClientError(
        f"Mount folder '{mount_name}' was not found. Available top folders: {available}"
    )


def list_child_folders(
    client: ApsDataClient,
    *,
    project_id: str,
    folder_id: str,
) -> list[dict[str, Any]]:
    resources = client.paginate(
        f"/data/v1/projects/{project_id}/folders/{encode_folder_id(folder_id)}/contents"
    )
    return [resource for resource in resources if resource.get("type") == "folders"]


def read_folder_tree(
    client: ApsDataClient,
    *,
    hub_id: str,
    project_id: str,
    mount_name: str = DEFAULT_MOUNT_FOLDER,
) -> FolderTree:
    mount_folder = find_mount_folder(
        list_top_folders(client, hub_id=hub_id, project_id=project_id),
        mount_name=mount_name,
    )
    mount_folder_id = str(mount_folder.get("id", ""))
    tree = FolderTree(
        mount_folder_id=mount_folder_id,
        mount_folder_name=resource_name(mount_folder) or mount_name,
    )

    def walk(parent_id: str, parent_path: str) -> None:
        for child in list_child_folders(
            client,
            project_id=project_id,
            folder_id=parent_id,
        ):
            child_name = resource_name(child)
            child_id = str(child.get("id", ""))
            child_path = f"{parent_path}/{child_name}" if parent_path else child_name
            tree.paths[child_path] = child_id
            walk(child_id, child_path)

    walk(mount_folder_id, "")
    return tree


def compute_dry_run(
    plan_paths: list[str],
    tree: FolderTree,
    *,
    mount_name: str = DEFAULT_MOUNT_FOLDER,
) -> DryRunResult:
    ordered = sort_paths_parent_first(plan_paths)
    would_create: list[str] = []
    would_skip: list[str] = []
    blocking_errors: list[str] = []
    known_paths = set(tree.paths)

    for path in ordered:
        parent = parent_path(path)
        name = folder_name(path)
        if parent and parent not in known_paths:
            blocking_errors.append(
                f"Missing parent folder '{parent}' required for '{path}'"
            )
            continue
        if tree.has_path(path):
            would_skip.append(path)
            continue
        if parent:
            siblings = tree.child_names(parent)
        else:
            siblings = tree.child_names("")
        if name in siblings:
            would_skip.append(path)
            known_paths.add(path)
            continue
        would_create.append(path)
        known_paths.add(path)

    return DryRunResult(
        mount_folder=mount_name,
        mount_folder_id=tree.mount_folder_id,
        would_create=would_create,
        would_skip=would_skip,
        blocking_errors=blocking_errors,
    )


def build_create_folder_payload(*, name: str, parent_folder_id: str) -> dict[str, Any]:
    return {
        "jsonapi": {"version": "1.0"},
        "data": {
            "type": "folders",
            "attributes": {
                "name": name,
                "extension": dict(BIM360_FOLDER_EXTENSION),
            },
            "relationships": {
                "parent": {
                    "data": {
                        "type": "folders",
                        "id": parent_folder_id,
                    }
                }
            },
        },
    }


def create_folder(
    client: ApsDataClient,
    *,
    project_id: str,
    name: str,
    parent_folder_id: str,
) -> dict[str, Any]:
    payload = build_create_folder_payload(name=name, parent_folder_id=parent_folder_id)
    response = client.post_json(
        f"/data/v1/projects/{project_id}/folders",
        payload,
    )
    return response.get("data", {})


def create_missing_folders(
    client: ApsDataClient,
    *,
    hub_id: str,
    project_id: str,
    plan_paths: list[str],
    mount_name: str = DEFAULT_MOUNT_FOLDER,
) -> CreateResult:
    tree = read_folder_tree(
        client,
        hub_id=hub_id,
        project_id=project_id,
        mount_name=mount_name,
    )
    dry_run = compute_dry_run(plan_paths, tree, mount_name=mount_name)
    if dry_run.blocking_errors:
        raise ApsClientError("; ".join(dry_run.blocking_errors))

    created: list[str] = []
    skipped_existing = list(dry_run.would_skip)

    for path in dry_run.would_create:
        parent = parent_path(path)
        name = folder_name(path)
        if parent:
            parent_id = tree.paths[parent]
        else:
            parent_id = tree.mount_folder_id
        folder = create_folder(
            client,
            project_id=project_id,
            name=name,
            parent_folder_id=parent_id,
        )
        folder_id = str(folder.get("id", ""))
        tree.paths[path] = folder_id
        created.append(path)

    return CreateResult(created=created, skipped_existing=skipped_existing)


def verify_folder_plan(
    plan_paths: list[str],
    tree: FolderTree,
) -> VerifyResult:
    missing: list[str] = []
    mismatches: list[str] = []

    for path in sort_paths_parent_first(plan_paths):
        if not tree.has_path(path):
            missing.append(path)
            continue
        parent = parent_path(path)
        expected_name = folder_name(path)
        if parent:
            siblings = tree.child_names(parent)
        else:
            siblings = tree.child_names("")
        if expected_name not in siblings:
            mismatches.append(path)

    return VerifyResult(
        passed=not missing and not mismatches,
        missing_after_create=missing,
        name_mismatches=mismatches,
    )


def dry_run_for_project(
    client: ApsDataClient,
    *,
    hub_id: str,
    project_id: str,
    plan_paths: list[str],
    mount_name: str = DEFAULT_MOUNT_FOLDER,
) -> DryRunResult:
    tree = read_folder_tree(
        client,
        hub_id=hub_id,
        project_id=project_id,
        mount_name=mount_name,
    )
    return compute_dry_run(plan_paths, tree, mount_name=mount_name)


def verify_for_project(
    client: ApsDataClient,
    *,
    hub_id: str,
    project_id: str,
    plan_paths: list[str],
    mount_name: str = DEFAULT_MOUNT_FOLDER,
) -> VerifyResult:
    tree = read_folder_tree(
        client,
        hub_id=hub_id,
        project_id=project_id,
        mount_name=mount_name,
    )
    return verify_folder_plan(plan_paths, tree)


def format_paths_as_tree(
    paths: list[str],
    *,
    root_label: str = "Project Files",
) -> str:
    """Render flat folder paths as an indented tree."""
    nodes: dict[str, list[str]] = {"": []}

    def ensure(path: str) -> None:
        nodes.setdefault(path, [])

    for path in sort_paths_parent_first(paths):
        ensure(path)
        parent = parent_path(path)
        name = folder_name(path)
        if parent:
            ensure(parent)
            if name not in nodes[parent]:
                nodes[parent].append(name)
        elif name not in nodes[""]:
            nodes.setdefault("", []).append(name)

    for children in nodes.values():
        children.sort()

    lines = [f"{root_label}/"]

    def walk(parent: str, prefix: str) -> None:
        children = nodes.get(parent, [])
        for index, child in enumerate(children):
            child_path = f"{parent}/{child}" if parent else child
            connector = "└── " if index == len(children) - 1 else "├── "
            lines.append(f"{prefix}{connector}{child}/")
            extension = "    " if index == len(children) - 1 else "│   "
            walk(child_path, prefix + extension)

    walk("", "")
    return "\n".join(lines)


def format_dry_run_summary(result: DryRunResult) -> str:
    lines = [
        f"Mount: {result.mount_folder}",
        f"Would create ({len(result.would_create)}):",
    ]
    if result.would_create:
        lines.append(format_paths_as_tree(result.would_create))
    else:
        lines.append("  (none)")
    lines.append(f"Would skip ({len(result.would_skip)}):")
    if result.would_skip:
        for path in result.would_skip:
            lines.append(f"  - {path}")
    else:
        lines.append("  (none)")
    if result.blocking_errors:
        lines.append("Blocking errors:")
        for error in result.blocking_errors:
            lines.append(f"  - {error}")
    return "\n".join(lines)
