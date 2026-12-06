"""Plotly figures for seeded probabilistic runs, scenario comparison, and flip thresholds.

All series passed to Plotly graph_objects are plain Python lists for compatibility
with pandas 3.1 and plotly 7.2.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import plotly.graph_objects as go

from engine.psa import PSAResult
from engine.thresholds import FlipThresholdRow, ScenarioComparison
from ui.charts_breakeven import empty_plotly_figure
from ui.helpers import fmt_money


def make_psa_histogram_plotly(
    psa_res: PSAResult, accounting_view: str = "full_accounting"
) -> go.Figure:
    """Build binned distribution bar chart for seeded Monte Carlo headline draws."""
    if not psa_res.can_compute or not psa_res.draws_headline:
        return empty_plotly_figure(
            "Seeded Probabilistic Range Distribution",
            "Enter required local inputs to run seeded probabilistic draws.",
        )

    draws = [float(x) for x in psa_res.draws_headline]
    cur = psa_res.currency
    lo_v = min(draws)
    hi_v = max(draws)

    if hi_v - lo_v <= 1e-9:
        centers = [lo_v]
        counts = [len(draws)]
        widths = [1.0]
    else:
        n_bins = 24
        step = (hi_v - lo_v) / n_bins
        counts = [0 for _ in range(n_bins)]
        for val in draws:
            idx = min(n_bins - 1, max(0, int((val - lo_v) / step)))
            counts[idx] += 1
        centers = [lo_v + (i + 0.5) * step for i in range(n_bins)]
        widths = [step * 0.92 for _ in range(n_bins)]

    colors = ["#15803d" if c >= 0.0 else "#dc2626" for c in centers]
    hover = [
        f"Bin center: {fmt_money(c, cur, signed=True)}<br>Draws: {cnt} ({cnt / len(draws) * 100.0:.1f}%)"
        for c, cnt in zip(centers, counts, strict=True)
    ]

    use_cash = accounting_view == "direct_cash" or not psa_res.full_accounting_available
    mean_val = psa_res.mean_cash_net if use_cash else psa_res.mean_full_net
    basis_lbl = "Direct Cash Net" if use_cash else "Full Accounting Net"

    fig = go.Figure(
        data=[
            go.Bar(
                x=centers,
                y=counts,
                width=widths,
                marker={"color": colors},
                hovertext=hover,
                hoverinfo="text",
                name="Monte Carlo draws",
            )
        ]
    )
    fig.add_vline(x=0.0, line_dash="dot", line_color="#475569", line_width=1.4)
    fig.add_vline(
        x=float(mean_val),
        line_dash="dash",
        line_color="#0f172a",
        line_width=1.6,
        annotation_text=f"Mean {fmt_money(mean_val, cur, signed=True)}",
        annotation_position="top right",
    )
    fig.update_layout(
        title={
            "text": (
                f"Seeded Exploratory Range Distribution ({psa_res.n_draws} draws, "
                f"seed={psa_res.seed}, {basis_lbl})"
            )
        },
        xaxis={"title": f"Headline net value per patient ({cur}; green >= 0, red < 0)"},
        yaxis={"title": "Number of draws"},
        template="plotly_white",
        height=380,
        margin={"l": 60, "r": 30, "t": 60, "b": 55},
        showlegend=False,
    )
    return fig


def make_scenario_compare_plotly(comp: ScenarioComparison) -> go.Figure:
    """Build grouped component bar chart comparing two scenario presets in matched currency."""
    ra, rb = comp.result_a, comp.result_b
    if not (ra.can_compute and rb.can_compute):
        return empty_plotly_figure(
            "Side-by-Side Scenario Comparison",
            "Select two scenarios with complete unit costs to plot monetary bars.",
        )
    if not comp.same_currency:
        return empty_plotly_figure(
            "Side-by-Side Scenario Comparison",
            f"Currencies differ ({ra.currency} vs {rb.currency}); see table below for side-by-side figures.",
        )

    cur = ra.currency
    labels = [
        "Lab PCT Tests",
        "Pharmacy ABX",
        "C. difficile",
        "Direct Cash Net",
    ]
    vals_a = [
        float(-ra.test_cost_per_patient),
        float(ra.abx_saving_per_patient),
        float(ra.cdi_saving_per_patient),
        float(ra.direct_cash_net_per_patient),
    ]
    vals_b = [
        float(-rb.test_cost_per_patient),
        float(rb.abx_saving_per_patient),
        float(rb.cdi_saving_per_patient),
        float(rb.direct_cash_net_per_patient),
    ]
    if ra.full_accounting_available and rb.full_accounting_available:
        labels.extend(["Bed Capacity Value", "Full Accounting Net"])
        vals_a.extend([float(ra.bed_day_value_per_patient), float(ra.full_cost_diff_net_per_patient)])
        vals_b.extend([float(rb.bed_day_value_per_patient), float(rb.full_cost_diff_net_per_patient)])

    fig = go.Figure(
        data=[
            go.Bar(
                name=f"Scenario A ({comp.stay_a})",
                x=labels,
                y=vals_a,
                marker={"color": "#1d4ed8"},
                text=[fmt_money(v, cur, signed=True) for v in vals_a],
                textposition="outside",
            ),
            go.Bar(
                name=f"Scenario B ({comp.stay_b})",
                x=labels,
                y=vals_b,
                marker={"color": "#d97706"},
                text=[fmt_money(v, cur, signed=True) for v in vals_b],
                textposition="outside",
            ),
        ]
    )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#475569", line_width=1.2)
    fig.update_layout(
        title={"text": f"Per-Patient Component Comparison ({cur})"},
        xaxis={"title": "Budget line or subtotal"},
        yaxis={"title": f"Net impact per patient ({cur}, positive = saving)"},
        barmode="group",
        template="plotly_white",
        height=420,
        margin={"l": 60, "r": 30, "t": 65, "b": 65},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.01, "xanchor": "left", "x": 0.0},
    )
    return fig


def make_flip_thresholds_plotly(rows: list[FlipThresholdRow]) -> go.Figure:
    """Build horizontal margin chart showing how far each input sits from its zero-net flip point."""
    reachable_rows = [r for r in rows if r.reachable and r.threshold_value is not None]
    if not reachable_rows:
        return empty_plotly_figure(
            "What Must Be True: Margin to Break-Even",
            "No single-parameter break-even thresholds are reachable under current settings.",
        )

    ordered = list(reversed(reachable_rows))
    y_labels: list[str] = []
    margins_pct: list[float] = []
    colors: list[str] = []
    hovers: list[str] = []

    for r in ordered:
        th = float(r.threshold_value or 0.0)
        cur_v = float(r.current_value)
        signed_diff = (cur_v - th) if r.direction == "at least" else (th - cur_v)
        denom = abs(th) if abs(th) > 1e-6 else max(abs(cur_v), 1.0)
        pct = (signed_diff / denom) * 100.0
        y_labels.append(f"{r.label} ({r.direction} {th:.3g})")
        margins_pct.append(float(pct))
        colors.append("#15803d" if signed_diff >= -1e-9 else "#dc2626")
        hovers.append(
            f"{r.label}<br>Current: {cur_v:g} {r.unit}<br>"
            f"Break-even: {r.direction} {th:.4g} {r.unit}<br>"
            f"Margin: {pct:+.1f}%<br>Note: {r.note}"
        )

    fig = go.Figure(
        data=[
            go.Bar(
                y=y_labels,
                x=margins_pct,
                orientation="h",
                marker={"color": colors},
                text=[f"{p:+.1f}%" for p in margins_pct],
                textposition="outside",
                hovertext=hovers,
                hoverinfo="text",
            )
        ]
    )
    fig.add_vline(x=0.0, line_dash="dash", line_color="#0f172a", line_width=1.4)
    fig.update_layout(
        title={"text": "Single-Parameter Headroom or Shortfall Relative to Break-Even (%)"},
        xaxis={"title": "Signed margin vs break-even threshold (green >= 0% safe, red < 0% shortfall)"},
        yaxis={"title": "Parameter and required threshold"},
        template="plotly_white",
        height=max(330, 140 + 38 * len(ordered)),
        margin={"l": 250, "r": 50, "t": 60, "b": 55},
        showlegend=False,
    )
    return fig


__all__ = [
    "make_flip_thresholds_plotly",
    "make_psa_histogram_plotly",
    "make_scenario_compare_plotly",
]
