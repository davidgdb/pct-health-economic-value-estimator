"""Semantic catalog matching and code-verified text extraction for local Ollama.

Performs two honest local-model tasks that never invent numbers from memory:
(1) Semantic matching of free-text questions to shipped VALIDATED_CATALOG rows.
(2) Extraction from user-supplied text verified in code by verify_quote_and_number.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from engine.ai_http import (
    EMPTY_QUESTION_MESSAGE,
    NO_TEXT_MESSAGE,
    AISearchResponse,
    AgentStepEvent,
    DroppedCandidate,
    PostFn,
    active_provider_config,
    coerce_float,
    format_ai_error,
    parse_json_loose,
)
from engine.europe_pmc import FetchFn
from engine.guardrails import (
    AICandidate,
    detect_currency_and_year,
    verify_quote_and_number,
)
from engine.params import STATUS_AI_UNCONFIRMED
from engine.source_finder import VALIDATED_CATALOG

_TEST_TOPIC_TOKENS: tuple[str, ...] = (
    "pct",
    "procalcitonin",
    "test",
    "assay",
    "biomarker",
    "84145",
)


def semantic_lookup_validated(
    question: str,
    currency: str = "USD",
    *,
    base_url: str | None = None,
    model: str | None = None,
    timeout: float = 120.0,
    post_fn: PostFn | None = None,
    tags_fetch_fn: FetchFn | None = None,
) -> AISearchResponse:
    """Match a free-text question to shipped validated rows via Ollama without inventing values."""
    from engine.ai_ollama import call_ollama_chat, resolve_live_ollama_url, resolve_ollama_model

    _, raw_url, cfg_model = active_provider_config("ollama", base_url, model)
    if not question or not question.strip():
        return AISearchResponse(
            provider="ollama",
            model=cfg_model,
            exact_question="",
            message=EMPTY_QUESTION_MESSAGE,
            trail=[AgentStepEvent(1, "plan", EMPTY_QUESTION_MESSAGE)],
        )
    cfg_url = resolve_live_ollama_url(raw_url, base_url, post_fn, tags_fetch_fn)
    chosen_model = resolve_ollama_model(
        cfg_url, cfg_model, fetch_fn=tags_fetch_fn, skip_network=(post_fn is not None)
    )
    eligible = [h for h in VALIDATED_CATALOG if h.currency is None or h.currency == currency]
    catalog_lines = [
        f"- id={h.hit_id} | param={h.param_name} ({h.param_label}) | option={h.option_label} | unit={h.unit}"
        for h in eligible
    ]
    prompt = (
        "Select up to 5 catalog row IDs that best match the user's question. "
        "Never invent IDs or numbers. Return JSON: {\"hit_ids\": [\"...\"]}.\n\n"
        f"QUESTION: {question.strip()}\n\nCATALOG:\n" + "\n".join(catalog_lines)
    )
    try:
        resp = call_ollama_chat(
            cfg_url,
            chosen_model,
            [{"role": "user", "content": prompt}],
            json_mode=True,
            timeout=timeout,
            post_fn=post_fn,
        )
    except Exception as exc:
        err = format_ai_error(exc, "ollama")
        return AISearchResponse(
            provider="ollama",
            model=chosen_model,
            exact_question=question,
            error=err,
            trail=[AgentStepEvent(1, "error", err)],
            model_steps_used=1,
        )

    data = parse_json_loose(str((resp.get("message") or {}).get("content") or ""))
    raw_ids = data.get("hit_ids", []) if isinstance(data, dict) else []
    by_id = {h.hit_id: h for h in eligible}
    matched = [by_id[str(hid)] for hid in raw_ids if isinstance(hid, str) and str(hid) in by_id]
    return AISearchResponse(
        provider="ollama",
        model=chosen_model,
        exact_question=question,
        validated_hits=matched,
        message=(
            f"Matched {len(matched)} validated source row(s)."
            if matched
            else "No semantic match in validated catalog. Try broader keywords in Step 1 above, or switch to Agent literature search."
        ),
        trail=[
            AgentStepEvent(
                1,
                "validated_lookup",
                f"Semantic lookup inspected {len(eligible)} validated rows and matched {len(matched)}.",
            )
        ],
        model_steps_used=1,
    )


def extract_from_text(
    question: str,
    unit: str,
    source_text: str,
    *,
    source_title: str = "User-pasted source text",
    source_link: str = "",
    source_journal: str = "",
    source_year: str = "",
    is_probability: bool = False,
    base_url: str | None = None,
    model: str | None = None,
    timeout: float = 120.0,
    post_fn: PostFn | None = None,
    tags_fetch_fn: FetchFn | None = None,
) -> AISearchResponse:
    """Extract numeric candidates from user-supplied text via Ollama and verify quotes in code."""
    from engine.ai_ollama import call_ollama_chat, resolve_live_ollama_url, resolve_ollama_model

    _, raw_url, cfg_model = active_provider_config("ollama", base_url, model)
    if not source_text or not source_text.strip():
        return AISearchResponse(
            provider="ollama",
            model=cfg_model,
            exact_question=question,
            message=NO_TEXT_MESSAGE,
            needs_source_text=True,
            trail=[AgentStepEvent(1, "plan", NO_TEXT_MESSAGE)],
        )
    if not question or not question.strip():
        return AISearchResponse(
            provider="ollama",
            model=cfg_model,
            exact_question="",
            message=EMPTY_QUESTION_MESSAGE,
            trail=[AgentStepEvent(1, "plan", EMPTY_QUESTION_MESSAGE)],
        )

    cfg_url = resolve_live_ollama_url(raw_url, base_url, post_fn, tags_fetch_fn)
    chosen_model = resolve_ollama_model(
        cfg_url, cfg_model, fetch_fn=tags_fetch_fn, skip_network=(post_fn is not None)
    )
    clean_src = source_text.strip()
    prompt = (
        "You extract ONLY explicitly stated numbers from SOURCE TEXT. Never use outside memory.\n"
        "First check whether SOURCE TEXT explicitly states a numeric figure for the EXACT parameter in QUESTION "
        "(do NOT substitute a different cost or clinical metric; e.g., ICU day cost is NOT PCT test price).\n"
        "Return strict JSON with this schema:\n"
        "{\"reason\": \"brief check\", \"found\": true or false, "
        "\"candidates\": [{\"value\": number, \"unit\": \"string\", \"quote\": \"exact verbatim sentence from SOURCE TEXT\", \"year\": \"YYYY or empty\"}]}\n"
        "If not explicitly stated in SOURCE TEXT, set \"found\": false and \"candidates\": [].\n\n"
        f"QUESTION: {question.strip()}\nEXPECTED UNIT: {unit}\n"
        f"--- BEGIN SOURCE TEXT ---\n{clean_src}\n--- END SOURCE TEXT ---"
    )
    try:
        resp = call_ollama_chat(
            cfg_url,
            chosen_model,
            [{"role": "user", "content": prompt}],
            json_mode=True,
            timeout=timeout,
            post_fn=post_fn,
        )
    except Exception as exc:
        err = format_ai_error(exc, "ollama")
        return AISearchResponse(
            provider="ollama",
            model=chosen_model,
            exact_question=question,
            error=err,
            trail=[AgentStepEvent(1, "error", err)],
            model_steps_used=1,
        )

    parsed = parse_json_loose(str((resp.get("message") or {}).get("content") or ""))
    raw_items = (
        parsed["candidates"]
        if (
            isinstance(parsed, dict)
            and parsed.get("found") is not False
            and isinstance(parsed.get("candidates"), list)
        )
        else []
    )
    kept: list[AICandidate] = []
    dropped: list[DroppedCandidate] = []
    trail = [
        AgentStepEvent(1, "extract", f"Model '{chosen_model}' read {len(clean_src)} chars of source text.")
    ]
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        val = coerce_float(item.get("value"))
        c_unit = str(item.get("unit") or unit).strip()
        quote = str(item.get("quote") or item.get("sentence") or "").strip()
        yr = str(item.get("year") or source_year).strip()
        if val is None or not c_unit:
            dropped.append(
                DroppedCandidate(str(item.get("value")), quote, source_title, "Missing finite number or unit.")
            )
            trail.append(AgentStepEvent(1, "candidate_dropped", "Dropped candidate: missing finite number or unit."))
            continue
        ok, reason = verify_quote_and_number(val, quote, clean_src, is_probability=is_probability)
        if ok and ("/test" in unit.lower() or "tests/" in unit.lower()):
            if not any(tok in clean_src.lower() for tok in _TEST_TOPIC_TOKENS):
                ok = False
                reason = "Source text does not mention procalcitonin, tests, or assays."
        if not ok:
            dropped.append(DroppedCandidate(f"{val:g}", quote, source_title, reason))
            trail.append(AgentStepEvent(1, "candidate_dropped", f"Dropped {val:g} ({c_unit}): {reason}", quote))
            continue
        det_cur, det_py = detect_currency_and_year(c_unit, quote, yr)
        kept.append(
            AICandidate(
                value=val,
                unit=c_unit,
                quote=quote,
                source_title=source_title,
                link=source_link,
                journal=source_journal,
                year=yr or det_py,
                price_year=det_py,
                currency=det_cur,
                status=STATUS_AI_UNCONFIRMED,
            )
        )
        trail.append(AgentStepEvent(1, "candidate_kept", f"Kept {val:g} {c_unit} (quote & number verified).", quote))

    msg = (
        f"Verified {len(kept)} candidate(s) from source text."
        if kept
        else (
            "No verified candidate found in the provided text. Paste a sentence that explicitly "
            "states the number and unit for this parameter, or use Step 1 validated sources."
        )
    )
    return AISearchResponse(
        provider="ollama",
        model=chosen_model,
        exact_question=question,
        candidates=kept,
        dropped=dropped,
        trail=trail,
        message=msg,
        model_steps_used=1,
    )


__all__ = ["extract_from_text", "semantic_lookup_validated"]
