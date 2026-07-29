"""元问题：「你能做什么」类能力说明（不走检索/LLM）。

实现已并入 ``canned_answers``（类别 F）；本模块保留兼容入口。
"""

from __future__ import annotations

from rag.orchestrator.canned_answers import (
    is_canned_question,
    match_canned_answer,
)


def is_capabilities_help_question(question: str) -> bool:
    matched = match_canned_answer(question)
    return bool(matched and matched.entry.id == "f_capabilities")


def build_capabilities_help(*, question: str, answer_lang: str = "auto") -> str:
    matched = match_canned_answer(question, answer_lang=answer_lang)
    if matched and matched.entry.id == "f_capabilities":
        return matched.answer
    forced = match_canned_answer("你能做什么", answer_lang=answer_lang)
    if forced:
        return forced.answer
    return "我是本地 ACC × 港标 RAG 助手。"


__all__ = [
    "is_capabilities_help_question",
    "build_capabilities_help",
    "is_canned_question",
    "match_canned_answer",
]
