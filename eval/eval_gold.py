#!/usr/bin/env python3
"""Gold-set eval: routing accuracy, Recall@k, MRR — three layers, three numbers.

Headline metrics exclude ``eval_class=conversation`` (no-session follow-ups).
Hybrid rows report evidence hit-rate (0/2, 1/2, 2/2) in addition to strict AND
recall. Misses are tagged known_fail vs new so designed failures are not read
as fresh regressions.

Local orchestrator (default)::

    python eval/eval_gold.py

HTTP protocol (optional)::

    GOLD_EVAL_URL=http://127.0.0.1:8788 python eval/eval_gold.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from eval.gold_metrics import (  # noqa: E402
    evidence_hit_rate,
    evidence_hits,
    evidence_mrr,
    evidence_ranks,
    first_relevant_rank,
    is_headline_case,
    load_jsonl,
    recall_at_k,
    reciprocal_rank,
    suggest_failure_mode,
    track_ok,
)

DEFAULT_CASES = PROJECT_ROOT / "eval" / "gold" / "labeled_qa.jsonl"
DEFAULT_OUT = PROJECT_ROOT / "eval" / "results" / "gold_metrics.json"


def _retrieve_http(base_url: str, query: str, top_k: int) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/v1/retrieve"
    payload = json.dumps({"query": query, "top_k": top_k}).encode("utf-8")
    request = Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def _retrieve_local(orchestrator: Any, query: str, top_k: int) -> dict[str, Any]:
    from api.serialize import serialize_result

    result = orchestrator.ask(query, top_k=top_k, no_generate=True, record_turn=False)
    return serialize_result(result, query=query, include_answer=False)


def _compact_chunks(chunks: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    compact: list[dict[str, Any]] = []
    for index, chunk in enumerate(chunks[:limit], start=1):
        compact.append(
            {
                "rank": index,
                "track": chunk.get("track"),
                "title": chunk.get("title"),
                "source_url": chunk.get("source_url"),
                "source_file": chunk.get("source_file"),
                "score": chunk.get("score"),
            }
        )
    return compact


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gold routing + Recall@k + MRR (three layers)"
    )
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--url",
        default=os.getenv("GOLD_EVAL_URL", "").strip(),
        help="Protocol base URL (or GOLD_EVAL_URL). Empty = local orchestrator.",
    )
    args = parser.parse_args(argv)

    if not args.cases.is_file():
        print(f"Missing gold file: {args.cases}", file=sys.stderr)
        return 1

    cases = load_jsonl(args.cases)
    orchestrator = None
    if not args.url:
        from rag.orchestrator.pipeline import HybridOrchestrator

        try:
            orchestrator = HybridOrchestrator()
        except FileNotFoundError as exc:
            print(f"Index missing; skip gold eval: {exc}", file=sys.stderr)
            print("PASS (skipped)")
            return 0

    track_hits = 0
    track_total = 0
    recall_hits = 0
    recall_total = 0
    mrr_sum = 0.0
    mrr_n = 0
    ranking_not_first = 0
    ranking_not_first_known = 0
    ranking_not_first_new = 0
    hybrid_cov: Counter[str] = Counter()
    hybrid_hit_sum = 0.0
    hybrid_n = 0
    by_track: dict[str, dict[str, float]] = defaultdict(
        lambda: {
            "n": 0,
            "track_hit": 0,
            "recall_n": 0,
            "recall_hit": 0,
            "mrr_sum": 0.0,
            "mrr_n": 0,
            "evidence_hit_sum": 0.0,
            "evidence_n": 0,
        }
    )
    by_class: dict[str, dict[str, float]] = defaultdict(
        lambda: {"n": 0, "track_hit": 0, "recall_n": 0, "recall_hit": 0}
    )
    rows: list[dict[str, Any]] = []
    misses: list[dict[str, Any]] = []
    known_fail_still = 0
    new_misses = 0

    for case in cases:
        query = case["query"]
        expect_track = case.get("expect_track") or ""
        expect_recall = case.get("expect_recall") or []
        eval_class = case.get("eval_class") or "retrieval"
        baseline = case.get("baseline") or "pass"
        ranking_baseline = case.get("ranking_baseline") or ""
        in_headline = is_headline_case(eval_class)
        bucket = by_track[expect_track or "unknown"]
        class_bucket = by_class[eval_class]
        class_bucket["n"] += 1
        if in_headline:
            bucket["n"] += 1
        try:
            if args.url:
                body = _retrieve_http(args.url, query, args.top_k)
            else:
                body = _retrieve_local(orchestrator, query, args.top_k)
        except (URLError, FileNotFoundError, OSError) as exc:
            if in_headline and baseline == "known_fail":
                known_fail_still += 1
            elif in_headline:
                new_misses += 1
            misses.append(
                {
                    "id": case.get("id"),
                    "kind": "error",
                    "error": str(exc),
                    "eval_class": eval_class,
                    "baseline": baseline,
                    "ranking_baseline": ranking_baseline or None,
                }
            )
            continue

        predicted = body.get("track") or ""
        chunks = body.get("chunks") or []
        ranks = evidence_ranks(chunks, expect_recall) if expect_recall else []
        accept_tracks = case.get("accept_tracks") or []
        routed_ok = track_ok(predicted, expect_track, accept_tracks)
        if in_headline:
            track_total += 1
            if routed_ok:
                track_hits += 1
                bucket["track_hit"] += 1
        if routed_ok:
            class_bucket["track_hit"] += 1

        recall_ok: bool | None = None
        rr = 0.0
        e_mrr = 0.0
        first_rank = None
        hits = 0
        ev_total = 0
        hit_rate = None
        if expect_recall:
            hits, ev_total = evidence_hits(ranks)
            hit_rate = evidence_hit_rate(ranks)
            recall_ok = recall_at_k(ranks)
            first_rank = first_relevant_rank(ranks)
            rr = reciprocal_rank(first_rank)
            e_mrr = evidence_mrr(ranks)
            if in_headline:
                recall_total += 1
                bucket["recall_n"] += 1
                bucket["evidence_hit_sum"] += hits
                bucket["evidence_n"] += ev_total
                if recall_ok:
                    recall_hits += 1
                    bucket["recall_hit"] += 1
                mrr_sum += rr
                mrr_n += 1
                bucket["mrr_sum"] += rr
                bucket["mrr_n"] += 1
                if recall_ok and first_rank is not None and first_rank > 1:
                    ranking_not_first += 1
                    if ranking_baseline == "known_not_first":
                        ranking_not_first_known += 1
                    else:
                        ranking_not_first_new += 1
            class_bucket["recall_n"] += 1
            if recall_ok:
                class_bucket["recall_hit"] += 1
            if expect_track == "hybrid" and in_headline:
                hybrid_n += 1
                hybrid_hit_sum += hit_rate
                hybrid_cov[f"{hits}/{ev_total}"] += 1

        suggested = suggest_failure_mode(
            query=query,
            expect_track=expect_track,
            predicted_track=predicted,
            expect_recall=expect_recall,
            chunks=chunks,
            ranks=ranks,
            accept_tracks=accept_tracks,
        )
        row = {
            "id": case.get("id"),
            "query": query,
            "lang": case.get("lang"),
            "eval_class": eval_class,
            "baseline": baseline,
            "ranking_baseline": ranking_baseline or None,
            "expect_track": expect_track,
            "accept_tracks": accept_tracks or None,
            "predicted_track": predicted,
            "track_ok": routed_ok,
            "recall_ok": recall_ok,
            "evidence_hits": hits if expect_recall else None,
            "evidence_total": ev_total if expect_recall else None,
            "evidence_hit_rate": round(hit_rate, 4) if hit_rate is not None else None,
            "first_relevant_rank": first_rank,
            "reciprocal_rank": round(rr, 4) if expect_recall else None,
            "evidence_mrr": round(e_mrr, 4) if expect_recall else None,
            "evidence_ranks": ranks if expect_recall else None,
            "expect_recall": expect_recall,
            "chunks": _compact_chunks(chunks),
            "suggested_failure_mode": suggested,
        }
        rows.append(row)
        failed = (not routed_ok) or (recall_ok is False)
        if failed:
            if in_headline and baseline == "known_fail":
                known_fail_still += 1
            elif in_headline:
                new_misses += 1
            misses.append(
                {
                    "id": case.get("id"),
                    "query": query,
                    "kind": "track" if not routed_ok else "recall",
                    "eval_class": eval_class,
                    "baseline": baseline,
                    "ranking_baseline": ranking_baseline or None,
                    "expect_track": expect_track,
                    "predicted_track": predicted,
                    "evidence_hits": hits if expect_recall else None,
                    "evidence_total": ev_total if expect_recall else None,
                    "evidence_ranks": ranks,
                    "suggested_failure_mode": suggested,
                    "chunks": _compact_chunks(chunks),
                }
            )

    track_rate = track_hits / track_total if track_total else 0.0
    recall_rate = recall_hits / recall_total if recall_total else 0.0
    mrr = mrr_sum / mrr_n if mrr_n else 0.0

    per_track: dict[str, Any] = {}
    for name in sorted(by_track):
        stats = by_track[name]
        n = int(stats["n"])
        recall_n = int(stats["recall_n"])
        mrr_n_t = int(stats["mrr_n"])
        ev_n = int(stats["evidence_n"])
        per_track[name] = {
            "n": n,
            "track": round(stats["track_hit"] / n, 4) if n else 0.0,
            "recall": round(stats["recall_hit"] / recall_n, 4) if recall_n else None,
            "mrr": round(stats["mrr_sum"] / mrr_n_t, 4) if mrr_n_t else None,
            "evidence_hit_rate": (
                round(stats["evidence_hit_sum"] / ev_n, 4) if ev_n else None
            ),
        }

    per_class: dict[str, Any] = {}
    for name in sorted(by_class):
        stats = by_class[name]
        n = int(stats["n"])
        recall_n = int(stats["recall_n"])
        per_class[name] = {
            "n": n,
            "track": round(stats["track_hit"] / n, 4) if n else 0.0,
            "recall": round(stats["recall_hit"] / recall_n, 4) if recall_n else None,
            "in_headline": is_headline_case(name),
        }

    hybrid_coverage = {key: int(hybrid_cov[key]) for key in sorted(hybrid_cov)}
    conversation_n = int(by_class["conversation"]["n"]) if "conversation" in by_class else 0

    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cases_file": str(args.cases),
        "top_k": args.top_k,
        "headline_excludes": ["conversation"],
        "layers": {
            "routing": {
                "metric": "track_accuracy",
                "value": round(track_rate, 4),
                "hits": track_hits,
                "total": track_total,
            },
            "retrieval": {
                "metric": f"recall@{args.top_k}",
                "value": round(recall_rate, 4),
                "hits": recall_hits,
                "total": recall_total,
                "note": "strict AND of expect_recall; hybrid also has evidence_hit_rate",
            },
            "ranking": {
                "metric": f"mrr@{args.top_k}",
                "value": round(mrr, 4),
                "n": mrr_n,
                "recall_hits_not_rank1": ranking_not_first,
                "recall_hits_not_rank1_known": ranking_not_first_known,
                "recall_hits_not_rank1_new": ranking_not_first_new,
            },
        },
        "hybrid_evidence": {
            "n": hybrid_n,
            "mean_hit_rate": round(hybrid_hit_sum / hybrid_n, 4) if hybrid_n else None,
            "coverage": hybrid_coverage,
        },
        "regression": {
            "known_fail_still": known_fail_still,
            "new_misses": new_misses,
            "conversation_cases": conversation_n,
        },
        "per_track": per_track,
        "by_eval_class": per_class,
        "misses": misses,
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print("Gold eval — headline (excludes conversation follow-ups)")
    print(f"  cases: {track_total} headline / {len(cases)} total")
    print(
        f"  routing  track accuracy: {track_rate:.1%} "
        f"({track_hits}/{track_total})"
    )
    print(
        f"  retrieval recall@{args.top_k} (strict AND): {recall_rate:.1%} "
        f"({recall_hits}/{recall_total})"
    )
    if hybrid_n:
        cov = " ".join(f"{key}={count}" for key, count in sorted(hybrid_coverage.items()))
        print(
            f"  hybrid   evidence hit-rate: "
            f"{hybrid_hit_sum / hybrid_n:.1%} (n={hybrid_n})  coverage {cov}"
        )
    print(f"  ranking  MRR@{args.top_k}: {mrr:.3f} (n={mrr_n})")
    if ranking_not_first:
        print(
            f"  ranking  recall-hit but not rank-1: {ranking_not_first}/{recall_hits} "
            f"(known {ranking_not_first_known}, new {ranking_not_first_new})"
        )
    print("  per-track:")
    for name, stats in per_track.items():
        recall_s = f"{stats['recall']:.1%}" if stats["recall"] is not None else "n/a"
        mrr_s = f"{stats['mrr']:.3f}" if stats["mrr"] is not None else "n/a"
        hit_s = (
            f"{stats['evidence_hit_rate']:.1%}"
            if stats["evidence_hit_rate"] is not None
            else "n/a"
        )
        print(
            f"    {name}: n={stats['n']} track={stats['track']:.1%} "
            f"recall={recall_s} evidence_hit={hit_s} mrr={mrr_s}"
        )
    print("  by class:")
    for name, stats in per_class.items():
        recall_s = f"{stats['recall']:.1%}" if stats["recall"] is not None else "n/a"
        scope = "headline" if stats["in_headline"] else "excluded"
        print(
            f"    {name} [{scope}]: n={stats['n']} "
            f"track={stats['track']:.1%} recall={recall_s}"
        )
    print(
        f"  regression: known_fail still {known_fail_still}, "
        f"new misses {new_misses}"
    )
    if misses:
        print("  misses:")
        for item in misses:
            tag = item.get("baseline") or "pass"
            if item.get("eval_class") == "conversation":
                tag = "conversation"
            elif tag != "known_fail":
                tag = "new"
            print(
                f"    - [{tag}] {item.get('id')} {item.get('kind')} "
                f"mode={item.get('suggested_failure_mode')} "
                f"expect={item.get('expect_track')} got={item.get('predicted_track')} "
                f"hits={item.get('evidence_hits')}/{item.get('evidence_total')}"
            )
    print(f"  wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
