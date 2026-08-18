from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from acc_ops.client import ApsDataClient
from acc_ops.folders import (
    FolderTree,
    compute_dry_run,
    format_paths_as_tree,
    load_folder_plan,
    normalize_plan_paths,
    sort_paths_parent_first,
    verify_folder_plan,
)
from acc_ops.rate_limit import (
    RateLimiter,
    endpoint_key,
    retry_after_seconds,
)


def test_sort_paths_parent_first() -> None:
    paths = ["Shared/Structure", "WIP", "WIP/Architecture"]
    assert sort_paths_parent_first(paths) == [
        "WIP",
        "Shared/Structure",
        "WIP/Architecture",
    ]


def test_normalize_plan_paths_deduplicates_and_trims() -> None:
    assert normalize_plan_paths([" WIP ", "WIP", "/Shared/"]) == ["Shared", "WIP"]


def test_load_folder_plan_from_object(tmp_path: Path) -> None:
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(
        json.dumps(
            {
                "folders": [
                    {"path": "WIP/Architecture"},
                    {"path": "Shared"},
                ]
            }
        ),
        encoding="utf-8",
    )

    assert load_folder_plan(plan_path) == ["Shared", "WIP/Architecture"]


def test_compute_dry_run_creates_missing_and_skips_existing() -> None:
    tree = FolderTree(
        mount_folder_id="mount-id",
        mount_folder_name="Project Files",
        paths={"WIP": "wip-id"},
    )

    result = compute_dry_run(
        ["WIP", "WIP/Architecture", "Shared"],
        tree,
    )

    assert result.would_skip == ["WIP"]
    assert result.would_create == ["Shared", "WIP/Architecture"]
    assert result.blocking_errors == []


def test_compute_dry_run_blocks_missing_parent_not_in_plan() -> None:
    tree = FolderTree(
        mount_folder_id="mount-id",
        mount_folder_name="Project Files",
        paths={},
    )

    result = compute_dry_run(["WIP/Architecture"], tree)

    assert result.would_create == []
    assert "Missing parent folder 'WIP'" in result.blocking_errors[0]


def test_verify_folder_plan_passes_when_paths_exist() -> None:
    tree = FolderTree(
        mount_folder_id="mount-id",
        mount_folder_name="Project Files",
        paths={"WIP": "wip-id", "WIP/Architecture": "arch-id"},
    )

    result = verify_folder_plan(["WIP/Architecture", "WIP"], tree)

    assert result.passed is True
    assert result.missing_after_create == []
    assert result.name_mismatches == []


def test_verify_folder_plan_reports_missing_paths() -> None:
    tree = FolderTree(
        mount_folder_id="mount-id",
        mount_folder_name="Project Files",
        paths={"WIP": "wip-id"},
    )

    result = verify_folder_plan(["WIP", "Shared"], tree)

    assert result.passed is False
    assert result.missing_after_create == ["Shared"]


def test_format_paths_as_tree() -> None:
    tree = format_paths_as_tree(["01_WIP", "01_WIP/Team_Arch", "02_SHARED"])
    assert "Project Files/" in tree
    assert "01_WIP/" in tree
    assert "Team_Arch/" in tree
    assert "02_SHARED/" in tree


def test_endpoint_key_normalizes_ids() -> None:
    key = endpoint_key(
        "GET",
        "/data/v1/projects/b.abc/folders/urn%3Aadsk.wipprod%3Adm.folder%3Ax/contents",
    )
    assert key == "GET /data/v1/projects/{project_id}/folders/{folder_id}/contents"


def test_rate_limiter_spaces_requests() -> None:
    limiter = RateLimiter(limits_per_minute={"GET /project/v1/hubs": 60}, safety_factor=1.0)
    with patch("acc_ops.rate_limit.time.sleep") as sleep:
        limiter.wait_for("GET", "/project/v1/hubs")
        limiter.wait_for("GET", "/project/v1/hubs")
    assert sleep.call_count == 1


def test_retry_after_seconds_parses_header() -> None:
    assert retry_after_seconds({"Retry-After": "12"}) == 12
