"""Reusable parameter input widgets and Advanced mode study switches for Streamlit.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses

import streamlit as st

from engine.model import ModelSettings
from engine.params import PARAM_BY_NAME, STATUS_NO_SOURCE, ParamSpec
from engine.presets import STUDY_ANCHORS, apply_study_anchor, load_preset
from ui.helpers import clear_input_widget_keys, sync_param_value


def _trace_caption(m: dict[str, str], disp_st: str) -> None:
    """Show where a value comes from: short status line, full source only on request."""
    if st.session_state.get("show_input_sources", False):
        st.caption(f"Status: {disp_st} | Source: {m['source']}")
    else:
        st.caption(f"Status: {disp_st}")


def render_annual_volume_widget(
    inputs: dict[str, float | None],
    baseline_inputs: dict[str, float | None],
    meta: dict[str, dict[str, str]],
    baseline_meta: dict[str, dict[str, str]],
) -> None:
    """Render optional annual hospital patient volume number input (empty by default)."""
    spec = PARAM_BY_NAME["annual_eligible_patients"]
    cur_n = inputs.get("annual_eligible_patients")
    unit_str = meta[spec.name]["unit"]
    raw_n = st.number_input(
        f"{spec.label} ({unit_str})",
        min_value=0.0,
        value=(float(cur_n) if cur_n is not None else None),
        step=1.0,
        format="%.0f",
        key="input_annual_eligible_patients",
        placeholder="Leave empty for per-patient view only",
        help=spec.description,
    )
    sync_param_value(spec.name, raw_n, inputs, baseline_inputs, meta, baseline_meta)
    m = meta[spec.name]
    disp_st = STATUS_NO_SOURCE if inputs.get(spec.name) is None else m["status"]
    _trace_caption(m, disp_st)


def render_numeric_param_widget(
    spec: ParamSpec,
    inputs: dict[str, float | None],
    baseline_inputs: dict[str, float | None],
    meta: dict[str, dict[str, str]],
    baseline_meta: dict[str, dict[str, str]],
) -> None:
    """Render one numeric input parameter along with unit, trace status, and source."""
    if spec.name == "annual_eligible_patients":
        render_annual_volume_widget(inputs, baseline_inputs, meta, baseline_meta)
        return
    cur_val = inputs.get(spec.name)
    unit_str = meta[spec.name]["unit"]
    if spec.is_probability:
        step, fmt = 0.001, "%.4f"
    elif "cost_" in spec.name:
        step, fmt = 1.0, "%.2f"
    else:
        step, fmt = 0.1, "%.2f"
    min_v = float(spec.min_value)
    max_v = float(spec.max_value) if spec.max_value is not None else None
    val_arg = float(cur_val) if cur_val is not None else None
    new_val = st.number_input(
        f"{spec.label} ({unit_str})",
        min_value=min_v,
        max_value=max_v,
        value=val_arg,
        step=step,
        format=fmt,
        key=f"input_{spec.name}",
        help=spec.description,
    )
    sync_param_value(spec.name, new_val, inputs, baseline_inputs, meta, baseline_meta)
    m = meta[spec.name]
    disp_st = STATUS_NO_SOURCE if inputs.get(spec.name) is None else m["status"]
    _trace_caption(m, disp_st)


def render_advanced_switches(
    inputs: dict[str, float | None],
    baseline_inputs: dict[str, float | None],
    meta: dict[str, dict[str, str]],
    baseline_meta: dict[str, dict[str, str]],
    settings: ModelSettings,
) -> ModelSettings:
    """Render study anchor picker and pathway toggles in Advanced input mode."""
    st.markdown("**Pathway and Study Anchor Controls**")
    study_opts = ["preset_default", *list(STUDY_ANCHORS.keys())]
    saved_anchor = str(st.session_state.get("_last_study_anchor", "preset_default"))
    if st.session_state.get("adv_study_anchor") not in study_opts:
        st.session_state["adv_study_anchor"] = (
            saved_anchor if saved_anchor in study_opts else "preset_default"
        )
    study_id = st.selectbox(
        "Clinical study anchor override",
        options=study_opts,
        format_func=lambda k: (
            "Keep scenario preset clinical anchor"
            if k == "preset_default"
            else str(STUDY_ANCHORS[k]["label"])
        ),
        key="adv_study_anchor",
    )
    study_keys = ["abx_days_usual", "delta_abx_days_ref", "adherence_ref", "adherence_hospital"]
    if study_id != saved_anchor:
        if study_id == "preset_default":
            p_in, p_cfg, p_meta = load_preset(
                settings.preset_id,
                stay_mode_override=st.session_state.get("stay_mode", settings.stay_mode),
            )
            for k in study_keys:
                inputs[k] = p_in[k]
                baseline_inputs[k] = p_in[k]
                meta[k] = dict(p_meta[k])
                baseline_meta[k] = dict(p_meta[k])
            settings = dataclasses.replace(settings, adherence_locked=p_cfg.adherence_locked)
        else:
            next_in, next_cfg = apply_study_anchor(inputs, settings, study_id)
            anchor = STUDY_ANCHORS[study_id]
            for k in study_keys:
                inputs[k] = next_in[k]
                baseline_inputs[k] = next_in[k]
                entry = {
                    "source": str(anchor["source"]),
                    "status": STATUS_NO_SOURCE if next_in[k] is None else str(anchor["status"]),
                    "unit": PARAM_BY_NAME[k].unit,
                }
                meta[k] = dict(entry)
                baseline_meta[k] = dict(entry)
            settings = next_cfg
        clear_input_widget_keys(st.session_state, study_keys)
        st.session_state["_last_study_anchor"] = study_id
    if study_id != "preset_default":
        anc = STUDY_ANCHORS[study_id]
        st.caption(f"Study anchor source: {anc['source']} | Status: {anc['status']}")

    c1, c2, c3 = st.columns(3)
    with c1:
        inc_cdi = st.checkbox(
            "Include C. difficile pathway",
            value=bool(settings.include_cdi),
            key="adv_include_cdi",
        )
    with c2:
        cdi_guard = st.checkbox(
            "Pause C. difficile when stay reduction is on",
            value=bool(settings.prevent_cdi_stay_double_count),
            key="adv_cdi_guard",
        )
    with c3:
        is_slide3_2019 = settings.preset_id in ("us_icu_cost_b_slide3", "us_ward_lrti_cost_b_slide3")
        cpi_on = st.checkbox(
            "Apply 2017-to-2025 US Medical Care CPI scaling",
            value=bool(settings.apply_cpi_2025 and not is_slide3_2019),
            disabled=(settings.currency != "USD" or is_slide3_2019),
            key="adv_cpi_2025",
        )
        st.caption("BLS CPI CUUR0000SAM (475.3 to 580.5) | Status: seen in search summary only")
        if is_slide3_2019:
            st.caption("Disabled on Cost Table B (2019 USD): PARAMS.csv provides only 2017 and 2025 CPI indices.")

    return dataclasses.replace(
        settings,
        include_cdi=inc_cdi,
        prevent_cdi_stay_double_count=cdi_guard,
        apply_cpi_2025=(cpi_on if (settings.currency == "USD" and not is_slide3_2019) else False),
    )
