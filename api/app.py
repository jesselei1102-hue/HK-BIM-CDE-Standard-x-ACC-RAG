#!/usr/bin/env python3
"""Local retrieval protocol — stable JSON, not the demo UI.

Run from project root:
  source .venv/bin/activate
  uvicorn api.app:app --host 127.0.0.1 --port 8788
"""

from __future__ import annotations

import json
import os
import sys
from time import perf_counter
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from api.query_log import list_logs, log_query
from api.serialize import serialize_result
from rag.config import PROJECT_ROOT, get_config
from rag.industry_hk.config import get_industry_hk_config
from rag.orchestrator.pipeline import HybridOrchestrator
from rag.playbook_acc_hk.config import get_playbook_config

VALID_TRACKS = frozenset({"docs", "hk_cde", "playbook", "hybrid"})

app = FastAPI(title="ACC HK CDE retrieval protocol", version="1.0")
_orchestrator: HybridOrchestrator | None = None


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1)
    force_track: Literal["docs", "hk_cde", "playbook", "hybrid"] | None = None
    top_k: int = Field(default=3, ge=1, le=12)
    answer_lang: str = "auto"
    include_text: bool = False


def get_orchestrator() -> HybridOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = HybridOrchestrator(
            docs_config=get_config(),
            industry_config=get_industry_hk_config(),
            playbook_config=get_playbook_config(),
        )
    return _orchestrator


def _index_ready() -> bool:
    paths = (
        PROJECT_ROOT / ".rag_data" / "chunks.jsonl",
        PROJECT_ROOT / ".rag_data" / "industry_hk_cde" / "chunks.jsonl",
        PROJECT_ROOT / ".rag_data" / "playbook_acc_hk" / "chunks.jsonl",
    )
    return any(path.is_file() and path.stat().st_size > 0 for path in paths)


def _error_text(exc: BaseException) -> str:
    if isinstance(exc, HTTPException):
        detail = exc.detail
        return detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False)
    return str(exc)


def _safe_log(**kwargs: Any) -> None:
    try:
        log_query(**kwargs)
    except Exception as exc:  # noqa: BLE001 — logging must not fail the request
        print(f"query log failed: {exc}", file=sys.stderr)


def _run_ask(
    payload: QueryRequest,
    *,
    endpoint: str,
    no_generate: bool,
) -> dict[str, Any]:
    started = perf_counter()
    query = payload.query.strip()
    error: str | None = None
    body: dict[str, Any] | None = None
    try:
        if not query:
            raise HTTPException(status_code=400, detail="query is required")

        force = payload.force_track
        if force is not None and force not in VALID_TRACKS:
            raise HTTPException(status_code=400, detail=f"invalid force_track: {force}")

        try:
            result = get_orchestrator().ask(
                query,
                force_track=force,
                top_k=payload.top_k,
                no_generate=no_generate,
                answer_lang=payload.answer_lang,
                record_turn=False,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail=f"index missing: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 — protocol surfaces the error
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        body = serialize_result(
            result,
            query=query,
            include_text=payload.include_text,
            include_answer=not no_generate,
        )
        return body
    except HTTPException as exc:
        error = _error_text(exc)
        raise
    finally:
        elapsed = round((perf_counter() - started) * 1000.0, 2)
        chunks = []
        if body:
            chunks = [
                {key: value for key, value in chunk.items() if key != "text"}
                for chunk in (body.get("chunks") or [])
            ]
        _safe_log(
            endpoint=endpoint,
            query=query or payload.query,
            track=(body or {}).get("track"),
            capability=(body or {}).get("capability"),
            chunks=chunks,
            answer=None if no_generate else (body or {}).get("answer"),
            latency_ms=(body or {}).get("latency_ms", elapsed),
            error=error,
        )


@app.get("/health")
def health() -> dict[str, Any]:
    ready = _index_ready()
    return {"status": "ok" if ready else "degraded", "ready": ready}


@app.post("/v1/retrieve")
def retrieve(payload: QueryRequest) -> dict[str, Any]:
    return _run_ask(payload, endpoint="retrieve", no_generate=True)


@app.post("/v1/ask")
def ask(payload: QueryRequest) -> dict[str, Any]:
    return _run_ask(payload, endpoint="ask", no_generate=False)


@app.get("/v1/logs")
def logs(limit: int = Query(default=20, ge=1, le=200)) -> dict[str, Any]:
    items = list_logs(limit=limit)
    return {"count": len(items), "logs": items}


def main() -> None:
    import uvicorn

    host = os.getenv("RAG_API_HOST", "127.0.0.1")
    port = int(os.getenv("RAG_API_PORT", "8788"))
    uvicorn.run("api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
