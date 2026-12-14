"""Calculator view: Basic and Advanced inputs, headline outputs, breakdown, and exports.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses

import pandas as pd
import streamlit as st

from engine.model import ModelResult, ModelSettings, effective_unit_costs, run_model
from engine.params import PARAM_BY_NAME, PARAMS
from engine.presets import PRESETS
from engine.sensitivity import BreakEvenSummary, compute_break_even_summary, compute_tornado
from reporting.charts_mpl import build_one_page_pdf_bytes
from reporting.exports import build_run_csv_string
from ui.charts_plotly import make_department_plotly
from ui.helpers import (
    accounting_basis_label,
    fmt_money,
    render_missing_inputs_warning,
    values_differ,
)
from ui.i18n import tr
from ui.widgets_inputs import render_advanced_switches, render_numeric_param_widget


def _build_department_df(result: ModelResult) -> pd.DataFrame:
    """Create department comparison table across usual care, PCT arm, and net value."""
    if result.usual_arm is None or result.pct_arm is None:
        return pd.DataFrame()
    u, p, cur = result.usual_arm, result.pct_arm, result.currency
    rows = [
        ("Laboratory: PCT Assays", "Direct variable cash", u.pct_test_cost, p.pct_test_cost, -result.test_cost_per_patient),
        ("Pharmacy: Systemic Antibiotics", "Direct variable cash", u.abx_cost, p.abx_cost, result.abx_saving_per_patient),
        ("Infection Control: C. difficile", "Direct variable cash", u.cdi_cost, p.cdi_cost, result.cdi_saving_per_patient),
    ]
    if result.amr_active:
        rows.append(
            ("Infection Control: Resistant Infection (AMR)", "Direct variable cash", u.amr_cost, p.amr_cost, result.amr_saving_per_patient)
        )
    rows.append(
        ("Subtotal: Direct Variable Cash", "Direct variable cash", fmt_money(u.direct_variable_cost, cur), fmt_money(p.direct_variable_cost, cur), fmt_money(result.direct_cash_net_per_patient, cur, signed=True))
    )
    fa = result.full_accounting_available
    rows.extend(
        [
            ("ICU Bed-Day Capacity", "Fixed bed capacity", fmt_money(u.icu_cost, cur) if fa else "Requires bed tariff", fmt_money(p.icu_cost, cur) if fa else "Requires bed tariff", fmt_money(result.icu_bed_value_per_patient, cur, signed=True) if fa else "Requires bed tariff"),
            ("General Ward Bed-Day Capacity", "Fixed bed capacity", fmt_money(u.ward_cost, cur) if fa else "Requires bed tariff", fmt_money(p.ward_cost, cur) if fa else "Requires bed tariff", fmt_money(result.ward_bed_value_per_patient, cur, signed=True) if fa else "Requires bed tariff"),
            ("Total: Full Accounting Cost", "Full accounting", fmt_money(u.total_accounting_cost, cur) if fa else "Requires bed tariffs", fmt_money(p.total_accounting_cost, cur) if fa else "Requires bed tariffs", fmt_money(result.full_cost_diff_net_per_patient, cur, signed=True) if fa else "Requires bed tariffs"),
        ]
    )
    return pd.DataFrame(
        [
            {
                "Department / Line": name,
                "Accounting Category": cat,
                "Usual Care": u_val if isinstance(u_val, str) else fmt_money(u_val, cur),
                "PCT Pathway": p_val if isinstance(p_val, str) else fmt_money(p_val, cur),
                "Net Value (+ saves)": net_val if isinstance(net_val, str) else fmt_money(net_val, cur, signed=True),
            }
            for (name, cat, u_val, p_val, net_val) in rows
        ]
    )


def build_verdict(result: ModelResult, adherence_needed: float | None) -> tuple[str, str, bool]:
    """Return (big number, plain sentence, is_positive) for the top of the Calculator."""
    cur = result.currency
    net = result.headline_net_per_patient
    big = fmt_money(net, cur, signed=True) + " per patient"
    if net is None:
        return "No result yet", "Fill in the missing inputs below.", False
    if net > 1e-9:
        txt = "The PCT pathway saves money for each patient treated, compared with usual care."
    elif net < -1e-9:
        txt = "The PCT pathway costs more than usual care for each patient treated."
    else:
        txt = "The PCT pathway and usual care cost about the same."
    if adherence_needed is not None:
        txt += (
            f" It pays for itself if clinicians follow the PCT advice in at least "
            f"{adherence_needed * 100.0:.1f}% of cases."
        )
    return big, txt, net >= -1e-9


def _render_results_section(
    preset_label: str,
    inputs: dict[str, float | None],
    settings: ModelSettings,
    meta: dict[str, dict[str, str]],
    result: ModelResult,
    be_summary: BreakEvenSummary,
    lang: str = "en",
) -> None:
    """Render headline metrics, break-even thresholds, department table, and downloads."""
    cur = result.currency
    be_hero = (
        be_summary.adherence_direct_cash
        if settings.accounting_view == "direct_cash"
        else be_summary.adherence_full
    )
    hero_adh = be_hero.adherence if (be_hero.adherence is not None and be_hero.reachable) else None
    big, sentence, positive = build_verdict(result, hero_adh)
    st.markdown(
        f'<div class="pct-hero{"" if positive else " neg"}"><div class="big">{big}</div>'
        f'<div class="txt">{sentence}</div></div>',
        unsafe_allow_html=True,
    )
    st.subheader(tr("headline_sub", lang))
    st.caption(
        f"Active headline basis: {accounting_basis_label(settings.accounting_view)} | "
        f"Price basis: {result.price_year_label}"
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(tr("kpi_headline", lang), fmt_money(result.headline_net_per_patient, cur, signed=True))
    m2.metric(
        tr("kpi_full", lang),
        fmt_money(result.full_cost_diff_net_per_patient, cur, signed=True)
        if result.full_accounting_available
        else "Requires bed tariffs",
    )
    m3.metric(tr("kpi_cash", lang), fmt_money(result.direct_cash_net_per_patient, cur, signed=True))
    m4.metric(
        tr("kpi_beds", lang),
        f"{result.bed_days_freed_per_patient:.2f} days",
        delta=f"ICU {result.icu_days_saved_per_patient:.2f}d | Ward {result.ward_days_saved_per_patient:.2f}d",
        delta_color="off",
    )

    be_active = (
        be_summary.adherence_direct_cash
        if settings.accounting_view == "direct_cash"
        else be_summary.adherence_full
    )
    be_adh_txt = (
        f"{be_active.adherence * 100.0:.1f}%"
        if (be_active.adherence is not None and be_active.reachable)
        else ("Locked (1.0x)" if settings.adherence_locked else "Not reachable")
    )
    b1, b2, b3, b4 = st.columns(4)
    b1.metric(tr("kpi_be_adh", lang), be_adh_txt)
    b2.metric(
        tr("kpi_be_p_full", lang),
        fmt_money(be_summary.test_price_full, cur) if be_summary.test_price_full is not None else "n/a",
    )
    b3.metric(
        tr("kpi_be_p_cash", lang),
        fmt_money(be_summary.test_price_direct_cash, cur) if be_summary.test_price_direct_cash is not None else "n/a",
    )
    if be_summary.icu_days_needed_for_full_break_even is not None:
        icu_be_txt = f"{be_summary.icu_days_needed_for_full_break_even:.3f} days"
    elif settings.is_ward_only or (inputs.get("icu_days_usual") or 0.0) <= 0.0:
        icu_be_txt = "n/a (ward only)"
    elif inputs.get("cost_icu_day") is None:
        icu_be_txt = "n/a (enter ICU tariff)"
    else:
        icu_be_txt = "Not reachable"
    b4.metric(tr("kpi_be_icu", lang), icu_be_txt)
    st.caption(
        f"Full accounting adherence check: {be_summary.adherence_full.reason} | "
        f"Direct cash check: {be_summary.adherence_direct_cash.reason}"
    )

    if result.malley_low_adherence_warning:
        st.info(
            "Adherence non-linearity note: Hospital adherence is below 84%. Malley et al. (2023) found "
            "antibiotic reductions emerged mainly above 84% adherence; linear scaling (k = A / A_ref) may overstate savings."
        )
    if result.cdi_status == "paused_stay_guard":
        eff_cdi_cost = effective_unit_costs(inputs, settings)[0]["cdi"]
        cdi_c_txt = (
            f" ({fmt_money(eff_cdi_cost, cur)})"
            if inputs.get("cost_cdi_case") is not None
            else ""
        )
        st.info(
            "Double-count guard active: C. difficile cost savings are paused while hospital stay reduction is above zero "
            f"because the attributable C. difficile case cost{cdi_c_txt} includes extra stay days."
        )
    elif (
        not settings.prevent_cdi_stay_double_count
        and result.cdi_status == "active"
        and result.bed_days_freed_per_patient > 0.0
    ):
        st.warning(
            "Double-count warning: C. difficile cost saving and hospital stay reduction are both active. "
            "Sourced C. difficile case costs include extra hospital stay days."
        )
    if result.amr_active and result.bed_days_freed_per_patient > 0.0:
        st.info(
            "AMR stay-overlap note: Published attributable AMR case costs include excess stay days; check local accounting before combining with stay reductions."
        )
    if result.capped_resources:
        st.info(f"Resource floor cap reached on: {', '.join(result.capped_resources)} (cannot fall below zero).")

    if result.annual is not None:
        ann = result.annual
        st.subheader(f"Annual Hospital Totals ({ann.eligible_patients:,.0f} eligible patients/year)")
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Annual Headline Net", fmt_money(ann.headline_net, cur, signed=True))
        a2.metric(
            "Annual Full Accounting Net",
            fmt_money(ann.full_cost_diff_net, cur, signed=True)
            if result.full_accounting_available
            else "Requires bed tariffs",
        )
        a3.metric("Annual Direct Cash Net", fmt_money(ann.direct_cash_net_saving, cur, signed=True))
        a4.metric("Annual Freed Bed-Days", f"{ann.total_bed_days_freed:,.1f} days")
        st.caption(
            f"Annual physical reductions: {ann.abx_days_saved:,.1f} antibiotic days saved | "
            f"{ann.icu_days_freed:,.1f} ICU days freed | {ann.ward_days_freed:,.1f} ward days freed | "
            f"{ann.cdi_cases_avoided:,.2f} C. difficile cases avoided."
        )

    st.subheader(tr("dept_sub", lang))
    st.plotly_chart(make_department_plotly(result))
    st.dataframe(_build_department_df(result), hide_index=True, width="stretch")

    tornado_rows = compute_tornado(inputs, settings)
    csv_text = build_run_csv_string(preset_label, inputs, settings, meta, result, be_summary)
    pdf_bytes = build_one_page_pdf_bytes(
        preset_label, inputs, settings, result, be_summary, tornado_rows, meta=meta
    )
    d1, d2 = st.columns(2)
    with d1:
        st.download_button(
            tr("dl_csv", lang),
            data=csv_text,
            file_name=f"pct_run_{settings.preset_id}.csv",
            mime="text/csv",
            key="dl_run_csv",
        )
    with d2:
        st.download_button(
            tr("dl_pdf", lang),
            data=pdf_bytes,
            file_name=f"pct_summary_{settings.preset_id}.pdf",
            mime="application/pdf",
            key="dl_run_pdf",
        )


def render_calculator_page(input_mode: str, lang: str = "en") -> None:
    """Render the main Calculator screen for Basic or Advanced mode."""
    inputs: dict[str, float | None] = st.session_state["model_inputs"]
    baseline_inputs: dict[str, float | None] = st.session_state["baseline_inputs"]
    meta: dict[str, dict[str, str]] = st.session_state["model_meta"]
    baseline_meta: dict[str, dict[str, str]] = st.session_state["baseline_meta"]
    settings: ModelSettings = st.session_state["model_settings"]
    preset = PRESETS[settings.preset_id]

    st.header(tr("calc_header", lang))
    st.markdown(
        '<div class="pct-lede">Does procalcitonin (PCT) blood testing pay off in a hospital? '
        "This tool compares usual care with PCT-guided antibiotic use, per patient and per year. "
        "The result is shown first. Change the inputs below to see how it moves.</div>",
        unsafe_allow_html=True,
    )
    results_slot = st.container()
    st.markdown(f"**{tr('active_preset', lang)}** {preset.label}")
    st.caption(f"{preset.description} | Source: {preset.source_file} | Status: {preset.status}")
    st.toggle(
        "Show the full source under each input",
        value=False,
        key="show_input_sources",
    )

    with st.expander(tr("inputs_expander", lang), expanded=True):
        if input_mode == "Advanced":
            settings = render_advanced_switches(
                inputs, baseline_inputs, meta, baseline_meta, settings
            )
            param_list = list(PARAMS)
        else:
            pre_res = run_model(inputs, settings)
            scaling_on = (
                (not settings.adherence_locked)
                and (inputs.get("adherence_ref") is not None)
                and ((inputs.get("adherence_ref") or 0.0) > 0.0)
            )
            names = [
                "annual_eligible_patients",
                "icu_days_usual",
                "ward_days_usual",
                "abx_days_usual",
                "pct_tests_per_patient",
            ]
            if scaling_on:
                names.append("adherence_hospital")
            else:
                st.caption("Clinician adherence scaling is locked at 1.0x for this study preset.")
            st.caption(
                "Trial antibiotic reductions and complication parameters can be edited in Advanced mode or Source finder; stay reductions use the sidebar switch."
            )
            names.extend(["cost_icu_day", "cost_ward_day", "cost_abx_day", "cost_pct_test"])
            err_blob = " ".join(pre_res.validation_errors)
            for spec in PARAMS:
                if spec.name not in names and (
                    spec.name in pre_res.missing_inputs
                    or f"({spec.name})" in err_blob
                    or (baseline_inputs.get(spec.name) is None and inputs.get(spec.name) is not None)
                ):
                    names.append(spec.name)
            param_list = [PARAM_BY_NAME[n] for n in names]

        cols = st.columns(2)
        for idx, spec in enumerate(param_list):
            with cols[idx % 2]:
                render_numeric_param_widget(
                    spec, inputs, baseline_inputs, meta, baseline_meta
                )

    if input_mode == "Advanced":
        stay_edited = values_differ(
            inputs.get("delta_icu_days_ref"), baseline_inputs.get("delta_icu_days_ref")
        ) or values_differ(
            inputs.get("delta_ward_days_ref"), baseline_inputs.get("delta_ward_days_ref")
        )
        need_stay_rerun = False
        if stay_edited and settings.stay_mode != "custom":
            settings = dataclasses.replace(settings, stay_mode="custom")
            st.session_state["_pending_stay_widget_val"] = "custom"
            need_stay_rerun = True
        elif not stay_edited and settings.stay_mode == "custom":
            restored = str(st.session_state.get("_base_stay_mode", "off"))
            settings = dataclasses.replace(settings, stay_mode=restored)
            st.session_state["_pending_stay_widget_val"] = restored
            need_stay_rerun = True
        if (inputs.get("adherence_ref") or 0.0) <= 0.0:
            settings = dataclasses.replace(settings, adherence_locked=True)
        else:
            settings = dataclasses.replace(settings, adherence_locked=False)
        st.session_state["model_settings"] = settings
        if need_stay_rerun:
            st.rerun()
    if settings.stay_mode == "custom":
        st.caption(
            "Custom Advanced stay reduction values are active. Use the sidebar stay switch or reset button to restore a preset stay mode."
        )

    st.session_state["model_settings"] = settings
    result = run_model(inputs, settings)
    with results_slot:
        if not result.can_compute:
            render_missing_inputs_warning(result)
            return
        be_summary = compute_break_even_summary(inputs, settings)
        _render_results_section(preset.label, inputs, settings, meta, result, be_summary, lang=lang)
