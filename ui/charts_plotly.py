"""Interactive Plotly figures for department breakdown and tornado sensitivity.

All series passed to Plotly graph_objects are plain Python lists for compatibility
with pandas 3.1 and plotly 7.2.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import plotly.graph_objects as go

from engine.model import ModelResult
from engine.sensitivity import TornadoRow
from ui.charts_breakeven import (
    empty_plotly_figure,
    make_adherence_breakeven_plotly,
    make_price_breakeven_plotly,
    make_two_way_plotly,
)
from ui.helpers import fmt_money


def make_department_plotly(result: ModelResult) -> go.Figure:
    """Build per-patient cost impact bar chart separating cash lines from bed capacity."""
    if not result.can_compute:
        return empty_plotly_figure(
            "Per-Patient Value by Hospital Component",
            "Enter required local unit costs to view department impacts.",
        )

    cur = result.currency
    labels: list[str] = [
        "Lab PCT Tests",
        "Pharmacy ABX",
        "C. difficile",
    ]
    values: list[float] = [
        float(-result.test_cost_per_patient),
        float(result.abx_saving_per_patient),
        float(result.cdi_saving_per_patient),
    ]
    groups: list[str] = [
        "Direct variable cash",
        "Direct variable cash",
        "Direct variable cash",
    ]

    if result.amr_active:
        labels.append("Resistant Infection (AMR)")
        values.append(float(result.amr_saving_per_patient))
        groups.append("Direct variable cash")

    labels.extend(["Direct Cash Net"])
    values.extend([float(result.direct_cash_net_per_patient)])
    groups.extend(["Subtotal"])
    if result.full_accounting_available:
        labels.extend(["ICU Bed Capacity", "Ward Bed Capacity", "Full Accounting Net"])
        values.extend(
            [
                float(result.icu_bed_value_per_patient),
                float(result.ward_bed_value_per_patient),
                float(result.full_cost_diff_net_per_patient),
            ]
        )
        groups.extend(["Bed capacity value", "Bed capacity value", "Subtotal"])

    colors: list[str] = []
    for val, grp in zip(values, groups, strict=True):
        if grp == "Bed capacity value":
            colors.append("#0284c7" if val >= 0.0 else "#dc2626")
        elif grp == "Subtotal":
            colors.append("#0f766e" if val >= 0.0 else "#b91c1c")
        else:
            colors.append("#15803d" if val >= 0.0 else "#dc2626")

    text_labels: list[str] = [fmt_money(v, cur, signed=True) for v in values]
    hover_text: list[str] = [
        f"{lbl} ({grp}): {fmt_money(v, cur, signed=True)}"
        for lbl, grp, v in zip(labels, groups, values, strict=True)
    ]

    fig = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=values,
                marker={"color": colors},
                text=text_labels,
                textposition="outside",
                hovertext=hover_text,
                hoverinfo="text",
                name="Per-patient impact",
            )
        ]
    )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#475569", line_width=1.2)
    fig.update_layout(
        title={"text": f"Per-Patient Value Breakdown ({result.price_year_label})"},
        xaxis={"title": "Hospital budget line or capacity component"},
        yaxis={"title": f"Net impact per patient ({cur}, positive = saving)"},
        template="plotly_white",
        height=420,
        margin={"l": 60, "r": 30, "t": 60, "b": 80},
        showlegend=False,
    )
    return fig


def make_tornado_plotly(
    result: ModelResult, tornado_rows: list[TornadoRow]
) -> go.Figure:
    """Build horizontal one-way sensitivity tornado chart around base headline output."""
    if not result.can_compute:
        return empty_plotly_figure(
            "One-Way Tornado Sensitivity",
            "Enter required local inputs to run sensitivity ranges.",
        )
    if not tornado_rows:
        return empty_plotly_figure(
            "One-Way Tornado Sensitivity",
            "No active parameters have non-zero sensitivity spread under current switches.",
        )

    cur = result.currency
    ordered = list(reversed(tornado_rows[:12]))
    base_val = float(tornado_rows[0].base_output)

    y_labels: list[str] = [f"{r.label} [{r.status}]" for r in ordered]
    low_bases: list[float] = []
    high_bases: list[float] = []
    low_deltas: list[float] = []
    high_deltas: list[float] = []
    for r in ordered:
        lo_out, hi_out = min(r.output_at_low, r.output_at_high), max(r.output_at_low, r.output_at_high)
        if base_val < lo_out - 1e-6 or base_val > hi_out + 1e-6:
            low_bases.append(float(lo_out))
            low_deltas.append(float(hi_out - lo_out))
            high_bases.append(float(hi_out))
            high_deltas.append(0.0)
        else:
            low_bases.append(base_val)
            low_deltas.append(float(r.output_at_low - base_val))
            high_bases.append(base_val)
            high_deltas.append(float(r.output_at_high - base_val))

    low_hover: list[str] = [
        f"{r.label}<br>Low input: {r.low_input:g} {r.unit}<br>"
        f"Output: {fmt_money(r.output_at_low, cur, signed=True)}<br>"
        f"Spread: {fmt_money(r.spread, cur)}"
        for r in ordered
    ]
    high_hover: list[str] = [
        f"{r.label}<br>High input: {r.high_input:g} {r.unit}<br>"
        f"Output: {fmt_money(r.output_at_high, cur, signed=True)}<br>"
        f"Spread: {fmt_money(r.spread, cur)}"
        for r in ordered
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Low sourced bound",
            y=y_labels,
            x=low_deltas,
            base=low_bases,
            orientation="h",
            marker={"color": "#2563eb"},
            hovertext=low_hover,
            hoverinfo="text",
        )
    )
    fig.add_trace(
        go.Bar(
            name="High sourced bound",
            y=y_labels,
            x=high_deltas,
            base=high_bases,
            orientation="h",
            marker={"color": "#d97706"},
            hovertext=high_hover,
            hoverinfo="text",
        )
    )
    fig.add_vline(
        x=base_val,
        line_dash="dash",
        line_color="#0f172a",
        line_width=1.4,
    )
    fig.update_layout(
        title={
            "text": (
                f"One-Way Tornado Sensitivity around Base "
                f"{fmt_money(base_val, cur, signed=True)}"
            )
        },
        xaxis={"title": f"Headline net value ({cur})"},
        yaxis={"title": "Parameter [trace status]"},
        barmode="overlay",
        template="plotly_white",
        height=max(360, 140 + 34 * len(ordered)),
        margin={"l": 220, "r": 30, "t": 65, "b": 55},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.01, "xanchor": "left", "x": 0.0},
    )
    return fig


__all__ = [
    "empty_plotly_figure",
    "make_adherence_breakeven_plotly",
    "make_department_plotly",
    "make_price_breakeven_plotly",
    "make_tornado_plotly",
    "make_two_way_plotly",
]
