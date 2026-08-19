"""LLM judge for generation-layer eval (pass/fail per RAG_评测方法论)."""

from __future__ import annotations

import json
import re
from typing import Any

import ollama

from rag.config import get_config

_VALID_CORRECTNESS = frozenset({"pass", "fail"})
_VALID_COMPLETENESS = frozenset({"pass", "partial", "fail"})
_VALID_FAILURE_MODES = frozenset(
    {
        "hallucination",
        "off_topic",
        "incomplete_coverage",
        "factual_error",
        "grounded_but_wrong_track",
    }
)

JUDGE_SYSTEM = """你是 RAG 生成层评测裁判。只能依据提供的检索原文判断，禁止使用自有知识。

禁止回答用户问题本身。禁止复述系统回答。只输出 JSON。

输出单个 JSON 对象（不要 markdown 代码块、不要任何前后缀文字），字段：
- correctness: "pass" | "fail" — 答案中的事实、数字、条款是否与原文一致
- faithfulness: "pass" | "fail" — 是否编造原文不支持的内容
- relevance: "pass" | "fail" — 是否回应了用户问题
- completeness: "pass" | "partial" | "fail" — 原文中存在的相关要点是否被覆盖
- overall: "pass" | "fail"
- rationale: 字符串（中文，说明依据哪段原文标题/内容做判断）
- failure_mode: null 或以下之一：
  hallucination | off_topic | incomplete_coverage | factual_error | grounded_but_wrong_track

判定规则：
- correctness、faithfulness、relevance 任一 fail → overall=fail
- completeness=fail → overall=fail；completeness=partial 时若其他均 pass 可 overall=pass
- 若原文域与问题不匹配但答案忠实引用错误来源、导致整体结论仍错 → failure_mode=grounded_but_wrong_track
- 若答案明确写「根据现有资料无法确认」且原文确实不足 → faithfulness/relevance 可 pass
"""


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise ValueError("empty judge response")
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    # Salvage truncated JSON from format=json mode
    start = text.find("{")
    if start >= 0:
        fragment = text[start:]
        for end in range(len(fragment), 1, -1):
            try:
                parsed = json.loads(fragment[:end] + "}")
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue
    raise ValueError(f"no JSON object in judge response: {text[:200]}")


def _normalize_verdict(raw: dict[str, Any]) -> dict[str, Any]:
    correctness = str(raw.get("correctness", "fail")).lower()
    faithfulness = str(raw.get("faithfulness", "fail")).lower()
    relevance = str(raw.get("relevance", "fail")).lower()
    completeness = str(raw.get("completeness", "fail")).lower()
    overall = str(raw.get("overall", "fail")).lower()
    rationale = str(raw.get("rationale") or "").strip()
    failure_mode = raw.get("failure_mode")
    if failure_mode is not None:
        failure_mode = str(failure_mode).strip() or None
        if failure_mode not in _VALID_FAILURE_MODES:
            failure_mode = None

    if correctness not in _VALID_CORRECTNESS:
        correctness = "fail"
    if faithfulness not in _VALID_CORRECTNESS:
        faithfulness = "fail"
    if relevance not in _VALID_CORRECTNESS:
        relevance = "fail"
    if completeness not in _VALID_COMPLETENESS:
        completeness = "fail"

    if (
        correctness == "fail"
        or faithfulness == "fail"
        or relevance == "fail"
        or completeness == "fail"
    ):
        overall = "fail"
    else:
        overall = "pass"

    if overall == "fail" and not failure_mode:
        if faithfulness == "fail":
            failure_mode = "hallucination"
        elif relevance == "fail":
            failure_mode = "off_topic"
        elif correctness == "fail":
            failure_mode = "factual_error"
        elif completeness == "fail":
            failure_mode = "incomplete_coverage"

    return {
        "correctness": correctness,
        "faithfulness": faithfulness,
        "relevance": relevance,
        "completeness": completeness,
        "overall": overall,
        "rationale": rationale or "（裁判未给出理由）",
        "failure_mode": failure_mode,
    }


def _format_sources(chunks: list[dict[str, Any]], *, max_chars: int = 8000) -> str:
    parts: list[str] = []
    used = 0
    for index, chunk in enumerate(chunks, start=1):
        title = chunk.get("title") or ""
        url = chunk.get("source_url") or ""
        content = chunk.get("content") or chunk.get("text") or ""
        block = f"[{index}] title={title}\nsource_url={url}\n{content}\n"
        if used + len(block) > max_chars:
            remaining = max_chars - used
            if remaining > 200:
                parts.append(block[:remaining] + "\n…(truncated)")
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


def judge_generation(
    *,
    query: str,
    answer: str,
    retrieved_chunks: list[dict[str, Any]],
    predicted_track: str,
    expect_track: str | None = None,
    judge_model: str | None = None,
) -> dict[str, Any]:
    """Return methodology §3.2 judge block."""
    config = get_config()
    model = judge_model or __import__("os").getenv("RAG_JUDGE_MODEL") or config.models.generation_model
    client = ollama.Client(
        host=config.models.ollama_host,
        timeout=config.models.request_timeout_seconds,
        trust_env=False,
    )
    track_hint = ""
    if expect_track and expect_track != predicted_track:
        track_hint = (
            f"\n分析师先验：此题更期望 track={expect_track}，系统路由为 {predicted_track}。"
            "若答案忠实于检索原文但整体仍因来源域错误而答非所问，请设 failure_mode=grounded_but_wrong_track。"
        )
    user = (
        f"问题：{query}\n"
        f"系统路由 track：{predicted_track}\n"
        f"{track_hint}\n"
        f"检索原文：\n{_format_sources(retrieved_chunks)}\n\n"
        f"系统回答：\n{answer}\n"
    )
    def _call(extra: str = "") -> str:
        response = client.chat(
            model=model,
            messages=[
                {"role": "system", "content": JUDGE_SYSTEM + extra},
                {"role": "user", "content": user},
            ],
            think=False,
            format="json",
            options={"temperature": 0.0, "num_predict": 500},
        )
        message = response.get("message") if isinstance(response, dict) else getattr(response, "message", None)
        if isinstance(message, dict):
            return (message.get("content") or message.get("thinking") or "").strip()
        return (getattr(message, "content", None) or getattr(message, "thinking", None) or "").strip()

    last_error: Exception | None = None
    content = ""
    for attempt in range(2):
        try:
            content = _call(
                extra=""
                if attempt == 0
                else "\n上次未返回合法 JSON。本次必须只输出 JSON 对象，第一个字符是 {，最后一个字符是 }。"
            )
            verdict = _normalize_verdict(_extract_json(content))
            last_error = None
            break
        except Exception as exc:  # noqa: BLE001 — retry judge parse
            last_error = exc
    if last_error is not None:
        raise ValueError(f"judge parse failed: {last_error}; raw={content[:240]}") from last_error

    if (
        expect_track
        and expect_track != predicted_track
        and verdict["faithfulness"] == "pass"
        and verdict["correctness"] == "pass"
        and verdict["overall"] == "fail"
        and not verdict["failure_mode"]
    ):
        verdict["failure_mode"] = "grounded_but_wrong_track"

    return verdict
