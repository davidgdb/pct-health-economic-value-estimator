"""Local Ollama model discovery and non-streaming POST /api/chat REST client.

Supports health probing via GET /api/version, installed model listing via GET /api/tags,
safe fallback selection (excluding heavy 35B/70B and gemma4 models), and non-streaming
POST /api/chat (JSON mode and native tool calling).
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import json
import os
from typing import Any

from engine.ai_extract import extract_from_text, semantic_lookup_validated
from engine.ai_http import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_PROVIDER,
    EMPTY_QUESTION_MESSAGE,
    NO_KEY_MESSAGE,
    NO_TEXT_MESSAGE,
    AISearchResponse,
    AgentStepEvent,
    DroppedCandidate,
    PostFn,
    active_provider_config,
    coerce_float,
    default_http_post,
    format_ai_error,
    parse_json_loose,
    scrub_secret,
)
from engine.europe_pmc import FetchFn, default_http_fetch

_HEAVY_OR_UNSAFE_MODEL_TOKENS: tuple[str, ...] = (
    "gemma4",
    "qwen4:35b",
    "32b",
    "35b",
    "70b",
    "embed",
)


def probe_ollama_version(
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    timeout: float = 2.0,
    fetch_fn: FetchFn | None = None,
) -> str | None:
    """Probe GET {base_url}/api/version; return version string if reachable else None."""
    getter = fetch_fn if fetch_fn is not None else default_http_fetch
    try:
        raw = getter(f"{base_url.rstrip('/')}/api/version", {"Accept": "application/json"}, timeout)
        data = json.loads(raw.decode("utf-8", errors="replace"))
        if isinstance(data, dict) and data.get("version"):
            return str(data["version"])
    except Exception:
        return None
    return None


def list_ollama_models(
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    timeout: float = 5.0,
    fetch_fn: FetchFn | None = None,
) -> list[str]:
    """List installed model names from GET {base_url}/api/tags."""
    getter = fetch_fn if fetch_fn is not None else default_http_fetch
    try:
        raw = getter(f"{base_url.rstrip('/')}/api/tags", {"Accept": "application/json"}, timeout)
        data = json.loads(raw.decode("utf-8", errors="replace"))
        if isinstance(data, dict) and isinstance(data.get("models"), list):
            return [
                str(m.get("name") or m.get("model") or "").strip()
                for m in data["models"]
                if isinstance(m, dict) and (m.get("name") or m.get("model"))
            ]
    except Exception:
        return []
    return []


def resolve_ollama_model(
    base_url: str,
    desired_model: str,
    fetch_fn: FetchFn | None = None,
    *,
    skip_network: bool = False,
) -> str:
    """Return desired_model if installed, or pick a lightweight fallback from /api/tags."""
    if skip_network and fetch_fn is None:
        return desired_model
    installed = list_ollama_models(base_url, timeout=3.0, fetch_fn=fetch_fn)
    if not installed:
        return desired_model
    if desired_model in installed:
        return desired_model
    if ":" not in desired_model and f"{desired_model}:latest" in installed:
        return f"{desired_model}:latest"
    safe = [
        m
        for m in installed
        if not any(tok in m.lower() for tok in _HEAVY_OR_UNSAFE_MODEL_TOKENS)
    ]
    if DEFAULT_OLLAMA_MODEL in safe:
        return DEFAULT_OLLAMA_MODEL
    return safe[0] if safe else desired_model


def resolve_live_ollama_url(
    cfg_url: str,
    base_url_override: str | None = None,
    post_fn: PostFn | None = None,
    tags_fetch_fn: FetchFn | None = None,
) -> str:
    """When PCT_AI_BASE_URL is unset in live mode, fall back to localhost:3950 if :11434 is closed."""
    if (
        post_fn is not None
        or tags_fetch_fn is not None
        or base_url_override is not None
        or (os.environ.get("PCT_AI_BASE_URL") or "").strip()
    ):
        return cfg_url
    if probe_ollama_version(cfg_url, timeout=0.5) is not None:
        return cfg_url
    alt_url = "http://127.0.0.1:3950"
    if probe_ollama_version(alt_url, timeout=0.5) is not None:
        return alt_url
    return cfg_url


def call_ollama_chat(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    json_mode: bool = False,
    timeout: float = 120.0,
    post_fn: PostFn | None = None,
) -> dict[str, Any]:
    """Call POST {base_url}/api/chat with stream=False and optional tools or JSON mode."""
    poster = post_fn if post_fn is not None else default_http_post
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.0},
    }
    if tools:
        payload["tools"] = tools
    elif json_mode:
        payload["format"] = "json"

    raw = poster(
        f"{base_url.rstrip('/')}/api/chat",
        {"Accept": "application/json"},
        json.dumps(payload).encode("utf-8"),
        timeout,
    )
    parsed = json.loads(raw.decode("utf-8", errors="replace"))
    if not isinstance(parsed, dict):
        raise ValueError("Malformed Ollama /api/chat response.")
    return parsed


__all__ = [
    "AISearchResponse",
    "AgentStepEvent",
    "DEFAULT_GEMINI_MODEL",
    "DEFAULT_OLLAMA_BASE_URL",
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_PROVIDER",
    "DroppedCandidate",
    "EMPTY_QUESTION_MESSAGE",
    "NO_KEY_MESSAGE",
    "NO_TEXT_MESSAGE",
    "PostFn",
    "active_provider_config",
    "call_ollama_chat",
    "coerce_float",
    "default_http_post",
    "extract_from_text",
    "format_ai_error",
    "list_ollama_models",
    "parse_json_loose",
    "probe_ollama_version",
    "resolve_live_ollama_url",
    "resolve_ollama_model",
    "scrub_secret",
    "semantic_lookup_validated",
]
