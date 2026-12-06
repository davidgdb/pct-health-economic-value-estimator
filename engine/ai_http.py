"""Shared AI response types, provider configuration, and stdlib HTTP/JSON helpers.

Uses only the Python 3.12 standard library (json, math, os, re, urllib). Never
embeds, stores, logs, or echoes API keys.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from engine.europe_pmc import POLITE_USER_AGENT
from engine.guardrails import AICandidate
from engine.source_finder import ValidatedSourceHit

DEFAULT_PROVIDER = "ollama"
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "llama3.2:latest"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"

NO_KEY_MESSAGE = "External AI search needs GEMINI_API_KEY. Validated sources still work."
NO_TEXT_MESSAGE = "Paste the source text, or use the validated sources."
EMPTY_QUESTION_MESSAGE = (
    "Question is empty. Enter a parameter question above, re-select a target model parameter, "
    "or apply a Step 1 validated source."
)

PostFn = Callable[[str, dict[str, str], bytes, float], bytes]

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_NUM_PARSE_RE = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+")


@dataclass(frozen=True)
class AgentStepEvent:
    """One auditable step in the AI search or extraction trail shown in the UI."""

    step: int
    kind: str
    summary: str
    detail: str = ""


@dataclass(frozen=True)
class DroppedCandidate:
    """Record of an AI candidate rejected by deterministic code verification."""

    raw_value: str
    quote: str
    source_title: str
    reason: str


@dataclass(frozen=True)
class AISearchResponse:
    """Structured result returned by find_value, extract_from_text, and agent runs."""

    provider: str
    model: str
    exact_question: str
    candidates: list[AICandidate] = field(default_factory=list)
    validated_hits: list[ValidatedSourceHit] = field(default_factory=list)
    dropped: list[DroppedCandidate] = field(default_factory=list)
    trail: list[AgentStepEvent] = field(default_factory=list)
    message: str = ""
    error: str | None = None
    needs_api_key: bool = False
    needs_source_text: bool = False
    model_steps_used: int = 0
    fetches_used: int = 0
    elapsed_seconds: float = 0.0


def default_http_post(
    url: str, headers: dict[str, str], body: bytes, timeout: float
) -> bytes:
    """Send one JSON POST request via urllib.request with no automatic retries."""
    merged = {
        "Content-Type": "application/json",
        "User-Agent": POLITE_USER_AGENT,
        **headers,
    }
    req = urllib.request.Request(url, data=body, headers=merged, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def scrub_secret(text: str, secret: str | None) -> str:
    """Redact any occurrence of an API key from error or diagnostic messages."""
    if not text:
        return ""
    out = text
    if secret and len(secret) >= 4:
        out = out.replace(secret, "[REDACTED]")
    return out


def parse_json_loose(raw_text: str) -> Any:
    """Parse raw or markdown-fenced JSON returned by a language model."""
    txt = raw_text.strip()
    if not txt:
        return None
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        pass
    m = _FENCE_RE.search(txt)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            pass
    first_brace = txt.find("{")
    last_brace = txt.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        try:
            return json.loads(txt[first_brace : last_brace + 1])
        except json.JSONDecodeError:
            return None
    return None


def coerce_float(raw_val: Any) -> float | None:
    """Convert float, int, or formatted numeric string ('$1,893.15') to finite float."""
    if isinstance(raw_val, bool) or raw_val is None:
        return None
    if isinstance(raw_val, (int, float)):
        val = float(raw_val)
        return val if math.isfinite(val) else None
    s = str(raw_val).strip().replace("\u2212", "-")
    m = _NUM_PARSE_RE.search(s)
    if not m:
        return None
    try:
        val = float(m.group(0).replace(",", ""))
        return val if math.isfinite(val) else None
    except ValueError:
        return None


def active_provider_config(
    provider_override: str | None = None,
    base_url_override: str | None = None,
    model_override: str | None = None,
) -> tuple[str, str, str]:
    """Resolve (provider, base_url, model) from overrides or environment variables."""
    prov = (provider_override or os.environ.get("PCT_AI_PROVIDER") or DEFAULT_PROVIDER).strip().lower()
    if prov not in ("ollama", "gemini"):
        prov = DEFAULT_PROVIDER
    base_url = (
        base_url_override or os.environ.get("PCT_AI_BASE_URL") or DEFAULT_OLLAMA_BASE_URL
    ).strip().rstrip("/")
    env_model = (model_override or os.environ.get("PCT_AI_MODEL") or "").strip()
    if env_model:
        model = env_model
    else:
        model = DEFAULT_GEMINI_MODEL if prov == "gemini" else DEFAULT_OLLAMA_MODEL
    return prov, base_url, model


def format_ai_error(exc: BaseException, provider: str, secret: str | None = None) -> str:
    """Map HTTP, timeout, or connection errors to plain user-facing text with next steps."""
    if isinstance(exc, TimeoutError):
        return scrub_secret(
            f"{provider.title()} model request timed out. Try a shorter text, narrow the question, or use Step 1 validated sources.",
            secret,
        )
    if isinstance(exc, urllib.error.HTTPError):
        code = exc.code
        if code in (401, 403):
            return (
                "API authentication failed (HTTP 401/403). Check GEMINI_API_KEY in your shell, "
                "switch PCT_AI_PROVIDER=ollama, or use Step 1 validated sources."
            )
        if code == 404:
            return (
                f"{provider.title()} endpoint or model was not found (HTTP 404). "
                "Check PCT_AI_MODEL and PCT_AI_BASE_URL, pull the model, or use Step 1 validated sources."
            )
        if code == 429:
            return (
                "Rate limit or quota reached (HTTP 429). Wait briefly without rapid retries, "
                "or use Step 1 validated sources."
            )
        return scrub_secret(
            f"{provider.title()} returned HTTP {code}. Check service settings or use Step 1 validated sources.",
            secret,
        )
    if isinstance(exc, urllib.error.URLError):
        if provider == "ollama":
            return (
                "No local Ollama server answered at PCT_AI_BASE_URL. "
                "Start the local server, check PCT_AI_BASE_URL, or use Step 1 validated sources."
            )
        return "Could not connect to the external AI service. Check internet access or use Step 1 validated offline sources."
    return scrub_secret(
        f"{provider.title()} request failed cleanly. Check provider settings, try Paste text mode, or use Step 1 validated sources.",
        secret,
    )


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
    "coerce_float",
    "default_http_post",
    "format_ai_error",
    "parse_json_loose",
    "scrub_secret",
]
