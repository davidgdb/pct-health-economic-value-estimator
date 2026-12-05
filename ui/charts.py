"""Interactive Plotly charts for the Streamlit app (no remote fonts or network calls)."""

from __future__ import annotations

import plotly.graph_objects as go

from engine.model import ModelResult
from engine.sensitivity import AdherenceCurvePoint, BreakEvenAdherenceResult, TornadoBar
from ui.charts_compare import make_comparison_chart, make_probabilistic_chart, padded_bar_range

__all__ = [
    "make_break_even_chart",
    "make_comparison_chart",
    "make_department_chart",
    "make_probabilistic_chart",
    "make_tornado_chart",
]

_LAYOUT_FONT = dict(family="sans-serif", size=12)


def make_department_chart(result: ModelResult, lang: str = "en") -> go.Figure:
    """Plot per-patient lab cost vs cash savings vs bed-day accounting value."""
    dept = result.department
    cur = result.currency
    de = lang == "de"
    labels = [
        "Labor (PCT-Tests)" if de else "Lab (PCT tests)",
        "Apotheke (Antibiotika)" if de else "Pharmacy (abx cash)",
        "Vermiedene CDI (Cash)" if de else "Avoided CDI (cash)",
    ]
    lab_neg = 0.0 if abs(dept.lab_cost or 0.0) < 0.005 else -(dept.lab_cost or 0.0)
    values = [
        lab_neg,
        dept.pharmacy_cash_saving or 0.0,
        dept.cdi_cash_saving or 0.0,
    ]
    colors = ["#dc2626", "#0f766e", "#0d9488"]
    if result.amr_active:
        labels.append("Vermiedene AMR (Cash)" if de else "Avoided AMR (cash)")
        values.append(dept.amr_cash_saving or 0.0)
        colors.append("#14b8a6")
    labels.extend(
        [
            "Bettentage (kalkul.)" if de else "Bed-days (accounting)",
            "Gesamt-Netto" if de else "Total net difference",
        ]
    )
    values.extend([dept.bed_day_accounting_value or 0.0, dept.total_net_cost_difference or 0.0])
    colors.extend(["#2563eb", "#0f172a" if values[-1] >= 0 else "#b91c1c"])
    cur_lbl = f"{cur} (2025 CPI-adj.)" if result.cpi_multiplier > 1.0 and cur == "USD" else cur
    fig = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=values,
                marker_color=colors,
                text=[("0.00" if abs(v) < 0.005 else f"{v:+,.2f}") for v in values],
                textposition="outside",
                cliponaxis=False,
                hovertemplate=f"%{{x}}<br>{'Netto' if de else 'Net'}: %{{y:+,.2f}} {cur_lbl}<extra></extra>",
            )
        ]
    )
    fig.add_hline(y=0.0, line_color="#64748b", line_width=1)
    fig.update_layout(
        title=(
            f"Budgetaufteilung je Patient ({cur_lbl})"
            if de
            else f"Department Budget Split per Patient ({cur_lbl})"
        ),
        yaxis_title=(
            f"Kostendifferenz ({cur_lbl}, + = Einsparung)"
            if de
            else f"Cost difference ({cur_lbl}, + = saving)"
        ),
        yaxis=dict(automargin=True, range=padded_bar_range(values)),
        font=_LAYOUT_FONT,
        height=390,
        margin=dict(l=40, r=20, t=60, b=40),
    )
    return fig


