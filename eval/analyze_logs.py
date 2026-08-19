#!/usr/bin/env python3
"""Mine unlabeled production logs (SQLite) — not gold metrics.

Looks at: track mix, empty/weak recall, chunk hit long-tail, latency p50/p95,
and proposes hard queries to label back into the gold set.
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.query_log import get_db_path  # noqa: E402
from eval.gold_metrics import load_jsonl  # noqa: E402
from rag.config import PROJECT_ROOT as RAG_ROOT  # noqa: E402

GOLD_PATH = RAG_ROOT / "eval" / "gold" / "labeled_qa.jsonl"
DEFAULT_OUT = RAG_ROOT / "eval" / "results" / "log_analysis.json"
INDEX_CHUNK_PATHS = (
    RAG_ROOT / ".rag_data" / "chunks.jsonl",
    RAG_ROOT / ".rag_data" / "industry_hk_cde" / "chunks.jsonl",
    RAG_ROOT / ".rag_data" / "playbook_acc_hk" / "chunks.jsonl",
)


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((p / 100) * (len(ordered) - 1)))))
    return round(ordered[index], 2)


def _latency_summary(values: list[float]) -> dict[str, float | int]:
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "p50_ms": _pct(values, 50),
        "p95_ms": _pct(values, 95),
        "mean_ms": round(sum(values) / len(values), 2),
        "min_ms": round(min(values), 2),
        "max_ms": round(max(values), 2),
    }


def _load_logs(db_path: Path) -> list[dict[str, Any]]:
    if not db_path.is_file():
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT id, created_at, endpoint, query, track, capability,
               chunks_json, answer, latency_ms, error
        FROM query_logs
        ORDER BY id ASC
        """
    ).fetchall()
    conn.close()
    items: list[dict[str, Any]] = []
    for row in rows:
        try:
            chunks = json.loads(row["chunks_json"] or "[]")
        except json.JSONDecodeError:
            chunks = []
        items.append(
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "endpoint": row["endpoint"],
                "query": row["query"],
                "track": row["track"],
                "capability": row["capability"],
                "chunks": chunks if isinstance(chunks, list) else [],
                "answer": row["answer"],
                "latency_ms": row["latency_ms"],
                "error": row["error"],
            }
        )
    return items


def _index_urls() -> dict[str, int]:
    counts: Counter[str] = Counter()
    for path in INDEX_CHUNK_PATHS:
        if not path.is_file():
            continue
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                url = str(record.get("source_url") or "").strip()
                if url:
                    counts[url] += 1
    return dict(counts)


def _gold_queries() -> set[str]:
    if not GOLD_PATH.is_file():
        return set()
    return {(row.get("query") or "").strip() for row in load_jsonl(GOLD_PATH)}


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in (text or ""))


def _is_empty(chunks: list[dict[str, Any]], score_floor: float) -> bool:
    if not chunks:
        return True
    scores = [float(chunk.get("score") or 0.0) for chunk in chunks]
    return max(scores) < score_floor


def _score_floor(logs: list[dict[str, Any]]) -> float:
    top1: list[float] = []
    for item in logs:
        chunks = item.get("chunks") or []
        if not chunks:
            continue
        top1.append(float(chunks[0].get("score") or 0.0))
    if len(top1) < 5:
        return 0.02
    ordered = sorted(top1)
    # 10th percentile of observed top-1 scores — weak hits fall below this.
    idx = max(0, int(math.floor(0.10 * (len(ordered) - 1))))
    return round(ordered[idx], 4)


