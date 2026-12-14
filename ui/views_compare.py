"""Scenario Compare (side-by-side presets) and 'What Must Be True' threshold view.

Exposes open student choices side by side without silently picking one, and solves
exact single-parameter break-even thresholds on the active calculator scenario.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from engine.model import ModelResult, ModelSettings, run_model
from engine.presets import PRESETS, STAY_MODES
from engine.thresholds import ScenarioComparison, compare_scenarios, compute_flip_thresholds
from ui.charts_psa_compare import make_flip_thresholds_plotly, make_scenario_compare_plotly
from ui.helpers import accounting_basis_label, fmt_money, render_missing_inputs_warning
from ui.i18n import tr


def _fmt_be_adh(comp_res: ModelResult, adh_val: float | None, reachable: bool, locked: bool) -> str:
    if not comp_res.can_compute:
        return "empty"
    if adh_val is not None and reachable:
        return f"{adh_val * 100.0:.1f}%"
    return "Locked (1.0x)" if locked else "Not reachable"


def _build_compare_df(comp: ScenarioComparison) -> pd.DataFrame:
    """Create side-by-side summary table for Scenario A, Scenario B, and B minus A."""
    ra, rb = comp.result_a, comp.result_b
    ba, bb = comp.breakeven_a, comp.breakeven_b
    pa, pb = PRESETS[comp.preset_a_id], PRESETS[comp.preset_b_id]

    def _cell_money(res: ModelResult, val: float, signed: bool = False, need_full: bool = False) -> str:
        if not res.can_compute:
            return "Requires local EUR"
        if need_full and not res.full_accounting_available:
            return "Requires bed tariffs"
        return fmt_money(val, res.currency, signed=signed)

    delta_cur = ra.currency if comp.same_currency else "USD"
    rows = [
        ("Source file", pa.source_file, pb.source_file, "Open team choice"),
        ("Trace status", pa.status, pb.status, "Provenance badge"),
        ("Price basis", ra.price_year_label if ra.can_compute else pa.settings.currency, rb.price_year_label if rb.can_compute else pb.settings.currency, "Matched" if comp.same_currency else "Different currency"),
        ("Stay reduction mode", comp.stay_a, comp.stay_b, "Length-of-stay switch"),
        ("C. difficile module", ra.cdi_status if ra.can_compute else "paused", rb.cdi_status if rb.can_compute else "paused", "Double-count guard"),
        ("PCT lab test spend / pt", _cell_money(ra, ra.test_cost_per_patient), _cell_money(rb, rb.test_cost_per_patient), fmt_money(rb.test_cost_per_patient - ra.test_cost_per_patient, delta_cur, signed=True) if comp.same_currency else "n/a"),
        ("Antibiotic saving / pt", _cell_money(ra, ra.abx_saving_per_patient, signed=True), _cell_money(rb, rb.abx_saving_per_patient, signed=True), fmt_money(rb.abx_saving_per_patient - ra.abx_saving_per_patient, delta_cur, signed=True) if comp.same_currency else "n/a"),
        ("C. difficile saving / pt", _cell_money(ra, ra.cdi_saving_per_patient, signed=True), _cell_money(rb, rb.cdi_saving_per_patient, signed=True), fmt_money(rb.cdi_saving_per_patient - ra.cdi_saving_per_patient, delta_cur, signed=True) if comp.same_currency else "n/a"),
        ("Direct Variable Cash Net / pt", _cell_money(ra, ra.direct_cash_net_per_patient, signed=True), _cell_money(rb, rb.direct_cash_net_per_patient, signed=True), fmt_money(comp.delta_b_minus_a_cash_net, delta_cur, signed=True) if comp.delta_b_minus_a_cash_net is not None else "n/a"),
        ("Freed hospital bed-days / pt", f"{ra.bed_days_freed_per_patient:.2f} days" if ra.can_compute else "empty", f"{rb.bed_days_freed_per_patient:.2f} days" if rb.can_compute else "empty", f"{comp.delta_b_minus_a_bed_days:+.2f} days" if comp.delta_b_minus_a_bed_days is not None else "n/a"),
        ("Bed-day capacity value / pt", _cell_money(ra, ra.bed_day_value_per_patient, signed=True, need_full=True), _cell_money(rb, rb.bed_day_value_per_patient, signed=True, need_full=True), fmt_money(rb.bed_day_value_per_patient - ra.bed_day_value_per_patient, delta_cur, signed=True) if (comp.same_currency and ra.full_accounting_available and rb.full_accounting_available) else "n/a"),
        ("Full Accounting Net / pt", _cell_money(ra, ra.full_cost_diff_net_per_patient, signed=True, need_full=True), _cell_money(rb, rb.full_cost_diff_net_per_patient, signed=True, need_full=True), fmt_money(comp.delta_b_minus_a_full_net, delta_cur, signed=True) if (comp.delta_b_minus_a_full_net is not None and ra.full_accounting_available and rb.full_accounting_available) else "n/a"),
        ("Break-even adherence (Full)", _fmt_be_adh(ra, ba.adherence_full.adherence, ba.adherence_full.reachable, pa.settings.adherence_locked), _fmt_be_adh(rb, bb.adherence_full.adherence, bb.adherence_full.reachable, pb.settings.adherence_locked), "Piecewise exact"),
        ("Break-even test price (Full)", fmt_money(ba.test_price_full, ra.currency) if ba.test_price_full is not None else "n/a", fmt_money(bb.test_price_full, rb.currency) if bb.test_price_full is not None else "n/a", "Max price for net >= 0"),
    ]
    return pd.DataFrame(
        [
            {
                "Metric / Provenance": m,
                f"Scenario A ({comp.preset_a_id})": va,
                f"Scenario B ({comp.preset_b_id})": vb,
                "Difference (B minus A)": vd,
            }
            for (m, va, vb, vd) in rows
        ]
    )


def render_compare_page(lang: str = "en") -> None:
    """Render side-by-side preset comparison and 'What Must Be True' threshold tables."""
    inputs: dict[str, float | None] = st.session_state["model_inputs"]
    settings: ModelSettings = st.session_state["model_settings"]
    preset_keys = list(PRESETS.keys())
    stay_keys = list(STAY_MODES.keys())

    st.header(tr("compare_header", lang))
    st.caption(
        "Compare open Group 3 preset choices side by side, then inspect exact single-input "
        "thresholds that flip the active scenario across break-even."
    )

    st.subheader("1. Side-by-Side Preset Comparison")
    default_b = "us_icu_cost_b_slide3" if "us_icu_cost_b_slide3" in preset_keys else preset_keys[0]
    if st.session_state.get("cmp_preset_a") not in preset_keys:
        st.session_state["cmp_preset_a"] = "us_icu_cost_a_task2"
    if st.session_state.get("cmp_stay_a") not in stay_keys:
        st.session_state["cmp_stay_a"] = stay_keys[0]
    if st.session_state.get("cmp_preset_b") not in preset_keys:
        st.session_state["cmp_preset_b"] = default_b
    if st.session_state.get("cmp_stay_b") not in stay_keys:
        st.session_state["cmp_stay_b"] = stay_keys[0]

    c_left, c_right = st.columns(2)
    with c_left:
        pid_a = st.selectbox(
            "Scenario A preset",
            options=preset_keys,
            format_func=lambda pid: PRESETS[pid].label,
            key="cmp_preset_a",
        )
        stay_a = st.selectbox(
            "Scenario A length-of-stay mode",
            options=stay_keys,
            format_func=lambda m: STAY_MODES[m]["label"],
            key="cmp_stay_a",
        )
    with c_right:
        pid_b = st.selectbox(
            "Scenario B preset",
            options=preset_keys,
            format_func=lambda pid: PRESETS[pid].label,
            key="cmp_preset_b",
        )
        stay_b = st.selectbox(
            "Scenario B length-of-stay mode",
            options=stay_keys,
            format_func=lambda m: STAY_MODES[m]["label"],
            key="cmp_stay_b",
        )

    comp = compare_scenarios(
        pid_a, stay_a, pid_b, stay_b, accounting_view=settings.accounting_view
    )
    ra, rb = comp.result_a, comp.result_b

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "Scenario A Headline Net",
        fmt_money(ra.headline_net_per_patient, ra.currency, signed=True) if ra.can_compute else "Enter EUR",
    )
    k2.metric(
        "Scenario B Headline Net",
        fmt_money(rb.headline_net_per_patient, rb.currency, signed=True) if rb.can_compute else "Enter EUR",
    )
    delta_head = (
        comp.delta_b_minus_a_cash_net
        if settings.accounting_view == "direct_cash"
        else comp.delta_b_minus_a_full_net
    )
    k3.metric(
        "Headline Delta (B minus A)",
        fmt_money(delta_head, ra.currency, signed=True) if delta_head is not None else "n/a",
    )
    k4.metric(
        "Freed Bed-Days Delta (B minus A)",
        f"{comp.delta_b_minus_a_bed_days:+.2f} days" if comp.delta_b_minus_a_bed_days is not None else "n/a",
    )

    if not ra.can_compute or not rb.can_compute:
        st.info(
            "Germany G-DRG starts with empty EUR tariffs (status: no source found). "
            "Use the Calculator page to test local EUR tariffs, or compare US Cost Tables A and B here."
        )
    st.plotly_chart(make_scenario_compare_plotly(comp))
    st.dataframe(_build_compare_df(comp), hide_index=True, width="stretch")

    st.subheader("2. What Must Be True: Break-Even Flip Thresholds (Active Scenario)")
    active_preset = PRESETS[settings.preset_id]
    st.markdown(f"**Active calculator scenario:** {active_preset.label}")
    st.caption(
        f"Evaluated on {accounting_basis_label(settings.accounting_view)} | "
        f"Stay mode: {settings.stay_mode}"
    )

    active_res = run_model(inputs, settings)
    if not active_res.can_compute:
        render_missing_inputs_warning(active_res)
        return
    if settings.accounting_view == "full_accounting" and not active_res.full_accounting_available:
        st.warning("Enter local ICU and ward bed-day tariffs to solve Full Accounting thresholds.")
        return

    flip_rows = compute_flip_thresholds(inputs, settings)
    cur_net = active_res.headline_net_per_patient
    state_word = "net-saving" if cur_net >= 0.0 else "net-cost"
    st.caption(
        f"Current active headline result is {fmt_money(cur_net, active_res.currency, signed=True)}/patient ({state_word}). "
        "Each row below holds all other inputs constant and solves the exact value where net value equals zero."
    )

    st.plotly_chart(make_flip_thresholds_plotly(flip_rows))
    if flip_rows:
        flip_df = pd.DataFrame(
            [
                {
                    "Parameter": r.label,
                    "Unit": r.unit,
                    "Current Value": f"{r.current_value:.4g}",
                    "Condition for Net >= 0": (
                        f"{r.direction} {r.threshold_value:.4g}"
                        if (r.reachable and r.threshold_value is not None)
                        else "Not reachable alone"
                    ),
                    "Sourced [Low, High]": (
                        f"[{r.low_bound:g}, {r.high_bound:g}]"
                        if (r.low_bound is not None and r.high_bound is not None)
                        else "One-sided or local"
                    ),
                    "Inside Sourced Range?": (
                        "Yes" if r.within_sourced_range is True else ("No" if r.within_sourced_range is False else "n/a")
                    ),
                    "Status": r.status,
                    "Source": r.source,
                    "Note": r.note,
                }
                for r in flip_rows
            ]
        )
        st.dataframe(flip_df, hide_index=True, width="stretch")
