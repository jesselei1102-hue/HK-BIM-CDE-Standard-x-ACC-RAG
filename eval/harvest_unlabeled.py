#!/usr/bin/env python3
"""Replay unlabeled / messy queries into the SQLite request log.

Gold is labeled. This harvest is the unlabeled side: demo-bank variants,
follow-ups, and informal phrasings that real users type. Each retrieve is
logged via api.query_log so step 3 can mine patterns.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.query_log import log_query  # noqa: E402
from api.serialize import serialize_result  # noqa: E402
from eval.gold_metrics import load_jsonl  # noqa: E402

GOLD_PATH = PROJECT_ROOT / "eval" / "gold" / "labeled_qa.jsonl"
BANK_PATH = PROJECT_ROOT / "knowledge" / "demo_question_bank.json"
QUESTIONS_TXT = PROJECT_ROOT / "eval" / "questions.txt"

# Informal / follow-up / OOD phrasings not in the labeled gold set.
MESSY_QUERIES = [
    "那子文件夹呢？",
    "transmittal怎么发",
    "EMSD_Code 怎么用",
    "LOIN 中文是什么意思",
    "文件最大可以多大",
    "火星上怎么建项目",
    "Owner 看不见 WIP 是权限问题还是产品限制",
    "怎么上传链接文件",
    "GBP 法定图则怎么提交",
    "WIP 和 Shared 有什么区别",
    "Action Upon Completion 怎么设",
    "Information Container ID 中文怎么说",
    "Civil 命名 Building 字段等于什么",
    "明天会下雨吗",
    "status code suitability 怎么填",
    "桌面连接器上传有什么变化",
    "按港标配权限，子文件夹要不要单独设",
    "CIC BIM Standard 里 WIP Gateway 是什么",
]


def _gold_queries() -> set[str]:
    if not GOLD_PATH.is_file():
        return set()
    return {(row.get("query") or "").strip() for row in load_jsonl(GOLD_PATH)}


def _bank_queries() -> list[str]:
    if not BANK_PATH.is_file():
        return []
    payload = json.loads(BANK_PATH.read_text(encoding="utf-8"))
    items = payload.get("questions") if isinstance(payload, dict) else payload
    queries: list[str] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        for key in ("zh", "en"):
            text = (item.get(key) or "").strip()
            if text:
                queries.append(text)
    return queries


def _questions_txt() -> list[str]:
    if not QUESTIONS_TXT.is_file():
        return []
    out: list[str] = []
    for line in QUESTIONS_TXT.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def unlabeled_queries() -> list[str]:
    gold = _gold_queries()
    seen: set[str] = set()
    ordered: list[str] = []
    for query in [*MESSY_QUERIES, *_questions_txt(), *_bank_queries()]:
        text = query.strip()
        if not text or text in gold or text in seen:
            continue
        seen.add(text)
        ordered.append(text)
    return ordered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Harvest unlabeled queries into SQLite logs")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--limit", type=int, default=0, help="0 = all")
    args = parser.parse_args(argv)

    queries = unlabeled_queries()
    if args.limit > 0:
        queries = queries[: args.limit]
    if not queries:
        print("no unlabeled queries")
        return 0

    from rag.orchestrator.pipeline import HybridOrchestrator

    orchestrator = HybridOrchestrator()
    print(f"Harvest unlabeled retrieve → SQLite  n={len(queries)}")
    for index, query in enumerate(queries, start=1):
        try:
            result = orchestrator.ask(
                query, top_k=args.top_k, no_generate=True, record_turn=False
            )
            body = serialize_result(result, query=query, include_answer=False)
            log_query(
                endpoint="retrieve",
                query=query,
                track=body.get("track"),
                capability=body.get("capability"),
                chunks=body.get("chunks") or [],
                answer=None,
                latency_ms=body.get("latency_ms"),
                error=None,
            )
            n_chunks = len(body.get("chunks") or [])
            print(
                f"  [{index}/{len(queries)}] track={body.get('track')} "
                f"chunks={n_chunks} {query[:48]}"
            )
        except Exception as exc:  # noqa: BLE001 — harvest must continue
            log_query(
                endpoint="retrieve",
                query=query,
                error=str(exc),
            )
            print(f"  [{index}/{len(queries)}] ERROR {exc} {query[:48]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