def _hard_candidates(
    logs: list[dict[str, Any]],
    *,
    gold: set[str],
    empty_ids: set[int],
    limit: int,
) -> list[dict[str, Any]]:
    scored: list[tuple[int, dict[str, Any]]] = []
    seen_q: set[str] = set()
    for item in logs:
        query = (item.get("query") or "").strip()
        if not query or query in gold or query in seen_q:
            continue
        seen_q.add(query)
        chunks = item.get("chunks") or []
        track = item.get("track") or ""
        reasons: list[str] = []
        weight = 0
        if item.get("id") in empty_ids or not chunks:
            reasons.append("empty_or_weak_recall")
            weight += 5
        if track in {"meta", "out_of_domain"} and query not in gold:
            reasons.append(f"track_{track}")
            weight += 3
        if track == "hybrid" and len({c.get("track") for c in chunks}) < 2:
            reasons.append("hybrid_missing_tracks")
            weight += 2
        if _has_cjk(query) and any(
            "help.autodesk.com" in str(c.get("source_url") or "") for c in chunks
        ):
            reasons.append("zh_query_en_docs")
            weight += 1
        if len(query) <= 8:
            reasons.append("short_query")
            weight += 1
        if item.get("error"):
            reasons.append("error")
            weight += 4
        if not reasons:
            continue
        scored.append(
            (
                weight,
                {
                    "query": query,
                    "track": track,
                    "capability": item.get("capability"),
                    "chunk_count": len(chunks),
                    "top_urls": [c.get("source_url") for c in chunks[:3]],
                    "reasons": reasons,
                    "weight": weight,
                },
            )
        )
    scored.sort(key=lambda pair: (-pair[0], pair[1]["query"]))
    return [item for _, item in scored[:limit]]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze unlabeled SQLite query logs")
    parser.add_argument("--db", type=Path, default=get_db_path())
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--candidates", type=int, default=10)
    args = parser.parse_args(argv)

    db_path = args.db if args.db.is_absolute() else RAG_ROOT / args.db
    logs = _load_logs(db_path)
    if not logs:
        print(f"No logs at {db_path}. Harvest first: python eval/harvest_unlabeled.py")
        return 0

    gold = _gold_queries()
    floor = _score_floor(logs)
    empty_ids: set[int] = set()
    track_counts: Counter[str] = Counter()
    endpoint_counts: Counter[str] = Counter()
    hit_urls: Counter[str] = Counter()
    latencies: list[float] = []
    unlabeled = 0

    for item in logs:
        endpoint_counts[item.get("endpoint") or "unknown"] += 1
        track_counts[item.get("track") or "unknown"] += 1
        query = (item.get("query") or "").strip()
        if query and query not in gold:
            unlabeled += 1
        if item.get("latency_ms") is not None:
            latencies.append(float(item["latency_ms"]))
        chunks = item.get("chunks") or []
        if _is_empty(chunks, floor) or item.get("error"):
            empty_ids.add(int(item["id"]))
        for chunk in chunks:
            url = str(chunk.get("source_url") or "").strip()
            if url:
                hit_urls[url] += 1

    index_urls = _index_urls()
    never_hit = sorted(url for url in index_urls if url not in hit_urls)
    hit_once = sum(1 for count in hit_urls.values() if count == 1)
    candidates = _hard_candidates(
        logs, gold=gold, empty_ids=empty_ids, limit=args.candidates
    )

    n = len(logs)
    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "db": str(db_path),
        "calls": n,
        "unlabeled_queries": unlabeled,
        "gold_queries_in_log": n - unlabeled,
        "endpoints": dict(endpoint_counts),
        "track_mix": {
            track: {"n": count, "share": round(count / n, 4) if n else 0}
            for track, count in track_counts.most_common()
        },
        "empty_or_weak_recall": {
            "score_floor": floor,
            "n": len(empty_ids),
            "rate": round(len(empty_ids) / n, 4) if n else 0,
            "queries": [
                {
                    "id": item["id"],
                    "query": item.get("query"),
                    "track": item.get("track"),
                    "error": item.get("error"),
                    "chunk_count": len(item.get("chunks") or []),
                }
                for item in logs
                if item["id"] in empty_ids
            ][:40],
        },
        "chunk_long_tail": {
            "index_urls": len(index_urls),
            "hit_urls": len(hit_urls),
            "never_hit_urls": len(never_hit),
            "never_hit_share": round(len(never_hit) / len(index_urls), 4)
            if index_urls
            else None,
            "hit_once": hit_once,
            "top_hit_urls": hit_urls.most_common(15),
            "never_hit_sample": never_hit[:20],
        },
        "latency": _latency_summary(latencies),
        "gold_backfill_candidates": candidates,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print("Log analysis (unlabeled traffic)")
    print(f"  calls: {n}  unlabeled: {unlabeled}  db={db_path}")
    print("  track mix:")
    for track, stats in report["track_mix"].items():
        print(f"    {track}: {stats['n']} ({stats['share']:.1%})")
    empty = report["empty_or_weak_recall"]
    print(
        f"  empty/weak recall: {empty['rate']:.1%} "
        f"({empty['n']}/{n}) floor={empty['score_floor']}"
    )
    tail = report["chunk_long_tail"]
    print(
        f"  chunk long-tail: hit {tail['hit_urls']}/{tail['index_urls']} urls, "
        f"never-hit {tail['never_hit_urls']} ({tail['never_hit_share']})"
    )
    lat = report["latency"]
    if lat.get("n"):
        print(f"  latency: p50={lat['p50_ms']}ms p95={lat['p95_ms']}ms n={lat['n']}")
    print("  gold backfill candidates:")
    for item in candidates:
        print(
            f"    - [{item['weight']}] {item['query'][:60]} "
            f"track={item['track']} {item['reasons']}"
        )
    print(f"  wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
