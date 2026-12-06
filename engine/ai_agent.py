"""Agent-mode literature search loop for local Ollama models + Europe PMC.

Implements up to 4 model steps, 8 literature fetches, and 90 seconds per question
using Ollama /api/chat tool calling with a plain JSON-plan fallback and a fixed
search-open-extract fallback for small local models (such as llama3.2:latest).
Code verifies every quote and number and assigns only app-fetched URLs.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import time
from typing import Any

from engine.ai_agent_tools import (
    AGENT_TOOLS,
    AgentState,
    execute_agent_tool,
    judge_candidates,
)
from engine.ai_http import EMPTY_QUESTION_MESSAGE
from engine.ai_ollama import (
    AISearchResponse,
    AgentStepEvent,
    PostFn,
    active_provider_config,
    call_ollama_chat,
    format_ai_error,
    parse_json_loose,
    resolve_live_ollama_url,
    resolve_ollama_model,
)
from engine.europe_pmc import EuropePMCSource, FetchFn, build_keyword_query

MAX_AGENT_STEPS = 4
MAX_AGENT_FETCHES = 8
MAX_AGENT_SECONDS = 90.0

_VALID_TOOL_NAMES: frozenset[str] = frozenset(
    {"search_literature", "open_abstract", "open_full_text", "lookup_validated", "finish"}
)


def _extract_calls_from_response(resp: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Extract tool calls from native message.tool_calls or JSON-plan message.content."""
    msg = resp.get("message") if isinstance(resp.get("message"), dict) else {}
    raw_calls = msg.get("tool_calls")
    calls: list[tuple[str, dict[str, Any]]] = []
    if isinstance(raw_calls, list):
        for tc in raw_calls:
            if isinstance(tc, dict) and isinstance(tc.get("function"), dict):
                fn = tc["function"]
                t_name = str(fn.get("name") or "").strip()
                t_args = fn.get("arguments")
                if isinstance(t_args, str):
                    t_args = parse_json_loose(t_args)
                if t_name in _VALID_TOOL_NAMES and isinstance(t_args, dict):
                    calls.append((t_name, t_args))
    if calls:
        return calls

    content = str(msg.get("content") or "").strip()
    parsed = parse_json_loose(content)
    if isinstance(parsed, dict):
        t_name = str(parsed.get("tool") or parsed.get("action") or parsed.get("name") or "").strip()
        t_args = parsed.get("arguments") if isinstance(parsed.get("arguments"), dict) else parsed.get("args")
        if t_name in _VALID_TOOL_NAMES and isinstance(t_args, dict):
            return [(t_name, t_args)]
        if t_name in _VALID_TOOL_NAMES:
            return [(t_name, parsed)]
        if isinstance(parsed.get("candidates"), list):
            return [("finish", {"candidates": parsed["candidates"]})]
    return []


