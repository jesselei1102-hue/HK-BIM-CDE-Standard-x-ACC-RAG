#!/usr/bin/env python3
"""Batch retrieval eval for CICBIMS real questions (retrieval layer only)."""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.serialize import serialize_result
from eval.gold_metrics import suggest_failure_mode
from rag.orchestrator.classify import classify_intent
from rag.orchestrator.pipeline import HybridOrchestrator

QUESTIONS_MD = Path("/Users/jiaxi/Downloads/CICBIMS_questions.md")
DEFAULT_OUT = PROJECT_ROOT / "eval" / "results" / "cicbims_questions_retrieval.jsonl"
DEFAULT_SUMMARY = PROJECT_ROOT / "eval" / "results" / "cicbims_questions_summary.json"


def _parse_questions(path: Path) -> list[dict]:
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("#"):
            continue
        m = re.match(r"#(\d+)\.\s*(.+)", line)
        if not m:
            continue
        num = int(m.group(1))
        query = m.group(2).strip()
        rows.append({"id": f"cicbims_q{num:02d}", "num": num, "query": query})
    return rows


def _heuristic_expect_track(query: str, num: int) -> str:
    """Analyst prior for retrieval-layer comparison (not committed gold)."""
    q = query.lower()
    if num <= 10:
        return "hk_cde"
    if 11 <= num <= 20:
        return "docs"
    if 21 <= num <= 31:
        return "hk_cde"
    if re.search(r"autodesk\s*docs|docs\s*问题|docs\s*查看器|viewer|issues|android", q, re.I):
        return "docs"
    if re.search(r"acc|forma|权限矩阵|wf-[abcd]|项目说明书|推荐配置|buildings|civil", q, re.I):
        if re.search(r"cicbims|iso\s*19650|gbdr|devb|harmonisation|港标|cde\s*网关", q, re.I):
            return "hybrid"
        return "playbook"
    return "playbook"


def _compact_chunks(chunks: list[dict], limit: int = 5) -> list[dict]:
    out: list[dict] = []
    for i, c in enumerate(chunks[:limit], start=1):
        out.append(
            {
                "rank": i,
                "track": c.get("track"),
                "title": c.get("title"),
                "source_url": c.get("source_url"),
                "score": c.get("score"),
            }
        )
    return out


def main() -> int:
    if not QUESTIONS_MD.is_file():
        print(f"Missing questions file: {QUESTIONS_MD}", file=sys.stderr)
        return 1

    cases = _parse_questions(QUESTIONS_MD)
    try:
        orch = HybridOrchestrator()
    except FileNotFoundError as exc:
        print(f"Index missing: {exc}", file=sys.stderr)
        return 1

    rows: list[dict] = []
    track_counts: dict[str, int] = {}
    heuristic_hits = 0
    heuristic_total = 0

    for case in cases:
        query = case["query"]
        decision = classify_intent(query)
        predicted = decision.track
        expect_heuristic = _heuristic_expect_track(query, case["num"])
        track_ok_heuristic = predicted == expect_heuristic
        track_counts[predicted] = track_counts.get(predicted, 0) + 1
        if predicted != "out_of_domain":
            heuristic_total += 1
            if track_ok_heuristic:
                heuristic_hits += 1

        result = orch.ask(query, top_k=5, no_generate=True, record_turn=False)
        body = serialize_result(result, query=query, include_answer=False)
        chunks = body.get("chunks") or []
        compact = _compact_chunks(chunks)

        row = {
            "id": case["id"],
            "num": case["num"],
            "query": query,
            "lang": "zh",
            "expect_track_heuristic": expect_heuristic,
            "predicted_track": predicted,
            "track_ok_heuristic": track_ok_heuristic,
            "capability": decision.capability,
            "routing_reason": decision.reason,
            "routing_source": decision.routing_source,
            "retrieved_chunks": compact,
            "top1_track": compact[0]["track"] if compact else None,
            "top1_title": compact[0]["title"] if compact else None,
            "top1_score": compact[0]["score"] if compact else None,
        }
        if not track_ok_heuristic and predicted != "out_of_domain":
            row["failure_mode_guess"] = suggest_failure_mode(
                query=query,
                expect_track=expect_heuristic,
                predicted_track=predicted,
                expect_recall=[],
                chunks=chunks,
                ranks=[],
            )
        rows.append(row)

    DEFAULT_OUT.parent.mkdir(parents=True, exist_ok=True)
    with DEFAULT_OUT.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    mismatches = [r for r in rows if not r["track_ok_heuristic"] and r["predicted_track"] != "out_of_domain"]
    by_section = {
        "CICBIMS CDE (1-10)": [r for r in rows if 1 <= r["num"] <= 10],
        "Docs Issues (11-20)": [r for r in rows if 11 <= r["num"] <= 20],
        "DEVB/GBDR (21-31)": [r for r in rows if 21 <= r["num"] <= 31],
        "Playbook/ACC (32-51)": [r for r in rows if 32 <= r["num"] <= 51],
    }
    section_stats = {}
    for name, section_rows in by_section.items():
        n = len(section_rows)
        hits = sum(1 for r in section_rows if r["track_ok_heuristic"])
        section_stats[name] = {"n": n, "heuristic_track_match": hits, "rate": round(hits / n, 3) if n else 0}

    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "questions_file": str(QUESTIONS_MD),
        "n": len(rows),
        "predicted_track_distribution": track_counts,
        "heuristic_routing_accuracy": round(heuristic_hits / heuristic_total, 4) if heuristic_total else 0,
        "heuristic_routing_hits": heuristic_hits,
        "heuristic_routing_total": heuristic_total,
        "heuristic_mismatch_count": len(mismatches),
        "by_section": section_stats,
        "note": "expect_track_heuristic is analyst prior, not committed gold; no recall@k without expect_recall labels",
    }
    DEFAULT_SUMMARY.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"CICBIMS questions retrieval — {len(rows)} cases")
    print(f"  heuristic routing match: {heuristic_hits}/{heuristic_total} ({summary['heuristic_routing_accuracy']:.1%})")
    print("  predicted track distribution:")
    for track, count in sorted(track_counts.items(), key=lambda x: -x[1]):
        print(f"    {track}: {count}")
    print("  by section (heuristic prior):")
    for name, stats in section_stats.items():
        print(f"    {name}: {stats['heuristic_track_match']}/{stats['n']} ({stats['rate']:.1%})")
    if mismatches:
        print(f"  heuristic mismatches ({len(mismatches)}):")
        for row in mismatches[:15]:
            print(
                f"    Q{row['num']:02d} expect={row['expect_track_heuristic']} "
                f"got={row['predicted_track']} cap={row.get('capability')} "
                f"| {row['query'][:50]}..."
            )
        if len(mismatches) > 15:
            print(f"    ... and {len(mismatches) - 15} more")
    print(f"  wrote {DEFAULT_OUT}")
    print(f"  wrote {DEFAULT_SUMMARY}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
