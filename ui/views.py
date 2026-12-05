"""Main Estimator tab for the Streamlit app (Basic and Advanced modes)."""

from __future__ import annotations

import streamlit as st

from engine.model import ModelConfig, run_model
from engine.params import PARAMETER_SPECS, ParameterSpec
from engine.presets import (
    CLINICAL_STUDIES,
    PRESETS,
    STAY_MODES,
    PresetSpec,
    build_preset_inputs,
)
from engine.sensitivity import break_even_adherence, break_even_test_price
from ui.exports import render_download_buttons
from ui.i18n import tr
from ui.probabilistic_view import render_probabilistic_section
from ui.results_view import render_estimator_results


def _set_demo_hospital(target_key: str) -> None:
    st.session_state[target_key] = 500.0
    st.session_state["shared_annual_eligible_patients"] = 500.0


def _display_unit(spec: ParameterSpec, currency: str, allow_cpi_2025: bool) -> str:
    if spec.group != "unit_costs":
        return spec.unit
    unit_str = spec.unit.replace("USD", currency)
    if currency != "USD":
        return unit_str.replace(" (2017 base)", "")
    if not allow_cpi_2025:
        return unit_str.replace("2017 base", "2019 base")
    return unit_str


def _render_param_input(
    spec: ParameterSpec,
    default_val: float | None,
    source: str,
    status: str,
    sig: str,
    currency: str,
    allow_cpi_2025: bool,
    disabled: bool = False,
    lang: str = "en",
) -> float | None:
    de = lang == "de"
    src_lbl = "Quelle" if de else "Source"
    if spec.is_percent:
        pct_key = f"pct_{sig}_{spec.name}"
        default_pct = None if default_val is None else round(float(default_val) * 100.0, 2)
        min_pct = float(spec.min_value * 100.0)
        max_pct = float((spec.max_value if spec.max_value is not None else 1.0) * 100.0)
        val_pct = st.number_input(
            f"{spec.label} (%)",
            min_value=min_pct,
            max_value=max_pct,
            value=default_pct,
            step=1.0,
            format="%.2f",
            key=pct_key,
            disabled=disabled,
            placeholder="Optional",
            help=f"{src_lbl}: {source} | Status: {status}",
        )
        st.caption(f"{src_lbl}: {source} [{status}]")
        return None if val_pct is None else float(val_pct) / 100.0

    key = f"param_{sig}_{spec.name}"
    min_v = float(spec.min_value)
    max_v = None if spec.max_value is None else float(spec.max_value)
    step_v = 10.0 if spec.name == "annual_eligible_patients" else 0.1
    fmt = "%.0f" if spec.name == "annual_eligible_patients" else "%.2f"
    init_v = None if default_val is None else float(default_val)
    if spec.name == "annual_eligible_patients" and key not in st.session_state and "shared_annual_eligible_patients" in st.session_state:
        init_v = st.session_state["shared_annual_eligible_patients"]
    unit_label = _display_unit(spec, currency, allow_cpi_2025)

    def _number_widget() -> float | None:
        return st.number_input(
            f"{spec.label} ({unit_label})",
            min_value=min_v,
            max_value=max_v,
            value=init_v,
            step=step_v,
            format=fmt,
            key=key,
            disabled=disabled,
            placeholder="Klinikwert eingeben" if de else "Enter hospital value",
            help=f"{src_lbl}: {source} | Status: {status}",
        )

    if spec.name == "annual_eligible_patients":
        if st.session_state.get("_last_ann_sig") != sig:
            if "shared_annual_eligible_patients" in st.session_state:
                st.session_state[key] = st.session_state["shared_annual_eligible_patients"]
                init_v = st.session_state[key]
            st.session_state["_last_ann_sig"] = sig
        in_col, btn_col = st.columns([3, 2], vertical_alignment="bottom")
        with in_col:
            val = _number_widget()
        with btn_col:
            st.button(
                tr(lang, "load_demo_hospital"),
                key="ui_load_demo_hospital",
                on_click=_set_demo_hospital,
                args=(key,),
            )
        st.session_state["shared_annual_eligible_patients"] = None if val is None else float(val)
    else:
        val = _number_widget()
    st.caption(f"{src_lbl}: {source} [{status}]")
    return None if val is None else float(val)


