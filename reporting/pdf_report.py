"""Single-page Matplotlib PDF summary report builder for PCT scenario runs.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import io
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from engine.model import ModelResult, ModelSettings, apply_stay_mode
from engine.params import (
    DISCLAIMER,
    PARAM_BY_NAME,
    PARAMS,
    STATUS_AI_CONFIRMED,
    STATUS_NO_SOURCE,
    STATUS_USER_ENTERED,
    default_meta,
)
from engine.presets import PRESETS, STAY_MODES
from engine.sensitivity import BreakEvenSummary, TornadoRow


def fmt_pdf_money(value: float, currency: str, signed: bool = False) -> str:
    """Format a currency amount in USD or EUR without special non-ASCII glyphs."""
    sign = ""
    if value < -1e-9:
        sign = "-"
    elif signed and value > 1e-9:
        sign = "+"
    mag = f"{abs(value):,.2f}"
    if currency == "EUR":
        return f"{sign}EUR {mag}"
    return f"{sign}${mag}"


def _missing_unit_label(key: str, spec_unit: str, currency: str) -> str:
    """Return EUR unit label when reporting missing local EUR cost inputs."""
    if currency == "EUR" and key.startswith("cost_"):
        if key == "cost_pct_test":
            return "EUR/test"
        return "EUR/case" if key in ("cost_cdi_case", "cost_amr_case") else "EUR/day"
    return spec_unit


def missing_summary_lines(result: ModelResult) -> list[str]:
    """Build plain-language lines listing missing inputs and validation errors."""
    lines: list[str] = []
    if result.missing_inputs:
        lines.append("Missing required inputs (status: no source found; enter local values):")
        for key in result.missing_inputs:
            spec = PARAM_BY_NAME.get(key)
            label = spec.label if spec is not None else key
            unit = f" [{_missing_unit_label(key, spec.unit, result.currency)}]" if spec is not None else ""
            lines.append(f"  * {label} ({key}){unit} - status: {STATUS_NO_SOURCE}")
    for err in result.validation_errors:
        lines.append(f"  * Validation error: {err}")
    if not lines:
        lines.append("No active parameters have non-zero sensitivity spread under current settings.")
    return lines


def _resolve_pdf_meta(
    settings: ModelSettings, meta: dict[str, dict[str, str]] | None
) -> dict[str, dict[str, str]]:
    """Return caller-provided session metadata or fall back to preset defaults."""
    if meta is not None:
        return {k: dict(v) for k, v in meta.items()}
    resolved = default_meta()
    preset_obj = PRESETS.get(settings.preset_id)
    if preset_obj is not None:
        for k, v in preset_obj.meta_overrides.items():
            resolved[k] = dict(v)
    return resolved


def _wrap_lines(lines: list[str], width: int = 98) -> str:
    """Wrap bullet lines cleanly so none clip off the right edge of an A4 page."""
    wrapped: list[str] = []
    for line in lines:
        indent = "    " if line.startswith("  * ") else ""
        wrapped.append(textwrap.fill(line, width=width, subsequent_indent=indent))
    return "\n".join(wrapped)


def build_one_page_pdf_bytes(
    preset_label: str,
    inputs: dict[str, float | None],
    settings: ModelSettings,
    result: ModelResult,
    be_summary: BreakEvenSummary,
    tornado_rows: list[TornadoRow],
    meta: dict[str, dict[str, str]] | None = None,
) -> bytes:
    """Build a single-page A4 PDF summary separating full cost from direct cash."""
    buf = io.BytesIO()
    fig = plt.figure(figsize=(8.27, 11.69), facecolor="white")
    work = apply_stay_mode(inputs, settings.stay_mode, is_ward_only=settings.is_ward_only)
    active_meta = _resolve_pdf_meta(settings, meta)

    fig.text(0.06, 0.965, "PCT-Guided Antibiotic Stewardship Value Summary", fontsize=13.5, fontweight="bold", color="#0f172a")
    fig.text(0.06, 0.943, textwrap.shorten(preset_label, width=92, placeholder="..."), fontsize=9.2, color="#334155")
    stay_info = STAY_MODES.get(settings.stay_mode, {"label": settings.stay_mode})["label"]
    fig.text(
        0.06,
        0.925,
        f"Currency: {settings.currency} ({result.price_year_label}) | View: {settings.accounting_view} | "
        f"Stay switch: {textwrap.shorten(stay_info, width=50, placeholder='...')}",
        fontsize=8,
        color="#475569",
    )

    key_names = (
        "icu_days_usual", "ward_days_usual", "abx_days_usual", "pct_tests_per_patient",
        "adherence_hospital", "delta_abx_days_ref", "delta_icu_days_ref", "delta_ward_days_ref",
        "cost_icu_day", "cost_ward_day", "cost_abx_day", "cost_pct_test", "cost_cdi_case",
    )
    in_lines = ["Key Active Inputs (value, unit, trace status):"]
    for k in key_names:
        spec = PARAM_BY_NAME.get(k)
        if spec is None:
            continue
        val = work.get(k)
        m = active_meta.get(k, {})
        st_tag = STATUS_NO_SOURCE if val is None else m.get("status", spec.status)
        unit = m.get("unit", spec.unit)
        val_txt = "empty" if val is None else f"{val:g}"
        in_lines.append(f"  * {spec.label}: {val_txt} {unit} [{st_tag}]")
    for spec in PARAMS:
        if spec.name in key_names or work.get(spec.name) is None:
            continue
        m_extra = active_meta.get(spec.name, {})
        st_extra = m_extra.get("status", spec.status)
        if st_extra in (STATUS_AI_CONFIRMED, STATUS_USER_ENTERED):
            u_extra = m_extra.get("unit", spec.unit)
            in_lines.append(f"  * {spec.label}: {work[spec.name]:g} {u_extra} [{st_extra}]")
    fig.text(0.06, 0.902, _wrap_lines(in_lines, width=102), fontsize=7.5, color="#1e293b", va="top", linespacing=1.25)

    if not result.can_compute:
        miss_txt = "Results & Break-Even Summary:\n" + _wrap_lines(missing_summary_lines(result), width=95)
        fig.text(
            0.06, 0.56, miss_txt, fontsize=8.8, color="#1e293b", va="top",
            bbox={"boxstyle": "round,pad=0.5", "facecolor": "#f1f5f9", "edgecolor": "#cbd5e1"},
        )
    else:
        cur = result.currency
        amr_part = (
            f" + AMR {fmt_pdf_money(result.amr_saving_per_patient, cur)}"
            if result.amr_active
            else ""
        )
        bed_val_txt = (
            fmt_pdf_money(result.bed_day_value_per_patient, cur)
            if result.full_accounting_available
            else "Requires local ICU/ward tariffs"
        )
        full_net_txt = (
            fmt_pdf_money(result.full_cost_diff_net_per_patient, cur, signed=True)
            if result.full_accounting_available
            else "Requires local ICU/ward tariffs"
        )
        res_lines = [
            "Per-Patient Accounting vs Cash Breakdown (model outputs from traced inputs above):",
            f"  * PCT laboratory test spend: {fmt_pdf_money(result.test_cost_per_patient, cur)} ({work.get('pct_tests_per_patient') or 0:g} tests)",
            f"  * Direct Variable Cash Savings (Gross): {fmt_pdf_money(result.direct_cash_gross_per_patient, cur)} "
            f"(ABX {fmt_pdf_money(result.abx_saving_per_patient, cur)} + CDI {fmt_pdf_money(result.cdi_saving_per_patient, cur)}{amr_part}; CDI status: {result.cdi_status})",
            f"  * Direct Variable Cash Net Saving: {fmt_pdf_money(result.direct_cash_net_per_patient, cur, signed=True)} (excludes fixed bed-day overhead)",
            f"  * Bed-Day Capacity Value: {bed_val_txt} "
            f"(Freed days: {result.icu_days_saved_per_patient:.2f} ICU + {result.ward_days_saved_per_patient:.2f} ward = {result.bed_days_freed_per_patient:.2f} days/pt)",
            f"  * Full Accounting Cost Difference (Net): {full_net_txt} "
            f"| Antibiotic days saved: {result.abx_days_saved_per_patient:.2f} days/pt",
        ]
        if result.annual is not None:
            ann = result.annual
            ann_full = (
                fmt_pdf_money(ann.full_cost_diff_net, cur, signed=True)
                if result.full_accounting_available
                else "Requires bed tariffs"
            )
            res_lines.append(
                f"  * Annual Hospital Totals (N={ann.eligible_patients:g}): Direct Cash Net {fmt_pdf_money(ann.direct_cash_net_saving, cur, signed=True)} "
                f"| Full Net {ann_full} | Freed Bed-Days {ann.total_bed_days_freed:.1f}"
            )
        fig.text(
            0.06, 0.595, _wrap_lines(res_lines, width=96), fontsize=7.6, color="#0f172a", va="top", linespacing=1.25,
            bbox={"boxstyle": "round,pad=0.45", "facecolor": "#f8fafc", "edgecolor": "#cbd5e1"},
        )

        be_f = (
            f"{be_summary.adherence_full.adherence * 100.0:.1f}%"
            if (be_summary.adherence_full.adherence is not None and be_summary.adherence_full.reachable)
            else be_summary.adherence_full.reason
        )
        be_c = (
            f"{be_summary.adherence_direct_cash.adherence * 100.0:.1f}%"
            if (be_summary.adherence_direct_cash.adherence is not None and be_summary.adherence_direct_cash.reachable)
            else be_summary.adherence_direct_cash.reason
        )
        p_f = fmt_pdf_money(be_summary.test_price_full, cur) if be_summary.test_price_full is not None else "n/a"
        p_c = fmt_pdf_money(be_summary.test_price_direct_cash, cur) if be_summary.test_price_direct_cash is not None else "n/a"
        if be_summary.icu_days_needed_for_full_break_even is not None:
            icu_be = f"{be_summary.icu_days_needed_for_full_break_even:.3f} ICU days/pt"
        elif settings.is_ward_only or (work.get("icu_days_usual") or 0.0) <= 0.0:
            icu_be = "n/a (ward-only pathway)"
        elif work.get("cost_icu_day") is None:
            icu_be = "n/a (enter local ICU tariff)"
        else:
            icu_be = "Not reachable within baseline ICU stay"

        be_lines = [
            "Break-Even Thresholds:",
            f"  * Break-even clinician adherence (Full Accounting): {be_f}",
            f"  * Break-even clinician adherence (Direct Cash): {be_c}",
            f"  * Max PCT test price: {p_f}/test (Full Accounting) | {p_c}/test (Direct Cash)",
            f"  * ICU stay reduction needed for full break-even: {icu_be}",
        ]
        fig.text(0.06, 0.398, _wrap_lines(be_lines, width=98), fontsize=7.6, color="#1e293b", va="top", linespacing=1.24)

        if tornado_rows:
            ax = fig.add_axes([0.39, 0.06, 0.55, 0.22])
            top = tornado_rows[:7]
            base_v = top[0].base_output
            for i, r in enumerate(top):
                lo_out, hi_out = min(r.output_at_low, r.output_at_high), max(r.output_at_low, r.output_at_high)
                if base_v < lo_out - 1e-6 or base_v > hi_out + 1e-6:
                    ax.barh(i, hi_out - lo_out, left=lo_out, height=0.55, color="#2563eb", alpha=0.82)
                else:
                    w_lo = abs(r.output_at_low - r.base_output)
                    w_hi = abs(r.output_at_high - r.base_output)
                    if w_lo > 1e-6:
                        ax.barh(i, w_lo, left=min(r.base_output, r.output_at_low), height=0.55, color="#2563eb", alpha=0.88)
                    if w_hi > 1e-6:
                        ax.barh(i, w_hi, left=min(r.base_output, r.output_at_high), height=0.55, color="#d97706", alpha=0.88)
            ax.axvline(base_v, color="#0f172a", linestyle="dashed", linewidth=1.0)
            ax.set_yticks(list(range(len(top))))
            ax.set_yticklabels([f"{r.label} [{r.status}]" for r in top], fontsize=6.8)
            ax.invert_yaxis()
            ax.tick_params(axis="x", labelsize=7)
            ax.set_title("Top One-Way Sensitivity Drivers (Low = Blue, High = Amber)", fontsize=8.2, fontweight="bold")
            ax.grid(axis="x", linestyle="dotted", alpha=0.4)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
        else:
            fig.text(0.06, 0.23, "No active parameters have non-zero sensitivity spread.", fontsize=8.5, color="#475569")

    fig.text(0.5, 0.015, DISCLAIMER, ha="center", va="bottom", fontsize=7.8, color="#475569", style="italic")
    with PdfPages(buf) as pdf:
        pdf.savefig(fig, facecolor="white")
    plt.close(fig)
    return buf.getvalue()
