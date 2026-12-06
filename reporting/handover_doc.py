"""Handover document (.docx) summary builder and shared live preset table helpers.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.shared import Inches as DocxInches, Pt as DocxPt, RGBColor as DocxRGB

from engine.model import run_model
from engine.params import DISCLAIMER
from engine.presets import OPEN_CHOICES_SUMMARY, PRESETS, STAY_MODES, load_preset
from engine.sensitivity import compute_break_even_summary
from engine.validation import ValidationReport


def fmt_deck_money(val: float, currency: str, signed: bool = False) -> str:
    """Format a monetary figure in USD or EUR for slide and handover tables."""
    sign = ""
    if val < -1e-9:
        sign = "-"
    elif signed and val > 1e-9:
        sign = "+"
    mag = f"{abs(val):,.2f}"
    return f"{sign}EUR {mag}" if currency == "EUR" else f"{sign}${mag}"


def clean_deck_pct(pct: float) -> str:
    """Format a percentage to two decimal places without negative zero."""
    val = 0.0 if abs(pct) < 0.005 else pct
    return f"{val:.2f}%"


def live_preset_rows() -> list[list[str]]:
    """Compute live summary rows across all presets in PRESETS."""
    rows: list[list[str]] = []
    for pid, preset in PRESETS.items():
        inputs, settings, _ = load_preset(pid)
        res = run_model(inputs, settings)
        be = compute_break_even_summary(inputs, settings)
        if not res.can_compute:
            miss = ", ".join(res.missing_inputs)
            rows.append([
                preset.label,
                preset.source_file,
                preset.status,
                "Empty (enter EUR)",
                f"Missing: {miss}",
                "Requires local EUR",
                "n/a",
            ])
            continue
        cur = res.currency
        be_adh = (
            f"{be.adherence_full.adherence * 100.0:.1f}%"
            if (be.adherence_full.adherence is not None and be.adherence_full.reachable)
            else ("Locked 1.0x" if settings.adherence_locked else "Not reachable")
        )
        be_pr = f"{fmt_deck_money(be.test_price_full, cur)}/test" if be.test_price_full is not None else "n/a"
        rows.append([
            preset.label,
            preset.source_file,
            preset.status,
            fmt_deck_money(res.test_cost_per_patient, cur),
            fmt_deck_money(res.direct_cash_net_per_patient, cur, signed=True),
            fmt_deck_money(res.full_cost_diff_net_per_patient, cur, signed=True)
            if res.full_accounting_available
            else "Requires bed tariffs",
            f"{be_adh} | {be_pr}",
        ])
    return rows


def live_stay_switch_rows() -> list[list[str]]:
    """Compute live stay-switch comparison rows for US ICU Cost Table A and Cost Table B."""
    rows: list[list[str]] = []
    for pid, short_name in (
        ("us_icu_cost_a_task2", "US ICU Cost Table A (2017 USD)"),
        ("us_icu_cost_b_slide3", "US ICU Cost Table B (2019 USD)"),
    ):
        for mode_key in ("off", "conservative", "published_model"):
            inputs, settings, _ = load_preset(pid, stay_mode_override=mode_key)
            res = run_model(inputs, settings)
            mode_meta = STAY_MODES[mode_key]
            rows.append([
                short_name,
                mode_key,
                f"{mode_meta['source']} ({mode_meta['status']})",
                f"{res.icu_days_saved_per_patient:.1f} ICU + {res.ward_days_saved_per_patient:.1f} ward",
                res.cdi_status,
                fmt_deck_money(res.direct_cash_net_per_patient, res.currency, signed=True),
                fmt_deck_money(res.full_cost_diff_net_per_patient, res.currency, signed=True),
            ])
    return rows


def _add_docx_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.style = "Table Grid"
    hdr_cells = tbl.rows[0].cells
    for idx, text in enumerate(headers):
        hdr_cells[idx].text = text
        for p in hdr_cells[idx].paragraphs:
            p.paragraph_format.space_after = DocxPt(1)
            for r in p.runs:
                r.bold = True
                r.font.size = DocxPt(8.5)
    for row in rows:
        cells = tbl.add_row().cells
        for idx, val in enumerate(row):
            cells[idx].text = val
            for p in cells[idx].paragraphs:
                p.paragraph_format.space_after = DocxPt(1)
                for r in p.runs:
                    r.font.size = DocxPt(8.0)


def write_handover_docx(path: Path, report: ValidationReport) -> None:
    """Write a concise 1 to 2 page .docx handover summary with live engine tables."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()
    for sec in doc.sections:
        sec.top_margin = DocxInches(0.55)
        sec.bottom_margin = DocxInches(0.55)
        sec.left_margin = DocxInches(0.6)
        sec.right_margin = DocxInches(0.6)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = DocxPt(9.5)

    doc.add_heading("PCT Stewardship Value Estimator: Team Handover Summary", level=1)
    p_disc = doc.add_paragraph()
    r_disc = p_disc.add_run(DISCLAIMER)
    r_disc.italic = True
    r_disc.font.size = DocxPt(9)
    r_disc.font.color.rgb = DocxRGB(0x47, 0x55, 0x69)
    p_disc.paragraph_format.space_after = DocxPt(6)

    doc.add_heading("1. Five Open Team Modeling Choices", level=2)
    _add_docx_table(
        doc,
        ["Open Choice", "Team File Options", "Recommended Monday Demo Default"],
        [[c["choice"], c["options"], c["recommendation"]] for c in OPEN_CHOICES_SUMMARY],
    )

    doc.add_heading("2. Live-Computed Preset Summary (Stay Reduction Off)", level=2)
    _add_docx_table(
        doc,
        ["Preset", "Source File", "Status", "PCT Spend/pt", "Direct Cash Net/pt", "Full Net/pt", "Break-Even (Adh | Price)"],
        live_preset_rows(),
    )

    doc.add_heading("3. Live Stay-Switch Sensitivity (US ICU Cost Tables A & B)", level=2)
    _add_docx_table(
        doc,
        ["Scenario", "Stay Mode", "Source & Status", "Freed Days/pt", "CDI Guard", "Direct Cash Net/pt", "Full Net/pt"],
        live_stay_switch_rows(),
    )

    doc.add_heading("4. Validation Against Mewes et al. (2019) & Hand Check", level=2)
    stay = report.stay_saving_check
    tot = report.total_saving_check
    hand = report.hand_worked_base_check
    p_val = doc.add_paragraph(
        f"Hospital-stay saving rebuild matches Mewes 2019 (${stay.engine_value:,.2f} engine vs "
        f"${stay.target_value:,.2f} published, {clean_deck_pct(stay.gap_percent)} gap; {stay.status}). "
        f"Partial total saving from recorded team-file inputs is ${tot.engine_value:,.2f} vs "
        f"${tot.target_value:,.2f} published ({clean_deck_pct(tot.gap_percent)} gap; {tot.status}). "
        f"MODEL.md SAPS 2016 base hand-check matches +${hand.engine_value:.2f} ({clean_deck_pct(hand.gap_percent)} gap; {hand.status}). "
        "Missing primary Mewes 2019 sub-table inputs (no source found in team notes):"
    )
    p_val.paragraph_format.space_after = DocxPt(3)
    for item in report.missing_inputs_for_full_mewes_total:
        bp = doc.add_paragraph(style="List Bullet")
        bp.add_run(item).font.size = DocxPt(8.5)
        bp.paragraph_format.space_after = DocxPt(1)

    doc.save(str(out_path))
