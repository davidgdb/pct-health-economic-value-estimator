"""CSV and Markdown export builders for model runs, parameter sources, and validation.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

from engine.model import ModelResult, ModelSettings, apply_stay_mode
from engine.params import (
    DISCLAIMER,
    EXTRA_TRACED_SOURCES,
    PARAM_BY_NAME,
    PARAMS,
    STATUS_AI_CONFIRMED,
    STATUS_NO_SOURCE,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
    STATUS_USER_ENTERED,
)
from engine.sensitivity import BreakEvenSummary
from engine.validation import ValidationCheckRow, ValidationReport

MEWES_INPUT_SOURCES: dict[str, tuple[str, str]] = {
    "icu_days_usual": ("input/us_cost_task_2_midterm.txt#L34 (Mewes 2019 sepsis 12.0d)", STATUS_TEAM_FILE),
    "delta_icu_days_ref": ("input/us_cost_task_2_midterm.txt#L43 (Mewes 2019 -3.6d ICU)", STATUS_TEAM_FILE),
    "cost_icu_day": ("input/us_cost_task_2_midterm.txt#L58 (Mewes 2019 $1,893.15/day, 2017 USD)", STATUS_TEAM_FILE),
    "ward_days_usual": ("input/us_cost_task_2_midterm.txt#L35 (Mewes 2019 sepsis 5.8d)", STATUS_TEAM_FILE),
    "delta_ward_days_ref": ("input/us_cost_task_2_midterm.txt#L35-36 (Mewes 2019 -0.7d ward)", STATUS_TEAM_FILE),
    "cost_ward_day": ("input/us_cost_task_2_midterm.txt#L60 (Mewes 2019 $1,270.58/day, 2017 USD)", STATUS_TEAM_FILE),
    "abx_days_usual": ("input/MEWES_paper.txt#L80 & input/us_cost_task_2_midterm.txt#L34 (13.37d)", STATUS_TEAM_FILE),
    "delta_abx_days_ref": ("input/MEWES_paper.txt#L80 (Mewes 2019 -5.83d ABX)", STATUS_TEAM_FILE),
    "cost_abx_day": ("input/us_cost_task_2_midterm.txt#L62 (Mewes 2019 sepsis $57.13/day)", STATUS_TEAM_FILE),
    "pct_tests_per_patient": ("input/us_cost_task_2_midterm.txt#L65 (Mewes 2019 5 tests/patient)", STATUS_TEAM_FILE),
    "cost_pct_test": ("input/us_cost_task_2_midterm.txt#L65 (Mewes 2019 $49.66/test)", STATUS_TEAM_FILE),
}


def _clean_pct(pct: float) -> str:
    """Format a percentage to 2 decimals without negative zero."""
    val = 0.0 if abs(pct) < 0.005 else pct
    return f"{val:.2f}%"


def _fmt_usd_signed(val: float) -> str:
    """Format signed USD to 2 decimal places."""
    if abs(val) < 0.005:
        return "$0.00"
    sign = "+" if val > 0 else "-"
    return f"{sign}${abs(val):,.2f}"


def build_run_csv_string(
    preset_label: str,
    inputs: dict[str, float | None],
    settings: ModelSettings,
    meta: dict[str, dict[str, str]],
    result: ModelResult,
    be_summary: BreakEvenSummary,
) -> str:
    """Build a UTF-8 CSV export for one scenario run with source and status columns."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["section", "name", "label", "value", "unit", "source", "status", "note"])

    writer.writerow([
        "disclaimer", "project_disclaimer", "Student project disclaimer",
        DISCLAIMER, "", "Project governance rule", STATUS_TEAM_FILE,
        "Included once per exported document",
    ])

    setting_rows = [
        ("preset_id", "Scenario preset ID", settings.preset_id, "Preset configuration"),
        ("preset_label", "Scenario preset label", preset_label, "Active scenario label"),
        ("currency", "Active currency", settings.currency, "USD or EUR"),
        ("stay_mode", "Length-of-stay switch", settings.stay_mode, "off, conservative, published_model, or custom"),
        ("include_cdi", "Include C. difficile module", str(settings.include_cdi), "Active when stay guard allows"),
        ("prevent_cdi_stay_double_count", "Prevent CDI stay double-counting", str(settings.prevent_cdi_stay_double_count), "Pauses $11,287.72 CDI cost when stay reduction > 0"),
        ("adherence_locked", "Lock adherence at 1.0x trial effect", str(settings.adherence_locked), "True when anchor trial lacks single A_ref"),
        ("apply_cpi_2025", "Apply 2017 to 2025 US Medical Care CPI", str(settings.apply_cpi_2025), "BLS Medical Care CPI multiplier"),
        ("accounting_view", "Headline accounting view", settings.accounting_view, "full_accounting or direct_cash"),
        ("is_ward_only", "Ward-only pathway flag", str(settings.is_ward_only), "Zero ICU baseline days when True"),
    ]
    for s_name, s_label, s_val, s_note in setting_rows:
        writer.writerow(["settings", s_name, s_label, s_val, "", "ModelSettings", STATUS_TEAM_FILE, s_note])

    work = apply_stay_mode(inputs, settings.stay_mode, is_ward_only=settings.is_ward_only)
    active_statuses: set[str] = set()
    for spec in PARAMS:
        val = work.get(spec.name)
        m = meta.get(spec.name, {})
        unit = m.get("unit", spec.unit)
        src = m.get("source", spec.source)
        st = STATUS_NO_SOURCE if val is None else m.get("status", spec.status)
        if val is not None:
            active_statuses.add(st)
        val_str = "" if val is None else str(val)
        writer.writerow(["input", spec.name, spec.label, val_str, unit, src, st, spec.description])

    cur_unit = f"{result.currency}/patient"
    run_src = "Derived by engine.model.run_model from traced inputs above"
    if not result.can_compute:
        run_st = STATUS_NO_SOURCE
    elif STATUS_AI_CONFIRMED in active_statuses:
        run_st = STATUS_AI_CONFIRMED
    elif STATUS_USER_ENTERED in active_statuses:
        run_st = STATUS_USER_ENTERED
    elif STATUS_SEARCH_ONLY in active_statuses:
        run_st = STATUS_SEARCH_ONLY
    else:
        run_st = STATUS_TEAM_FILE
    if not result.can_compute:
        note_parts: list[str] = []
        if result.missing_inputs:
            note_parts.append("Missing required inputs: " + ", ".join(result.missing_inputs))
        if result.validation_errors:
            note_parts.append("Validation errors: " + "; ".join(result.validation_errors))
        writer.writerow([
            "result", "can_compute", "Model can compute", "False", "",
            run_src, STATUS_NO_SOURCE,
            " | ".join(note_parts) if note_parts else "Model inputs incomplete",
        ])
    else:
        fa = result.full_accounting_available
        bed_note = "Economic value of freed ICU and ward bed-days" if fa else "Requires local ICU and ward tariffs"
        res_rows = [
            ("can_compute", "Model can compute", "True", "", "All required inputs supplied"),
            ("full_accounting_available", "Full accounting available", str(fa), "", bed_note),
            ("price_year_label", "Effective price year", result.price_year_label, "", "Price basis"),
            ("cdi_status", "C. difficile module state", result.cdi_status, "", "Double-count guard state"),
            ("adherence_factor_k", "Adherence scaling factor k", f"{result.adherence_factor_k:.4f}", "ratio", "k = A / A_ref when active"),
            ("test_cost_per_patient", "PCT test cost per patient", f"{result.test_cost_per_patient:.4f}", cur_unit, "Serial PCT laboratory spend"),
            ("abx_saving_per_patient", "Antibiotic drug saving per patient", f"{result.abx_saving_per_patient:.4f}", cur_unit, "Direct pharmacy variable saving"),
            ("cdi_saving_per_patient", "C. difficile saving per patient", f"{result.cdi_saving_per_patient:.4f}", cur_unit, "Attributable CDI saving"),
            ("amr_saving_per_patient", "AMR saving per patient", f"{result.amr_saving_per_patient:.4f}", cur_unit, "Standalone AMR saving if supplied"),
            ("direct_cash_gross_per_patient", "Direct variable cash gross saving", f"{result.direct_cash_gross_per_patient:.4f}", cur_unit, "ABX + CDI + AMR gross saving"),
            ("direct_cash_net_per_patient", "Direct variable cash net saving", f"{result.direct_cash_net_per_patient:.4f}", cur_unit, "Direct cash saving minus PCT test spend (excludes bed overhead)"),
            ("bed_day_value_per_patient", "Bed-day capacity accounting value", f"{result.bed_day_value_per_patient:.4f}" if fa else "", cur_unit, bed_note),
            ("full_cost_diff_gross_per_patient", "Full accounting gross cost difference", f"{result.full_cost_diff_gross_per_patient:.4f}" if fa else "", cur_unit, bed_note),
            ("full_cost_diff_net_per_patient", "Full accounting net cost difference", f"{result.full_cost_diff_net_per_patient:.4f}" if fa else "", cur_unit, bed_note),
            ("headline_net_per_patient", "Active view headline net per patient", f"{result.headline_net_per_patient:.4f}", cur_unit, f"Matches {settings.accounting_view} view"),
            ("abx_days_saved_per_patient", "Antibiotic days saved per patient", f"{result.abx_days_saved_per_patient:.4f}", "days/patient", "Physical antibiotic therapy reduction"),
            ("icu_days_saved_per_patient", "ICU bed-days freed per patient", f"{result.icu_days_saved_per_patient:.4f}", "days/patient", "Physical ICU capacity freed"),
            ("ward_days_saved_per_patient", "General ward bed-days freed per patient", f"{result.ward_days_saved_per_patient:.4f}", "days/patient", "Physical ward capacity freed"),
            ("bed_days_freed_per_patient", "Total hospital bed-days freed per patient", f"{result.bed_days_freed_per_patient:.4f}", "days/patient", "ICU plus ward days freed"),
        ]
        for r_name, r_lbl, r_val, r_unit, r_note in res_rows:
            writer.writerow(["result", r_name, r_lbl, r_val, r_unit, run_src, run_st, r_note])

        if result.annual is not None:
            ann = result.annual
            ann_unit = f"{result.currency}/year"
            ann_rows = [
                ("annual_eligible_patients_used", "Annual eligible patients", f"{ann.eligible_patients:.1f}", "patients/year", "Hospital cohort size N"),
                ("annual_direct_cash_net_saving", "Annual direct variable cash net saving", f"{ann.direct_cash_net_saving:.2f}", ann_unit, "Excludes fixed bed-day capacity value"),
                ("annual_full_cost_diff_net", "Annual full accounting net cost difference", f"{ann.full_cost_diff_net:.2f}" if fa else "", ann_unit, bed_note),
                ("annual_total_bed_days_freed", "Annual hospital bed-days freed", f"{ann.total_bed_days_freed:.2f}", "days/year", "Physical freed ICU and ward days"),
                ("annual_abx_days_saved", "Annual antibiotic days saved", f"{ann.abx_days_saved:.2f}", "days/year", "Physical antibiotic days avoided"),
            ]
            for a_name, a_lbl, a_val, a_unit, a_note in ann_rows:
                writer.writerow(["annual", a_name, a_lbl, a_val, a_unit, run_src, run_st, a_note])

    be_src = "Derived by engine.sensitivity.compute_break_even_summary"
    af = be_summary.adherence_full
    ac = be_summary.adherence_direct_cash
    be_rows = [
        ("break_even_adherence_full", "Break-even adherence (Full Accounting)", "" if af.adherence is None else f"{af.adherence:.4f}", "proportion", af.reason),
        ("break_even_adherence_direct_cash", "Break-even adherence (Direct Cash)", "" if ac.adherence is None else f"{ac.adherence:.4f}", "proportion", ac.reason),
        ("break_even_test_price_full", "Break-even PCT test price (Full Accounting)", "" if be_summary.test_price_full is None else f"{be_summary.test_price_full:.4f}", f"{result.currency}/test", "Max test price for zero full net difference"),
        ("break_even_test_price_direct_cash", "Break-even PCT test price (Direct Cash)", "" if be_summary.test_price_direct_cash is None else f"{be_summary.test_price_direct_cash:.4f}", f"{result.currency}/test", "Max test price for zero direct cash net"),
        ("icu_days_needed_for_full_break_even", "ICU days saved needed for full break-even", "" if be_summary.icu_days_needed_for_full_break_even is None else f"{be_summary.icu_days_needed_for_full_break_even:.4f}", "days/patient", "Accounts for CDI stay double-count guard"),
    ]
    for b_name, b_lbl, b_val, b_unit, b_note in be_rows:
        writer.writerow(["break_even", b_name, b_lbl, b_val, b_unit, be_src, run_st, b_note])

    return buf.getvalue()


