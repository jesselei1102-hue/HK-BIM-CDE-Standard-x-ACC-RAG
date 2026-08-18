#!/usr/bin/env python3
"""ACC folder listing, dry-run, creation, and verification.

Examples:
    python scripts/acc_folders.py list-hubs
    python scripts/acc_folders.py resolve-project --query "test agentic workflow"
    python scripts/acc_folders.py dry-run --hub-id b.xxx --project-id b.yyy --plan plan.json
    python scripts/acc_folders.py create --hub-id b.xxx --project-id b.yyy --plan plan.json --confirm
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from acc_ops.auth import ApsAuthConfig, ApsAuthError, ApsThreeLeggedAuth  # noqa: E402
from acc_ops.client import ApsClientError, ApsDataClient  # noqa: E402
from acc_ops.folders import (  # noqa: E402
    create_missing_folders,
    dry_run_for_project,
    find_projects_across_hubs,
    format_dry_run_summary,
    get_hub,
    list_hubs,
    list_projects,
    load_folder_plan,
    verify_for_project,
)


def _build_client(hub_id: str | None) -> ApsDataClient:
    config = ApsAuthConfig.from_env()
    auth = ApsThreeLeggedAuth(config)
    client = ApsDataClient(auth)
    if hub_id:
        hub = get_hub(client, hub_id)
        client.set_region(hub.region)
    return client


def _print_json(payload: object) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def cmd_list_hubs(args: argparse.Namespace) -> int:
    client = _build_client(None)
    hubs = list_hubs(client, query=args.query)
    if args.format == "json":
        _print_json([hub.__dict__ for hub in hubs])
    else:
        for hub in hubs:
            print(f"- {hub.name} | {hub.id} | {hub.region}")
    return 0


def cmd_list_projects(args: argparse.Namespace) -> int:
    client = _build_client(args.hub_id)
    projects = list_projects(client, args.hub_id, query=args.query)
    if args.format == "json":
        _print_json([project.__dict__ for project in projects])
    else:
        for project in projects:
            print(f"- {project.name} | {project.id}")
    return 0


def cmd_resolve_project(args: argparse.Namespace) -> int:
    client = _build_client(None)
    matches = find_projects_across_hubs(client, args.query)
    if args.format == "json":
        _print_json(
            [
                {
                    "hub_id": match.hub.id,
                    "hub_name": match.hub.name,
                    "region": match.hub.region,
                    "project_id": match.project.id,
                    "project_name": match.project.name,
                }
                for match in matches
            ]
        )
    else:
        if not matches:
            print(f"No projects matched: {args.query}")
            return 1
        for match in matches:
            print(
                f"- {match.project.name} in {match.hub.name} "
                f"| project={match.project.id} | hub={match.hub.id}"
            )
    return 0 if matches else 1


def cmd_dry_run(args: argparse.Namespace) -> int:
    client = _build_client(args.hub_id)
    plan_paths = load_folder_plan(Path(args.plan))
    result = dry_run_for_project(
        client,
        hub_id=args.hub_id,
        project_id=args.project_id,
        plan_paths=plan_paths,
        mount_name=args.mount,
    )
    if args.format == "json":
        _print_json(result.to_dict())
    else:
        print(format_dry_run_summary(result))
    return 1 if result.blocking_errors else 0


def cmd_create(args: argparse.Namespace) -> int:
    if not args.confirm:
        print("Refusing to create folders without --confirm.", file=sys.stderr)
        return 2
    client = _build_client(args.hub_id)
    plan_paths = load_folder_plan(Path(args.plan))
    result = create_missing_folders(
        client,
        hub_id=args.hub_id,
        project_id=args.project_id,
        plan_paths=plan_paths,
        mount_name=args.mount,
    )
    if args.format == "json":
        _print_json(result.to_dict())
    else:
        print(f"Created ({len(result.created)}):")
        for path in result.created:
            print(f"  - {path}")
        print(f"Skipped existing ({len(result.skipped_existing)}):")
        for path in result.skipped_existing:
            print(f"  - {path}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    client = _build_client(args.hub_id)
    plan_paths = load_folder_plan(Path(args.plan))
    result = verify_for_project(
        client,
        hub_id=args.hub_id,
        project_id=args.project_id,
        plan_paths=plan_paths,
        mount_name=args.mount,
    )
    if args.format == "json":
        _print_json(result.to_dict())
    else:
        status = "PASSED" if result.passed else "FAILED"
        print(f"Verification: {status}")
        if result.missing_after_create:
            print("Missing:")
            for path in result.missing_after_create:
                print(f"  - {path}")
        if result.name_mismatches:
            print("Name mismatches:")
            for path in result.name_mismatches:
                print(f"  - {path}")
    return 0 if result.passed else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ACC folder operations")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_hubs_parser = subparsers.add_parser("list-hubs", help="List accessible hubs")
    list_hubs_parser.add_argument("--query", help="Filter hubs by name substring")
    list_hubs_parser.add_argument("--format", choices=("text", "json"), default="text")

    list_projects_parser = subparsers.add_parser(
        "list-projects",
        help="List projects in a hub",
    )
    list_projects_parser.add_argument("--hub-id", required=True)
    list_projects_parser.add_argument("--query", help="Filter projects by name substring")
    list_projects_parser.add_argument("--format", choices=("text", "json"), default="text")

    resolve_parser = subparsers.add_parser(
        "resolve-project",
        help="Search for a project name across all accessible hubs",
    )
    resolve_parser.add_argument("--query", required=True)
    resolve_parser.add_argument("--format", choices=("text", "json"), default="text")

    for name in ("dry-run", "create", "verify"):
        command_parser = subparsers.add_parser(
            name,
            help={
                "dry-run": "Compare a folder plan with the current ACC tree",
                "create": "Create missing folders from a plan",
                "verify": "Verify a folder plan exists in ACC",
            }[name],
        )
        command_parser.add_argument("--hub-id", required=True)
        command_parser.add_argument("--project-id", required=True)
        command_parser.add_argument("--plan", required=True, help="Folder plan JSON path")
        command_parser.add_argument(
            "--mount",
            default="Project Files",
            help="Top-level ACC folder to mount under",
        )
        command_parser.add_argument("--format", choices=("text", "json"), default="text")
        if name == "create":
            command_parser.add_argument(
                "--confirm",
                action="store_true",
                help="Required flag before any write call",
            )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "list-hubs":
            return cmd_list_hubs(args)
        if args.command == "list-projects":
            return cmd_list_projects(args)
        if args.command == "resolve-project":
            return cmd_resolve_project(args)
        if args.command == "dry-run":
            return cmd_dry_run(args)
        if args.command == "create":
            return cmd_create(args)
        if args.command == "verify":
            return cmd_verify(args)
        parser.error(f"Unknown command: {args.command}")
        return 2
    except (ApsAuthError, ApsClientError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
