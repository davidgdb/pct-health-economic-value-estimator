"""Unified AI provider router (Ollama local default + keyed REST web grounding).

Selects between 'ollama' (default) and 'gemini' via PCT_AI_PROVIDER using only the
Python 3.12 standard library. Never embeds, stores, logs, or echoes API keys.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import json
import os
from typing import Any

from engine.ai_agent import run_literature_agent
from engine.ai_http import EMPTY_QUESTION_MESSAGE
from engine.ai_ollama import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_PROVIDER,
    NO_KEY_MESSAGE,
    NO_TEXT_MESSAGE,
    AISearchResponse,
    AgentStepEvent,
    DroppedCandidate,
    PostFn,
    active_provider_config,
    call_ollama_chat,
    coerce_float,
    default_http_post,
    extract_from_text,
    format_ai_error,
    list_ollama_models,
    parse_json_loose,
    probe_ollama_version,
    resolve_ollama_model,
    scrub_secret,
    semantic_lookup_validated,
)
from engine.europe_pmc import FetchFn
from engine.guardrails import (
    AICandidate,
    detect_currency_and_year,
    normalize_ws,
    verify_quote_and_number,
)
from engine.params import PARAM_BY_NAME, STATUS_AI_UNCONFIRMED

GEMINI_REST_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _match_grounded_chunk_link(
    quote: str,
    g_meta: dict[str, Any],
    grounded_urls: dict[int, tuple[str, str]],
) -> tuple[str, str]:
    """Resolve a grounded chunk URI only when groundingSupports links that chunk to quote."""
    supports = g_meta.get("groundingSupports")
    if not isinstance(supports, list) or not quote or not grounded_urls:
        return "", ""
    norm_q = normalize_ws(quote).lower()
    for sup in supports:
        if not isinstance(sup, dict):
            continue
        seg = sup.get("segment") if isinstance(sup.get("segment"), dict) else {}
        seg_txt = normalize_ws(str(seg.get("text") or "")).lower()
        idxs = sup.get("groundingChunkIndices")
        if not seg_txt or not isinstance(idxs, list):
            continue
        if norm_q in seg_txt or seg_txt in norm_q:
            for idx in idxs:
                if isinstance(idx, int) and idx in grounded_urls:
                    return grounded_urls[idx]
    return "", ""


def _find_value_gemini(
    question: str,
    unit: str,
    context_note: str,
    model: str,
    timeout: float = 20.0,
    post_fn: PostFn | None = None,
) -> AISearchResponse:
    """Call REST generateContent with web search grounding behind GEMINI_API_KEY."""
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    full_q = f"{question.strip()} (Expected unit: {unit}. {context_note})".strip()
    if not api_key:
        return AISearchResponse(
            provider="gemini",
            model=model,
            exact_question=full_q,
            message=NO_KEY_MESSAGE,
            needs_api_key=True,
            trail=[AgentStepEvent(1, "plan", NO_KEY_MESSAGE, full_q)],
        )
    if not question or not question.strip():
        return AISearchResponse(
            provider="gemini",
            model=model,
            exact_question="",
            message=EMPTY_QUESTION_MESSAGE,
            trail=[AgentStepEvent(1, "plan", EMPTY_QUESTION_MESSAGE)],
        )

    prompt = (
        "Find peer-reviewed or official public hospital figures answering the question below.\n"
        "Return strict JSON only (no markdown prose): "
        "{\"candidates\": [{\"value\": number, \"unit\": \"string\", "
        "\"quote\": \"exact verbatim sentence from source\", \"source_title\": \"string\", "
        "\"journal\": \"string\", \"year\": \"YYYY\", \"link\": \"https://...\"}]}\n"
        "Every candidate MUST include an exact verbatim sentence containing the number and an https link. "
        "If none is verifiable, return {\"candidates\": []}.\n\n"
        f"QUESTION: {full_q}"
    )
    url = f"{GEMINI_REST_BASE}/{model}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.1},
    }
    poster = post_fn if post_fn is not None else default_http_post
    try:
        raw = poster(
            url,
            {"x-goog-api-key": api_key, "Accept": "application/json"},
            json.dumps(body).encode("utf-8"),
            timeout,
        )
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except Exception as exc:
        err = format_ai_error(exc, "gemini", secret=api_key)
        return AISearchResponse(
            provider="gemini",
            model=model,
            exact_question=full_q,
            error=err,
            trail=[AgentStepEvent(1, "error", err)],
            model_steps_used=1,
        )

    cands_list = data.get("candidates") if isinstance(data, dict) else None
    if not isinstance(cands_list, list) or not cands_list or not isinstance(cands_list[0], dict):
        return AISearchResponse(
            provider="gemini",
            model=model,
            exact_question=full_q,
            message="External AI service returned an empty response. Rephrase the question or use Step 1 validated sources.",
            trail=[AgentStepEvent(1, "error", "Empty candidates array in API response.")],
            model_steps_used=1,
        )

    first = cands_list[0]
    parts = ((first.get("content") or {}).get("parts")) or []
    text_out = scrub_secret(
        "\n".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)),
        api_key,
    )
    g_meta = first.get("groundingMetadata") if isinstance(first.get("groundingMetadata"), dict) else {}
    chunks = g_meta.get("groundingChunks") if isinstance(g_meta.get("groundingChunks"), list) else []
    grounded_urls: dict[int, tuple[str, str]] = {}
    for idx, ch in enumerate(chunks):
        if isinstance(ch, dict) and isinstance(ch.get("web"), dict):
            u = str(ch["web"].get("uri") or "").strip()
            t = str(ch["web"].get("title") or "").strip()
            if u.startswith(("https://", "http://")):
                grounded_urls[idx] = (u, t)
    valid_grounded_set = {u for u, _ in grounded_urls.values()}

    parsed = parse_json_loose(text_out)
    items = parsed.get("candidates", []) if isinstance(parsed, dict) else []
    if not isinstance(items, list):
        items = []

    is_prob = "prob" in unit.lower() or "prop" in unit.lower()
    kept: list[AICandidate] = []
    dropped: list[DroppedCandidate] = []
    trail = [AgentStepEvent(1, "search", f"Grounded web search returned {len(grounded_urls)} web chunk(s).")]
    for item in items:
        if not isinstance(item, dict):
            continue
        val = coerce_float(item.get("value"))
        c_unit = str(item.get("unit") or unit).strip()
        quote = scrub_secret(str(item.get("quote") or "").strip(), api_key)
        title = scrub_secret(str(item.get("source_title") or "").strip(), api_key)
        link = scrub_secret(str(item.get("link") or "").strip(), api_key)
        if grounded_urls and link not in valid_grounded_set:
            matched_u, fallback_title = _match_grounded_chunk_link(quote, g_meta, grounded_urls)
            link = matched_u
            title = title or fallback_title
        elif not link.startswith(("https://", "http://")):
            link, fallback_title = _match_grounded_chunk_link(quote, g_meta, grounded_urls)
            title = title or fallback_title
        if val is None or not quote or not link.startswith(("https://", "http://")):
            dropped.append(
                DroppedCandidate(str(item.get("value")), quote, title, "Missing number, verbatim quote, or https link.")
            )
            trail.append(AgentStepEvent(1, "candidate_dropped", "Dropped candidate missing number, quote, or link."))
            continue
        ok_num, reason = verify_quote_and_number(val, quote, quote, is_probability=is_prob)
        if not ok_num:
            dropped.append(DroppedCandidate(f"{val:g}", quote, title, reason))
            trail.append(AgentStepEvent(1, "candidate_dropped", f"Dropped {val:g}: {reason}"))
            continue
        yr = str(item.get("year") or "").strip()
        det_cur, det_py = detect_currency_and_year(c_unit, quote, yr)
        kept.append(
            AICandidate(
                value=val,
                unit=c_unit,
                quote=quote,
                source_title=title or "Grounded web source",
                link=link,
                journal=str(item.get("journal") or "").strip(),
                year=yr or det_py,
                price_year=det_py,
                currency=det_cur,
                status=STATUS_AI_UNCONFIRMED,
            )
        )
        trail.append(AgentStepEvent(1, "candidate_kept", f"Kept {val:g} {c_unit} with link and quote.", link))

    return AISearchResponse(
        provider="gemini",
        model=model,
        exact_question=full_q,
        candidates=kept,
        dropped=dropped,
        trail=trail,
        message=(
            f"Found {len(kept)} grounded candidate(s)."
            if kept
            else "No grounded candidate met quote and link checks. Try a more specific question or use Step 1 validated sources."
        ),
        model_steps_used=1,
        fetches_used=1,
    )


def find_value(
    question: str,
    unit: str,
    context: str | dict[str, Any] | None = None,
    *,
    provider: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    post_fn: PostFn | None = None,
    fetch_fn: FetchFn | None = None,
    tags_fetch_fn: FetchFn | None = None,
) -> AISearchResponse:
    """Unified hybrid AI search entry point routed by PCT_AI_PROVIDER ('ollama' or 'gemini')."""
    prov, cfg_url, cfg_model = active_provider_config(provider, base_url, model)
    ctx_dict: dict[str, Any] = context if isinstance(context, dict) else {}
    ctx_str = context if isinstance(context, str) else str(ctx_dict.get("setting_note") or "")
    param_name = str(ctx_dict.get("param_name") or "")
    is_prob = (
        bool(PARAM_BY_NAME[param_name].is_probability)
        if param_name in PARAM_BY_NAME
        else ("prob" in unit.lower() or "prop" in unit.lower())
    )

    if prov == "gemini":
        return _find_value_gemini(question, unit, ctx_str, cfg_model, post_fn=post_fn)

    mode = str(ctx_dict.get("mode") or "agent")
    if mode == "paste_text" or "source_text" in ctx_dict:
        return extract_from_text(
            question,
            unit,
            str(ctx_dict.get("source_text") or ""),
            source_title=str(ctx_dict.get("source_title") or "User-pasted source text"),
            is_probability=is_prob,
            base_url=cfg_url,
            model=cfg_model,
            post_fn=post_fn,
            tags_fetch_fn=tags_fetch_fn if tags_fetch_fn is not None else fetch_fn,
        )
    if mode == "semantic_validated":
        return semantic_lookup_validated(
            question,
            currency=str(ctx_dict.get("currency") or "USD"),
            base_url=cfg_url,
            model=cfg_model,
            post_fn=post_fn,
            tags_fetch_fn=tags_fetch_fn if tags_fetch_fn is not None else fetch_fn,
        )

    return run_literature_agent(
        question=question,
        unit=unit,
        currency=str(ctx_dict.get("currency") or "USD"),
        is_probability=is_prob,
        base_url=cfg_url,
        model=cfg_model,
        post_fn=post_fn,
        fetch_fn=fetch_fn,
        tags_fetch_fn=tags_fetch_fn,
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
    "GEMINI_REST_BASE",
    "NO_KEY_MESSAGE",
    "NO_TEXT_MESSAGE",
    "PostFn",
    "active_provider_config",
    "call_ollama_chat",
    "coerce_float",
    "default_http_post",
    "extract_from_text",
    "find_value",
    "format_ai_error",
    "list_ollama_models",
    "parse_json_loose",
    "probe_ollama_version",
    "resolve_ollama_model",
    "scrub_secret",
    "semantic_lookup_validated",
]
