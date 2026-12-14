"""Streamlit entry point for the PCT Health Economic Value Estimator.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses

import streamlit as st

from engine.model import ModelSettings, apply_stay_mode
from engine.params import DISCLAIMER
from engine.presets import PRESETS, STAY_MODES, load_preset
from ui.helpers import accounting_basis_label, clear_input_widget_keys
from ui.i18n import (
    SUPPORTED_LANGS,
    accounting_label_i18n,
    mode_label,
    nav_label,
    tr,
)
from ui.style import inject_style
from ui.tour import render_demo_tour
from ui.views_analysis import render_analysis_page
from ui.views_audit import (
    render_assumptions_page,
    render_sources_page,
    render_validation_page,
)
from ui.views_calc import render_calculator_page
from ui.views_compare import render_compare_page
from ui.views_source_finder import render_source_finder_page

DEFAULT_PRESET_ID = "us_icu_cost_a_task2"

NAV_PAGES: tuple[str, ...] = (
    "Calculator",
    "Source finder",
    "Charts & Sensitivity",
    "Compare & Thresholds",
    "Validation",
    "Sources",
    "Assumptions & Limits",
)


def _apply_fresh_preset(
    preset_id: str,
    stay_mode_override: str | None = None,
    accounting_view_override: str | None = None,
) -> None:
    """Load a scenario preset into session_state before downstream widgets instantiate."""
    inputs, settings, meta = load_preset(preset_id, stay_mode_override=stay_mode_override)
    if accounting_view_override in ("full_accounting", "direct_cash"):
        settings = dataclasses.replace(settings, accounting_view=accounting_view_override)
    if stay_mode_override in STAY_MODES:
        stay_info = STAY_MODES[stay_mode_override]
        for sk in ("delta_icu_days_ref", "delta_ward_days_ref"):
            meta[sk] = {
                "source": stay_info["source"],
                "status": stay_info["status"],
                "unit": meta[sk]["unit"],
            }
    st.session_state["model_inputs"] = dict(inputs)
    st.session_state["baseline_inputs"] = dict(inputs)
    st.session_state["model_meta"] = {k: dict(v) for k, v in meta.items()}
    st.session_state["baseline_meta"] = {k: dict(v) for k, v in meta.items()}
    st.session_state["model_settings"] = settings
    st.session_state["_active_preset_id"] = preset_id
    st.session_state["_base_stay_mode"] = settings.stay_mode
    st.session_state["_active_stay_mode"] = settings.stay_mode
    st.session_state["_last_study_anchor"] = "preset_default"
    st.session_state["stay_mode"] = settings.stay_mode
    st.session_state["accounting_view"] = settings.accounting_view
    st.session_state["tw_matrix_view"] = settings.accounting_view
    st.session_state.pop("_pending_stay_widget_val", None)
    st.session_state.pop("sf_undo_stack", None)
    st.session_state.pop("sf_last_response", None)
    st.session_state.pop("sf_last_target_param", None)
    st.session_state.pop("_sf_synced_filter", None)
    for k in [k for k in list(st.session_state.keys()) if str(k).startswith("sf_ack_")]:
        st.session_state.pop(k, None)
    clear_input_widget_keys(st.session_state)


def _init_session_state() -> None:
    """Initialize session_state defaults and stage pre-widget transitions cleanly."""
    if st.session_state.pop("_force_reset_preset", False):
        cur_pid = str(st.session_state.get("preset_id", DEFAULT_PRESET_ID))
        _apply_fresh_preset(cur_pid)
        return

    tour_cfg = st.session_state.pop("_pending_tour_config", None)
    if isinstance(tour_cfg, dict):
        pid = str(tour_cfg.get("preset_id", DEFAULT_PRESET_ID))
        st.session_state["preset_id"] = pid
        st.session_state["nav_page"] = str(tour_cfg.get("nav_page", "Calculator"))
        st.session_state["input_mode"] = "Basic"
        _apply_fresh_preset(
            pid,
            stay_mode_override=str(tour_cfg.get("stay_mode", "off")),
            accounting_view_override=str(tour_cfg.get("accounting_view", "full_accounting")),
        )
        return

    pending_stay = st.session_state.pop("_pending_stay_widget_val", None)
    if pending_stay is not None:
        st.session_state["stay_mode"] = str(pending_stay)
        st.session_state["_active_stay_mode"] = str(pending_stay)

    if "model_inputs" not in st.session_state:
        st.session_state.setdefault("ui_lang", "en")
        st.session_state.setdefault("nav_page", "Calculator")
        st.session_state.setdefault("input_mode", "Basic")
        st.session_state.setdefault("preset_id", DEFAULT_PRESET_ID)
        _apply_fresh_preset(DEFAULT_PRESET_ID)


def _render_sidebar() -> tuple[str, str, str]:
    """Render sidebar navigation and global switches; return (nav_page, input_mode, lang)."""
    lang_pre = str(st.session_state.get("ui_lang", "en"))
    st.sidebar.title(tr("sidebar_title", lang_pre))
    st.sidebar.caption(tr("sidebar_caption", lang_pre))

    lang: str = st.sidebar.radio(
        tr("lang_label", lang_pre),
        options=list(SUPPORTED_LANGS),
        format_func=lambda code: "English" if code == "en" else "Deutsch",
        horizontal=True,
        key="ui_lang",
    )

    nav_page: str = st.sidebar.radio(
        tr("nav_label", lang),
        options=list(NAV_PAGES),
        format_func=lambda p: nav_label(p, lang),
        key="nav_page",
    )

    input_mode: str = st.sidebar.radio(
        tr("mode_label", lang),
        options=["Basic", "Advanced"],
        format_func=lambda m: mode_label(m, lang),
        horizontal=True,
        key="input_mode",
    )

    preset_id: str = st.sidebar.selectbox(
        tr("preset_label", lang),
        options=list(PRESETS.keys()),
        format_func=lambda pid: PRESETS[pid].label,
        key="preset_id",
    )
    if st.session_state.get("_active_preset_id") != preset_id:
        _apply_fresh_preset(preset_id)

    cur_cfg_pre: ModelSettings = st.session_state["model_settings"]
    stay_opts = list(STAY_MODES.keys())
    if cur_cfg_pre.stay_mode == "custom" or st.session_state.get("stay_mode") == "custom":
        stay_opts.append("custom")

    stay_mode: str = st.sidebar.selectbox(
        tr("stay_label", lang),
        options=stay_opts,
        format_func=lambda mode: (
            tr("custom_stay", lang) if mode == "custom" else STAY_MODES[mode]["label"]
        ),
        key="stay_mode",
    )
    if stay_mode != "custom" and st.session_state.get("_active_stay_mode") != stay_mode:
        cur_cfg: ModelSettings = st.session_state["model_settings"]
        st.session_state["model_inputs"] = apply_stay_mode(
            st.session_state["model_inputs"], stay_mode, is_ward_only=cur_cfg.is_ward_only
        )
        st.session_state["baseline_inputs"] = apply_stay_mode(
            st.session_state["baseline_inputs"], stay_mode, is_ward_only=cur_cfg.is_ward_only
        )
        stay_info = STAY_MODES[stay_mode]
        for sk in ("delta_icu_days_ref", "delta_ward_days_ref"):
            entry = {
                "source": stay_info["source"],
                "status": stay_info["status"],
                "unit": st.session_state["baseline_meta"][sk]["unit"],
            }
            st.session_state["model_meta"][sk] = dict(entry)
            st.session_state["baseline_meta"][sk] = dict(entry)
        st.session_state["model_settings"] = dataclasses.replace(cur_cfg, stay_mode=stay_mode)
        st.session_state["_base_stay_mode"] = stay_mode
        st.session_state["_active_stay_mode"] = stay_mode
        clear_input_widget_keys(st.session_state, ["delta_icu_days_ref", "delta_ward_days_ref"])

    accounting_view: str = st.sidebar.radio(
        tr("accounting_label", lang),
        options=["full_accounting", "direct_cash"],
        format_func=lambda v: accounting_label_i18n(v, lang, accounting_basis_label(v)),
        key="accounting_view",
    )
    cur_cfg = st.session_state["model_settings"]
    if cur_cfg.accounting_view != accounting_view:
        st.session_state["model_settings"] = dataclasses.replace(
            cur_cfg, accounting_view=accounting_view
        )
        st.session_state["tw_matrix_view"] = accounting_view

    st.sidebar.checkbox(tr("tour_toggle", lang), value=False, key="show_demo_tour")

    if st.sidebar.button(tr("reset_btn", lang), key="reset_preset_btn"):
        st.session_state["_force_reset_preset"] = True
        st.rerun()

    return nav_page, input_mode, lang


def main() -> None:
    """Configure page, render sidebar and active view, and display disclaimer once."""
    st.set_page_config(
        page_title="PCT Health Economic Value Estimator",
        page_icon=":material/biotech:",
        layout="wide",
    )
    inject_style()
    _init_session_state()
    nav_page, input_mode, lang = _render_sidebar()

    if st.session_state.get("show_demo_tour", False):
        render_demo_tour(lang)

    if nav_page == "Calculator":
        render_calculator_page(input_mode, lang=lang)
    elif nav_page == "Source finder":
        render_source_finder_page(lang=lang)
    elif nav_page == "Charts & Sensitivity":
        render_analysis_page(lang=lang)
    elif nav_page == "Compare & Thresholds":
        render_compare_page(lang=lang)
    elif nav_page == "Validation":
        render_validation_page(lang=lang)
    elif nav_page == "Sources":
        render_sources_page(lang=lang)
    elif nav_page == "Assumptions & Limits":
        render_assumptions_page(lang=lang)

    st.divider()
    de_note = tr("de_disclaimer_note", lang)
    st.caption(f"{DISCLAIMER} ({de_note})" if de_note else DISCLAIMER)


if __name__ == "__main__":
    main()
