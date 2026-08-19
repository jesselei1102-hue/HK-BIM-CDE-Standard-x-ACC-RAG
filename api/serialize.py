"""Stable JSON contract for the local retrieval protocol.

UI (`web_hybrid`) and CLI (`ask.py`) keep their own shapes; this module is the
HTTP contract used by `api.app` and gold eval.
"""

from __future__ import annotations

from typing import Any

from rag.retrieval import RetrievedChunk


def serialize_chunk(
    chunk: RetrievedChunk,
    track: str,
    *,
    include_text: bool = False,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "track": track,
        "chunk_id": chunk.chunk_id,
        "title": chunk.title or "",
        "source_url": chunk.source_url or "",
        "source_file": chunk.source_file or "",
        "score": float(chunk.score or 0.0),
    }
    if include_text:
        payload["text"] = chunk.text or ""
    return payload


def collect_tracked_chunks(result: Any) -> list[tuple[str, RetrievedChunk]]:
    """Return (track, chunk) pairs in display order."""
    merged = getattr(result, "merged", None)
    if merged is not None and getattr(merged, "tracked", None):
        return [(item.track, item.chunk) for item in merged.tracked]

    track = getattr(result, "track", "docs") or "docs"
    if track == "hk_cde":
        return [("hk_cde", chunk) for chunk in (result.chunks_industry or [])]
    if track == "playbook":
        return [("playbook", chunk) for chunk in (result.chunks_playbook or [])]
    if track == "hybrid":
        items: list[tuple[str, RetrievedChunk]] = []
        items.extend(("docs", chunk) for chunk in (result.chunks_docs or []))
        items.extend(("hk_cde", chunk) for chunk in (result.chunks_industry or []))
        items.extend(("playbook", chunk) for chunk in (result.chunks_playbook or []))
        return items
    return [("docs", chunk) for chunk in (result.chunks_docs or [])]


def _total_latency_ms(result: Any) -> float:
    debug = getattr(result, "debug", None)
    latency = getattr(debug, "latency_ms", None) if debug is not None else None
    if isinstance(latency, dict):
        value = latency.get("total")
        if value is not None:
            return round(float(value), 2)
        if latency:
            return round(float(sum(latency.values())), 2)
        return 0.0
    if latency is None:
        return 0.0
    return round(float(latency), 2)


from rag.config import get_config


def _generation_metadata(result: Any) -> dict[str, Any]:
    raw = getattr(result, "answer", None)
    if raw is None:
        return {}
    cfg = get_config()
    meta: dict[str, Any] = {
        "context_tokens_used": int(getattr(raw, "context_tokens", 0) or 0),
        "max_context_tokens": cfg.retrieval.maximum_context_tokens,
    }
    finish = getattr(raw, "finish_reason", None)
    if finish:
        meta["finish_reason"] = finish
    if getattr(raw, "prompt_tokens", None) is not None:
        meta["prompt_tokens"] = raw.prompt_tokens
    if getattr(raw, "completion_tokens", None) is not None:
        meta["completion_tokens"] = raw.completion_tokens
    return meta


def serialize_result(
    result: Any,
    *,
    query: str,
    include_text: bool = False,
    include_answer: bool = True,
) -> dict[str, Any]:
    intent = getattr(getattr(result, "debug", None), "intent", None)
    capability = getattr(intent, "capability", None) if intent is not None else None
    answer = None
    if include_answer:
        raw = getattr(result, "answer", None)
        if raw is not None:
            answer = getattr(raw, "answer", None)
    chunks = [
        serialize_chunk(chunk, track, include_text=include_text)
        for track, chunk in collect_tracked_chunks(result)
    ]
    return {
        "query": query,
        "track": getattr(result, "track", None),
        "capability": capability,
        "chunks": chunks,
        "answer": answer,
        "latency_ms": _total_latency_ms(result),
        **(_generation_metadata(result) if include_answer else {}),
    }
