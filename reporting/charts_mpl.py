"""Offline Matplotlib PNG charts and re-exported single-page PDF summary builder.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from engine.model import ModelResult
from engine.params import DISCLAIMER
from engine.sensitivity import BreakEvenSummary, TornadoRow
from reporting.pdf_report import (
    build_one_page_pdf_bytes,
    fmt_pdf_money,
    missing_summary_lines,
)


def _save_diagnostic_png(path: Path, title: str, preset_label: str, result: ModelResult) -> None:
    """Render a clean diagnostic PNG when local unit costs or required inputs are empty."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9.5, 5.2), facecolor="white")
    ax.set_facecolor("#f8fafc")
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.axis("off")

    wrapped_preset = "\n".join(textwrap.wrap(preset_label, width=78))
    ax.text(0.04, 0.90, title, fontsize=13, fontweight="bold", color="#0f172a", va="top")
    ax.text(0.04, 0.81, wrapped_preset, fontsize=9.5, color="#334155", va="top")
    notice = (
        "Calculation paused: zero local unit costs were invented for empty fields. "
        "Enter hospital-specific values to compute net savings and sensitivity ranges."
    )
    ax.text(
        0.04,
        0.67,
        "\n".join(textwrap.wrap(notice, width=85)),
        fontsize=10,
        color="#1e3a5f",
        va="top",
        bbox={"boxstyle": "round,pad=0.5", "facecolor": "#e0f2fe", "edgecolor": "#7dd3fc"},
    )
    body = "\n".join(missing_summary_lines(result))
    ax.text(0.04, 0.48, body, fontsize=9.5, color="#1e293b", va="top")

    fig.text(0.5, 0.02, DISCLAIMER, ha="center", va="bottom", fontsize=8, color="#475569", style="italic")
    fig.savefig(out_path, dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def save_tornado_png(
    path: Path,
    preset_label: str,
    result: ModelResult,
    tornado_rows: list[TornadoRow],
) -> None:
    """Save horizontal one-way sensitivity tornado bars around base net output."""
    if not result.can_compute or not tornado_rows:
        _save_diagnostic_png(path, "One-Way Sensitivity (Tornado)", preset_label, result)
        return

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = tornado_rows[:12]
    fig_h = max(4.8, 1.9 + 0.42 * len(rows))
    fig, ax = plt.subplots(figsize=(10.2, fig_h), facecolor="white")

    y_pos = list(range(len(rows)))
    base_val = rows[0].base_output
    labels: list[str] = []

    for idx, r in enumerate(rows):
        lo_out, hi_out = min(r.output_at_low, r.output_at_high), max(r.output_at_low, r.output_at_high)
        if base_val < lo_out - 1e-6 or base_val > hi_out + 1e-6:
            ax.barh(idx, hi_out - lo_out, left=lo_out, height=0.56, color="#2563eb", alpha=0.82)
        else:
            low_left = min(r.base_output, r.output_at_low)
            low_width = abs(r.output_at_low - r.base_output)
            high_left = min(r.base_output, r.output_at_high)
            high_width = abs(r.output_at_high - r.base_output)
            if low_width > 1e-6:
                ax.barh(idx, low_width, left=low_left, height=0.56, color="#2563eb", alpha=0.88)
            if high_width > 1e-6:
                ax.barh(idx, high_width, left=high_left, height=0.56, color="#d97706", alpha=0.88)
        labels.append(f"{r.label} ({r.low_input:g} to {r.high_input:g}) [{r.status}]")

    ax.axvline(base_val, color="#0f172a", linestyle="dashed", linewidth=1.2)
    ax.axvline(0.0, color="#64748b", linestyle="dotted", linewidth=1.0)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8.5)
    ax.invert_yaxis()
    ax.grid(axis="x", linestyle="dotted", alpha=0.45, color="#94a3b8")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    base_txt = fmt_pdf_money(base_val, result.currency, signed=True)
    ax.set_xlabel(
        f"Headline net per-patient value ({result.price_year_label}; base = {base_txt})",
        fontsize=9.5,
    )
    short_preset = textwrap.shorten(preset_label, width=82, placeholder="...")
    ax.set_title(
        f"One-Way Tornado Sensitivity: {short_preset}\nRanges and statuses from PARAMS.csv and team files",
        fontsize=10.5,
        fontweight="bold",
        pad=10,
    )
    legend_handles = [
        Patch(facecolor="#2563eb", alpha=0.88, label="Low parameter bound"),
        Patch(facecolor="#d97706", alpha=0.88, label="High parameter bound"),
    ]
    ax.legend(handles=legend_handles, loc="lower right", fontsize=8.5, frameon=True)

    fig.tight_layout(rect=(0.0, 0.05, 1.0, 1.0))
    fig.text(0.5, 0.01, DISCLAIMER, ha="center", va="bottom", fontsize=8, color="#475569", style="italic")
    fig.savefig(out_path, dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def save_break_even_png(
    path: Path,
    preset_label: str,
    result: ModelResult,
    be_summary: BreakEvenSummary,
    adh_curve: list[dict[str, float]],
    price_curve: list[dict[str, float]],
) -> None:
    """Save a 2-panel break-even chart for clinician adherence and PCT test price."""
    if not result.can_compute or not adh_curve or not price_curve:
        _save_diagnostic_png(path, "Break-Even Sensitivity Curves", preset_label, result)
        return

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(12.2, 5.3), facecolor="white")

    x_adh = [pt["adherence"] * 100.0 for pt in adh_curve]
    if result.full_accounting_available:
        ax_l.plot(x_adh, [pt["full_cost_diff_net"] for pt in adh_curve], color="#1d4ed8", linewidth=2.3, label="Full accounting net")
    ax_l.plot(x_adh, [pt["direct_cash_net"] for pt in adh_curve], color="#0f766e", linestyle="dashed", linewidth=2.0, label="Direct cash net")
    ax_l.axhline(0.0, color="#64748b", linestyle="dotted", linewidth=1.0)

    if result.adherence_scaling_active:
        be_f = be_summary.adherence_full
        be_c = be_summary.adherence_direct_cash
        notes_l: list[str] = []
        if be_f.adherence is not None and be_f.reachable:
            ax_l.axvline(be_f.adherence * 100.0, color="#1d4ed8", linestyle="dotted", linewidth=1.2)
            notes_l.append(f"Full break-even: {be_f.adherence * 100.0:.1f}%")
        else:
            notes_l.append(f"Full: {be_f.reason}")
        if be_c.adherence is not None and be_c.reachable:
            if be_f.adherence is None or abs(be_c.adherence - be_f.adherence) > 1e-3:
                ax_l.axvline(be_c.adherence * 100.0, color="#0f766e", linestyle="dotted", linewidth=1.2)
            notes_l.append(f"Cash break-even: {be_c.adherence * 100.0:.1f}%")
        ax_l.text(
            0.03, 0.96, "\n".join(notes_l), transform=ax_l.transAxes, fontsize=8,
            va="top", bbox={"boxstyle": "round,pad=0.35", "facecolor": "#f8fafc", "edgecolor": "#cbd5e1"},
        )
    else:
        ax_l.text(
            0.03, 0.96,
            "Locked 1.0x trial effect:\nStudy anchor has no single A_ref\n(seen in team file).",
            transform=ax_l.transAxes, fontsize=8, va="top",
            bbox={"boxstyle": "round,pad=0.35", "facecolor": "#fef3c7", "edgecolor": "#f59e0b"},
        )

    ax_l.set_title("Net Saving vs Clinician Adherence", fontsize=10, fontweight="bold")
    ax_l.set_xlabel("Hospital clinician adherence (%)", fontsize=9)
    ax_l.set_ylabel(f"Net per-patient value ({result.price_year_label})", fontsize=9)
    ax_l.grid(True, linestyle="dotted", alpha=0.45, color="#94a3b8")
    ax_l.spines["top"].set_visible(False)
    ax_l.spines["right"].set_visible(False)
    ax_l.legend(loc="lower right", fontsize=8)

    x_pr = [pt["test_price"] for pt in price_curve]
    max_x = max(x_pr) if x_pr else 120.0
    if result.full_accounting_available:
        ax_r.plot(x_pr, [pt["full_cost_diff_net"] for pt in price_curve], color="#1d4ed8", linewidth=2.3, label="Full accounting net")
    ax_r.plot(x_pr, [pt["direct_cash_net"] for pt in price_curve], color="#0f766e", linestyle="dashed", linewidth=2.0, label="Direct cash net")
    ax_r.axhline(0.0, color="#64748b", linestyle="dotted", linewidth=1.0)

    notes_r: list[str] = []
    if be_summary.test_price_full is not None:
        if 0.0 <= be_summary.test_price_full <= max_x * 1.02:
            ax_r.axvline(be_summary.test_price_full, color="#1d4ed8", linestyle="dotted", linewidth=1.2)
        notes_r.append(f"Max test price (full): {fmt_pdf_money(be_summary.test_price_full, result.currency)}/test")
    if be_summary.test_price_direct_cash is not None:
        if 0.0 <= be_summary.test_price_direct_cash <= max_x * 1.02:
            ax_r.axvline(be_summary.test_price_direct_cash, color="#0f766e", linestyle="dotted", linewidth=1.2)
        notes_r.append(f"Max test price (cash): {fmt_pdf_money(be_summary.test_price_direct_cash, result.currency)}/test")
    if notes_r:
        ax_r.text(
            0.97, 0.96, "\n".join(notes_r), transform=ax_r.transAxes, fontsize=8,
            ha="right", va="top", bbox={"boxstyle": "round,pad=0.35", "facecolor": "#f8fafc", "edgecolor": "#cbd5e1"},
        )

    ax_r.set_title("Net Saving vs PCT Test Price", fontsize=10, fontweight="bold")
    ax_r.set_xlabel(f"PCT test unit price ({result.currency}/test)", fontsize=9)
    ax_r.set_ylabel(f"Net per-patient value ({result.price_year_label})", fontsize=9)
    ax_r.grid(True, linestyle="dotted", alpha=0.45, color="#94a3b8")
    ax_r.spines["top"].set_visible(False)
    ax_r.spines["right"].set_visible(False)
    ax_r.legend(loc="lower left", fontsize=8)

    short_preset = textwrap.shorten(preset_label, width=90, placeholder="...")
    fig.suptitle(
        f"Break-Even Threshold Analysis: {short_preset}\nSourced from PARAMS.csv and team preset files",
        fontsize=11, fontweight="bold", y=0.98,
    )
    fig.tight_layout(rect=(0.0, 0.05, 1.0, 0.90))
    fig.text(0.5, 0.01, DISCLAIMER, ha="center", va="bottom", fontsize=8, color="#475569", style="italic")
    fig.savefig(out_path, dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)


__all__ = ["build_one_page_pdf_bytes", "save_break_even_png", "save_tornado_png"]
