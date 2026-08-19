"""Schema checks for the committed gold label set (no index / LLM)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLD_PATH = ROOT / "eval" / "gold" / "labeled_qa.jsonl"
VALID_TRACKS = {"docs", "hk_cde", "playbook", "hybrid", "out_of_domain"}
VALID_EVAL_CLASS = {"retrieval", "lang_swap", "conversation"}
VALID_BASELINE = {"pass", "known_fail"}


def _load() -> list[dict]:
    rows = []
    with GOLD_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def test_gold_file_has_24_plus_ood_coverage():
    rows = _load()
    assert len(rows) >= 24
    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids))
    tracks = {row["expect_track"] for row in rows}
    assert {"docs", "hk_cde", "playbook", "hybrid"} <= tracks
    assert "out_of_domain" in tracks
    assert any("天气" in row["query"] for row in rows)
    assert any("ZZ-99" in row["query"] for row in rows)
    assert any(row.get("sourced_from") == "production_log" for row in rows)


def test_gold_row_schema():
    for row in _load():
        assert row["id"]
        assert row["query"]
        assert row.get("lang") in {"zh", "en"}
        assert row["expect_track"] in VALID_TRACKS
        assert isinstance(row.get("expect_recall"), list)
        if row.get("sourced_from"):
            assert row["sourced_from"] in {"production_log", "gold_seed"}
        eval_class = row.get("eval_class") or "retrieval"
        assert eval_class in VALID_EVAL_CLASS
        baseline = row.get("baseline") or "pass"
        assert baseline in VALID_BASELINE
        if row.get("ranking_baseline"):
            assert row["ranking_baseline"] == "known_not_first"
        for alt in row.get("accept_tracks") or []:
            assert alt in VALID_TRACKS
            assert alt != row["expect_track"]
        for item in row["expect_recall"]:
            assert item.get("track") in {"docs", "hk_cde", "playbook"}
            assert item.get("match") or item.get("match_any")


def test_lang_swap_inverts_track_language():
    rows = _load()
    swaps = [row for row in rows if (row.get("eval_class") or "") == "lang_swap"]
    assert len(swaps) >= 5
    zh_hk = [
        row
        for row in swaps
        if row["expect_track"] == "hk_cde" and row["lang"] == "zh"
    ]
    en_pb = [
        row
        for row in swaps
        if row["expect_track"] == "playbook" and row["lang"] == "en"
    ]
    assert len(zh_hk) >= 3
    assert len(en_pb) >= 3
    queries = {row["query"] for row in swaps}
    assert any("资料交换" in q or "信息需求" in q for q in queries)
    assert any("WF-C" in q or "PROJECT_BOUNDARY" in q for q in queries)


def test_conversation_followup_is_excluded_class():
    rows = _load()
    follow = [row for row in rows if row["id"] == "gold_prod_followup_subfolder"]
    assert len(follow) == 1
    assert follow[0]["eval_class"] == "conversation"
    assert follow[0]["baseline"] == "known_fail"


def test_known_fail_anchors_exist():
    rows = {row["id"]: row for row in _load()}
    for case_id in (
        "gold_hk_container",
        "gold_prod_followup_subfolder",
    ):
        assert rows[case_id]["baseline"] == "known_fail"
    assert rows["gold_prod_filesize_full"]["ranking_baseline"] == "known_not_first"
    assert rows["gold_hy_perm"]["ranking_baseline"] == "known_not_first"
    assert rows["gold_hy_workflow"]["ranking_baseline"] == "known_not_first"
    assert rows["gold_cicbims_q16"].get("baseline", "pass") == "pass"
    assert rows["gold_cicbims_q26"].get("baseline", "pass") == "pass"
    assert rows["gold_cicbims_q32"]["expect_track"] == "hybrid"
    assert rows["gold_cicbims_q36"]["expect_track"] == "hybrid"
    assert rows["gold_cicbims_q44"]["expect_track"] == "playbook"
    assert "hybrid" in rows["gold_cicbims_q03"]["accept_tracks"]
    assert rows["gold_cicbims_q21"]["expect_track"] == "hk_cde"
    assert rows["gold_cicbims_q21"]["expect_recall"][0]["match"] == "executive_summary"
    assert rows["gold_cicbims_q23"]["expect_recall"][0]["match"] == "executive_summary"
