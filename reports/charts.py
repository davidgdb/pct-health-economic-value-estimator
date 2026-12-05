"""Headless matplotlib PNG chart generators for tornado and break-even curves."""

from __future__ import annotations

from pathlib import Path
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from engine.params import DISCLAIMER_TEXT
from engine.sensitivity import AdherenceCurvePoint, BreakEvenAdherenceResult, TornadoBar


def _save_empty_chart(title: str, message: str, output_path: Path) -> Path:
    """Render an informative placeholder PNG when unit costs are not yet entered."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8.5, 4.5), dpi=150)
    try:
        ax.axis("off")
        ax.text(0.5, 0.65, title, ha="center", va="center", fontsize=13, fontweight="bold")
        ax.text(0.5, 0.45, message, ha="center", va="center", fontsize=10, color="#475569")
        fig.text(0.5, 0.03, DISCLAIMER_TEXT, ha="center", fontsize=8, color="#64748b")
        fig.savefig(output_path, dpi=150, bbox_inches="tight")
    finally:
        plt.close(fig)
    return output_path


def save_tornado_png(
    bars: list[TornadoBar],
    base_net: float | None,
    currency: str,
    title: str,
    output_path: Path,
    max_bars: int = 8,
) -> Path:
    """Render a one-way sensitivity tornado PNG chart."""
    if base_net is None or not bars:
        return _save_empty_chart(
            title,
            "Unit costs are missing for this preset. Enter local costs to view sensitivity.",
            output_path,
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    top_bars = list(reversed(bars[:max_bars]))
    y_pos = list(range(len(top_bars)))

    fig, ax = plt.subplots(figsize=(9.0, max(4.0, 0.55 * len(top_bars) + 1.8)), dpi=150)
    try:
        for idx, bar in enumerate(top_bars):
            low_left = min(base_net, bar.net_at_low)
            low_width = abs(bar.net_at_low - base_net)
            high_left = min(base_net, bar.net_at_high)
            high_width = abs(bar.net_at_high - base_net)
            ax.barh(
                idx,
                low_width,
                left=low_left,
                height=0.58,
                color="#2563eb",
                alpha=0.85,
                label="Low input bound" if idx == 0 else None,
            )
            ax.barh(
                idx,
                high_width,
                left=high_left,
                height=0.58,
                color="#d97706",
                alpha=0.85,
                label="High input bound" if idx == 0 else None,
            )

        ax.axvline(base_net, color="#0f172a", linewidth=1.4, label=f"Base ({base_net:,.2f} {currency})")
        ax.axvline(0.0, color="#64748b", linestyle="--", linewidth=1.0, label="Break-even (0)")
        ax.set_yticks(y_pos)
        ax.set_yticklabels([b.label for b in top_bars], fontsize=9)
        ax.set_xlabel(f"Net cost difference per patient ({currency}, positive = saving)")
        ax.set_title(title, fontsize=11, fontweight="bold", pad=12)
        ax.grid(axis="x", linestyle=":", alpha=0.5)
        ax.legend(loc="best", fontsize=8)
        fig.text(0.5, 0.01, DISCLAIMER_TEXT, ha="center", fontsize=8, color="#64748b")
        fig.tight_layout(rect=(0.0, 0.04, 1.0, 1.0))
        fig.savefig(output_path, dpi=150, bbox_inches="tight")
    finally:
        plt.close(fig)
    return output_path


def save_break_even_png(
    curve: list[AdherenceCurvePoint],
    be_result: BreakEvenAdherenceResult,
    current_adherence: float | None,
    currency: str,
    title: str,
    output_path: Path,
) -> Path:
    """Render a break-even adherence curve PNG chart."""
    if not curve:
        return _save_empty_chart(
            title,
            "Unit costs are missing for this preset. Enter local costs to view break-even.",
            output_path,
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    x_pct = [pt.adherence * 100.0 for pt in curve]
    y_total = [pt.net_per_patient for pt in curve]
    y_cash = [pt.direct_cash_net_per_patient for pt in curve]

    fig, ax = plt.subplots(figsize=(8.8, 4.8), dpi=150)
    try:
        ax.plot(x_pct, y_total, color="#0f766e", linewidth=2.2, label="Total net saving (incl. bed-days)")
        if any(abs(a - b) > 1e-6 for a, b in zip(y_total, y_cash)):
            ax.plot(
                x_pct,
                y_cash,
                color="#2563eb",
                linestyle="--",
                linewidth=1.8,
                label="Direct cash net saving (excl. bed-days)",
            )
        ax.axhline(0.0, color="#64748b", linestyle=":", linewidth=1.2, label="Break-even line (0)")

        if be_result.adherence is not None and 0.0 <= be_result.adherence <= 1.0:
            be_pct = be_result.adherence * 100.0
            ax.axvline(be_pct, color="#dc2626", linestyle="--", linewidth=1.3)
            ax.scatter([be_pct], [0.0], color="#dc2626", zorder=5, label=f"Break-even: {be_pct:.1f}%")

        if current_adherence is not None and 0.0 <= current_adherence <= 1.0:
            nearest = min(curve, key=lambda p: abs(p.adherence - current_adherence))
            ax.scatter(
                [nearest.adherence * 100.0],
                [nearest.net_per_patient],
                color="#0f172a",
                s=55,
                zorder=6,
                label=f"Current ({nearest.adherence * 100:.1f}%)",
            )

        ax.set_xlabel("Hospital physician adherence (%)")
        ax.set_ylabel(f"Net saving per patient ({currency})")
        ax.set_title(title, fontsize=11, fontweight="bold", pad=12)
        ax.set_xlim(0.0, 100.0)
        ax.grid(True, linestyle=":", alpha=0.5)
        ax.legend(loc="best", fontsize=8)
        footer_txt = textwrap.fill(f"{be_result.note}  |  {DISCLAIMER_TEXT}", width=105)
        bottom_pad = 0.07 if "\n" in footer_txt else 0.04
        fig.text(0.5, 0.01, footer_txt, ha="center", va="bottom", fontsize=8, color="#64748b")
        fig.tight_layout(rect=(0.0, bottom_pad, 1.0, 1.0))
        fig.savefig(output_path, dpi=150, bbox_inches="tight")
    finally:
        plt.close(fig)
    return output_path
