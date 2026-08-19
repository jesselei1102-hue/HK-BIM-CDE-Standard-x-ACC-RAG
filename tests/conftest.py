from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


@pytest.fixture(autouse=True)
def _set_test_rag_source_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep config validation from requiring local output/DOCS in CI."""
    monkeypatch.setenv("RAG_SOURCE_DIR", ".")
