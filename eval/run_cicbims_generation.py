#!/usr/bin/env python3
"""CICBIMS real questions — generation layer eval (methodology §3.2)."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.serialize import collect_tracked_chunks, serialize_result
from eval.generation_judge import judge_generation
from eval.run_cicbims_questions import (
    DEFAULT_OUT as RETRIEVAL_OUT,
    QUESTIONS_MD,
    _heuristic_expect_track,
    _parse_questions,
)
from rag.config import get_config
from rag.orchestrator.pipeline import HybridOrchestrator

DEFAULT_OUT = PROJECT_ROOT / "eval" / "results" / "cicbims_questions_generation.jsonl"
DEFAULT_SUMMARY = PROJECT_ROOT / "eval" / "results" / "cicbims_questions_generation_summary.json"


def _chunks_for_record(result: object) -> list[dict]:
    items: list[dict] = []
    for track, chunk in collect_tracked_chunks(result):
        items.append(
            {
                "title": chunk.title or "",
                "source_url": chunk.source_url or "",
                "content": chunk.text or "",
                "track": track,
            }
        )
    return items


def _load_done_ids(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    done: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("id"):
            done.add(str(row["id"]))
    return done


def _append_row(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _write_summary(path: Path, rows: list[dict]) -> dict:
    n = len(rows)
    judged = [r for r in rows if r.get("judge")]
    errors = [r for r in rows if r.get("error")]
    overall_pass = sum(1 for r in judged if r["judge"].get("overall") == "pass")
    by_dim = {
        dim: Counter(r["judge"].get(dim) for r in judged)
        for dim in ("correctness", "faithfulness", "relevance", "completeness", "overall")
    }
    failure_modes = Counter(
        r["judge"].get("failure_mode") for r in judged if r["judge"].get("failure_mode")
    )
    grounded_wrong = sum(
        1 for r in judged if r["judge"].get("failure_mode") == "grounded_but_wrong_track"
    )
    cross_layer = sum(
        1
        for r in judged
        if not r.get("track_ok_heuristic")
        and r.get("predicted_track") != "out_of_domain"
        and r["judge"].get("faithfulness") == "pass"
        and r["judge"].get("overall") == "fail"
    )
    finish_reasons = Counter(r.get("finish_reason") for r in rows if r.get("finish_reason"))
    length_truncated = sum(1 for r in rows if r.get("finish_reason") == "length")
    ctx_used = [int(r.get("context_tokens_used") or 0) for r in rows if r.get("context_tokens_used") is not None]
    max_ctx = rows[0].get("max_context_tokens") if rows else get_config().retrieval.maximum_context_tokens
    latencies = [float(r["latency_ms"]) for r in rows if r.get("latency_ms") is not None]
    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "questions_file": str(QUESTIONS_MD),
        "n": n,
        "judged": len(judged),
        "errors": len(errors),
        "overall_pass": overall_pass,
        "overall_pass_rate": round(overall_pass / len(judged), 4) if judged else 0,
        "by_dimension": {k: dict(v) for k, v in by_dim.items()},
        "failure_modes": dict(failure_modes),
        "grounded_but_wrong_track": grounded_wrong,
        "cross_layer_routing_fail_faithful_fail": cross_layer,
        "finish_reason": dict(finish_reasons),
        "finish_reason_length_count": length_truncated,
        "context_tokens_used_max": max(ctx_used) if ctx_used else 0,
        "context_tokens_used_mean": round(sum(ctx_used) / len(ctx_used), 1) if ctx_used else 0,
        "max_context_tokens": max_ctx,
        "context_at_limit_count": sum(1 for v in ctx_used if v >= max_ctx),
        "latency_ms_avg": round(sum(latencies) / len(latencies), 1) if latencies else 0,
        "latency_ms_p50": round(sorted(latencies)[len(latencies) // 2], 1) if latencies else 0,
        "note": "Generation layer per RAG_评测方法论 §3.2; expect_track_heuristic is analyst prior",
    }
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="CICBIMS generation-layer batch eval")
    parser.add_argument("--questions", type=Path, default=QUESTIONS_MD)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--limit", type=int, default=0, help="0 = all")
    parser.add_argument("--resume", action="store_true", help="Skip ids already in output jsonl")
    parser.add_argument(
        "--retry-errors",
        action="store_true",
        help="Drop rows with error from output and re-run those ids",
    )
    parser.add_argument("--judge-model", default="", help="Default: RAG_JUDGE_MODEL or generation model")
    args = parser.parse_args()

    if not args.questions.is_file():
        print(f"Missing questions file: {args.questions}", file=sys.stderr)
        return 1

    cases = _parse_questions(args.questions)
    if args.limit > 0:
        cases = cases[: args.limit]

    done_ids = _load_done_ids(args.out) if args.resume else set()
    if args.retry_errors and args.out.is_file():
        kept: list[dict] = []
        retry_ids: set[str] = set()
        for line in args.out.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("error"):
                retry_ids.add(str(row["id"]))
            else:
                kept.append(row)
        if retry_ids:
            args.out.write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept),
                encoding="utf-8",
            )
            done_ids = {str(r["id"]) for r in kept}
            print(f"  retry-errors: will re-run {len(retry_ids)} cases")
    elif not args.resume and args.out.exists():
        args.out.unlink()

    try:
        orch = HybridOrchestrator()
    except FileNotFoundError as exc:
        print(f"Index missing: {exc}", file=sys.stderr)
        return 1

    judge_model = args.judge_model or None
    rows: list[dict] = list(
        json.loads(line)
        for line in args.out.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ) if args.resume and args.out.is_file() else []

    total = len(cases)
    print(f"CICBIMS generation eval — {total} cases")
    print(f"  out: {args.out}")
    if done_ids:
        print(f"  resume: skipping {len(done_ids)} done")

    for index, case in enumerate(cases, start=1):
        case_id = case["id"]
        if case_id in done_ids:
            continue
        query = case["query"]
        expect_track = _heuristic_expect_track(query, case["num"])
        t0 = time.perf_counter()
        error = ""
        final_answer = ""
        predicted_track = ""
        capability = None
        retrieved: list[dict] = []
        judge_block: dict | None = None
        finish_reason: str | None = None
        context_tokens_used: int | None = None
        max_context_tokens = get_config().retrieval.maximum_context_tokens

        try:
            result = orch.ask(
                query,
                top_k=args.top_k,
                no_generate=False,
                record_turn=False,
            )
            body = serialize_result(result, query=query, include_answer=True)
            predicted_track = body.get("track") or ""
            final_answer = body.get("answer") or ""
            capability = body.get("capability")
            retrieved = _chunks_for_record(result)
            finish_reason = body.get("finish_reason")
            if body.get("context_tokens_used") is not None:
                context_tokens_used = int(body["context_tokens_used"])
            elif getattr(result, "answer", None) is not None:
                context_tokens_used = int(getattr(result.answer, "context_tokens", 0) or 0)
            if body.get("max_context_tokens") is not None:
                max_context_tokens = int(body["max_context_tokens"])
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

            if predicted_track in {"out_of_domain", "meta"} or not final_answer.strip():
                judge_block = {
                    "correctness": "pass" if predicted_track == "out_of_domain" else "fail",
                    "faithfulness": "pass",
                    "relevance": "pass" if predicted_track in {"out_of_domain", "meta"} else "fail",
                    "completeness": "pass" if predicted_track == "out_of_domain" else "fail",
                    "overall": "pass" if predicted_track == "out_of_domain" else "fail",
                    "rationale": f"track={predicted_track}，未走常规定义问答生成",
                    "failure_mode": None if predicted_track == "out_of_domain" else "off_topic",
                }
            else:
                judge_block = judge_generation(
                    query=query,
                    answer=final_answer,
                    retrieved_chunks=retrieved,
                    predicted_track=predicted_track,
                    expect_track=expect_track,
                    judge_model=judge_model,
                )
        except Exception as exc:  # noqa: BLE001 — batch must continue
            error = str(exc)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

        track_ok = predicted_track == expect_track
        record_chunks = [
            {"title": c["title"], "source_url": c["source_url"], "content": c["content"]}
            for c in retrieved
        ]
        row = {
            "id": case_id,
            "query": query,
            "predicted_track": predicted_track,
            "expect_track_heuristic": expect_track,
            "track_ok_heuristic": track_ok,
            "capability": capability,
            "retrieved_chunks": record_chunks,
            "final_answer": final_answer,
            "finish_reason": finish_reason,
            "context_tokens_used": context_tokens_used,
            "max_context_tokens": max_context_tokens,
            "judge": judge_block,
            "latency_ms": latency_ms,
            "error": error,
        }
        _append_row(args.out, row)
        rows.append(row)
        done_ids.add(case_id)

        overall = (judge_block or {}).get("overall", "?")
        elapsed = latency_ms / 1000.0
        trunc = " LEN" if finish_reason == "length" else ""
        ctx = f" ctx={context_tokens_used}/{max_context_tokens}" if context_tokens_used is not None else ""
        print(
            f"  [{index}/{total}] {case_id} track={predicted_track or '?':8} "
            f"overall={overall}{trunc}{ctx} ({elapsed:.1f}s)"
            + (f" ERR={error[:60]}" if error else "")
        )

    summary = _write_summary(args.summary, rows)
    print(
        f"\nGeneration overall pass: {summary['overall_pass']}/{summary['judged']} "
        f"({summary['overall_pass_rate']:.1%})"
    )
    print(f"  grounded_but_wrong_track: {summary['grounded_but_wrong_track']}")
    print(f"  finish_reason: {summary['finish_reason']} (length truncations: {summary['finish_reason_length_count']})")
    print(
        f"  context_tokens_used: max={summary['context_tokens_used_max']} "
        f"mean={summary['context_tokens_used_mean']} "
        f"limit={summary['max_context_tokens']} "
        f"at_limit={summary['context_at_limit_count']}"
    )
    print(f"  failure_modes: {summary['failure_modes']}")
    print(f"  wrote {args.out}")
    print(f"  wrote {args.summary}")

    # Refresh retrieval-only jsonl companion if missing (non-blocking note)
    if not RETRIEVAL_OUT.is_file():
        print(f"  note: run eval/run_cicbims_questions.py for retrieval-only companion", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