def _run_fixed_fallback(
    state: AgentState,
    pmc: EuropePMCSource,
    cfg_url: str,
    chosen_model: str,
    max_steps: int,
    max_fetches: int,
    max_seconds: float,
    model_timeout: float,
    post_fn: PostFn | None,
) -> None:
    """Deterministic fallback: search keywords, open top 5 abstracts, and extract in 1 call."""
    step_label = min(max_steps, state.model_steps + 1)
    state.trail.append(
        AgentStepEvent(
            step_label,
            "fallback",
            "Activated fixed fallback plan: keyword search -> open top 5 abstracts -> extract.",
        )
    )
    if (
        not state.last_search_hits
        and state.fetches_used < max_fetches
        and state.remaining_seconds(max_seconds) > 0.5
    ):
        kw_query = build_keyword_query(state.question)
        execute_agent_tool(
            "search_literature", {"query": kw_query}, state, pmc, step_label, max_fetches, max_seconds
        )
        if state.offline_error:
            return

    opened_count = 0
    for hit in state.last_search_hits:
        if opened_count >= 5:
            break
        if hit.abstract_text:
            if hit.paper_id not in state.opened_texts:
                execute_agent_tool(
                    "open_abstract", {"id": hit.paper_id}, state, pmc, step_label, max_fetches, max_seconds
                )
            opened_count += 1

    if (
        not state.opened_texts
        or state.model_steps >= max_steps
        or state.remaining_seconds(max_seconds) <= 1.0
    ):
        return

    bundles = [
        f"[PAPER_ID: {pid}] Title: {h.title} ({h.pub_year})\nAbstract: {txt}"
        for pid, (txt, h) in list(state.opened_texts.items())[:5]
        if txt
    ]
    if not bundles:
        return

    prompt = (
        "Extract ONLY numbers explicitly stated in the opened abstracts below that directly answer QUESTION.\n"
        "Never guess or invent. Copy quote character-for-character from the abstract.\n"
        "Return strict JSON: {\"reason\": \"short check\", \"found\": true or false, "
        "\"candidates\": [{\"paper_id\": \"exact PAPER_ID\", \"value\": number, \"unit\": \"string\", "
        "\"quote\": \"exact verbatim sentence from that abstract\"}]}\n\n"
        f"QUESTION: {state.question}\nEXPECTED UNIT: {state.unit}\n\n" + "\n\n".join(bundles)
    )
    state.model_steps += 1
    rem_t = max(1.0, min(model_timeout, state.remaining_seconds(max_seconds)))
    try:
        resp = call_ollama_chat(
            cfg_url,
            chosen_model,
            [{"role": "user", "content": prompt}],
            json_mode=True,
            timeout=rem_t,
            post_fn=post_fn,
        )
    except Exception as exc:
        err = format_ai_error(exc, "ollama")
        state.offline_error = err
        state.trail.append(AgentStepEvent(state.model_steps, "error", err))
        return

    parsed = parse_json_loose(str((resp.get("message") or {}).get("content") or ""))
    if (
        isinstance(parsed, dict)
        and parsed.get("found") is not False
        and isinstance(parsed.get("candidates"), list)
    ):
        judge_candidates(parsed["candidates"], state, state.model_steps)