def write_sources_csv(path: Path) -> None:
    """Write out/sources.csv covering all 22 PARAMS, EXTRA_TRACED_SOURCES, and DISCLAIMER once."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow([
            "category", "name", "label", "unit", "default_value",
            "low", "high", "source", "status", "disclaimer_or_note",
        ])
        for spec in PARAMS:
            writer.writerow([
                f"model_param_{spec.mode}",
                spec.name,
                spec.label,
                spec.unit,
                "" if spec.value is None else str(spec.value),
                "" if spec.low is None else str(spec.low),
                "" if spec.high is None else str(spec.high),
                spec.source,
                spec.status,
                spec.description,
            ])
        for extra in EXTRA_TRACED_SOURCES:
            writer.writerow([
                "extra_traced_source",
                extra["name"],
                extra["name"].replace("_", " ").title(),
                extra["unit"],
                extra["value"],
                "",
                "",
                extra["source"],
                extra["status"],
                "Additional benchmark or preset figure traced in team files",
            ])
        writer.writerow([
            "disclaimer",
            "project_disclaimer",
            "Student project disclaimer",
            "",
            "",
            "",
            "",
            "Project governance rule",
            STATUS_TEAM_FILE,
            DISCLAIMER,
        ])


def _format_check_md_row(chk: ValidationCheckRow) -> str:
    eng = f"${chk.engine_value:,.2f}" if chk.engine_value >= 100 else _fmt_usd_signed(chk.engine_value)
    tgt = f"${chk.target_value:,.2f}" if chk.target_value >= 100 else _fmt_usd_signed(chk.target_value)
    gap_d = _fmt_usd_signed(chk.gap_dollars)
    gap_p = _clean_pct(chk.gap_percent)
    complete_txt = "Yes (exact)" if chk.is_complete_rebuild else "Partial (missing sub-tables)"
    return (
        f"| {chk.label} | {eng} | {tgt} | {gap_d} | {gap_p} | "
        f"{complete_txt} | {chk.source} | {chk.status} |"
    )


def write_validation_md(path: Path, report: ValidationReport) -> None:
    """Write out/validation.md documenting the Mewes et al. (2019) rebuild and hand check."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    stay = report.stay_saving_check
    tot = report.total_saving_check
    hand = report.hand_worked_base_check

    lines: list[str] = [
        "# Model Validation Report: Mewes et al. (2019) & Internal Hand Check",
        "",
        f"> {DISCLAIMER}",
        "",
        "## 1. Executive Summary",
        "",
        f"- **Target study:** {report.study_name} (`{report.study_source}`).",
        (
            f"- **Hospital-stay saving rebuild:** Engine computes **${stay.engine_value:,.2f}** vs "
            f"**${stay.target_value:,.2f}** published (**{_clean_pct(stay.gap_percent)}** gap; `{stay.status}`)."
        ),
        (
            f"- **Total sepsis saving partial rebuild:** Engine computes **${tot.engine_value:,.2f}** from "
            f"recorded team-file inputs vs **${tot.target_value:,.2f}** published "
            f"(**{_fmt_usd_signed(tot.gap_dollars)}** / **{_clean_pct(tot.gap_percent)}** gap; `{tot.status}`). "
            "No missing resource lines were invented to close this gap."
        ),
        (
            f"- **MODEL.md Section 4 SAPS 2016 base hand-check:** Engine computes "
            f"**{_fmt_usd_signed(hand.engine_value)}** (`+${hand.engine_value:.5f}`) vs "
            f"**{_fmt_usd_signed(hand.target_value)}** hand-worked target (**{_clean_pct(hand.gap_percent)}** gap; `{hand.status}`)."
        ),
        "",
        "## 2. Benchmark Comparison Table",
        "",
        "| Check | Engine Value | Published / Target | Dollar Gap | Percent Gap | Complete Rebuild? | Source | Status |",
        "| :--- | ---: | ---: | ---: | ---: | :--- | :--- | :--- |",
        _format_check_md_row(stay),
        _format_check_md_row(tot),
        _format_check_md_row(hand),
        "",
        "### Arithmetic Explanations",
        "",
        f"- **Hospital-stay component:** {stay.explanation}",
        f"- **Partial total component:** {tot.explanation}",
        f"- **SAPS 2016 base case:** {hand.explanation}",
        "",
        "## 3. Mewes et al. (2019) Inputs Used in Validation Rebuild",
        "",
        "| Parameter | Label | Value Used | Unit | Source | Status |",
        "| :--- | :--- | ---: | :--- | :--- | :--- |",
    ]

    for key, val in report.mewes_inputs_used.items():
        spec = PARAM_BY_NAME.get(key)
        lbl = spec.label if spec is not None else key
        unit = spec.unit if spec is not None else ""
        src, st = MEWES_INPUT_SOURCES.get(
            key,
            (spec.source if spec is not None else report.study_source, STATUS_TEAM_FILE),
        )
        lines.append(f"| `{key}` | {lbl} | {val:g} | {unit} | {src} | {st} |")

    lines.extend([
        "",
        "## 4. Missing Mewes et al. (2019) Inputs Explaining the -31.13% Total Gap",
        "",
        "The following inputs from the published Mewes 2019 model are absent from the team notes (`status: no source found`):",
        "",
    ])
    for item in report.missing_inputs_for_full_mewes_total:
        lines.append(f"- {item}")

    lines.extend([
        "",
        "## 5. Validation Governance Notes",
        "",
    ])
    for note in report.notes:
        lines.append(f"- {note}")
    lines.append("")

    out_path.write_text("\n".join(lines), encoding="utf-8")