def make_tornado_chart(
    bars: list[TornadoBar],
    base_net: float,
    currency: str,
    max_bars: int = 8,
    lang: str = "en",
) -> go.Figure:
    """Plot one-way sensitivity tornado bars around base net savings."""
    de = lang == "de"
    top_bars = list(reversed(bars[:max_bars]))
    y_labels = [b.label for b in top_bars]

    fig = go.Figure()
    low_lbl = "Unterwert" if de else "Low"
    high_lbl = "Oberwert" if de else "High"
    net_lbl = "Netto" if de else "Net"
    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=[b.net_at_low - base_net for b in top_bars],
            base=[base_net for _ in top_bars],
            orientation="h",
            name="Unterer Eingabewert" if de else "Low input bound",
            marker_color="#2563eb",
            customdata=[
                [
                    f"{b.low_value:,.4f}" if 0 < abs(b.low_value) < 1 else f"{b.low_value:,.2f}",
                    b.net_at_low,
                    b.unit,
                ]
                for b in top_bars
            ],
            hovertemplate=f"%{{y}}<br>{low_lbl}: %{{customdata[0]}} %{{customdata[2]}}<br>{net_lbl}: %{{customdata[1]:+,.2f}} {currency}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=[b.net_at_high - base_net for b in top_bars],
            base=[base_net for _ in top_bars],
            orientation="h",
            name="Oberer Eingabewert" if de else "High input bound",
            marker_color="#d97706",
            customdata=[
                [
                    f"{b.high_value:,.4f}" if 0 < abs(b.high_value) < 1 else f"{b.high_value:,.2f}",
                    b.net_at_high,
                    b.unit,
                ]
                for b in top_bars
            ],
            hovertemplate=f"%{{y}}<br>{high_lbl}: %{{customdata[0]}} %{{customdata[2]}}<br>{net_lbl}: %{{customdata[1]:+,.2f}} {currency}<extra></extra>",
        )
    )
    fig.add_vline(
        x=base_net,
        line_color="#0f172a",
        line_width=2,
        annotation_text="Basis" if de else "Base",
        annotation_position="top right",
        annotation_yshift=-18,
    )
    fig.add_vline(
        x=0.0,
        line_color="#64748b",
        line_dash="dash",
        line_width=1.5,
        annotation_text="Break-Even",
        annotation_position="bottom left" if abs(base_net) < 50.0 else "top left",
    )
    fig.update_layout(
        title=(
            f"Einweg-Sensitivitaet Tornado ({currency} je Patient)"
            if de
            else f"One-Way Sensitivity Tornado ({currency} per patient)"
        ),
        xaxis_title=(
            f"Nettoeinsparung je Patient ({currency})"
            if de
            else f"Net saving per patient ({currency})"
        ),
        barmode="overlay",
        font=_LAYOUT_FONT,
        height=max(360, 46 * len(top_bars) + 120),
        margin=dict(l=20, r=20, t=72, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    return fig


def make_break_even_chart(
    curve: list[AdherenceCurvePoint],
    be_result: BreakEvenAdherenceResult,
    current_adherence: float | None,
    currency: str,
    lang: str = "en",
) -> go.Figure:
    """Plot net savings vs clinician adherence from 0% to 100%."""
    de = lang == "de"
    x_pct = [pt.adherence * 100.0 for pt in curve]
    adh_hover = "Adhaerenz" if de else "Adherence"
    sav_hover = "Einsparung" if de else "Saving"
    curve_hover = f"{adh_hover}: %{{x:.1f}}%<br>{sav_hover}: %{{y:+,.2f}} {currency}<extra></extra>"
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x_pct,
            y=[pt.net_per_patient for pt in curve],
            mode="lines",
            name="Gesamt-Nettoeinsparung" if de else "Total net saving",
            line=dict(color="#0f766e", width=3),
            hovertemplate=curve_hover,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x_pct,
            y=[pt.direct_cash_net_per_patient for pt in curve],
            mode="lines",
            name="Direkte Cash-Einsparung" if de else "Direct cash net saving",
            line=dict(color="#2563eb", width=2, dash="dash"),
            hovertemplate=curve_hover,
        )
    )
    fig.add_hline(y=0.0, line_color="#64748b", line_dash="dot", line_width=1.5)

    if be_result.adherence is not None and 0.0 <= be_result.adherence <= 1.0:
        be_pct = be_result.adherence * 100.0
        fig.add_trace(
            go.Scatter(
                x=[be_pct],
                y=[0.0],
                mode="markers",
                name=f"Break-Even ({be_pct:.1f}%)",
                marker=dict(color="#dc2626", size=10),
                hovertemplate=curve_hover,
            )
        )

    if curve and current_adherence is not None and 0.0 <= current_adherence <= 1.0:
        nearest = min(curve, key=lambda pt: abs(pt.adherence - current_adherence))
        fig.add_trace(
            go.Scatter(
                x=[nearest.adherence * 100.0],
                y=[nearest.net_per_patient],
                mode="markers",
                name=(
                    f"Klinik-Adhaerenz ({nearest.adherence * 100:.1f}%)"
                    if de
                    else f"Hospital adherence ({nearest.adherence * 100:.1f}%)"
                ),
                marker=dict(color="#0f172a", size=11, symbol="diamond"),
                hovertemplate=curve_hover,
            )
        )

    fig.update_layout(
        title=(
            f"Break-Even-Adhaerenzkurve ({currency} je Patient)"
            if de
            else f"Break-Even Adherence Curve ({currency} per patient)"
        ),
        xaxis_title="Aerztliche Adhaerenz (%)" if de else "Hospital physician adherence (%)",
        yaxis_title=(
            f"Nettoeinsparung je Patient ({currency})"
            if de
            else f"Net saving per patient ({currency})"
        ),
        xaxis=dict(range=[0, 100]),
        font=_LAYOUT_FONT,
        height=390,
        margin=dict(l=40, r=20, t=75, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    return fig
