#!/usr/bin/env python3
"""CLI for the local retrieval protocol.

  python -m api                 # start server on 8788
  python -m api retrieve "WIP"
  python -m api ask "如何设置文件夹权限"
  python -m api gold
  python -m api logs
  python -m api health
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from typing import Any

from fastapi import HTTPException

from rag.config import PROJECT_ROOT


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="start-api",
        description="Local retrieval protocol (API + gold eval + SQLite logs).",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("serve", help="Start uvicorn on 127.0.0.1:8788 (default)")
    sub.add_parser("health", help="Index readiness")

    retrieve = sub.add_parser("retrieve", help="Retrieve only (no generate)")
    retrieve.add_argument("query", help="User question")
    retrieve.add_argument("--force-track", choices=["docs", "hk_cde", "playbook", "hybrid"])
    retrieve.add_argument("--top-k", type=int, default=3)
    retrieve.add_argument("--answer-lang", default="auto")
    retrieve.add_argument("--include-text", action="store_true")

    ask = sub.add_parser("ask", help="Retrieve + generate")
    ask.add_argument("query", help="User question")
    ask.add_argument("--force-track", choices=["docs", "hk_cde", "playbook", "hybrid"])
    ask.add_argument("--top-k", type=int, default=3)
    ask.add_argument("--answer-lang", default="auto")
    ask.add_argument("--include-text", action="store_true")

    gold = sub.add_parser("gold", help="Labeled gold: routing + Recall@k + MRR")
    gold.add_argument("eval_args", nargs=argparse.REMAINDER, help="Passed to eval/eval_gold.py")

    harvest = sub.add_parser(
        "harvest",
        help="Replay unlabeled queries into SQLite logs (step 3 traffic)",
    )
    harvest.add_argument("--limit", type=int, default=0)

    analyze = sub.add_parser(
        "logs-analyze",
        help="Mine SQLite logs: track mix, empty recall, long-tail, latency",
    )

    logs = sub.add_parser("logs", help="Show recent SQLite request logs")
    logs.add_argument("--limit", type=int, default=20)
    return parser


def _cmd_serve() -> int:
    from api.app import main as serve

    host = os.getenv("RAG_API_HOST", "127.0.0.1")
    port = os.getenv("RAG_API_PORT", "8788")
    print(f"Retrieval protocol API → http://{host}:{port}")
    print("  GET  /health")
    print("  POST /v1/retrieve   POST /v1/ask")
    print("  GET  /v1/logs")
    print("（换端口：RAG_API_PORT=8791 ./start-api）")
    print("一次性调用：./start-api retrieve \"WIP 是什么\"")
    serve()
    return 0


def _cmd_health() -> int:
    from api.app import health

    _print_json(health())
    return 0


def _cmd_query(
    *,
    query: str,
    endpoint: str,
    force_track: str | None,
    top_k: int,
    answer_lang: str,
    include_text: bool,
) -> int:
    from api.app import QueryRequest, _run_ask

    payload = QueryRequest(
        query=query,
        force_track=force_track,
        top_k=top_k,
        answer_lang=answer_lang,
        include_text=include_text,
    )
    try:
        body = _run_ask(
            payload,
            endpoint=endpoint,
            no_generate=(endpoint == "retrieve"),
        )
    except HTTPException as exc:
        _print_json({"error": exc.detail, "status": exc.status_code})
        return 1
    _print_json(body)
    return 0


def _cmd_gold(eval_args: list[str]) -> int:
    path = PROJECT_ROOT / "eval" / "eval_gold.py"
    spec = importlib.util.spec_from_file_location("eval_gold_cli", path)
    if spec is None or spec.loader is None:
        print(f"missing {path}", file=sys.stderr)
        return 1
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    extra = [item for item in eval_args if item != "--"]
    return int(module.main(extra) or 0)


def _cmd_logs(limit: int) -> int:
    from api.query_log import list_logs

    items = list_logs(limit=limit)
    _print_json({"count": len(items), "logs": items})
    return 0


def _cmd_harvest(limit: int) -> int:
    from eval.harvest_unlabeled import main as harvest_main

    extra = ["--limit", str(limit)] if limit else []
    return int(harvest_main(extra) or 0)


def _cmd_logs_analyze() -> int:
    from eval.analyze_logs import main as analyze_main

    return int(analyze_main([]) or 0)


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    command = args.command or "serve"
    if command == "serve":
        return _cmd_serve()
    if command == "health":
        return _cmd_health()
    if command in {"retrieve", "ask"}:
        return _cmd_query(
            query=args.query,
            endpoint=command,
            force_track=args.force_track,
            top_k=args.top_k,
            answer_lang=args.answer_lang,
            include_text=args.include_text,
        )
    if command == "gold":
        return _cmd_gold(list(args.eval_args or []))
    if command == "harvest":
        return _cmd_harvest(args.limit)
    if command == "logs-analyze":
        return _cmd_logs_analyze()
    if command == "logs":
        return _cmd_logs(args.limit)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
