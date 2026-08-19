"""Labeled gold metrics: routing accuracy, Recall@k, MRR (no answer quality)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


FAILURE_MODES = (
    "routing_error",
    "ranking",
    "chunk_split",
    "cross_language",
    "semantic_near_miss",
    "empty_recall",
    "ood_leak",
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def chunk_haystack(chunk: dict[str, Any]) -> str:
    return " ".join(
        str(chunk.get(key) or "")
        for key in ("source_url", "source_file")
    ).lower()


def chunk_matches(chunk: dict[str, Any], item: dict[str, Any]) -> bool:
    expect_track = (item.get("track") or "").strip().lower() or None
    if expect_track and (chunk.get("track") or "").lower() != expect_track:
        return False
    haystack = chunk_haystack(chunk)
    required = str(item.get("match") or "").strip().lower()
    alternatives = [
        str(part).strip().lower()
        for part in (item.get("match_any") or [])
        if str(part).strip()
    ]
    if required and required not in haystack:
        return False
    if alternatives and not any(part in haystack for part in alternatives):
        return False
    if not required and not alternatives:
        return False
    return True


def evidence_ranks(
    chunks: list[dict[str, Any]],
    expect_recall: list[dict[str, Any]],
) -> list[int | None]:
    ranks: list[int | None] = []
    for item in expect_recall:
        found: int | None = None
        for index, chunk in enumerate(chunks, start=1):
            if chunk_matches(chunk, item):
                found = index
                break
        ranks.append(found)
    return ranks


def recall_at_k(ranks: list[int | None]) -> bool:
    return bool(ranks) and all(rank is not None for rank in ranks)


def evidence_hits(ranks: list[int | None]) -> tuple[int, int]:
    """(hits, total) for multi-evidence rows — hybrid should use ratio, not only AND."""
    total = len(ranks)
    hits = sum(1 for rank in ranks if rank is not None)
    return hits, total


def evidence_hit_rate(ranks: list[int | None]) -> float:
    hits, total = evidence_hits(ranks)
    return hits / total if total else 0.0


def is_headline_case(eval_class: str | None) -> bool:
    """Conversation follow-ups are scored, but not in headline retrieval/routing."""
    return (eval_class or "retrieval") != "conversation"


def track_ok(predicted: str, expect: str, accept_tracks: list[str] | None = None) -> bool:
    """Primary expect_track, plus optional acceptable alternatives (e.g. hybrid)."""
    if predicted == expect:
        return True
    return bool(accept_tracks) and predicted in accept_tracks


def first_relevant_rank(ranks: list[int | None]) -> int | None:
    present = [rank for rank in ranks if rank is not None]
    return min(present) if present else None


def reciprocal_rank(rank: int | None) -> float:
    return 0.0 if rank is None else 1.0 / float(rank)


def evidence_mrr(ranks: list[int | None]) -> float:
    if not ranks:
        return 0.0
    return sum(reciprocal_rank(rank) for rank in ranks) / len(ranks)


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in text)


def suggest_failure_mode(
    *,
    query: str,
    expect_track: str,
    predicted_track: str,
    expect_recall: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    ranks: list[int | None],
    accept_tracks: list[str] | None = None,
) -> str | None:
    """Heuristic only — step 2 still needs a human label on each miss."""
    routed_ok = track_ok(predicted_track, expect_track, accept_tracks)
    if expect_track == "out_of_domain" and not routed_ok:
        return "ood_leak"
    if not routed_ok:
        return "routing_error"
    if not expect_recall:
        return None
    if not chunks:
        return "empty_recall"
    if recall_at_k(ranks):
        first = first_relevant_rank(ranks)
        if first is not None and first > 1:
            return "ranking"
        return None
    hay = " ".join(chunk_haystack(chunk) for chunk in chunks)
    if _has_cjk(query) and "help.autodesk.com" in hay and "hk_cde://" not in hay:
        return "cross_language"
    if any(rank is not None for rank in ranks) and any(rank is None for rank in ranks):
        return "semantic_near_miss"
    return "semantic_near_miss"
