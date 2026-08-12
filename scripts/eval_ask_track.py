#!/usr/bin/env python3
"""Ask-level track contract: assert HybridOrchestrator.ask().track (not only classify)."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from rag.orchestrator.pipeline import HybridOrchestrator  # noqa: E402


def _load_cases(path: Path) -> list[dict]:
    cases: list[dict] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                cases.append(json.loads(line))
    return cases


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Eval ask().track routing contract")
    parser.add_argument(
        "--cases",
        type=Path,
        default=PROJECT_ROOT / "eval" / "ask_track_cases.jsonl",
    )
    parser.add_argument(
        "--tag",
        action="append",
        default=[],
        help="Only run cases containing this tag (repeatable)",
    )
    args = parser.parse_args(argv)
    cases = _load_cases(args.cases)
    if args.tag:
        tags = set(args.tag)
        cases = [c for c in cases if tags.intersection(c.get("tags") or [])]

    orchestrator = HybridOrchestrator()
    passed = 0
    retrieve_ms: list[float] = []
    reasons: dict[str, int] = {}
    failures: list[str] = []

    print(f"Ask-track cases: {len(cases)}")
    print("-" * 72)
    for case in cases:
        query = case["query"]
        result = orchestrator.ask(query, no_generate=True)
        track = result.track
        reason = result.debug.intent.reason if result.debug and result.debug.intent else "-"
        reasons[reason] = reasons.get(reason, 0) + 1
        latency = (result.debug.latency_ms or {}) if result.debug else {}
        if "retrieve" in latency:
            retrieve_ms.append(float(latency["retrieve"]))

        expect_exact = case.get("expect_track")
        expect_in = case.get("expect_track_in") or (
            [expect_exact] if expect_exact else None
        )
        forbid = set(case.get("expect_not_track") or [])

        ok = True
        detail = []
        if expect_in is not None and track not in expect_in:
            ok = False
            detail.append(f"got={track} expect_in={expect_in}")
        if track in forbid:
            ok = False
            detail.append(f"forbidden track {track}")

        status = "OK" if ok else "FAIL"
        print(f"[{status}] {case['id']}: track={track} reason={reason}")
        if detail:
            print(f"       {'; '.join(detail)}")
            failures.append(f"{case['id']}: {'; '.join(detail)}")
        if ok:
            passed += 1

    print("-" * 72)
    print(f"AskTrack: {passed}/{len(cases)}")
    if retrieve_ms:
        p95 = sorted(retrieve_ms)[max(0, int(len(retrieve_ms) * 0.95) - 1)]
        print(
            f"retrieve_ms: n={len(retrieve_ms)} "
            f"avg={statistics.mean(retrieve_ms):.1f} p95={p95:.1f}"
        )
    print("intent_reason histogram:")
    for key, count in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {count:3d}  {key}")
    if failures:
        print("FAILURES:")
        for line in failures:
            print(f"  - {line}")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