def run_literature_agent(
    question: str,
    unit: str,
    *,
    currency: str = "USD",
    is_probability: bool = False,
    base_url: str | None = None,
    model: str | None = None,
    max_model_steps: int = MAX_AGENT_STEPS,
    max_fetches: int = MAX_AGENT_FETCHES,
    max_seconds: float = MAX_AGENT_SECONDS,
    model_timeout: float = 120.0,
    post_fn: PostFn | None = None,
    fetch_fn: FetchFn | None = None,
    tags_fetch_fn: FetchFn | None = None,
) -> AISearchResponse:
    """Drive bounded local-model literature search on Europe PMC with code verification."""
    _, raw_url, cfg_model = active_provider_config("ollama", base_url, model)
    if not question or not question.strip():
        return AISearchResponse(
            provider="ollama",
            model=cfg_model,
            exact_question="",
            message=EMPTY_QUESTION_MESSAGE,
            trail=[AgentStepEvent(1, "plan", EMPTY_QUESTION_MESSAGE)],
        )
    cfg_url = resolve_live_ollama_url(raw_url, base_url, post_fn, tags_fetch_fn if tags_fetch_fn is not None else fetch_fn)
    chosen_model = resolve_ollama_model(
        cfg_url,
        cfg_model,
        fetch_fn=tags_fetch_fn,
        skip_network=(post_fn is not None),
    )
    pmc = EuropePMCSource(fetch_fn=fetch_fn)
    state = AgentState(question.strip(), unit, currency, is_probability)

    sys_prompt = (
        "You are a careful health-economics research agent. Use tools step by step (at most 4 steps):\n"
        "1) Search peer-reviewed papers with search_literature(query) using concise medical keywords.\n"
        "2) Open relevant papers with open_abstract(id) or open_full_text(id) for open-access PMCIDs.\n"
        "3) Call finish(candidates) with exact verbatim sentences and numbers from opened papers, "
        "or refine your query if nothing matched. Never invent numbers, quotes, or paper IDs."
    )
    user_prompt = f"Question: {state.question}\nExpected unit: {unit}\nActive currency: {currency}"
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_prompt},
    ]

    use_native_tools = True
    need_fixed_fallback = False

    while state.model_steps < max_model_steps:
        rem = state.remaining_seconds(max_seconds)
        if rem <= 1.0:
            state.trail.append(AgentStepEvent(state.model_steps, "limit_stop", "Stopped at 90-second time limit."))
            break
        if state.fetches_used >= max_fetches:
            state.trail.append(AgentStepEvent(state.model_steps, "limit_stop", "Stopped at 8-fetch limit."))
            break

        # If a small model spent earlier steps searching without opening or extracting, reserve the
        # final model step for deterministic abstract opening + structured JSON extraction.
        if (
            max_model_steps >= 3
            and state.model_steps == max_model_steps - 1
            and not state.kept
        ):
            need_fixed_fallback = True
            break

        step_idx = state.model_steps + 1
        call_timeout = max(1.0, min(model_timeout, rem))
        state.model_steps += 1
        try:
            if use_native_tools:
                resp = call_ollama_chat(
                    cfg_url, chosen_model, messages, tools=AGENT_TOOLS, timeout=call_timeout, post_fn=post_fn
                )
            else:
                json_hint = (
                    "Return JSON for your next tool action: "
                    "{\"tool\": \"search_literature\"|\"open_abstract\"|\"open_full_text\"|\"lookup_validated\"|\"finish\", "
                    "\"args\": {...}}"
                )
                resp = call_ollama_chat(
                    cfg_url,
                    chosen_model,
                    [*messages, {"role": "user", "content": json_hint}],
                    json_mode=True,
                    timeout=call_timeout,
                    post_fn=post_fn,
                )
        except Exception as exc:
            if use_native_tools and "400" in str(exc):
                use_native_tools = False
                state.model_steps -= 1
                state.trail.append(
                    AgentStepEvent(step_idx, "plan", "Model lacks native tool calling; switched to JSON-plan mode.")
                )
                continue
            err = format_ai_error(exc, "ollama")
            state.offline_error = err
            state.trail.append(AgentStepEvent(step_idx, "error", err))
            break

        calls = _extract_calls_from_response(resp)
        if not calls:
            state.trail.append(AgentStepEvent(step_idx, "plan", "Model returned no usable tool call."))
            need_fixed_fallback = True
            break

        assistant_msg = resp.get("message")
        if isinstance(assistant_msg, dict):
            messages.append(assistant_msg)

        finished = False
        for t_name, t_args in calls:
            obs_json, done_flag = execute_agent_tool(
                t_name, t_args, state, pmc, step_idx, max_fetches, max_seconds
            )
            messages.append({"role": "tool", "tool_name": t_name, "content": obs_json})
            if done_flag:
                finished = True
                break
        if finished:
            if not state.opened_texts and not state.offline_error:
                need_fixed_fallback = True
            break

    if (
        (need_fixed_fallback or (not state.kept and (not state.opened_texts or state.last_search_hits)))
        and not state.offline_error
        and state.model_steps < max_model_steps
    ):
        _run_fixed_fallback(
            state, pmc, cfg_url, chosen_model, max_model_steps, max_fetches, max_seconds, model_timeout, post_fn
        )

    elapsed = time.monotonic() - state.start_mono
    if state.offline_error:
        msg = state.offline_error
    elif state.kept:
        msg = f"Agent verified {len(state.kept)} candidate(s) across {len(state.opened_texts)} opened paper(s)."
    elif state.fetches_used > 0 and not state.hits_by_key:
        msg = (
            "Literature search returned 0 matching papers. Broaden the question keywords, "
            "switch to Paste text mode, or use Step 1 validated sources."
        )
    else:
        msg = (
            f"No verified candidate passed quote and number checks ({len(state.opened_texts)} paper(s) opened). "
            "Refine the question, switch to Paste text mode with a paper excerpt, or use Step 1 validated sources."
        )
    return AISearchResponse(
        provider="ollama",
        model=chosen_model,
        exact_question=state.question,
        candidates=state.kept,
        validated_hits=state.validated_hits,
        dropped=state.dropped,
        trail=state.trail,
        message=msg,
        error=state.offline_error,
        model_steps_used=state.model_steps,
        fetches_used=state.fetches_used,
        elapsed_seconds=round(elapsed, 3),
    )


__all__ = [
    "MAX_AGENT_FETCHES",
    "MAX_AGENT_SECONDS",
    "MAX_AGENT_STEPS",
    "run_literature_agent",
]
