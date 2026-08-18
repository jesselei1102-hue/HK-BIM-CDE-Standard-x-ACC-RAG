from __future__ import annotations

import pytest

from scripts.check_folder_structure_by_rules import _required_paths_from_rules
from scripts.check_naming_conformance import _classify_conforming_status


def test_required_paths_from_rules_normalizes_whitespace_and_slashes() -> None:
    rules = {
        "project_rules": {
            "folder_structure": {
                "required_paths": [" WIP ", "WIP", "/Shared/", "  "],
            }
        }
    }
    assert _required_paths_from_rules(rules) == ["WIP", "Shared"]


def test_required_paths_from_rules_rejects_non_list() -> None:
    rules = {"project_rules": {"folder_structure": {"required_paths": "abc"}}}
    with pytest.raises(ValueError):
        _required_paths_from_rules(rules)


def test_required_paths_from_rules_rejects_non_string_entries() -> None:
    rules = {"project_rules": {"folder_structure": {"required_paths": [1, 2]}}}
    with pytest.raises(ValueError):
        _required_paths_from_rules(rules)


def test_classify_conforming_status() -> None:
    assert _classify_conforming_status({"conformingStatus": "CONFORMING"}) == "CONFORMING"
    assert (
        _classify_conforming_status({"conformingStatus": "NON_CONFORMING"})
        == "NON_CONFORMING"
    )
    assert _classify_conforming_status({"conformingStatus": None}) == "NONE"
    assert _classify_conforming_status({}) == "NONE"
    assert _classify_conforming_status({"conformingStatus": "UNKNOWN"}) == "NONE"

