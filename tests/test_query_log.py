"""SQLite query log for the local retrieval protocol."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient

from api.app import app
from api.query_log import list_logs, log_query
from rag.generation import Answer
from rag.orchestrator.classify import IntentDecision
from rag.orchestrator.pipeline import OrchestratorDebug, OrchestratorResult
from rag.retrieval import RetrievedChunk


@pytest.fixture(autouse=True)
def _tmp_query_log(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_QUERY_LOG_DB", str(tmp_path / "query_logs.sqlite"))
    return tmp_path / "query_logs.sqlite"


@dataclass
class _FakeOrchestrator:
    result: OrchestratorResult | None = None
    error: Exception | None = None
    last_kwargs: dict = field(default_factory=dict)

    def ask(self, question: str, **kwargs):
        self.last_kwargs = {"question": question, **kwargs}
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


def _chunk() -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="c1",
        title="Manage Folder Permissions",
        source_url="https://help.autodesk.com/view/DOCS/ENU/?guid=Folder_Permissions",
        source_file="DOCS_help_002.md",
        page_index=1,
        line_start=1,
        product="DOCS",
        chunk_index=0,
        chunk_count=1,
        token_count=12,
        text="FULL BODY SHOULD NOT BE LOGGED",
        score=0.91,
    )


def _result(*, answer: str | None = None) -> OrchestratorResult:
    intent = IntentDecision(
        track="docs",
        capability="permissions",
        product_query="folder permissions",
        industry_query=None,
        playbook_query=None,
        has_product_signal=True,
        has_industry_signal=False,
        has_playbook_signal=False,
        reason="test",
    )
    chunk = _chunk()
    ans = None
    if answer is not None:
        ans = Answer(question="q", answer=answer, contexts=[chunk], model="test")
    return OrchestratorResult(
        track="docs",
        answer=ans,
        chunks_docs=[chunk],
        chunks_industry=[],
        chunks_playbook=[],
        merged=None,
        debug=OrchestratorDebug(intent=intent, latency_ms={"total": 8.0}),
    )


def test_log_query_roundtrip(_tmp_query_log):
    row_id = log_query(
        endpoint="retrieve",
        query="WIP",
        track="hk_cde",
        capability=None,
        chunks=[{"track": "hk_cde", "chunk_id": "x", "text": "secret"}],
        answer=None,
        latency_ms=3.2,
        error=None,
    )
    assert row_id >= 1
    rows = list_logs(limit=5)
    assert rows[0]["query"] == "WIP"
    assert rows[0]["track"] == "hk_cde"
    assert rows[0]["endpoint"] == "retrieve"
    assert "text" not in rows[0]["chunks"][0]


def test_retrieve_writes_log_without_chunk_text(monkeypatch):
    monkeypatch.setattr(
        "api.app.get_orchestrator",
        lambda: _FakeOrchestrator(result=_result()),
    )
    client = TestClient(app)
    response = client.post("/v1/retrieve", json={"query": "folder permissions"})
    assert response.status_code == 200
    listed = client.get("/v1/logs", params={"limit": 5})
    assert listed.status_code == 200
    body = listed.json()
    assert body["count"] >= 1
    row = body["logs"][0]
    assert row["endpoint"] == "retrieve"
    assert row["query"] == "folder permissions"
    assert row["track"] == "docs"
    assert row["error"] is None
    assert row["chunks"][0]["chunk_id"] == "c1"
    assert "text" not in row["chunks"][0]


def test_ask_error_is_logged(monkeypatch):
    monkeypatch.setattr(
        "api.app.get_orchestrator",
        lambda: _FakeOrchestrator(error=RuntimeError("boom")),
    )
    client = TestClient(app)
    response = client.post("/v1/ask", json={"query": "how to set permissions"})
    assert response.status_code == 500
    listed = client.get("/v1/logs").json()["logs"][0]
    assert listed["endpoint"] == "ask"
    assert listed["query"] == "how to set permissions"
    assert listed["error"] == "boom"
    assert listed["answer"] is None
