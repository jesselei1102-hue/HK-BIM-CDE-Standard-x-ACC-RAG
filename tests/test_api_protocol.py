"""Protocol API: health + retrieve contract (orchestrator mocked)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient

from api.app import app
from rag.generation import Answer
from rag.orchestrator.classify import IntentDecision
from rag.orchestrator.pipeline import OrchestratorDebug, OrchestratorResult
from rag.retrieval import RetrievedChunk


@pytest.fixture(autouse=True)
def _tmp_query_log(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_QUERY_LOG_DB", str(tmp_path / "query_logs.sqlite"))


@dataclass
class _FakeOrchestrator:
    result: OrchestratorResult
    last_kwargs: dict = field(default_factory=dict)

    def ask(self, question: str, **kwargs):
        self.last_kwargs = {"question": question, **kwargs}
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
        text="Set folder permissions so subfolders inherit access.",
        score=0.91,
    )


def _result(*, track: str = "docs", answer: str | None = None) -> OrchestratorResult:
    intent = IntentDecision(
        track=track,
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
        track=track,
        answer=ans,
        chunks_docs=[chunk],
        chunks_industry=[],
        chunks_playbook=[],
        merged=None,
        debug=OrchestratorDebug(intent=intent, latency_ms={"total": 12.5}),
    )


def test_health_returns_status_and_ready():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert "status" in body
    assert "ready" in body
    assert isinstance(body["ready"], bool)


def test_retrieve_stable_fields_without_text(monkeypatch):
    fake = _FakeOrchestrator(_result())
    monkeypatch.setattr("api.app.get_orchestrator", lambda: fake)
    # FastAPI caches the dependency only if Depends() — we call get_orchestrator
    # inside the handler, so patching the module attribute is enough.
    client = TestClient(app)
    response = client.post("/v1/retrieve", json={"query": "如何设置文件夹权限", "top_k": 3})
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "如何设置文件夹权限"
    assert body["track"] == "docs"
    assert body["capability"] == "permissions"
    assert body["answer"] is None
    assert body["latency_ms"] == 12.5
    assert len(body["chunks"]) == 1
    chunk = body["chunks"][0]
    assert chunk["track"] == "docs"
    assert chunk["chunk_id"] == "c1"
    assert chunk["title"] == "Manage Folder Permissions"
    assert "Folder_Permissions" in chunk["source_url"]
    assert chunk["source_file"] == "DOCS_help_002.md"
    assert "text" not in chunk
    assert fake.last_kwargs["no_generate"] is True
    assert fake.last_kwargs["record_turn"] is False


def test_retrieve_include_text(monkeypatch):
    monkeypatch.setattr("api.app.get_orchestrator", lambda: _FakeOrchestrator(_result()))
    client = TestClient(app)
    response = client.post(
        "/v1/retrieve",
        json={"query": "folder permissions", "include_text": True},
    )
    assert response.status_code == 200
    assert "inherit" in response.json()["chunks"][0]["text"]


def test_ask_includes_answer(monkeypatch):
    monkeypatch.setattr(
        "api.app.get_orchestrator",
        lambda: _FakeOrchestrator(_result(answer="Set permissions on the folder.")),
    )
    client = TestClient(app)
    response = client.post("/v1/ask", json={"query": "how to set folder permissions"})
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Set permissions on the folder."
    assert body["track"] == "docs"


def test_cli_retrieve_prints_protocol_json(monkeypatch, capsys):
    from api.cli import main as cli_main

    monkeypatch.setattr(
        "api.app.get_orchestrator",
        lambda: _FakeOrchestrator(_result()),
    )
    assert cli_main(["retrieve", "如何设置文件夹权限", "--top-k", "3"]) == 0
    body = json.loads(capsys.readouterr().out)
    assert body["track"] == "docs"
    assert body["answer"] is None
    assert body["chunks"][0]["chunk_id"] == "c1"
