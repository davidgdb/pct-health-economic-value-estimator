"""Side-by-side Scenario Compare tab for open team choices."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from engine.model import ModelConfig, ModelResult, run_model
from engine.presets import CLINICAL_STUDIES, PRESETS, STAY_MODES, build_preset_inputs
from engine.sensitivity import BreakEvenAdherenceResult, break_even_adherence, break_even_test_price
from reports.pptx_helpers import fmt_break_even, fmt_money, fmt_test_price, neg_cost
from ui.charts import make_comparison_chart
from ui.i18n import tr


@st.cache_data(show_spinner=False)
def _cached_compare_scenario(
    preset_id: str,
    study_id: str,
    stay_id: str,
    adh_pct: float | None,
    apply_cpi: bool,
) -> tuple[ModelResult, BreakEvenAdherenceResult, float | None]:
    preset = PRESETS[preset_id]
    study = CLINICAL_STUDIES[study_id]
    inputs, _ = build_preset_inputs(preset_id, study_id=study_id, stay_mode_id=stay_id)
    if study.adherence_ref is not None and adh_pct is not None:
        inputs["adherence_hospital"] = adh_pct / 100.0
    cfg = ModelConfig(
        currency=preset.currency,
        include_cdi=True,
        prevent_cdi_stay_double_count=True,
        apply_cpi_2025=apply_cpi,
        allow_cpi_2025=preset.allow_cpi_2025,
        lock_adherence_scaling=(study.adherence_ref is None),
    )
    res = run_model(inputs, cfg)
    be_adh = break_even_adherence(inputs, cfg)
    be_price = break_even_test_price(inputs, cfg, direct_cash_only=False)
    return res, be_adh, be_price


def _run_scenario_column(
    tag: str,
    title: str,
    default_preset_idx: int,
    lang: str = "en",
) -> tuple[str, ModelResult, BreakEvenAdherenceResult, float | None]:
    """Render selectors for one scenario column and return its engine results."""
    de = lang == "de"
    st.markdown(f"#### {title}")
    preset_ids = list(PRESETS.keys())
    preset_id = st.selectbox(
        "Preset" if not de else "Voreinstellung",
        options=preset_ids,
        index=default_preset_idx,
        format_func=lambda pid: PRESETS[pid].label,
        key=f"cmp_preset_{tag}",
    )
    preset = PRESETS[preset_id]

    study_ids = list(CLINICAL_STUDIES.keys())
    study_id = st.selectbox(
        "Klinische Studie" if de else "Clinical study",
        options=study_ids,
        index=study_ids.index(preset.default_study_id),
        format_func=lambda sid: CLINICAL_STUDIES[sid].label,
        key=f"cmp_study_{tag}_{preset_id}",
    )

    stay_ids = list(STAY_MODES.keys())
    stay_id = st.selectbox(
        "Verweildauer-Schalter" if de else "Stay reduction switch",
        options=stay_ids,
        index=stay_ids.index(preset.default_stay_mode),
        format_func=lambda lid: STAY_MODES[lid].label,
        key=f"cmp_stay_{tag}_{preset_id}",
    )

    inputs, _ = build_preset_inputs(preset_id, study_id=study_id, stay_mode_id=stay_id)
    study = CLINICAL_STUDIES[study_id]

    adh_pct: float | None = None
    if study.adherence_ref is not None:
        adh_pct = st.slider(
            "Klinik-Adhaerenz (%)" if de else "Hospital adherence (%)",
            min_value=0.0,
            max_value=100.0,
            value=round(float(inputs.get("adherence_hospital") or study.adherence_ref) * 100.0, 1),
            step=1.0,
            key=f"cmp_adh_{tag}_{preset_id}_{study_id}",
        )
    else:
        st.caption(
            "Adhaerenz-Skalierung auf 1,0x gesperrt (kein einzelnes A_ref)."
            if de
            else "Adherence scaling locked at 1.0x (study has no single A_ref)."
        )

    apply_cpi = False
    if preset.allow_cpi_2025:
        apply_cpi = st.checkbox(
            "2017 USD auf 2025 USD anpassen" if de else "Adjust 2017 USD to 2025 USD",
            value=False,
            key=f"cmp_cpi_{tag}_{preset_id}",
        )

    res, be_adh, be_price = _cached_compare_scenario(
        preset_id=preset_id,
        study_id=study_id,
        stay_id=stay_id,
        adh_pct=adh_pct,
        apply_cpi=apply_cpi,
    )
    details = [study_id, stay_id]
    if adh_pct is not None:
        adh_txt = f"{adh_pct:.1f}".rstrip("0").rstrip(".")
        details.append(f"{adh_txt}%")
    if apply_cpi:
        details.append("2025 CPI")
    short_label = f"{preset.preset_id} ({', '.join(details)})"
    return short_label, res, be_adh, be_price


def render_compare_page(lang: str = "en") -> None:
    """Render side-by-side comparison of any two preset/study/stay scenarios."""
    de = lang == "de"
    st.subheader(tr(lang, "cmp_header"))
    st.write(tr(lang, "cmp_intro"))

    col_a, col_b = st.columns(2)
    with col_a:
        label_a, res_a, be_a, price_a = _run_scenario_column(
            "a", "Szenario A (Basis)" if de else "Scenario A (Baseline)", 0, lang=lang
        )
    with col_b:
        label_b, res_b, be_b, price_b = _run_scenario_column(
            "b", "Szenario B (Alternative)" if de else "Scenario B (Alternative)", 1, lang=lang
        )

    if res_a.currency != res_b.currency:
        st.warning(
            f"Szenario A nutzt {res_a.currency} und Szenario B nutzt {res_b.currency}. Betraege nicht direkt subtrahieren."
            if de
            else f"Scenario A uses {res_a.currency} and Scenario B uses {res_b.currency}. Do not subtract amounts across currencies."
        )

    da, db = res_a.department, res_b.department
    be_a_str = fmt_break_even(be_a, lang=lang)
    be_b_str = fmt_break_even(be_b, lang=lang)

    d_unit = "T" if de else "d"
    d_pt_unit = "T/Pat." if de else "d/pt"
    rows = [
        ("Labor PCT-Testkosten / Pat." if de else "Lab PCT test cost / pt", fmt_money(neg_cost(da.lab_cost), res_a.currency, lang=lang), fmt_money(neg_cost(db.lab_cost), res_b.currency, lang=lang)),
        ("Apotheke Antibiotika-Cash / Pat." if de else "Pharmacy abx saving / pt", fmt_money(da.pharmacy_cash_saving, res_a.currency, lang=lang), fmt_money(db.pharmacy_cash_saving, res_b.currency, lang=lang)),
        ("Vermiedene CDI-Kosten / Pat." if de else "Avoided CDI saving / pt", fmt_money(da.cdi_cash_saving, res_a.currency, lang=lang), fmt_money(db.cdi_cash_saving, res_b.currency, lang=lang)),
        ("Direkter Netto-Cash / Pat." if de else "Direct cash net saving / pt", fmt_money(da.direct_cash_net_saving, res_a.currency, lang=lang), fmt_money(db.direct_cash_net_saving, res_b.currency, lang=lang)),
        ("Bettentag-Bewertung / Pat." if de else "Bed-day accounting / pt", fmt_money(da.bed_day_accounting_value, res_a.currency, lang=lang), fmt_money(db.bed_day_accounting_value, res_b.currency, lang=lang)),
        ("Gesamt-Nettodifferenz / Pat." if de else "Total net difference / pt", fmt_money(da.total_net_cost_difference, res_a.currency, lang=lang), fmt_money(db.total_net_cost_difference, res_b.currency, lang=lang)),
        ("Vermiedene Antibiotikatage / Pat." if de else "Antibiotic days avoided / pt", f"{res_a.delta_abx_days:.2f} {d_unit}", f"{res_b.delta_abx_days:.2f} {d_unit}"),
        ("Freie Bettentage / Pat." if de else "Bed-days freed / pt", f"{res_a.delta_icu_days + res_a.delta_ward_days:.2f} {d_unit}", f"{res_b.delta_icu_days + res_b.delta_ward_days:.2f} {d_unit}"),
        ("Break-Even-Adhaerenz" if de else "Break-even adherence", be_a_str, be_b_str),
        ("Max. PCT-Testpreis" if de else "Max PCT test price", fmt_test_price(price_a, res_a.currency, res_a.cost_ready, lang=lang), fmt_test_price(price_b, res_b.currency, res_b.cost_ready, lang=lang)),
    ]
    comp_df = pd.DataFrame(rows, columns=["Kennzahl" if de else "Metric", f"A: {label_a}", f"B: {label_b}"])
    st.dataframe(comp_df, width="stretch", hide_index=True)

    if res_a.cost_ready and res_b.cost_ready and res_a.currency == res_b.currency:
        ann_n = st.number_input(
            "Optionale jaehrliche Patientenzahl fuer Differenzrechnung"
            if de
            else "Optional annual eligible patients for difference scaling",
            min_value=0.0,
            value=None,
            step=50.0,
            format="%.0f",
            placeholder="Optional",
            key="cmp_annual_patients",
        )
        d_cash = (db.direct_cash_net_saving or 0.0) - (da.direct_cash_net_saving or 0.0)
        d_total = (db.total_net_cost_difference or 0.0) - (da.total_net_cost_difference or 0.0)
        d_abx = res_b.delta_abx_days - res_a.delta_abx_days
        k1, k2, k3 = st.columns(3)
        has_ann = ann_n is not None and ann_n > 0
        ann_lbl = "Jahr" if de else "Annual"
        with k1:
            ann_cash_txt = (
                f"{ann_lbl}: {fmt_money(d_cash * float(ann_n), res_a.currency, lang=lang)}"
                if has_ann
                else None
            )
            st.metric(
                "Delta Direkt-Cash (B - A)" if de else "Delta Direct Cash (B - A)",
                fmt_money(d_cash, res_a.currency, lang=lang),
                delta=ann_cash_txt,
            )
        with k2:
            ann_delta_txt = (
                f"{ann_lbl}: {fmt_money(d_total * float(ann_n), res_a.currency, lang=lang)}"
                if has_ann
                else None
            )
            st.metric(
                "Delta Gesamt-Netto (B - A)" if de else "Delta Total Net (B - A)",
                fmt_money(d_total, res_a.currency, lang=lang),
                delta=ann_delta_txt,
            )
        with k3:
            ann_abx_txt = (
                f"{ann_lbl}: {d_abx * float(ann_n):+,.1f} {d_unit}"
                if has_ann
                else None
            )
            st.metric(
                "Delta Antibiotikatage (B - A)" if de else "Delta Antibiotic Days (B - A)",
                f"{d_abx:+.2f} {d_pt_unit}",
                delta=ann_abx_txt,
            )
        st.plotly_chart(
            make_comparison_chart(f"A: {label_a}", res_a, f"B: {label_b}", res_b, lang=lang),
            width="stretch",
        )
    else:
        st.info(
            "Balkendiagramm ausgeblendet: beide Szenarien brauchen dieselbe Waehrung und vollstaendige Stueckkosten."
            if de
            else "Comparison chart hidden until both scenarios share the same currency and have complete unit costs."
        )
