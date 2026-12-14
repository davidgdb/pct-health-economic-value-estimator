"""Hybrid Source Finder view: Step 1 validated catalog + Step 2 AI literature search.

Checks shipped validated sources first (offline, always on), then runs the local model
(Europe PMC agent loop, pasted-text extraction, or semantic catalog lookup) or
optional GEMINI_API_KEY grounded search. Requires human confirmation before any
external candidate enters the model, tags confirmed entries in exports, and supports Undo.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from engine.ai_agent import MAX_AGENT_FETCHES, MAX_AGENT_SECONDS, MAX_AGENT_STEPS
from engine.ai_ollama import AISearchResponse, NO_KEY_MESSAGE, active_provider_config
from engine.ai_search import find_value
from engine.guardrails import UndoEntry, undo_last_confirmation
from engine.model import ModelSettings, run_model
from engine.params import PARAM_BY_NAME, PARAMS, STATUS_AI_CONFIRMED
from engine.presets import PRESETS
from engine.sensitivity import active_param_unit, compute_break_even_summary
from engine.source_finder import (
    EXTERNAL_AI_RULE_TEXT,
    build_planned_external_search,
    has_validated_source,
    list_active_input_provenance,
    search_validated_sources,
)
from reporting.exports import build_run_csv_string
from ui.helpers import fmt_input_val, fmt_money
from ui.i18n import tr
from ui.widgets_source_finder import (
    commit_state_transition,
    render_ai_response_panel,
    render_validated_hits_list,
)

OLLAMA_MODE_LABELS: dict[str, str] = {
    "agent": "Agent literature search (Europe PMC + local model, max 4 steps / 8 fetches / 90s)",
    "paste_text": "Extract from pasted or uploaded source text (strict verbatim quote check)",
    "semantic_validated": "Semantic match over shipped validated catalog (no external numbers)",
}


def render_source_finder_page(lang: str = "en") -> None:
    """Render the Hybrid Source Finder tab (validated lookup, AI search, confirm, undo)."""
    inputs: dict[str, float | None] = st.session_state["model_inputs"]
    meta: dict[str, dict[str, str]] = st.session_state["model_meta"]
    settings: ModelSettings = st.session_state["model_settings"]
    preset = PRESETS[settings.preset_id]
    undo_stack: list[UndoEntry] = st.session_state.setdefault("sf_undo_stack", [])

    st.header(tr("source_finder_header", lang))
    st.markdown(tr("sf_guide", lang))
    st.toggle(tr("sf_show_details", lang), value=False, key="sf_show_details")
    if st.session_state.pop("sf_toast_pending", False):
        note = st.session_state.get("sf_applied_note")
        if isinstance(note, dict):
            st.toast(str(note.get("text", "")))

    # Top live model bar + Undo + Run CSV export (carries STATUS_AI_CONFIRMED automatically).
    live_res = run_model(inputs, settings)
    top_l, top_m, top_r = st.columns([1.6, 1.2, 1])
    with top_l:
        if live_res.can_compute:
            st.metric(
                tr("kpi_headline", lang),
                fmt_money(live_res.headline_net_per_patient, live_res.currency, signed=True),
                delta=f"Direct Cash: {fmt_money(live_res.direct_cash_net_per_patient, live_res.currency, signed=True)}",
                delta_color="off",
                delta_arrow="off",
            )
        else:
            st.warning(
                f"Active preset ({preset.preset_id}) is waiting for {len(live_res.missing_inputs)} local input(s): "
                + ", ".join(live_res.missing_inputs)
                + ". Enter local values on Calculator, apply a Step 1 clinical source, or confirm a Step 2 source below."
            )
    with top_m:
        if undo_stack:
            last_u = undo_stack[-1]
            last_lbl = PARAM_BY_NAME[last_u.param_name].label
            st.caption(f"Last applied: {last_lbl} = {last_u.applied_value:g} ({last_u.applied_status})")
            if st.button(tr("sf_undo_btn", lang), key="sf_undo_btn", width="stretch"):
                next_in, next_cfg, next_meta, restored = undo_last_confirmation(
                    inputs, settings, meta, undo_stack
                )
                if restored is not None:
                    prev_txt = (
                        "empty" if restored.previous_value is None else f"{restored.previous_value:g}"
                    )
                    st.session_state["sf_undo_note"] = (
                        f"Undone: {PARAM_BY_NAME[restored.param_name].label} is back to {prev_txt}."
                    )
                    st.session_state.pop("sf_applied_note", None)
                    commit_state_transition(
                        restored.param_name, next_in, next_cfg, next_meta, settings.stay_mode
                    )
        undo_note = st.session_state.get("sf_undo_note")
        if undo_note:
            st.info(str(undo_note))
    with top_r:
        be_sum = compute_break_even_summary(inputs, settings)
        csv_data = build_run_csv_string(preset.label, inputs, settings, meta, live_res, be_sum)
        st.download_button(
            tr("sf_dl_short", lang),
            data=csv_data,
            file_name=f"pct_run_{settings.preset_id}.csv",
            mime="text/csv",
            key="sf_dl_csv",
        )

    # 1. Full 22-parameter active provenance table.
    prov_rows = list_active_input_provenance(inputs, settings, meta)
    prov_df = pd.DataFrame(
        [
            {
                "Parameter": r.param_name,
                "Label": r.label,
                "Active Value": fmt_input_val(r.value, PARAM_BY_NAME[r.param_name].is_probability),
                "Unit": r.unit,
                "Status": r.status,
                "Validated Catalog?": "Yes" if r.has_validated_hits else "No (use Step 2)",
                "Source": r.source,
            }
            for r in prov_rows
        ]
    )
    with st.expander("Where each current input comes from", expanded=False):
        st.dataframe(prov_df, hide_index=True, width="stretch")

    # 2. Step 1: Validated offline catalog search.
    st.subheader(tr("sf_step1", lang))
    param_opts = ["__all__", *[spec.name for spec in PARAMS]]
    f_col1, f_col2 = st.columns([2, 2])
    with f_col1:
        filt_param = st.selectbox(
            "Filter by model input",
            options=param_opts,
            format_func=lambda p: (
                "All 22 model parameters"
                if p == "__all__"
                else f"{PARAM_BY_NAME[p].label} ({p})"
            ),
            key="sf_filter_param",
        )
    with f_col2:
        kw_query = st.text_input(
            "Search keyword (name, synonym, study, or unit)",
            value="",
            placeholder="e.g., procalcitonin price, SAPS adherence, difficile, ward stay",
            key="sf_query",
        )

    val_hits = search_validated_sources(
        param_name=filt_param, query=kw_query, currency=settings.currency
    )
    shown = 8
    if filt_param == "__all__" and not kw_query.strip() and len(val_hits) > shown:
        st.caption(tr("sf_list_first", lang).format(n=shown, total=len(val_hits)))
        render_validated_hits_list(
            val_hits[:shown], inputs, settings, meta, undo_stack,
            key_prefix="sf_val", show_count=False, lang=lang,
        )
        rest = val_hits[shown:]
        with st.expander(tr("sf_list_more", lang).format(n=len(rest))):
            render_validated_hits_list(
                rest, inputs, settings, meta, undo_stack,
                key_prefix="sf_valmore", show_count=False, lang=lang,
            )
    else:
        render_validated_hits_list(val_hits, inputs, settings, meta, undo_stack, key_prefix="sf_val", lang=lang)

    # 3. Step 2: External Literature & AI Search.
    st.subheader(tr("sf_step2", lang))
    prov, base_url, model_name = active_provider_config()
    param_names = [spec.name for spec in PARAMS]
    if st.session_state.get("_sf_synced_filter") != filt_param:
        st.session_state["_sf_synced_filter"] = filt_param
        if filt_param != "__all__":
            st.session_state["sf_ai_param"] = filt_param
    if "sf_ai_param" not in st.session_state:
        st.session_state["sf_ai_param"] = "cost_pct_test"

    target_param: str = st.selectbox(
        "Target model parameter for AI lookup and guardrail check",
        options=param_names,
        format_func=lambda p: (
            f"{PARAM_BY_NAME[p].label} ({p}) "
            + ("[validated available]" if has_validated_source(p, settings.currency) else "[no validated source]")
        ),
        key="sf_ai_param",
    )
    target_spec = PARAM_BY_NAME[target_param]
    expected_unit = active_param_unit(target_param, settings, target_spec.unit)
    planned = build_planned_external_search(target_param, settings, query=kw_query)

    show_details = bool(st.session_state.get("sf_show_details", False))
    if show_details:
        st.caption(
            f"Active backend (`PCT_AI_PROVIDER`): `{prov}` | Model (`PCT_AI_MODEL`): `{model_name}` | "
            f"Expected unit: `{expected_unit}` | Confirmed tag: `{STATUS_AI_CONFIRMED}`"
        )
    else:
        st.caption(f"Search engine: {prov} | Expected unit: {expected_unit}")
    st.info(EXTERNAL_AI_RULE_TEXT)

    custom_q = st.text_input(
        "Question sent to AI / literature search",
        value=planned.exact_question,
        key=f"sf_question_{target_param}_{settings.currency}",
    )

    ollama_mode = "agent"
    pasted_text = ""
    if prov == "gemini":
        has_key = bool((os.environ.get("GEMINI_API_KEY") or "").strip())
        if not has_key:
            st.warning(NO_KEY_MESSAGE)
            st.caption(
                "Next step: Apply a Step 1 validated source above, set PCT_AI_PROVIDER=ollama for local search, "
                "or export GEMINI_API_KEY in your shell environment before launching the app."
            )
            st.code(custom_q, language="text")
    else:
        if show_details:
            st.caption(
                f"Local model endpoint (`PCT_AI_BASE_URL`): `{base_url}` | "
                f"Agent limits: max {MAX_AGENT_STEPS} model steps, {MAX_AGENT_FETCHES} Europe PMC fetches, {int(MAX_AGENT_SECONDS)}s."
            )
        ollama_mode = st.radio(
            "Local model operating mode",
            options=list(OLLAMA_MODE_LABELS.keys()),
            format_func=lambda m: OLLAMA_MODE_LABELS[m],
            key="sf_ollama_mode",
        )
        if ollama_mode == "paste_text":
            uploaded = st.file_uploader(
                "Optional: upload plain-text excerpt (.txt or .md)",
                type=["txt", "md"],
                key="sf_upload_txt",
            )
            default_txt = uploaded.getvalue().decode("utf-8", errors="replace") if uploaded is not None else ""
            if uploaded is not None:
                up_sig = f"{uploaded.name}:{len(default_txt)}"
                if st.session_state.get("_sf_last_upload_sig") != up_sig:
                    st.session_state["_sf_last_upload_sig"] = up_sig
                    st.session_state["sf_source_text"] = default_txt
            pasted_text = st.text_area(
                "Paste abstract, table row, or paper paragraph (quotes are checked character-for-character)",
                value=default_txt,
                height=130,
                key="sf_source_text",
            )

    if st.button("Run AI Source Finder", key="sf_run_ai_btn"):
        for k in [k for k in list(st.session_state.keys()) if str(k).startswith("sf_ack_")]:
            st.session_state.pop(k, None)
        ctx: dict[str, object] = {
            "param_name": target_param,
            "currency": settings.currency,
            "setting_note": f"Currency: {settings.currency}. Care setting: {preset.setting_group}.",
            "mode": ollama_mode,
        }
        if ollama_mode == "paste_text":
            ctx["source_text"] = pasted_text if pasted_text.strip() else default_txt
        resp = find_value(custom_q, expected_unit, ctx)
        st.session_state["sf_last_response"] = resp
        st.session_state["sf_last_target_param"] = target_param

    saved_resp = st.session_state.get("sf_last_response")
    st.subheader(tr("sf_step34", lang))
    if isinstance(saved_resp, AISearchResponse):
        resp_param = str(st.session_state.get("sf_last_target_param") or target_param)
        render_ai_response_panel(
            saved_resp, resp_param, inputs, settings, meta, undo_stack
        )
    else:
        st.caption(tr("sf_step34_empty", lang))
