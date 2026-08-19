"""Generation backend switch: Ollama vs oMLX (OpenAI-compatible)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from rag.config import ModelConfig, model_config_from_env
from rag.llm import chat, _chat_completions_url


def _config(**overrides: object) -> SimpleNamespace:
    models = ModelConfig(**overrides)  # type: ignore[arg-type]
    return SimpleNamespace(models=models)


def test_omlx_posts_openai_chat_completions(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "choices": [
                    {
                        "message": {"content": "WIP is Work in Progress."},
                        "finish_reason": "length",
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 8},
            }

    def _post(url: str, json: dict, headers: dict, timeout: float) -> _Response:
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        captured["timeout"] = timeout
        return _Response()

    monkeypatch.setattr("rag.llm.requests.post", _post)
    result = chat(
        [{"role": "user", "content": "WIP 是什么"}],
        config=_config(
            llm_backend="omlx",
            generation_model="qwen3.5-4b",
            openai_base_url="http://127.0.0.1:8000/v1",
        ),
        max_tokens=900,
        temperature=0.0,
    )
    assert captured["url"] == "http://127.0.0.1:8000/v1/chat/completions"
    body = captured["json"]
    assert isinstance(body, dict)
    assert body["model"] == "qwen3.5-4b"
    assert body["max_tokens"] == 900
    assert body["temperature"] == 0.0
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert result.content == "WIP is Work in Progress."
    assert result.finish_reason == "length"
    assert result.prompt_tokens == 12
    assert result.completion_tokens == 8


def test_ollama_uses_num_predict_and_think_false(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _Client:
        def __init__(self, **kwargs: object) -> None:
            captured["client"] = kwargs

        def chat(self, **kwargs: object) -> dict:
            captured["chat"] = kwargs
            return {
                "message": {"content": "ok"},
                "done_reason": "stop",
                "prompt_eval_count": 4,
                "eval_count": 2,
            }

    monkeypatch.setattr("ollama.Client", _Client)
    result = chat(
        [{"role": "user", "content": "hi"}],
        config=_config(llm_backend="ollama", generation_model="qwen3.5:4b"),
        max_tokens=280,
        json_mode=True,
    )
    chat_kwargs = captured["chat"]
    assert isinstance(chat_kwargs, dict)
    assert chat_kwargs["think"] is False
    assert chat_kwargs["format"] == "json"
    options = chat_kwargs["options"]
    assert isinstance(options, dict)
    assert options["num_predict"] == 280
    assert result.finish_reason == "stop"
    assert result.content == "ok"


def test_backend_aliases_mlx_to_omlx(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_LLM_BACKEND", "mlx")
    monkeypatch.setenv("RAG_SOURCE_DIR", ".")
    models = model_config_from_env()
    assert models.llm_backend == "omlx"


def test_openai_content_ignores_reasoning_only() -> None:
    from rag.llm import _openai_content

    content, finish = _openai_content(
        {
            "choices": [
                {
                    "message": {
                        "content": "",
                        "reasoning_content": "Analyze the Request in English...",
                    },
                    "finish_reason": "length",
                }
            ]
        }
    )
    assert content == ""
    assert finish == "length"


def test_chat_completions_url_accepts_host_or_v1() -> None:
    assert (
        _chat_completions_url("http://127.0.0.1:8000")
        == "http://127.0.0.1:8000/v1/chat/completions"
    )
    assert (
        _chat_completions_url("http://127.0.0.1:8000/v1/")
        == "http://127.0.0.1:8000/v1/chat/completions"
    )
