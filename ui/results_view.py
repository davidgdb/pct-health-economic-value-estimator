"""Results, pathway table, break-even summary, and sensitivity charts for Estimator tab."""

from __future__ import annotations

from dataclasses import asdict

import pandas as pd
import streamlit as st

from engine.model import ModelConfig, ModelResult
from engine.sensitivity import (
    AdherenceCurvePoint,
    BreakEvenAdherenceResult,
    TornadoBar,
    TwoWayGrid,
    break_even_test_price,
    compute_adherence_curve,
    compute_tornado,
    compute_two_way_grid,
)
from reports.pptx_helpers import fmt_break_even, fmt_break_even_note, fmt_money, fmt_test_price, neg_cost
from ui.charts import make_break_even_chart, make_department_chart, make_tornado_chart
from ui.i18n import tr


def two_way_test_prices(
    inputs: dict[str, float | None],
    cfg: ModelConfig,
    currency: str,
    cpi_mult: float = 1.0,
    eff_test_price: float | None = None,
) -> list[float] | None:
    """Return display-year PCT test price columns for the two-way sensitivity grid."""
    if currency == "USD":
        scale_p = cfg.apply_cpi_2025 and cpi_mult > 1.0 and not cfg.pct_test_price_unscaled_for_cpi
        mid_p = round(49.66 * cpi_mult, 2) if scale_p else 49.66
        base_prices = [27.22, mid_p, 95.81]
        if eff_test_price is not None and eff_test_price >= 0.0 and all(abs(eff_test_price - p) > 0.02 for p in base_prices):
            return sorted([*base_prices, round(eff_test_price, 2)])
        return None
    local_price = float(inputs.get("cost_pct_test") or 0.0)
    return (
        list(dict.fromkeys(round(local_price * f, 2) for f in (0.75, 1.0, 1.25)))
        if local_price > 0
        else [0.0]
    )


@st.cache_data(show_spinner=False)
def _cached_sensitivity(
    input_items: tuple[tuple[str, float | None], ...],
    cfg_items: tuple[tuple[str, object], ...],
    source_items: tuple[tuple[str, tuple[str, str]], ...],
    currency: str,
    cpi_mult: float = 1.0,
    eff_test_price: float | None = None,
) -> tuple[list[AdherenceCurvePoint], list[TornadoBar], TwoWayGrid, float | None]:
    inputs = dict(input_items)
    cfg = ModelConfig(**dict(cfg_items))  # type: ignore[arg-type]
    sources = dict(source_items)
    curve = compute_adherence_curve(inputs, cfg)
    tornado = compute_tornado(inputs, cfg, sources=sources)
    be_price_cash = break_even_test_price(inputs, cfg, direct_cash_only=True)
    grid_prices = two_way_test_prices(inputs, cfg, currency, cpi_mult, eff_test_price)
    grid = compute_two_way_grid(inputs, cfg, test_prices=grid_prices)
    return curve, tornado, grid, be_price_cash


