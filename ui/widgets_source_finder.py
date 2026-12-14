"""Candidate cards, audit trail, and validated hit widgets for the Source Finder view.

Displays code-verified AI candidates with quote, link, currency/year badges, range
and unit guardrails, replace-validated warnings, human confirmation, and audit trails.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from engine.ai_ollama import AISearchResponse
from engine.guardrails import (
    AICandidate,
    UndoEntry,
    check_candidate_guardrails,
    confirm_ai_candidate,
)
from engine.model import ModelSettings, apply_stay_mode, run_model
from engine.params import PARAM_BY_NAME, STATUS_AI_UNCONFIRMED
from engine.source_finder import ValidatedSourceHit, apply_validated_hit
from ui.helpers import clear_input_widget_keys, fmt_money
from ui.i18n import tr


def commit_state_transition(
    param_name: str,
    next_inputs: dict[str, float | None],
    next_settings: ModelSettings,
    next_meta: dict[str, dict[str, str]],
    prev_stay_mode: str,
) -> None:
    """Persist updated model state, clear cached widget keys, and rerun cleanly."""
    st.session_state["model_inputs"] = next_inputs
    st.session_state["model_meta"] = next_meta
    st.session_state["model_settings"] = next_settings
    clear_input_widget_keys(st.session_state, [param_name])
    for k in [k for k in list(st.session_state.keys()) if str(k).startswith("sf_ack_")]:
        st.session_state.pop(k, None)
    if next_settings.stay_mode != prev_stay_mode:
        st.session_state["_pending_stay_widget_val"] = next_settings.stay_mode
    st.rerun()


def _short_source(source: str) -> str:
    """Return the citation part of a source string, without the file path in front."""
    if "(" in source and source.rstrip().endswith(")"):
        return source[source.index("(") + 1 : source.rstrip().rindex(")")]
    return source


def render_validated_hits_list(
    hits: list[ValidatedSourceHit],
    inputs: dict[str, float | None],
    settings: ModelSettings,
    meta: dict[str, dict[str, str]],
    undo_stack: list[UndoEntry],
    key_prefix: str = "sf_val",
    show_count: bool = True,
    lang: str = "en",
) -> None:
    """Render shipped validated source hits with one-click Apply buttons.

    Every hit passed in is drawn, so any count shown matches the rows on screen.
    show_count: set False when the caller already shows its own count caption.
    """
    if not hits:
        st.info(
            "No shipped validated source matched this filter. Clear the keyword or parameter filter above, "
            "or use Step 2 below to search peer-reviewed literature or extract from pasted text."
        )
        return

    details = bool(st.session_state.get("sf_show_details", False))
    if show_count:
        st.caption(tr("sf_list_count", lang).format(n=len(hits), cur=settings.currency))
    note = st.session_state.get("sf_applied_note")
    for hit in hits:
        spec = PARAM_BY_NAME[hit.param_name]
        cur_val = inputs.get(hit.param_name)
        cur_meta = dict(meta.get(hit.param_name, {"source": spec.source, "status": spec.status, "unit": spec.unit}))
        btn_key = f"{key_prefix}_{hit.hit_id}"
        with st.container(border=True):
            c_info, c_btn = st.columns([3, 1.1], vertical_alignment="center")
            with c_info:
                name_txt = f" (`{hit.param_name}`)" if details else ""
                st.markdown(
                    f"**{hit.param_label}**{name_txt}: **{hit.value:g}** {hit.unit}  \n{hit.option_label}"
                )
                src_txt = hit.source if details else _short_source(hit.source)
                st.caption(f"Source: {src_txt} | Status: {hit.status}")
            with c_btn:
                if st.button(tr("sf_apply_btn", lang), key=btn_key, width="stretch"):
                    next_in, next_cfg, next_meta = apply_validated_hit(hit, inputs, settings, meta)
                    undo_stack.append(
                        UndoEntry(
                            param_name=hit.param_name,
                            previous_value=cur_val,
                            previous_meta=cur_meta,
                            previous_stay_mode=settings.stay_mode,
                            previous_adherence_locked=settings.adherence_locked,
                            applied_value=float(hit.value),
                            applied_status=hit.status,
                        )
                    )
                    new_res = run_model(next_in, next_cfg)
                    res_txt = (
                        f" Result now {fmt_money(new_res.headline_net_per_patient, new_res.currency, signed=True)} per patient."
                        if new_res.can_compute
                        else " The result still needs other inputs."
                    )
                    st.session_state["sf_applied_note"] = {
                        "key": btn_key,
                        "text": f"Applied: {hit.param_label} = {hit.value:g} {hit.unit}.{res_txt} Undo is at the top of the page.",
                    }
                    st.session_state.pop("sf_undo_note", None)
                    st.session_state["sf_toast_pending"] = True
                    if key_prefix != "sf_sem":
                        # A Step 1 apply ends any older Step 2 result, so its alerts do not linger.
                        st.session_state.pop("sf_last_response", None)
                        st.session_state.pop("sf_last_target_param", None)
                    commit_state_transition(
                        hit.param_name, next_in, next_cfg, next_meta, settings.stay_mode
                    )
            if isinstance(note, dict) and note.get("key") == btn_key:
                st.success(str(note.get("text", "")))


def _render_single_ai_candidate(
    idx: int,
    cand: AICandidate,
    target_param: str,
    inputs: dict[str, float | None],
    settings: ModelSettings,
    meta: dict[str, dict[str, str]],
    undo_stack: list[UndoEntry],
) -> None:
    """Render one code-verified AI candidate with guardrails and 'Use this value' button."""
    spec = PARAM_BY_NAME[target_param]
    work = apply_stay_mode(inputs, settings.stay_mode, is_ward_only=settings.is_ward_only)
    cur_val = work.get(target_param)
    cur_status = meta.get(target_param, {}).get("status", spec.status)
    guard = check_candidate_guardrails(
        target_param,
        cand.value,
        cand.unit,
        cand.quote,
        settings,
        cur_val,
        cur_status,
        pub_year=cand.year,
    )

    with st.container(border=True):
        st.markdown(
            f"**Candidate {idx + 1} for {spec.label} (`{target_param}`):** "
            f"`{cand.value:g}` {cand.unit} | Badge: `{STATUS_AI_UNCONFIRMED}`"
        )
        cite_bits = [b for b in (cand.source_title, cand.journal, cand.year, cand.paper_id) if b]
        if cite_bits:
            st.caption("Citation: " + " | ".join(cite_bits))
        if cand.link:
            st.markdown(f"Primary link: [{cand.link}]({cand.link})")
        st.markdown(f"> \"{cand.quote}\"")

        cur_disp = guard.detected_currency or "not stated"
        rng_txt = (
            f"[{guard.sourced_low:g}, {guard.sourced_high:g}] (PARAMS.csv)"
            if (guard.sourced_low is not None and guard.sourced_high is not None)
            else f"[{guard.plausible_low:g}, {guard.plausible_high:g}] (plausibility)"
        )
        st.caption(
            f"Detected currency: {cur_disp} | Price/pub year: {guard.detected_price_year} | "
            f"Reference range: {rng_txt}"
        )

        if not guard.hard_valid:
            st.error(
                (guard.rejection_reason or "Candidate violates hard parameter domain bounds.")
                + " 'Use this value' is disabled; convert the unit (for example divide a percentage by 100) or choose another candidate."
            )
        for warn in guard.warnings:
            st.warning(warn)

        needs_ack = (
            guard.replaces_validated
            or (not guard.currency_compatible)
            or (not guard.unit_compatible)
        )
        ack_ok = True
        if guard.hard_valid and needs_ack:
            ack_ok = st.checkbox(
                "I confirm applying this value despite replacing a validated source or unit/currency warning",
                value=False,
                key=f"sf_ack_{target_param}_{idx}",
            )

        btn_disabled = (not guard.hard_valid) or (needs_ack and not ack_ok)
        if st.button("Use this value", key=f"sf_use_cand_{idx}", disabled=btn_disabled):
            next_in, next_cfg, next_meta = confirm_ai_candidate(
                cand,
                target_param,
                inputs,
                settings,
                meta,
                undo_stack,
                confirm_replace_validated=ack_ok,
            )
            commit_state_transition(
                target_param, next_in, next_cfg, next_meta, settings.stay_mode
            )


def render_ai_response_panel(
    resp: AISearchResponse,
    target_param: str,
    inputs: dict[str, float | None],
    settings: ModelSettings,
    meta: dict[str, dict[str, str]],
    undo_stack: list[UndoEntry],
) -> None:
    """Render agent trail, dropped candidates, semantic catalog hits, and verified candidates."""
    st.markdown(
        f"**Provider:** `{resp.provider}` | **Model:** `{resp.model}` | "
        f"**Model steps:** `{resp.model_steps_used}` | **Fetches:** `{resp.fetches_used}` | "
        f"**Elapsed:** `{resp.elapsed_seconds:.2f}s`"
    )
    if resp.error:
        st.error(resp.error)
    elif resp.needs_api_key:
        st.info(
            f"{resp.message} Set GEMINI_API_KEY in your shell environment, switch PCT_AI_PROVIDER=ollama, "
            "or apply a Step 1 validated source above."
        )
    elif resp.needs_source_text:
        st.info(
            f"{resp.message} Upload a .txt/.md excerpt or paste the sentence containing the figure above, "
            "then click 'Run AI Source Finder' again (or switch to Agent literature search)."
        )
    elif resp.message:
        st.success(resp.message) if (resp.candidates or resp.validated_hits) else st.info(resp.message)

    if resp.trail:
        with st.expander("Search & Verification Audit Trail", expanded=True):
            trail_rows: list[dict[str, Any]] = [
                {
                    "Step": ev.step,
                    "Stage": ev.kind,
                    "Action / Outcome": ev.summary,
                    "Detail / Verbatim Evidence": ev.detail,
                }
                for ev in resp.trail
            ]
            st.dataframe(pd.DataFrame(trail_rows))

    if resp.dropped:
        with st.expander(f"Rejected Unverified Candidates ({len(resp.dropped)})", expanded=False):
            for dr in resp.dropped:
                st.caption(
                    f"- Rejected `{dr.raw_value}` ({dr.source_title or 'source'}): **{dr.reason}** "
                    + (f"| Quote: \"{dr.quote}\"" if dr.quote else "")
                )

    if resp.validated_hits:
        st.markdown("**Matched Validated Catalog Rows**")
        render_validated_hits_list(
            resp.validated_hits, inputs, settings, meta, undo_stack, key_prefix="sf_sem"
        )

    if resp.candidates:
        st.markdown(
            "**Verified External Candidates (`AI-found, not confirmed` until you click `Use this value`)**"
        )
        for idx, cand in enumerate(resp.candidates):
            _render_single_ai_candidate(
                idx, cand, target_param, inputs, settings, meta, undo_stack
            )