def render_estimator_tab(
    lang: str = "en",
) -> tuple[str, dict[str, tuple[str, str]], dict[str, float | None]]:
    """Render the main Estimator screen and return active preset_id, sources, and inputs."""
    col_p, col_s, col_l = st.columns(3)
    preset_ids = list(PRESETS.keys())
    with col_p:
        preset_id = st.selectbox(
            tr(lang, "preset_label"),
            options=preset_ids,
            index=0,
            format_func=lambda pid: PRESETS[pid].label,
            key="ui_preset_id",
        )
    preset: PresetSpec = PRESETS[preset_id]

    study_ids = list(CLINICAL_STUDIES.keys())
    with col_s:
        study_id = st.selectbox(
            tr(lang, "study_label"),
            options=study_ids,
            index=study_ids.index(preset.default_study_id),
            format_func=lambda sid: CLINICAL_STUDIES[sid].label,
            key=f"ui_study_{preset_id}",
        )

    stay_ids = list(STAY_MODES.keys())
    with col_l:
        stay_mode_id = st.selectbox(
            tr(lang, "stay_label"),
            options=stay_ids,
            index=stay_ids.index(preset.default_stay_mode),
            format_func=lambda lid: STAY_MODES[lid].label,
            key=f"ui_stay_{preset_id}",
        )

    preset_values, sources = build_preset_inputs(
        preset_id, study_id=study_id, stay_mode_id=stay_mode_id
    )
    sig = f"{preset_id}_{study_id}_{stay_mode_id}"
    study = CLINICAL_STUDIES[study_id]
    stay = STAY_MODES[stay_mode_id]

    opt_col1, opt_col2, opt_col3 = st.columns(3)
    with opt_col1:
        mode = st.radio(
            tr(lang, "input_mode"),
            options=["Basic", "Advanced"],
            format_func=lambda m: tr(lang, "mode_basic" if m == "Basic" else "mode_advanced"),
            horizontal=True,
            key="ui_input_mode",
        )
    with opt_col2:
        apply_cpi = False
        if preset.allow_cpi_2025:
            apply_cpi = st.checkbox(
                tr(lang, "cpi_checkbox"),
                value=False,
                key="ui_apply_cpi_2025",
            )
        else:
            py_lbl = "Preisjahr" if lang == "de" else "Price year"
            st.caption(f"{py_lbl}: {preset.price_year}")
    with opt_col3:
        include_cdi = st.checkbox(tr(lang, "include_cdi"), value=True, key="ui_include_cdi")

    with st.expander(tr(lang, "inputs_expander"), expanded=True):
        pay_lbl = "Verguetungssystem" if lang == "de" else "Payment system"
        st.caption(f"{preset.description} | {pay_lbl}: {preset.payment_system}")
        visible_specs = [
            spec
            for spec in PARAMETER_SPECS
            if mode == "Advanced"
            or spec.mode == "basic"
            or (
                spec.group == "unit_costs"
                and preset_values.get(spec.name) is None
                and spec.name != "cost_amr_case"
            )
        ]
        user_inputs: dict[str, float | None] = {}
        overrides: dict[str, float | None] = st.session_state.setdefault("ui_param_overrides", {})
        left_col, right_col = st.columns(2)
        for idx, spec in enumerate(visible_specs):
            src, status = sources[spec.name]
            target_col = left_col if idx % 2 == 0 else right_col
            ref_ov_key = f"{sig}::adherence_ref"
            eff_a_ref = (
                user_inputs["adherence_ref"]
                if "adherence_ref" in user_inputs
                else overrides.get(ref_ov_key, preset_values.get("adherence_ref"))
            )
            lock_adh_hosp = spec.name == "adherence_hospital" and eff_a_ref is None
            ov_key = f"{sig}::{spec.name}"
            param_default = overrides[ov_key] if ov_key in overrides else preset_values.get(spec.name)
            with target_col:
                val = _render_param_input(
                    spec,
                    param_default,
                    src,
                    status,
                    sig,
                    preset.currency,
                    preset.allow_cpi_2025,
                    disabled=lock_adh_hosp,
                    lang=lang,
                )
                user_inputs[spec.name] = val
                if spec.name != "annual_eligible_patients":
                    base_p_val = preset_values.get(spec.name)
                    changed = (val is None) != (base_p_val is None) or (
                        val is not None and base_p_val is not None and abs(val - base_p_val) > 1e-5
                    )
                    if changed:
                        overrides[ov_key] = val
                    else:
                        overrides.pop(ov_key, None)
        for spec in PARAMETER_SPECS:
            if spec.name not in user_inputs:
                ov_key = f"{sig}::{spec.name}"
                user_inputs[spec.name] = overrides[ov_key] if ov_key in overrides else preset_values.get(spec.name)

    cfg = ModelConfig(
        currency=preset.currency,
        include_cdi=include_cdi,
        prevent_cdi_stay_double_count=True,
        apply_cpi_2025=apply_cpi,
        allow_cpi_2025=preset.allow_cpi_2025,
        lock_adherence_scaling=(user_inputs.get("adherence_ref") is None),
    )
    result = run_model(user_inputs, cfg)
    be_adh = break_even_adherence(user_inputs, cfg)
    be_price = break_even_test_price(user_inputs, cfg, direct_cash_only=False)

    render_estimator_results(
        user_inputs=user_inputs,
        sources=sources,
        cfg=cfg,
        result=result,
        be_adh=be_adh,
        be_price=be_price,
        lang=lang,
    )
    render_probabilistic_section(user_inputs, cfg, result.currency, result.cost_ready, lang=lang)
    render_download_buttons(
        preset=preset,
        study_label=study.label,
        stay_label=stay.label,
        inputs=user_inputs,
        sources=sources,
        result=result,
        be_adh=be_adh,
        be_price=be_price,
        cfg=cfg,
        lang=lang,
    )
    return preset_id, sources, user_inputs