def render_estimator_results(
    user_inputs: dict[str, float | None],
    sources: dict[str, tuple[str, str]],
    cfg: ModelConfig,
    result: ModelResult,
    be_adh: BreakEvenAdherenceResult,
    be_price: float | None,
    lang: str = "en",
) -> None:
    """Render warnings, KPI cards, pathway table, What Must Be True, charts, and two-way grid."""
    de = lang == "de"
    st.subheader(tr(lang, "results_header"))
    if not result.cost_ready:
        missing_str = ", ".join(result.missing_cost_inputs)
        st.warning(
            f"Stueckkosten fehlen fuer dieses Preset: {missing_str}. Klinische Effekte werden gezeigt; lokale Kosten eingeben."
            if de
            else f"Unit costs are missing for this preset: {missing_str}. Clinical reductions are shown below; enter local hospital unit costs to compute financial results."
        )
    if result.low_adherence_warning:
        st.warning(
            "Klinik-Adhaerenz liegt unter 84%. Malley et al. (2023) fanden darunter keine signifikante Reduktion in ProACT; lineare Skalierung kann Einsparungen ueberschaetzen."
            if de
            else "Hospital adherence is below 84%. Malley et al. (2023) found adherence below 84% gave no significant antibiotic reduction in ProACT; linear scaling may overstate savings."
        )
    if result.cdi_status == "suppressed_double_count":
        st.info(
            "C.-difficile-Einsparungen pausieren bei aktiver Verweildauer-Reduktion, um Krankenhaustage nicht doppelt zu zaehlen."
            if de
            else "C. difficile savings are paused while length-of-stay reduction is active so extra hospital days in Mewes CDI costs are not counted twice."
        )

    m1, m2, m3, m4 = st.columns(4)
    dept = result.department
    with m1:
        st.metric(tr(lang, "metric_cash"), fmt_money(dept.direct_cash_net_saving, result.currency, lang=lang))
    with m2:
        freed_txt = "Bettentage frei" if de else "bed-days freed"
        st.metric(
            tr(lang, "metric_bed"),
            fmt_money(dept.bed_day_accounting_value, result.currency, lang=lang),
            delta=f"{result.delta_icu_days + result.delta_ward_days:.2f} {freed_txt}",
        )
    with m3:
        st.metric(tr(lang, "metric_total"), fmt_money(dept.total_net_cost_difference, result.currency, lang=lang))
    with m4:
        be_str = fmt_break_even(be_adh, lang=lang)
        max_price_str = fmt_test_price(be_price, result.currency, result.cost_ready, lang=lang)
        max_lbl = "Max. Testpreis" if de else "Max test price"
        st.metric(tr(lang, "metric_be"), be_str, delta=f"{max_lbl}: {max_price_str}")

    if de:
        st.caption(
            f"Vermiedene Antibiotikatage: {result.delta_abx_days:.2f} T/Pat. | "
            f"Adhaerenz-Faktor k: {result.scaling_factor_k:.2f}x ({'aktiv' if result.adherence_scaling_active else 'gesperrt bei 1,0x'}) | "
            f"AMR aktiv: {'ja' if result.amr_active else 'nein (Basis/Reduktion fehlt)'}"
        )
    else:
        st.caption(
            f"Antibiotic days avoided: {result.delta_abx_days:.2f} days/pt | "
            f"Adherence scaling k: {result.scaling_factor_k:.2f}x ({'active' if result.adherence_scaling_active else 'locked at 1.0x'}) | "
            f"AMR active: {'yes' if result.amr_active else 'no (missing verified baseline/drop)'}"
        )

    if result.annual is not None:
        ann = result.annual
        if de:
            st.success(
                f"Jahreseffekt ({int(round(ann.annual_eligible_patients))} Pat./Jahr): "
                f"Direkt-Cash {fmt_money(ann.direct_cash_net_saving, result.currency, lang=lang)}, "
                f"Gesamt-Netto {fmt_money(ann.total_net_cost_difference, result.currency, lang=lang)}, "
                f"{ann.abx_days_avoided:,.1f} Antibiotikatage, {ann.total_bed_days_freed:,.1f} Bettentage."
            )
        else:
            st.success(
                f"Annual hospital impact ({int(round(ann.annual_eligible_patients))} patients/year): "
                f"Direct cash net {fmt_money(ann.direct_cash_net_saving, result.currency, lang=lang)}, "
                f"Total net {fmt_money(ann.total_net_cost_difference, result.currency, lang=lang)}, "
                f"{ann.abx_days_avoided:,.1f} antibiotic days avoided, "
                f"{ann.total_bed_days_freed:,.1f} bed-days freed."
            )
    else:
        st.info(
            "Jaehrliche Patientenzahl ist leer. Es werden Pro-Patient-Werte gezeigt (Zahl eingeben oder oben 'Demo-Klinik laden' klicken)."
            if de
            else "Annual eligible patients is blank. Showing per-patient outputs only (enter patient volume or click 'Load demo hospital (500 patients per year)' above for annual totals)."
        )

    if result.cost_ready and dept.total_net_cost_difference is not None:
        st.subheader(tr(lang, "pathway_header"))
        ua, pa = result.usual_arm, result.pct_arm
        pathway_rows = [
            ("ITS-Verweildauer (Tage/Pat.)" if de else "ICU stay (days/pt)", f"{ua.icu_days:.2f}", f"{pa.icu_days:.2f}", fmt_money(dept.icu_bed_accounting_value, result.currency, lang=lang)),
            ("Normalstation (Tage/Pat.)" if de else "General ward stay (days/pt)", f"{ua.ward_days:.2f}", f"{pa.ward_days:.2f}", fmt_money(dept.ward_bed_accounting_value, result.currency, lang=lang)),
            ("Antibiotikatage (Tage/Pat.)" if de else "Antibiotic days (days/pt)", f"{ua.abx_days:.2f}", f"{pa.abx_days:.2f}", fmt_money(dept.pharmacy_cash_saving, result.currency, lang=lang)),
            ("C.-difficile-Risiko (%)" if de else "C. difficile risk (%)", f"{ua.cdi_prob * 100:.2f}%", f"{pa.cdi_prob * 100:.2f}%", fmt_money(dept.cdi_cash_saving, result.currency, lang=lang)),
        ]
        if result.amr_active:
            pathway_rows.append(
                ("AMR-Risiko (%)" if de else "Resistant infection (AMR) risk (%)", f"{ua.amr_prob * 100:.2f}%", f"{pa.amr_prob * 100:.2f}%", fmt_money(dept.amr_cash_saving, result.currency, lang=lang))
            )
        pathway_rows.extend([
            ("PCT-Tests (Tests/Pat.)" if de else "PCT tests (tests/pt)", f"{ua.pct_tests:.1f}", f"{pa.pct_tests:.1f}", fmt_money(neg_cost(dept.lab_cost), result.currency, lang=lang)),
            ("Gesamtkosten / Pat." if de else "Total pathway cost / pt", fmt_money(ua.total_cost, result.currency, lang=lang), fmt_money(pa.total_cost, result.currency, lang=lang), fmt_money(dept.total_net_cost_difference, result.currency, lang=lang)),
        ])
        cols = ["Ressource / Ergebnis", "Standard", "PCT-gesteuert", "Netto (+ = Einsparung)"] if de else ["Resource / Outcome", "Usual Care", "PCT-Guided Care", "Net Saving (+ = saving)"]
        st.dataframe(pd.DataFrame(pathway_rows, columns=cols), width="stretch", hide_index=True)

        st.markdown(f"**{tr(lang, 'wmt_header')}**")
        curve, tornado, grid, be_price_cash = _cached_sensitivity(
            tuple(sorted(user_inputs.items())),
            tuple(sorted(asdict(cfg).items())),
            tuple(sorted(sources.items())),
            result.currency,
            result.cpi_multiplier,
            result.effective_unit_costs.get("cost_pct_test"),
        )
        tp_tot = fmt_test_price(be_price, result.currency, result.cost_ready, lang=lang)
        tp_cash = fmt_test_price(be_price_cash, result.currency, result.cost_ready, lang=lang)
        wmt_lines = [
            f"- **{'Adhaerenz' if de else 'Adherence'}:** {fmt_break_even_note(be_adh, lang=lang)}",
            (
                f"- **PCT-Testpreis:** Break-Even bei {tp_tot} je Test (Gesamt-Netto) oder {tp_cash} (nur Direkt-Cash)."
                if de
                else f"- **PCT test price:** Hospital breaks even at {tp_tot} per test (total net) or {tp_cash} (direct cash only)."
            ),
        ]
        c_abx = result.effective_unit_costs.get("cost_abx_day")
        if c_abx and c_abx > 0:
            other_gross = (
                (dept.cdi_cash_saving or 0.0)
                + (dept.amr_cash_saving or 0.0)
                + (dept.bed_day_accounting_value or 0.0)
            )
            req_abx_days = max(0.0, ((dept.lab_cost or 0.0) - other_gross) / c_abx)
            exceeds = req_abx_days > result.usual_arm.abx_days + 1e-6
            extra_en = f" (exceeds usual {result.usual_arm.abx_days:.2f}d baseline)" if exceeds else ""
            extra_de = f" (uebersteigt Basis {result.usual_arm.abx_days:.2f}T)" if exceeds else ""
            wmt_lines.append(
                f"- **Noetige Antibiotikatage:** Mindestens {req_abx_days:.2f} vermiedene Tage/Pat. noetig (aktuell: {result.delta_abx_days:.2f} Tage/Pat.){extra_de}."
                if de
                else f"- **Antibiotic days needed:** Needs at least {req_abx_days:.2f} antibiotic days avoided/pt (current: {result.delta_abx_days:.2f} days/pt) at this test price{extra_en}."
            )
        flippers = [
            b
            for b in tornado
            if (b.net_at_low < 0.0 <= b.net_at_high) or (b.net_at_high < 0.0 <= b.net_at_low)
        ][:3]
        if flippers:
            flip_txt = "; ".join(
                f"{b.label} ({fmt_money(b.net_at_low, result.currency, lang=lang)} .. {fmt_money(b.net_at_high, result.currency, lang=lang)})"
                for b in flippers
            )
            wmt_lines.append(
                f"- **Vorzeichenwechsel im Tornado:** {flip_txt}."
                if de
                else f"- **Inputs that flip the result (Tornado sign flips):** {flip_txt}."
            )
        c_icu = result.effective_unit_costs.get("cost_icu_day")
        c_ward = result.effective_unit_costs.get("cost_ward_day")
        stay_cost: float | None = None
        stay_base = 0.0
        stay_unit_en = "ICU bed-days"
        stay_unit_de = "ITS-Bettentage"
        if result.usual_arm.icu_days > 0 and c_icu and c_icu > 0:
            stay_cost = c_icu
            stay_base = result.usual_arm.icu_days
        elif result.usual_arm.ward_days > 0 and c_ward and c_ward > 0:
            stay_cost = c_ward
            stay_base = result.usual_arm.ward_days
            stay_unit_en = "general ward bed-days"
            stay_unit_de = "Normalstations-Bettentage"
        if dept.direct_cash_net_saving is not None and dept.direct_cash_net_saving < -0.005 and stay_cost is not None:
            cdi_paused_if_stay = result.cdi_status == "active" and cfg.prevent_cdi_stay_double_count
            non_cdi_gap = (dept.lab_cost or 0.0) - (dept.pharmacy_cash_saving or 0.0) - (dept.amr_cash_saving or 0.0)
            cash_gap = max(abs(dept.direct_cash_net_saving), non_cdi_gap) if cdi_paused_if_stay else abs(dept.direct_cash_net_saving)
            req_stay = cash_gap / stay_cost
            exceeds_stay = req_stay > stay_base + 1e-6
            freed_now = result.delta_icu_days + result.delta_ward_days
            freed_en = f"; currently freeing {freed_now:.2f}d" if freed_now > 0 else ""
            freed_de = f"; aktuell {freed_now:.2f}T frei" if freed_now > 0 else ""
            stay_ex_en = f"; exceeds {stay_base:.1f}d baseline" if exceeds_stay else ""
            stay_ex_de = f"; uebersteigt Basis {stay_base:.1f}T" if exceeds_stay else ""
            cdi_note_en = "; stay reduction pauses CDI saving" if cdi_paused_if_stay else ""
            cdi_note_de = "; Verweildauer pausiert CDI" if cdi_paused_if_stay else ""
            wmt_lines.append(
                f"- **Verweildauer bei negativem Cash:** Mindestens {req_stay:.3f} {stay_unit_de} je Patient noetig ({cash_gap:,.2f} {result.currency}{cdi_note_de}{stay_ex_de}{freed_de})."
                if de
                else f"- **Stay days if direct cash is negative:** Needs at least {req_stay:.3f} {stay_unit_en} freed per patient (worth {cash_gap:,.2f} {result.currency}{cdi_note_en}{stay_ex_en}{freed_en}) to offset direct cash loss."
            )
        st.markdown("\n".join(wmt_lines))

        if cfg.lock_adherence_scaling:
            st.caption(
                "Hinweis: Diese Studie nennt kein einzelnes A_ref; die Kurve bleibt daher flach bei 1,0x (A_ref im Erweitert-Modus eintragbar)."
                if de
                else "Note: Adherence scaling is locked at 1.0x (no single A_ref reported), so the curve and two-way rows stay flat across adherence values."
            )
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(make_department_chart(result, lang=lang), width="stretch")
        with c2:
            active_adh = user_inputs.get("adherence_hospital") if result.adherence_scaling_active else None
            st.plotly_chart(
                make_break_even_chart(curve, be_adh, active_adh, result.currency, lang=lang),
                width="stretch",
            )

        if tornado:
            st.plotly_chart(
                make_tornado_chart(tornado, dept.total_net_cost_difference, result.currency, lang=lang),
                width="stretch",
            )

        st.subheader(tr(lang, "two_way_header"))
        two_way_metric = st.radio(
            "Angezeigter Tabellenwert" if de else "Two-way table metric",
            options=["total", "cash"],
            format_func=lambda opt: (
                ("Gesamt-Netto (inkl. Bettentage)" if de else "Total net difference (incl. bed-days)")
                if opt == "total"
                else ("Nur Direkt-Cash (ohne Bettentage)" if de else "Direct cash net only (excl. bed-days)")
            ),
            horizontal=True,
            key="ui_two_way_metric",
        )
        grid_rows = grid.net_per_patient_rows if two_way_metric == "total" else grid.direct_cash_net_rows
        adh_sfx = "% Adh." if de else "% adh"
        grid_df = pd.DataFrame(
            grid_rows,
            index=[f"{a * 100:.1f}{adh_sfx}" for a in grid.adherence_values],
            columns=[f"{p:,.2f} {result.currency}/{'Test' if de else 'test'}" for p in grid.test_prices],
        )
        st.dataframe(grid_df.round(2), width="stretch")
