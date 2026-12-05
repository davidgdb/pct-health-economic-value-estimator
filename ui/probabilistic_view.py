"""Streamlit section for seeded probabilistic sensitivity analysis."""

from __future__ import annotations

from dataclasses import asdict

import streamlit as st

from engine.model import ModelConfig
from engine.probabilistic import ProbabilisticResult, run_probabilistic_sensitivity
from reports.pptx_helpers import fmt_money
from ui.charts import make_probabilistic_chart
from ui.i18n import tr


@st.cache_data(show_spinner=False)
def _cached_probabilistic(
    input_items: tuple[tuple[str, float | None], ...],
    cfg_items: tuple[tuple[str, object], ...],
    n_runs: int,
    seed: int,
    include_stay: bool,
) -> ProbabilisticResult:
    cfg = ModelConfig(**dict(cfg_items))  # type: ignore[arg-type]
    return run_probabilistic_sensitivity(
        inputs=dict(input_items),
        config=cfg,
        n_runs=n_runs,
        seed=seed,
        include_stay_uncertainty=include_stay,
    )


def render_probabilistic_section(
    inputs: dict[str, float | None],
    cfg: ModelConfig,
    currency: str,
    cost_ready: bool,
    lang: str = "en",
) -> None:
    """Render controls, summary metrics, and histogram for a seeded Monte Carlo run."""
    with st.expander(tr(lang, "prob_header"), expanded=False):
        if not cost_ready:
            st.info(
                "Enter missing local unit costs above to run seeded Monte Carlo draws."
                if lang == "en"
                else "Geben Sie fehlende lokale Stueckkosten ein, um die Monte-Carlo-Analyse zu starten."
            )
            return

        c1, c2, c3 = st.columns([1.2, 1.0, 1.8])
        with c1:
            n_runs = st.selectbox(
                tr(lang, "prob_runs"),
                options=[200, 500, 1000],
                index=1,
                key="ui_prob_runs",
            )
        with c2:
            seed = int(
                st.number_input(
                    tr(lang, "prob_seed"),
                    min_value=0,
                    max_value=999999,
                    value=42,
                    step=1,
                    key="ui_prob_seed",
                )
            )
        with c3:
            include_stay = st.checkbox(
                tr(lang, "prob_stay_opt"),
                value=False,
                key="ui_prob_stay",
            )

        prob = _cached_probabilistic(
            tuple(sorted(inputs.items())),
            tuple(sorted(asdict(cfg).items())),
            int(n_runs),
            seed,
            include_stay,
        )
        de = lang == "de"
        if de:
            stay_de = (
                "inkl. Verweildauer-Unsicherheit (CDI pausiert gegen Doppelzaehlung)"
                if include_stay
                else "Verweildauer fest"
            )
            note_txt = (
                f"{prob.n_runs} seed-basierte Dreiecks-Ziehungen (Seed={prob.seed}, "
                f"{len(prob.sampled_params)} belegte Bereiche, {stay_de}). Variierte Eingaben: {', '.join(prob.sampled_params)}."
            )
            st.caption(note_txt)
        else:
            st.caption(f"{prob.note} Sampled inputs: {', '.join(prob.sampled_params)}.")

        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric(tr(lang, "prob_p05"), fmt_money(prob.net_p05, currency, lang=lang))
        with m2:
            st.metric(tr(lang, "prob_mean"), fmt_money(prob.net_mean, currency, lang=lang))
        with m3:
            st.metric(tr(lang, "prob_p95"), fmt_money(prob.net_p95, currency, lang=lang))
        with m4:
            pct_pos = 0.0 if prob.prob_cost_saving is None else prob.prob_cost_saving * 100.0
            cash_pos = 0.0 if prob.prob_cash_saving is None else prob.prob_cash_saving * 100.0
            cash_lbl = "Direkt-Cash" if de else "Direct cash"
            st.metric(
                tr(lang, "prob_pos"),
                f"{pct_pos:.1f}%",
                delta=f"{cash_lbl}: {cash_pos:.1f}%",
            )

        st.plotly_chart(make_probabilistic_chart(prob, currency, lang=lang), width="stretch")
