"""One-page executive PDF summary generator using matplotlib PdfPages."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import textwrap

import matplotlib

matplotlib.use("Agg")
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.pyplot as plt

from engine.model import ModelResult
from engine.params import DISCLAIMER_TEXT
from engine.presets import PresetSpec
from engine.sensitivity import BreakEvenAdherenceResult
from reports.pptx_helpers import fmt_break_even_note, fmt_money, fmt_test_price, neg_cost


def build_executive_pdf_bytes(
    preset: PresetSpec,
    study_label: str,
    stay_label: str,
    result: ModelResult,
    be_result: BreakEvenAdherenceResult,
    be_test_price: float | None,
    lang: str = "en",
) -> bytes:
    """Build a one-page executive summary PDF in memory and return its bytes."""
    de = lang == "de"
    buf = BytesIO()
    fig = plt.figure(figsize=(8.5, 11.0))
    try:
        ax_text = fig.add_axes((0.07, 0.45, 0.86, 0.50))
        ax_text.axis("off")

        cur = result.currency
        dept = result.department
        be_note = fmt_break_even_note(be_result, lang=lang)
        lines = [
            "PCT Wertrechner: Kurzbericht" if de else "PCT Health Economic Value Estimator: Executive Summary",
            *textwrap.wrap(f"{'Voreinstellung' if de else 'Preset'}: {preset.label}", width=88),
            *textwrap.wrap(f"{'Klinische Studie' if de else 'Clinical Study'}: {study_label}", width=88),
            *textwrap.wrap(f"{'Verweildauer' if de else 'Stay Mode'}: {stay_label}", width=88),
            (
                f"Preisjahr: {preset.price_year}  |  CPI-Faktor: {result.cpi_multiplier:.4f}x"
                if de
                else f"Price Year: {preset.price_year}  |  CPI multiplier: {result.cpi_multiplier:.4f}x"
            ),
            "",
            (
                "1. Finanzaufteilung je Patient (Direkt-Cash vs. Bettentage)"
                if de
                else "1. Per-Patient Financial Split (Cash vs Bed-Day Accounting)"
            ),
            (
                f"  Labor PCT-Testkosten:         {fmt_money(neg_cost(dept.lab_cost), cur, lang=lang)}"
                if de
                else f"  Lab PCT test cost:            {fmt_money(neg_cost(dept.lab_cost), cur)}"
            ),
            (
                f"  Apotheke Antibiotika-Cash:    {fmt_money(dept.pharmacy_cash_saving, cur, lang=lang)}"
                if de
                else f"  Pharmacy drug saving:         {fmt_money(dept.pharmacy_cash_saving, cur)}"
            ),
            (
                f"  Vermiedene CDI-Kosten:        {fmt_money(dept.cdi_cash_saving, cur, lang=lang)} (Status: {result.cdi_status})"
                if de
                else f"  Avoided C. difficile saving:  {fmt_money(dept.cdi_cash_saving, cur)} (status: {result.cdi_status})"
            ),
            (
                (
                    f"  Vermiedene AMR-Kosten:        {fmt_money(dept.amr_cash_saving, cur, lang=lang)}"
                    if result.amr_active
                    else "  Vermiedene AMR-Kosten:        Inaktiv"
                )
                if de
                else (
                    f"  Avoided AMR saving:           {fmt_money(dept.amr_cash_saving, cur)}"
                    if result.amr_active
                    else "  Avoided AMR saving:           Inactive"
                )
            ),
            (
                f"  Direkter Netto-Cash:          {fmt_money(dept.direct_cash_net_saving, cur, lang=lang)}"
                if de
                else f"  Direct cash net saving:       {fmt_money(dept.direct_cash_net_saving, cur)}"
            ),
            (
                f"  Bettentag-Bewertung:          {fmt_money(dept.bed_day_accounting_value, cur, lang=lang)} "
                f"({result.delta_icu_days + result.delta_ward_days:.2f} Bettentage frei)"
                if de
                else f"  Bed-day accounting value:     {fmt_money(dept.bed_day_accounting_value, cur)} "
                f"({result.delta_icu_days + result.delta_ward_days:.2f} bed-days freed)"
            ),
            (
                f"  Gesamt-Nettodifferenz:        {fmt_money(dept.total_net_cost_difference, cur, lang=lang)}"
                if de
                else f"  Total net cost difference:    {fmt_money(dept.total_net_cost_difference, cur)}"
            ),
            "",
            "2. Klinischer Effekt & Break-Even-Schwellen" if de else "2. Clinical Impact & Break-Even Thresholds",
            (
                f"  Vermiedene Antibiotikatage:   {result.delta_abx_days:.2f} Tage (k = {result.scaling_factor_k:.2f}x)"
                if de
                else f"  Antibiotic days avoided/pt:   {result.delta_abx_days:.2f} days (k = {result.scaling_factor_k:.2f}x)"
            ),
            *textwrap.wrap(
                f"  {'Break-Even-Adhaerenz' if de else 'Break-even adherence'}:         {be_note}",
                width=88,
                subsequent_indent="  ",
            ),
            (
                f"  Max. PCT-Testpreis:           {fmt_test_price(be_test_price, cur, result.cost_ready, lang=lang)}"
                if de
                else f"  Break-even PCT test price:    {fmt_test_price(be_test_price, cur, result.cost_ready)}"
            ),
        ]

        if result.annual is not None:
            ann = result.annual
            lines.extend(
                [
                    "",
                    (
                        f"3. Jahreskohorte ({int(round(ann.annual_eligible_patients))} Patienten/Jahr)"
                        if de
                        else f"3. Annual Cohort ({int(round(ann.annual_eligible_patients))} eligible patients/year)"
                    ),
                    (
                        f"  Jaehrlicher Direkt-Cash:      {fmt_money(ann.direct_cash_net_saving, cur, lang=lang)}"
                        if de
                        else f"  Annual direct cash net:       {fmt_money(ann.direct_cash_net_saving, cur)}"
                    ),
                    (
                        f"  Jaehrliches Gesamt-Netto:     {fmt_money(ann.total_net_cost_difference, cur, lang=lang)}"
                        if de
                        else f"  Annual total net difference:  {fmt_money(ann.total_net_cost_difference, cur)}"
                    ),
                    (
                        f"  Vermiedene Antibiotikatage:   {ann.abx_days_avoided:,.1f} Tage"
                        if de
                        else f"  Annual antibiotic days saved: {ann.abx_days_avoided:,.1f} days"
                    ),
                    (
                        f"  Freie Bettentage / Jahr:      {ann.total_bed_days_freed:,.1f} Tage"
                        if de
                        else f"  Annual bed-days freed:        {ann.total_bed_days_freed:,.1f} days"
                    ),
                ]
            )
        else:
            lines.extend(
                [
                    "",
                    (
                        "3. Jahreskohorte: Nicht angegeben (nur Pro-Patient-Werte)."
                        if de
                        else "3. Annual Cohort: Not specified (showing per-patient values only)."
                    ),
                ]
            )

        y_cursor = 0.99
        step = min(0.036, 0.92 / max(1, len(lines)))
        for idx, line in enumerate(lines):
            is_heading = idx == 0 or line.startswith(("1. ", "2. ", "3. "))
            weight = "bold" if is_heading else "normal"
            size = 12.5 if idx == 0 else (10.0 if weight == "bold" else 9.0)
            ax_text.text(
                0.0,
                y_cursor,
                line,
                fontsize=size,
                fontweight=weight,
                family="monospace" if not is_heading and line.startswith("  ") else "sans-serif",
                va="top",
            )
            y_cursor -= step

        ax_chart = fig.add_axes((0.12, 0.13, 0.78, 0.25))
        if result.cost_ready and dept.lab_cost is not None:
            labels = ["Labor\n(Kosten)" if de else "Lab\n(Cost)", "Apotheke\n(Cash)" if de else "Pharmacy\n(Cash)", "CDI\n(Cash)"]
            vals = [
                neg_cost(dept.lab_cost) or 0.0,
                dept.pharmacy_cash_saving or 0.0,
                dept.cdi_cash_saving or 0.0,
            ]
            if result.amr_active:
                labels.append("AMR\n(Cash)")
                vals.append(dept.amr_cash_saving or 0.0)
            labels.extend(["Bettentage\n(Kalk.)" if de else "Bed-Days\n(Acct.)", "Gesamt\nNetto" if de else "Total\nNet"])
            vals.extend([dept.bed_day_accounting_value or 0.0, dept.total_net_cost_difference or 0.0])
            colors = ["#dc2626" if v < 0 else "#0f766e" for v in vals]
            ax_chart.bar(labels, vals, color=colors, width=0.55)
            ax_chart.axhline(0.0, color="#475569", linewidth=1.0)
            y_cur = f"{cur} (2025 CPI-adj.)" if result.cpi_multiplier > 1.0 and cur == "USD" else cur
            ax_chart.set_ylabel(f"{y_cur} {'je Patient' if de else 'per patient'}")
            ax_chart.set_title(
                "Kosteneffekt je Patient nach Bereich" if de else "Department Cost Impact per Patient",
                fontsize=10,
                fontweight="bold",
            )
            ax_chart.grid(axis="y", linestyle=":", alpha=0.5)
        else:
            ax_chart.axis("off")
            ax_chart.text(
                0.5,
                0.5,
                (
                    "Stueckkosten fehlen fuer dieses Preset.\nLokale Kosten eingeben, um das Diagramm anzuzeigen."
                    if de
                    else "Unit costs are missing for this preset.\nEnter local unit costs to display the chart."
                ),
                ha="center",
                va="center",
                fontsize=10,
                color="#475569",
            )

        fig.text(0.5, 0.03, DISCLAIMER_TEXT, ha="center", fontsize=8.5, color="#475569")

        with PdfPages(buf) as pdf:
            pdf.savefig(fig)
    finally:
        plt.close(fig)

    buf.seek(0)
    return buf.getvalue()


def write_executive_pdf(
    preset: PresetSpec,
    study_label: str,
    stay_label: str,
    result: ModelResult,
    be_result: BreakEvenAdherenceResult,
    be_test_price: float | None,
    output_path: Path,
    lang: str = "en",
) -> Path:
    """Write the one-page executive PDF to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_bytes = build_executive_pdf_bytes(
        preset=preset,
        study_label=study_label,
        stay_label=stay_label,
        result=result,
        be_result=be_result,
        be_test_price=be_test_price,
        lang=lang,
    )
    output_path.write_bytes(pdf_bytes)
    return output_path
