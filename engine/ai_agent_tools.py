"""Tool schemas, bounded state, and deterministic code judge for the literature agent.

Executes search_literature, open_abstract, open_full_text, lookup_validated, and
finish sequentially, verifying every quote and number against opened paper text and
assigning only app-fetched URLs.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import json
import time
from typing import Any

from engine.ai_ollama import AgentStepEvent, DroppedCandidate, coerce_float
from engine.europe_pmc import (
    EuropePMCSource,
    LiteratureHit,
    build_keyword_query,
    format_literature_error,
)
from engine.guardrails import (
    AICandidate,
    detect_currency_and_year,
    normalize_ws,
    verify_quote_and_number,
)
from engine.params import STATUS_AI_UNCONFIRMED
from engine.source_finder import ValidatedSourceHit, search_validated_sources

AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "lookup_validated",
            "description": "Search the shipped validated clinical and cost source catalog first.",
            "parameters": {
                "type": "object",
                "properties": {"term": {"type": "string", "description": "Keyword to match"}},
                "required": ["term"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_literature",
            "description": "Search peer-reviewed papers on Europe PMC.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search terms"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_abstract",
            "description": "Open the abstract of a paper from search_literature by its id.",
            "parameters": {
                "type": "object",
                "properties": {"id": {"type": "string", "description": "Paper ID, PMID, or PMCID"}},
                "required": ["id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_full_text",
            "description": "Open matching full-text XML passages for an open-access PMCID.",
            "parameters": {
                "type": "object",
                "properties": {"id": {"type": "string", "description": "PMCID such as PMC13814379"}},
                "required": ["id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Submit extracted candidates with verbatim sentence quotes from opened papers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "candidates": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "paper_id": {"type": "string"},
                                "value": {"type": "number"},
                                "unit": {"type": "string"},
                                "quote": {"type": "string"},
                            },
                            "required": ["paper_id", "value", "unit", "quote"],
                        },
                    }
                },
                "required": ["candidates"],
            },
        },
    },
]


class AgentState:
    """Mutable state for a single bounded run_literature_agent invocation."""

    def __init__(self, question: str, unit: str, currency: str, is_probability: bool) -> None:
        self.question = question
        self.unit = unit
        self.currency = currency
        self.is_probability = is_probability
        self.start_mono = time.monotonic()
        self.model_steps = 0
        self.fetches_used = 0
        self.hits_by_key: dict[str, LiteratureHit] = {}
        self.last_search_hits: list[LiteratureHit] = []
        self.opened_texts: dict[str, tuple[str, LiteratureHit]] = {}
        self.validated_hits: list[ValidatedSourceHit] = []
        self.kept: list[AICandidate] = []
        self.dropped: list[DroppedCandidate] = []
        self.trail: list[AgentStepEvent] = []
        self.offline_error: str | None = None

    def remaining_seconds(self, limit_s: float) -> float:
        """Return remaining wall-clock budget in seconds."""
        return limit_s - (time.monotonic() - self.start_mono)

    def register_hit(self, hit: LiteratureHit) -> None:
        """Index a fetched LiteratureHit by canonical paper_id, PMID, and PMCID."""
        for k in (hit.paper_id, hit.pmid, hit.pmcid):
            if k:
                self.hits_by_key[k] = hit


def judge_candidates(
    raw_cands: list[Any], state: AgentState, step_num: int
) -> None:
    """Verify every proposed candidate against opened paper text and app-fetched links."""
    seen_sigs = {(round(c.value, 6), normalize_ws(c.quote)) for c in state.kept}
    for raw in raw_cands:
        if not isinstance(raw, dict):
            continue
        pid = str(raw.get("paper_id") or raw.get("id") or "").strip()
        val = coerce_float(raw.get("value"))
        c_unit = str(raw.get("unit") or state.unit).strip()
        quote = str(raw.get("quote") or raw.get("sentence") or "").strip()

        if val is None or not c_unit:
            state.dropped.append(
                DroppedCandidate(str(raw.get("value")), quote, pid, "Missing finite number or unit.")
            )
            state.trail.append(
                AgentStepEvent(step_num, "candidate_dropped", "Dropped candidate: missing finite number or unit.")
            )
            continue

        matched_entry: tuple[str, LiteratureHit] | None = None
        if pid in state.hits_by_key:
            canon_id = state.hits_by_key[pid].paper_id
            matched_entry = state.opened_texts.get(canon_id)
        elif pid in state.opened_texts:
            matched_entry = state.opened_texts[pid]

        if matched_entry is None and quote:
            norm_q = normalize_ws(quote)
            for opened_txt, hit_obj in state.opened_texts.values():
                if quote in opened_txt or (len(norm_q) >= 8 and norm_q in normalize_ws(opened_txt)):
                    matched_entry = (opened_txt, hit_obj)
                    break

        if matched_entry is None:
            reason = f"Paper '{pid or 'unspecified'}' was never opened or does not contain the quote."
            state.dropped.append(DroppedCandidate(f"{val:g}", quote, pid, reason))
            state.trail.append(
                AgentStepEvent(step_num, "candidate_dropped", f"Dropped {val:g}: {reason}", quote)
            )
            continue

        opened_txt, hit = matched_entry
        ok, reason = verify_quote_and_number(
            val, quote, opened_txt, is_probability=state.is_probability
        )
        if not ok:
            state.dropped.append(DroppedCandidate(f"{val:g}", quote, hit.title, reason))
            state.trail.append(
                AgentStepEvent(
                    step_num, "candidate_dropped", f"Dropped {val:g} from {hit.paper_id}: {reason}", quote
                )
            )
            continue

        sig = (round(val, 6), normalize_ws(quote))
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)
        det_cur, det_py = detect_currency_and_year(c_unit, quote, hit.pub_year)
        state.kept.append(
            AICandidate(
                value=val,
                unit=c_unit,
                quote=quote,
                source_title=hit.title,
                link=hit.url,
                journal=hit.journal,
                year=hit.pub_year,
                price_year=det_py,
                currency=det_cur,
                paper_id=hit.paper_id,
                status=STATUS_AI_UNCONFIRMED,
            )
        )
        state.trail.append(
            AgentStepEvent(
                step_num,
                "candidate_kept",
                f"Kept {val:g} {c_unit} from {hit.paper_id} ({hit.pub_year}) - quote & number verified.",
                f"{hit.url} | \"{quote}\"",
            )
        )


def execute_agent_tool(
    name: str,
    args: dict[str, Any],
    state: AgentState,
    pmc: EuropePMCSource,
    step_num: int,
    max_fetches: int,
    max_seconds: float,
) -> tuple[str, bool]:
    """Execute one agent tool sequentially; return (json_observation, should_finish)."""
    if name == "lookup_validated":
        term = str(args.get("term") or "").strip()
        v_hits = search_validated_sources(query=term, currency=state.currency)[:5]
        for vh in v_hits:
            if vh not in state.validated_hits:
                state.validated_hits.append(vh)
        state.trail.append(
            AgentStepEvent(step_num, "validated_lookup", f"lookup_validated('{term}') -> {len(v_hits)} hit(s).")
        )
        obs = [
            {"hit_id": h.hit_id, "param": h.param_name, "value": h.value, "unit": h.unit, "source": h.source}
            for h in v_hits
        ]
        return json.dumps({"validated_hits": obs}), False

    if name == "search_literature":
        query = str(args.get("query") or "").strip() or build_keyword_query(state.question)
        if state.fetches_used >= max_fetches or state.remaining_seconds(max_seconds) <= 0.5:
            state.trail.append(AgentStepEvent(step_num, "limit_stop", "Fetch or time budget reached before search."))
            return json.dumps({"error": "Fetch limit reached"}), False
        state.fetches_used += 1
        t_out = max(1.0, min(20.0, state.remaining_seconds(max_seconds)))
        try:
            hits = pmc.search(query, max_hits=10, timeout=t_out)
        except Exception as exc:
            err = format_literature_error(exc)
            state.offline_error = err
            state.trail.append(AgentStepEvent(step_num, "error", f"search_literature('{query}'): {err}"))
            return json.dumps({"error": err}), True
        state.last_search_hits = hits
        for h in hits:
            state.register_hit(h)
        state.trail.append(
            AgentStepEvent(step_num, "search", f"search_literature('{query}') -> {len(hits)} paper(s).")
        )
        summary = [
            {
                "id": h.paper_id, "title": h.title, "journal": h.journal, "year": h.pub_year,
                "has_abstract": bool(h.abstract_text), "is_open_access": h.is_open_access,
            }
            for h in hits
        ]
        return json.dumps({"papers": summary}), False

    if name in ("open_abstract", "open_full_text"):
        pid = str(args.get("id") or args.get("paper_id") or "").strip()
        hit = state.hits_by_key.get(pid)
        if hit is None and pid and state.fetches_used < max_fetches and state.remaining_seconds(max_seconds) > 0.5:
            state.fetches_used += 1
            try:
                found = pmc.search(pid, max_hits=3, timeout=max(1.0, min(20.0, state.remaining_seconds(max_seconds))))
                for fh in found:
                    state.register_hit(fh)
                hit = state.hits_by_key.get(pid) or (found[0] if found else None)
            except Exception as exc:
                state.offline_error = format_literature_error(exc)
        if hit is None:
            state.trail.append(AgentStepEvent(step_num, name, f"{name}('{pid}'): paper ID not found."))
            return json.dumps({"error": f"Unknown paper id {pid}"}), False

        if name == "open_full_text":
            passages = ""
            if hit.pmcid and state.fetches_used < max_fetches and state.remaining_seconds(max_seconds) > 0.5:
                state.fetches_used += 1
                kws = build_keyword_query(state.question, max_terms=8).split()
                try:
                    passages = pmc.fetch_full_text(
                        hit.pmcid, kws, timeout=max(1.0, min(20.0, state.remaining_seconds(max_seconds)))
                    )
                except Exception:
                    passages = ""
            full_txt = "\n".join(p for p in (hit.abstract_text, passages) if p).strip()
            state.opened_texts[hit.paper_id] = (full_txt, hit)
            state.trail.append(
                AgentStepEvent(
                    step_num, "open_full_text",
                    f"Opened full text for {hit.paper_id}: '{hit.title[:75]}' ({len(full_txt)} chars).",
                    hit.url,
                )
            )
            return json.dumps({"id": hit.paper_id, "title": hit.title, "year": hit.pub_year, "text": full_txt[:3600]}), False

        state.opened_texts[hit.paper_id] = (hit.abstract_text, hit)
        state.trail.append(
            AgentStepEvent(
                step_num, "open_abstract",
                f"Opened abstract for {hit.paper_id}: '{hit.title[:75]}' ({len(hit.abstract_text)} chars).",
                hit.url,
            )
        )
        return json.dumps({"id": hit.paper_id, "title": hit.title, "year": hit.pub_year, "abstract": hit.abstract_text}), False

    if name == "finish":
        cands = args.get("candidates")
        judge_candidates(cands if isinstance(cands, list) else [], state, step_num)
        return json.dumps({"kept": len(state.kept), "dropped": len(state.dropped)}), True

    return json.dumps({"error": f"Unknown tool {name}"}), False


__all__ = [
    "AGENT_TOOLS",
    "AgentState",
    "execute_agent_tool",
    "judge_candidates",
]
