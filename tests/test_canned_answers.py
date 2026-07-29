"""Tests for canned onboarding (A) and assistant-usage (F) answers."""

from __future__ import annotations

import pytest

from rag.orchestrator.canned_answers import (
    CANNED_ANSWERS,
    match_canned_answer,
)
from rag.orchestrator.capabilities_help import (
    build_capabilities_help,
    is_capabilities_help_question,
)


@pytest.mark.parametrize(
    ("question", "expected_id"),
    [
        ("如何开始一个香港的BIM Project？", "a_start_hk_bim_project"),
        ("如何开始一个香港 BIM 项目", "a_start_hk_bim_project"),
        ("How do I start a Hong Kong BIM project?", "a_start_hk_bim_project"),
        ("用 ACC 落地香港 BIM 项目，第一步做什么？", "a_acc_first_step"),
        ("从零到可用 CDE，推荐实施顺序是什么？", "a_cde_rollout_order"),
        ("香港 BIM 项目和普通 ACC 项目有什么不同？", "a_hk_vs_plain_acc"),
        ("开工前要准备哪些信息（PIR / EIR / BEP）？", "a_kickoff_prep"),
        ("你能做什么？", "f_capabilities"),
        ("What can you do?", "f_capabilities"),
        ("我该怎么提问才更容易得到有用答案？", "f_how_to_ask"),
        ("答案里的 Standards / Playbook / Docs 分别代表什么？", "f_track_meaning"),
        ("引用 [1][2] 是什么意思？会不会联网？", "f_citations_offline"),
        ("为什么有时会说根据现有资料无法确认？", "f_cannot_confirm"),
    ],
)
def test_canned_match_ids(question: str, expected_id: str) -> None:
    matched = match_canned_answer(question)
    assert matched is not None
    assert matched.entry.id == expected_id
    assert matched.answer
    assert matched.followups
    assert "接下来" in matched.answer or "Ask next" in matched.answer or "接下來" in matched.answer


def test_canned_does_not_steal_folder_how_to() -> None:
    matched = match_canned_answer("如何按港标在 ACC Docs 搭建文件夹结构？")
    assert matched is None


def test_canned_capabilities_excludes_folder_help() -> None:
    assert match_canned_answer("help with folder permissions") is None
    assert not is_capabilities_help_question("help with folder permissions")


def test_capabilities_help_compat() -> None:
    assert is_capabilities_help_question("你能做什么")
    text = build_capabilities_help(question="你能做什么", answer_lang="zh-Hans")
    assert "ACC" in text
    assert "不能" in text


def test_catalog_has_a_and_f() -> None:
    cats = {e.category for e in CANNED_ANSWERS}
    assert cats == {"A", "F"}
    assert any(e.id.startswith("a_") for e in CANNED_ANSWERS)
    assert any(e.id.startswith("f_") for e in CANNED_ANSWERS)


def test_english_answer_language() -> None:
    matched = match_canned_answer(
        "How do I start a Hong Kong BIM project?",
        answer_lang="en",
    )
    assert matched is not None
    assert "Direct answer" in matched.answer
    assert matched.followups[0].startswith("What") or "How" in matched.followups[0]
