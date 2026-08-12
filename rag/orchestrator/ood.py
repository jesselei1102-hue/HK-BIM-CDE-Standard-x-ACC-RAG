"""Out-of-domain refuse helpers (ask() short-circuit, no RAG)."""

from __future__ import annotations

from rag.answer_language import resolve_answer_language


def out_of_domain_refuse_answer(question: str, *, answer_lang: str = "auto") -> str:
    """OOD 拒绝文案：与「资料无法确认」风格一致，不走 RAG。"""
    lang = resolve_answer_language(question, answer_lang)
    if lang == "en":
        return (
            "This question is outside the ACC × Hong Kong BIM / CDE scope "
            "covered by this assistant.\n\n"
            "Cannot confirm from available materials. "
            "Please ask about Forma Data Management / ACC how-tos, "
            "HK BIM standards, or the ACC HK implementation playbook."
        )
    if lang == "zh-Hant":
        return (
            "此問題超出本助手覆蓋的 ACC × 香港 BIM / CDE 範圍。\n\n"
            "根據現有資料無法確認。"
            "請改問 Forma Data Management / ACC 操作、港標要求或 ACC HK 實施手冊。"
        )
    return (
        "此问题超出本助手覆盖的 ACC × 香港 BIM / CDE 范围。\n\n"
        "根据现有资料无法确认。"
        "请改问 Forma Data Management / ACC 操作、港标要求或 ACC HK 实施手册。"
    )
