"""Charts and Sensitivity view: Tornado, break-even sweeps, two-way table, and PSA.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from engine.model import ModelSettings, run_model
from engine.params import PARAM_BY_NAME
from engine.presets import PRESETS
from engine.psa import PSAResult, run_seeded_psa
from engine.sensitivity import (
    compute_adherence_curve,
    compute_break_even_summary,
    compute_test_price_curve,
    compute_tornado,
    compute_two_way_table,
)
from ui.charts_plotly import (
    make_adherence_breakeven_plotly,
    make_price_breakeven_plotly,
    make_tornado_plotly,
    make_two_way_plotly,
)
from ui.charts_psa_compare import make_psa_histogram_plotly
from ui.helpers import accounting_basis_label, fmt_money, render_missing_inputs_warning
from ui.i18n import tr


@st.cache_data(show_spinner=False)
def _cached_psa(
    items: tuple[tuple[str, float | None], ...],
    settings: ModelSettings,
    n_draws: int,
    seed: int,
    hold_adh: bool,
) -> PSAResult:
    """Memoize deterministic Monte Carlo runs across identical inputs and seeds."""
    return run_seeded_psa(
        dict(items), settings, n_draws=n_draws, seed=seed, hold_adherence_fixed=hold_adh
    )


def _skewed_param_names(inputs: dict[str, float | None], sampled: list[str], lang: str = "en") -> str:
    """List sampled inputs whose point value sits in the outer quarter of its sourced range."""
    names: list[str] = []
    for key in sampled:
        spec = PARAM_BY_NAME.get(key)
        val = inputs.get(key)
        if spec is None or val is None or spec.low is None or spec.high is None or spec.high <= spec.low:
            continue
        pos = (float(val) - spec.low) / (spec.high - spec.low)
        if pos < 0.25 or pos > 0.75:
            names.append(spec.label)
    lead = "z. B." if lang == "de" else "for example:"
    return f" ({lead} {', '.join(names[:4])})" if names else ""


def render_analysis_page(lang: str = "en") -> None:
    """Render interactive tornado, break-even adherence/price curves, two-way, and PSA."""
    inputs: dict[str, float | None] = st.session_state["model_inputs"]
    settings: ModelSettings = st.session_state["model_settings"]
    preset = PRESETS[settings.preset_id]

    st.header(tr("analysis_header", lang))
    st.markdown(f"**{tr('active_preset', lang)}** {preset.label}")
    st.caption(
        f"Headline basis: {accounting_basis_label(settings.accounting_view)} | "
        f"Source: {preset.source_file}"
    )

    result = run_model(inputs, settings)
    if not result.can_compute:
        render_missing_inputs_warning(result)
        return

    cur = result.currency
    use_annual = False
    if result.annual is not None:
        use_annual = st.checkbox(
            "Show tornado sensitivity in annual hospital totals",
            value=False,
            key="tornado_use_annual",
        )

    st.subheader("1. One-Way Tornado Sensitivity")
    st.caption(tr("an_tornado_what", lang))
    if settings.apply_cpi_2025:
        st.caption(
            "CPI note: Active 2017-to-2025 BLS Medical Care CPI scaling (x1.221) multiplies cross-study "
            "sensitivity bounds uniformly; non-2017 literature bounds are flagged in their source notes."
        )
    tornado_rows = compute_tornado(inputs, settings, use_annual=use_annual)
    st.plotly_chart(make_tornado_plotly(result, tornado_rows))
    if tornado_rows:
        tornado_df = pd.DataFrame(
            [
                {
                    "Parameter": r.label,
                    "Unit": r.unit,
                    "Low Bound": f"{r.low_input:g}",
                    "Base Input": f"{r.base_input:g}",
                    "High Bound": f"{r.high_input:g}",
                    "Output at Low": fmt_money(r.output_at_low, cur, signed=True),
                    "Base Output": fmt_money(r.base_output, cur, signed=True),
                    "Output at High": fmt_money(r.output_at_high, cur, signed=True),
                    "Total Spread": fmt_money(r.spread, cur),
                    "Status": r.status,
                    "Source": r.source,
                }
                for r in tornado_rows
            ]
        )
        st.dataframe(tornado_df, hide_index=True, width="stretch")
    else:
        st.info("No active parameters have non-zero sensitivity spread under the current switches.")

    be_summary = compute_break_even_summary(inputs, settings)

    st.subheader("2. Break-Even Physician Adherence")
    st.caption(tr("an_adh_what", lang))
    if not result.adherence_scaling_active:
        st.info(
            "Adherence scaling is locked at 1.0x for this study preset because no single reference "
            "study adherence (A_ref) is reported; curve remains flat across adherence."
        )
    adh_curve = compute_adherence_curve(inputs, settings)
    st.plotly_chart(make_adherence_breakeven_plotly(result, be_summary, adh_curve))
    st.caption(
        "Linear scaling applies k = A / A_ref once to reference study reductions and caps savings "
        "at usual-care baselines. Dotted line marks the 84% Malley et al. (2023) threshold."
    )

    st.subheader("3. Break-Even PCT Test Unit Price")
    st.caption(tr("an_price_what", lang))
    eff_base_price = float(inputs.get("cost_pct_test") or 50.0) * (
        1.0 if settings.pct_test_unscaled_in_cpi else result.cpi_multiplier
    )
    be_p_max = max(
        be_summary.test_price_full or 0.0,
        be_summary.test_price_direct_cash or 0.0,
    )
    sweep_max = max(120.0, eff_base_price * 2.0, min(be_p_max * 1.25, 600.0))
    price_curve = compute_test_price_curve(inputs, settings, max_price=sweep_max)
    st.plotly_chart(make_price_breakeven_plotly(result, be_summary, price_curve))
    p_full_txt = (
        f"{fmt_money(be_summary.test_price_full, cur)}/test"
        if be_summary.test_price_full is not None
        else "n/a (enter bed tariffs)"
    )
    p_cash_txt = (
        f"{fmt_money(be_summary.test_price_direct_cash, cur)}/test"
        if be_summary.test_price_direct_cash is not None
        else "n/a"
    )
    st.caption(
        f"Maximum break-even PCT test price ({result.price_year_label}): "
        f"{p_full_txt} (Full accounting) | {p_cash_txt} (Direct cash)."
    )

    st.subheader("4. Two-Way Sensitivity: Test Price vs Clinician Adherence")
    if not result.full_accounting_available:
        st.session_state["tw_matrix_view"] = "direct_cash"
        tw_opts = ["direct_cash"]
        st.caption(
            "Full Accounting two-way cells require local ICU and ward bed-day tariffs; showing Direct Cash basis."
        )
    else:
        tw_opts = ["full_accounting", "direct_cash"]
        if st.session_state.get("tw_matrix_view") not in tw_opts:
            st.session_state["tw_matrix_view"] = (
                "direct_cash" if settings.accounting_view == "direct_cash" else "full_accounting"
            )
    tw_basis = st.radio(
        "Two-way matrix accounting basis",
        options=tw_opts,
        format_func=accounting_basis_label,
        horizontal=True,
        key="tw_matrix_view",
    )
    two_way = compute_two_way_table(inputs, settings)
    st.plotly_chart(make_two_way_plotly(two_way, view=tw_basis))

    cells = (
        two_way.cells_direct_cash_net
        if tw_basis == "direct_cash"
        else two_way.cells_full_net
    )
    if cells:
        col_names = [f"{a * 100.0:.1f}% adherence" for a in two_way.adherence_cols]
        tw_rows = []
        for p_val, row_vals in zip(two_way.test_price_rows, cells, strict=True):
            entry: dict[str, str] = {"PCT Test Price": f"{fmt_money(p_val, cur)}/test"}
            for c_name, cell_v in zip(col_names, row_vals, strict=True):
                entry[c_name] = fmt_money(cell_v, cur, signed=True)
            tw_rows.append(entry)
        st.dataframe(pd.DataFrame(tw_rows), hide_index=True, width="stretch")
        grid_note = (
            "USD test price rows scaled by 2025 BLS CPI x1.221 from $27.22-$95.81 (with midpoints $38.44, $72.74)."
            if settings.apply_cpi_2025
            else "USD test price grid spans $27.22 (CMS CLFS) to $95.81 (Slide 3) with midpoints $38.44 and $72.74."
        )
        st.caption(
            "Sourced adherence grid: 39.4% (ProACT CAP), 44.0% (SAPS low), 53.0% (SAPS 48h), "
            f"64.8% (ProACT overall), 84.0% (Malley threshold), 90.8% (ProHOSP). {grid_note}"
        )

    st.subheader("5. Seeded Probabilistic Range Simulation (Monte Carlo)")
    st.markdown(tr("an_psa_what", lang))
    st.caption(
        "PARAMS.csv records cross-study low/high bounds rather than standard errors. "
        "This exploratory check draws deterministic triangular samples (low, active, high) "
        "over active parameters with two-sided bounds while holding A_ref and baseline C. difficile risk "
        "(0.009 in PARAMS.csv is Broyles post-PCT incidence) fixed at their point values."
    )
    if settings.apply_cpi_2025:
        st.caption(
            "CPI note: Active 2025 BLS Medical Care CPI scaling (x1.221) multiplies sampled USD cost draws uniformly."
        )
    p_col1, p_col2, p_col3 = st.columns(3)
    with p_col1:
        psa_seed = int(
            st.number_input(
                "Random seed (reproducible)",
                min_value=0.0,
                max_value=999999.0,
                value=42.0,
                step=1.0,
                format="%.0f",
                key="psa_seed_input",
            )
        )
    with p_col2:
        draw_opts = [200, 500, 1000, 2000]
        if st.session_state.get("psa_n_draws") not in draw_opts:
            st.session_state["psa_n_draws"] = 500
        psa_draws = int(
            st.selectbox(
                "Number of Monte Carlo draws",
                options=draw_opts,
                key="psa_n_draws",
            )
        )
    with p_col3:
        hold_adh = st.checkbox(
            "Hold clinician adherence fixed at point value",
            value=False,
            key="psa_hold_adherence",
        )

    psa_res = _cached_psa(tuple(sorted(inputs.items())), settings, psa_draws, psa_seed, hold_adh)
    if psa_res.can_compute and psa_res.sampled_params:
        use_cash_psa = settings.accounting_view == "direct_cash" or not psa_res.full_accounting_available
        mean_p = psa_res.mean_cash_net if use_cash_psa else psa_res.mean_full_net
        p05_p = psa_res.p05_cash_net if use_cash_psa else psa_res.p05_full_net
        p50_p = psa_res.p50_cash_net if use_cash_psa else psa_res.p50_full_net
        p95_p = psa_res.p95_cash_net if use_cash_psa else psa_res.p95_full_net
        pos_p = psa_res.prob_positive_cash if use_cash_psa else psa_res.prob_positive_full

        s1, s2, s3, s4 = st.columns(4)
        s1.metric("PSA Mean Net / Patient", fmt_money(mean_p, cur, signed=True))
        s2.metric("PSA Median (P50)", fmt_money(p50_p, cur, signed=True))
        s3.metric("P05 to P95 Interval", f"{fmt_money(p05_p, cur, signed=True)} to {fmt_money(p95_p, cur, signed=True)}")
        s4.metric("Share of Draws Net-Positive", f"{pos_p * 100.0:.1f}%")

        base_p = result.direct_cash_net_per_patient if use_cash_psa else result.full_cost_diff_net_per_patient
        if base_p is not None and mean_p is not None and abs(mean_p - base_p) > 0.05 * max(abs(base_p), 1.0):
            st.caption(
                tr("an_psa_mean_why", lang).format(
                    base=fmt_money(base_p, cur, signed=True),
                    names=_skewed_param_names(inputs, psa_res.sampled_params, lang),
                )
            )
        st.plotly_chart(make_psa_histogram_plotly(psa_res, accounting_view=settings.accounting_view))
        fixed_txt = ", ".join(psa_res.fixed_without_range) if psa_res.fixed_without_range else "none"
        widen_txt = (
            f" | Bounds widened to include active preset value on: {', '.join(psa_res.widened_to_active_params)}."
            if psa_res.widened_to_active_params
            else ""
        )
        st.caption(
            f"Sampled parameters ({len(psa_res.sampled_params)}): {', '.join(psa_res.sampled_params)} | "
            f"Held fixed at point value: {fixed_txt}.{widen_txt}"
        )
    else:
        st.info("No active parameters carry two-sided sourced bounds under the current settings.")
