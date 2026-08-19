"""Generation LLM backends. Embedding stays on Ollama.

``RAG_LLM_BACKEND=ollama`` (default) or ``omlx`` (OpenAI-compatible oMLX).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests


@dataclass(frozen=True)
class ChatResult:
    content: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    finish_reason: str | None = None


def _models(config: Any) -> Any:
    models = getattr(config, "models", None)
    if models is None:
        raise TypeError("config must expose .models")
    return models


def _map_finish_reason(raw: Any) -> str | None:
    if not raw:
        return None
    reason = str(raw).strip().lower()
    if reason in {"stop", "end_turn", "eos"}:
        return "stop"
    if reason in {"length", "max_tokens", "max_output_tokens"}:
        return "length"
    return None


def _ollama_token(response: Any, name: str) -> int | None:
    if isinstance(response, dict):
        value = response.get(name)
    else:
        value = getattr(response, name, None)
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _ollama_content(response: Any) -> str:
    message = getattr(response, "message", None)
    if message is None and isinstance(response, dict):
        message = response.get("message", {})
    if isinstance(message, dict):
        content = message.get("content") or ""
        thinking = message.get("thinking") or ""
    else:
        content = getattr(message, "content", None) or ""
        thinking = getattr(message, "thinking", None) or ""
    return str(content or thinking).strip()


def _chat_completions_url(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise ValueError("RAG_OPENAI_BASE_URL 不能为空")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions"


def _openai_content(payload: dict[str, Any]) -> tuple[str, str | None]:
    choices = payload.get("choices") or []
    if not choices:
        return "", None
    choice = choices[0] if isinstance(choices[0], dict) else {}
    message = choice.get("message") or {}
    # RAG answers must come from final content only — never reasoning/thinking blocks.
    content = message.get("content") or ""
    return str(content).strip(), _map_finish_reason(choice.get("finish_reason"))


def _chat_ollama(
    *,
    models: Any,
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
    json_mode: bool,
    timeout: float,
    model: str,
) -> ChatResult:
    import ollama

    client = ollama.Client(
        host=models.ollama_host,
        timeout=timeout,
        trust_env=False,
    )
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "think": False,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
        },
    }
    if json_mode:
        kwargs["format"] = "json"
    response = client.chat(**kwargs)
    finish = None
    if isinstance(response, dict):
        finish = _map_finish_reason(response.get("done_reason"))
    else:
        finish = _map_finish_reason(getattr(response, "done_reason", None))
    return ChatResult(
        content=_ollama_content(response),
        model=model,
        prompt_tokens=_ollama_token(response, "prompt_eval_count"),
        completion_tokens=_ollama_token(response, "eval_count"),
        finish_reason=finish,
    )


def _chat_omlx(
    *,
    models: Any,
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
    json_mode: bool,
    timeout: float,
    model: str,
) -> ChatResult:
    url = _chat_completions_url(models.openai_base_url)
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
        # Qwen on oMLX defaults to thinking mode; RAG needs direct answers like Ollama think=False.
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {models.openai_api_key or 'omlx'}",
    }
    response = requests.post(url, json=body, headers=headers, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    content, finish = _openai_content(payload if isinstance(payload, dict) else {})
    usage = payload.get("usage") if isinstance(payload, dict) else None
    prompt_tokens = None
    completion_tokens = None
    if isinstance(usage, dict):
        try:
            if usage.get("prompt_tokens") is not None:
                prompt_tokens = int(usage["prompt_tokens"])
            if usage.get("completion_tokens") is not None:
                completion_tokens = int(usage["completion_tokens"])
        except (TypeError, ValueError):
            pass
    return ChatResult(
        content=content,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        finish_reason=finish,
    )


def chat(
    messages: list[dict[str, str]],
    *,
    config: Any,
    max_tokens: int,
    temperature: float = 0.0,
    json_mode: bool = False,
    timeout: float | None = None,
    model: str | None = None,
) -> ChatResult:
    """Generate a completion via the configured backend."""
    models = _models(config)
    backend = str(getattr(models, "llm_backend", "ollama") or "ollama").lower()
    wait = float(timeout if timeout is not None else models.request_timeout_seconds)
    used_model = model or models.generation_model
    kwargs = {
        "models": models,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "json_mode": json_mode,
        "timeout": wait,
        "model": used_model,
    }
    if backend == "omlx":
        return _chat_omlx(**kwargs)
    if backend == "ollama":
        return _chat_ollama(**kwargs)
    raise ValueError(f"unsupported RAG_LLM_BACKEND: {backend}")
