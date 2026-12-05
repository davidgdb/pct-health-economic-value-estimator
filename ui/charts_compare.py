"""Scenario comparison and probabilistic distribution Plotly charts."""

from __future__ import annotations

import plotly.graph_objects as go

from engine.model import ModelResult
from engine.probabilistic import ProbabilisticResult

_LAYOUT_FONT = dict(family="sans-serif", size=12)


def padded_bar_range(values: list[float]) -> list[float]:
    """Return a padded [ymin, ymax] range so outside bar labels do not clip."""
    lo = min(0.0, min(values, default=0.0))
    hi = max(0.0, max(values, default=0.0))
    if lo == 0.0 and hi == 0.0:
        return [-1.0, 1.0]
    span = max(1.0, hi - lo)
    return [lo - 0.16 * span if lo < 0 else 0.0, hi + 0.18 * span if hi > 0 else 0.0]


def _fmt_bar_val(val: float) -> str:
    return "0" if abs(val) < 0.5 else f"{val:+,.0f}"


def make_comparison_chart(
    label_a: str,
    res_a: ModelResult,
    label_b: str,
    res_b: ModelResult,
    lang: str = "en",
) -> go.Figure:
    """Plot side-by-side budget components for two scenarios."""
    de = lang == "de"
    show_amr = res_a.amr_active or res_b.amr_active
    categories = [
        "Labor (PCT-Tests)" if de else "Lab (PCT tests)",
        "Apotheke (Cash)" if de else "Pharmacy (abx cash)",
        "Vermiedene CDI (Cash)" if de else "Avoided CDI (cash)",
    ]
    if show_amr:
        categories.append("Vermiedene AMR (Cash)" if de else "Avoided AMR (cash)")
    categories.extend(
        [
            "Bettentage (kalkul.)" if de else "Bed-days (accounting)",
            "Direkt-Cash Netto" if de else "Direct cash net",
            "Gesamt-Netto" if de else "Total net difference",
        ]
    )

    def _vals(res: ModelResult) -> list[float]:
        d = res.department
        lab_neg = 0.0 if abs(d.lab_cost or 0.0) < 0.005 else -(d.lab_cost or 0.0)
        vals = [lab_neg, d.pharmacy_cash_saving or 0.0, d.cdi_cash_saving or 0.0]
        if show_amr:
            vals.append(d.amr_cash_saving or 0.0)
        vals.extend(
            [
                d.bed_day_accounting_value or 0.0,
                d.direct_cash_net_saving or 0.0,
                d.total_net_cost_difference or 0.0,
            ]
        )
        return vals

    vals_a = _vals(res_a)
    vals_b = _vals(res_b)
    fig = go.Figure(
        data=[
            go.Bar(
                name=label_a,
                x=categories,
                y=vals_a,
                marker_color="#0f766e",
                text=[_fmt_bar_val(v) for v in vals_a],
                textposition="outside",
                cliponaxis=False,
                hovertemplate=f"%{{fullData.name}}<br>%{{x}}: %{{y:+,.2f}} {res_a.currency}<extra></extra>",
            ),
            go.Bar(
                name=label_b,
                x=categories,
                y=vals_b,
                marker_color="#2563eb",
                text=[_fmt_bar_val(v) for v in vals_b],
                textposition="outside",
                cliponaxis=False,
                hovertemplate=f"%{{fullData.name}}<br>%{{x}}: %{{y:+,.2f}} {res_b.currency}<extra></extra>",
            ),
        ]
    )
    fig.add_hline(y=0.0, line_color="#64748b", line_width=1)
    fig.update_layout(
        title=(
            "Direktvergleich der Szenarien (je Patient)"
            if de
            else "Side-by-Side Scenario Budget Comparison (per patient)"
        ),
        yaxis_title=(
            f"Kostendifferenz ({res_a.currency}, + = Einsparung)"
            if de
            else f"Cost difference ({res_a.currency}, + = saving)"
        ),
        barmode="group",
        yaxis=dict(automargin=True, range=padded_bar_range(vals_a + vals_b)),
        font=_LAYOUT_FONT,
        height=400,
        margin=dict(l=40, r=20, t=72, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    return fig


def make_probabilistic_chart(
    prob: ProbabilisticResult,
    currency: str,
    lang: str = "en",
) -> go.Figure:
    """Plot histogram of seeded Monte Carlo net savings per patient."""
    de = lang == "de"
    fig = go.Figure()
    fig.add_trace(
        go.Histogram(
            x=prob.samples_net,
            nbinsx=30,
            name="Gesamt-Netto" if de else "Total net saving",
            marker_color="#0f766e",
            opacity=0.82,
            hovertemplate=(
                f"{'Bereich' if de else 'Range'}: %{{x}} {currency}<br>"
                f"{'Ziehungen' if de else 'Draws'}: %{{y}}<extra></extra>"
            ),
        )
    )
    fig.add_vline(
        x=0.0,
        line_color="#dc2626",
        line_dash="dash",
        line_width=2,
        annotation_text="Break-Even (0)",
        annotation_position="top left",
        annotation_bgcolor="rgba(255,255,255,0.85)",
    )
    if prob.net_mean is not None:
        fig.add_vline(
            x=prob.net_mean,
            line_color="#0f172a",
            line_width=2,
            annotation_text=f"{'Mittelwert' if de else 'Mean'} ({prob.net_mean:+,.0f})",
            annotation_position="top right",
            annotation_yshift=-22,
            annotation_bgcolor="rgba(255,255,255,0.85)",
        )
    if prob.net_p05 is not None:
        fig.add_vline(
            x=prob.net_p05,
            line_color="#64748b",
            line_dash="dot",
            line_width=1.5,
            annotation_text=f"P5 ({prob.net_p05:+,.0f})",
            annotation_position="bottom left",
            annotation_yshift=0,
            annotation_bgcolor="rgba(255,255,255,0.85)",
        )
    if prob.net_p95 is not None:
        fig.add_vline(
            x=prob.net_p95,
            line_color="#64748b",
            line_dash="dot",
            line_width=1.5,
            annotation_text=f"P95 ({prob.net_p95:+,.0f})",
            annotation_position="bottom right",
            annotation_yshift=18,
            annotation_bgcolor="rgba(255,255,255,0.85)",
        )
    fig.update_layout(
        title=(
            f"Probabilistische Verteilung ({currency}/Patient)"
            if de
            else f"Probabilistic Net Cost Difference Distribution ({currency}/patient)"
        ),
        xaxis_title=(
            f"Gesamt-Nettoeinsparung je Patient ({currency}, + = Einsparung)"
            if de
            else f"Total net saving per patient ({currency}, + = saving)"
        ),
        yaxis_title="Ziehungen" if de else "Simulation draws",
        font=_LAYOUT_FONT,
        height=350,
        margin=dict(l=40, r=20, t=55, b=40),
    )
    return fig
