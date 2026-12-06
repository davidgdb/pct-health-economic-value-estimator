"""Break-even sweep curves and two-way sensitivity Plotly figures.

All series passed to Plotly graph_objects are plain Python lists for compatibility
with pandas 3.1 and plotly 7.2.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import plotly.graph_objects as go

from engine.model import ModelResult
from engine.sensitivity import BreakEvenSummary, TwoWayTable
from ui.helpers import fmt_money


def empty_plotly_figure(title: str, message: str) -> go.Figure:
    """Return a clean placeholder figure when inputs are incomplete or spread is zero."""
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font={"size": 14, "color": "#334155"},
    )
    fig.update_layout(
        title={"text": title},
        template="plotly_white",
        height=360,
        xaxis={"visible": False},
        yaxis={"visible": False},
        margin={"l": 40, "r": 40, "t": 60, "b": 40},
    )
    return fig


def make_adherence_breakeven_plotly(
    result: ModelResult,
    be_summary: BreakEvenSummary,
    adh_curve: list[dict[str, float]],
) -> go.Figure:
    """Build net per-patient value curve across clinician adherence from 0% to 100%."""
    if not result.can_compute or not adh_curve:
        return empty_plotly_figure(
            "Break-Even Clinician Adherence",
            "Enter required local inputs to view adherence break-even curves.",
        )

    cur = result.currency
    x_pct: list[float] = [float(pt["adherence"] * 100.0) for pt in adh_curve]
    y_full: list[float] = [float(pt["full_cost_diff_net"]) for pt in adh_curve]
    y_cash: list[float] = [float(pt["direct_cash_net"]) for pt in adh_curve]

    fig = go.Figure()
    if result.full_accounting_available:
        fig.add_trace(
            go.Scatter(
                name="Full accounting net",
                x=x_pct,
                y=y_full,
                mode="lines",
                line={"color": "#0f766e", "width": 2.6},
            )
        )
    fig.add_trace(
        go.Scatter(
            name="Direct variable cash net",
            x=x_pct,
            y=y_cash,
            mode="lines",
            line={"color": "#2563eb", "width": 2.2, "dash": "dash"},
        )
    )

    if be_summary.adherence_full.adherence is not None and be_summary.adherence_full.reachable:
        be_x = float(be_summary.adherence_full.adherence * 100.0)
        fig.add_trace(
            go.Scatter(
                name=f"Full break-even ({be_x:.1f}%)",
                x=[be_x],
                y=[0.0],
                mode="markers",
                marker={"color": "#0f766e", "size": 10, "symbol": "diamond"},
            )
        )
    if (
        be_summary.adherence_direct_cash.adherence is not None
        and be_summary.adherence_direct_cash.reachable
    ):
        be_cx = float(be_summary.adherence_direct_cash.adherence * 100.0)
        fig.add_trace(
            go.Scatter(
                name=f"Cash break-even ({be_cx:.1f}%)",
                x=[be_cx],
                y=[0.0],
                mode="markers",
                marker={"color": "#2563eb", "size": 10, "symbol": "circle"},
            )
        )

    fig.add_hline(y=0.0, line_dash="dot", line_color="#475569", line_width=1.2)
    if result.adherence_scaling_active:
        fig.add_vline(
            x=84.0,
            line_dash="dot",
            line_color="#b45309",
            line_width=1.2,
            annotation_text="Malley 2023 (84%)",
            annotation_position="top left",
        )

    fig.update_layout(
        title={"text": "Net Value per Patient Across Clinician Adherence"},
        xaxis={"title": "Hospital clinician adherence (%)", "range": [0.0, 100.0]},
        yaxis={"title": f"Net value per patient ({result.price_year_label})"},
        template="plotly_white",
        height=390,
        margin={"l": 60, "r": 30, "t": 65, "b": 55},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.01, "xanchor": "left", "x": 0.0},
    )
    return fig


def make_price_breakeven_plotly(
    result: ModelResult,
    be_summary: BreakEvenSummary,
    price_curve: list[dict[str, float]],
) -> go.Figure:
    """Build net per-patient value curve across unit PCT test prices."""
    if not result.can_compute or not price_curve:
        return empty_plotly_figure(
            "Break-Even PCT Test Price",
            "Enter required local inputs to view test-price break-even curves.",
        )

    cur = result.currency
    x_price: list[float] = [float(pt["test_price"]) for pt in price_curve]
    y_full: list[float] = [float(pt["full_cost_diff_net"]) for pt in price_curve]
    y_cash: list[float] = [float(pt["direct_cash_net"]) for pt in price_curve]
    max_x = max(x_price) if x_price else 0.0

    fig = go.Figure()
    if result.full_accounting_available:
        fig.add_trace(
            go.Scatter(
                name="Full accounting net",
                x=x_price,
                y=y_full,
                mode="lines",
                line={"color": "#0f766e", "width": 2.6},
            )
        )
    fig.add_trace(
        go.Scatter(
            name="Direct variable cash net",
            x=x_price,
            y=y_cash,
            mode="lines",
            line={"color": "#2563eb", "width": 2.2, "dash": "dash"},
        )
    )

    if be_summary.test_price_full is not None and 0.0 <= be_summary.test_price_full <= max_x:
        pf = float(be_summary.test_price_full)
        fig.add_trace(
            go.Scatter(
                name=f"Max price full ({fmt_money(pf, cur)})",
                x=[pf],
                y=[0.0],
                mode="markers",
                marker={"color": "#0f766e", "size": 10, "symbol": "diamond"},
            )
        )
    if (
        be_summary.test_price_direct_cash is not None
        and 0.0 <= be_summary.test_price_direct_cash <= max_x
    ):
        pc = float(be_summary.test_price_direct_cash)
        fig.add_trace(
            go.Scatter(
                name=f"Max price cash ({fmt_money(pc, cur)})",
                x=[pc],
                y=[0.0],
                mode="markers",
                marker={"color": "#2563eb", "size": 10, "symbol": "circle"},
            )
        )

    fig.add_hline(y=0.0, line_dash="dot", line_color="#475569", line_width=1.2)
    fig.update_layout(
        title={"text": "Net Value per Patient Across PCT Test Unit Price"},
        xaxis={"title": f"Cost per single PCT test ({result.price_year_label} / test)"},
        yaxis={"title": f"Net value per patient ({result.price_year_label})"},
        template="plotly_white",
        height=390,
        margin={"l": 60, "r": 30, "t": 65, "b": 55},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.01, "xanchor": "left", "x": 0.0},
    )
    return fig


def make_two_way_plotly(
    two_way: TwoWayTable, view: str = "full_accounting"
) -> go.Figure:
    """Build two-way sensitivity heatmap across PCT test price and adherence."""
    if view == "full_accounting" and not two_way.full_accounting_available:
        return empty_plotly_figure(
            "Two-Way Sensitivity Heatmap",
            "Enter local ICU and ward bed-day tariffs to view Full Accounting two-way cells.",
        )
    cells = (
        two_way.cells_direct_cash_net
        if view == "direct_cash"
        else two_way.cells_full_net
    )
    if not cells or not two_way.adherence_cols or not two_way.test_price_rows:
        return empty_plotly_figure(
            "Two-Way Sensitivity Heatmap",
            "Enter required local inputs to compute two-way sensitivity.",
        )

    cur = two_way.currency
    x_labels: list[str] = [f"{a * 100.0:.1f}%" for a in two_way.adherence_cols]
    y_labels: list[str] = [fmt_money(p, cur) for p in two_way.test_price_rows]
    z_vals: list[list[float]] = [[float(v) for v in row] for row in cells]
    text_grid: list[list[str]] = [
        [fmt_money(v, cur, signed=True) for v in row] for row in z_vals
    ]
    basis = "Direct Cash Net" if view == "direct_cash" else "Full Accounting Net"

    fig = go.Figure(
        data=[
            go.Heatmap(
                x=x_labels,
                y=y_labels,
                z=z_vals,
                text=text_grid,
                texttemplate="%{text}",
                colorscale=[
                    [0.0, "#dc2626"],
                    [0.5, "#f8fafc"],
                    [1.0, "#15803d"],
                ],
                zmid=0.0,
                colorbar={"title": {"text": f"Net ({cur})"}},
            )
        ]
    )
    fig.update_layout(
        title={"text": f"Two-Way Sensitivity: PCT Test Price vs Adherence ({basis})"},
        xaxis={"title": "Hospital clinician adherence (%)"},
        yaxis={"title": f"PCT test unit price ({cur}/test)", "autorange": "reversed"},
        template="plotly_white",
        height=400,
        margin={"l": 85, "r": 40, "t": 60, "b": 55},
    )
    return fig
