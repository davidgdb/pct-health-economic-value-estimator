"""Word executive brief generator (out/executive_brief.docx) using python-docx."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from docx import Document
from docx.document import Document as DocxDocument
from docx.shared import Pt

from engine.model import ModelConfig, run_model
from engine.params import (
    DISCLAIMER_TEXT,
    PARAMETER_SPECS,
    STATUS_MISSING,
    STATUS_SEARCH_SUMMARY,
    STATUS_TEAM_FILE,
)
from engine.presets import CLINICAL_STUDIES, PRESETS, STAY_MODES, build_preset_inputs
from engine.sensitivity import break_even_adherence, break_even_test_price
from engine.validation import run_all_validations
from reports.pptx_helpers import fmt_break_even, fmt_money, fmt_test_price


def _add_simple_table(doc: DocxDocument, headers: list[str], rows: list[list[str]]) -> None:
    """Add a compact styled table to a Word document."""
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    hdr_cells = table.rows[0].cells
    for idx, heading in enumerate(headers):
        hdr_cells[idx].text = heading
        for run in hdr_cells[idx].paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(9.5)

    for row_vals in rows:
        cells = table.add_row().cells
        for idx, val in enumerate(row_vals):
            cells[idx].text = val
            for run in cells[idx].paragraphs[0].runs:
                run.font.size = Pt(9)


def build_executive_docx_bytes() -> bytes:
    """Build a concise Word executive brief across all presets and validations."""
    doc = Document()
    title = doc.add_heading("PCT Health Economic Value Estimator: Executive Brief", level=1)
    title.runs[0].font.size = Pt(16)

    disc = doc.add_paragraph(DISCLAIMER_TEXT)
    disc.runs[0].italic = True

    doc.add_paragraph(
        "This brief summarizes the pure-Python hospital budget model comparing usual care with procalcitonin (PCT)-guided antibiotic stewardship. "
        "It keeps direct variable cash impacts (lab tests, antibiotic drugs, avoided C. difficile) separate from bed-day accounting capacity."
    )

    doc.add_heading("1. Open Team Choices & Preset Results", level=2)
    preset_rows: list[list[str]] = []
    for pid, preset in PRESETS.items():
        inputs, _ = build_preset_inputs(pid)
        study = CLINICAL_STUDIES[preset.default_study_id]
        stay = STAY_MODES[preset.default_stay_mode]
        cfg = ModelConfig(
            currency=preset.currency,
            include_cdi=True,
            prevent_cdi_stay_double_count=True,
            apply_cpi_2025=False,
            allow_cpi_2025=preset.allow_cpi_2025,
            lock_adherence_scaling=(study.adherence_ref is None),
        )
        res = run_model(inputs, cfg)
        be_adh = break_even_adherence(inputs, cfg)
        be_price = break_even_test_price(inputs, cfg, direct_cash_only=False)
        be_str = fmt_break_even(be_adh)
        be_cell = (
            f"{be_str} (max {fmt_test_price(be_price, res.currency, res.cost_ready)})"
            if res.cost_ready
            else be_str
        )
        preset_rows.append(
            [
                preset.preset_id,
                f"{preset.country} / {preset.setting}",
                preset.price_year,
                f"{study.study_id} / {stay.stay_mode_id}",
                fmt_money(res.department.direct_cash_net_saving, res.currency),
                fmt_money(res.department.total_net_cost_difference, res.currency),
                be_cell,
            ]
        )

    _add_simple_table(
        doc,
        ["Preset ID", "Setting", "Price Year", "Study / Stay", "Direct Cash / pt", "Total Net / pt", "Break-Even"],
        preset_rows,
    )

    doc.add_paragraph(
        "Recommended base choice: us_icu_cost_a (2017 USD from input/us_cost_task_2_midterm.txt, SAPS 2016 clinical anchor, stay reduction Off). "
        "Alternative presets (Slide 3 2019 USD, US Ward LRTI, and Germany G-DRG with blank EUR inputs) remain selectable without silent overrides."
    )

    doc.add_heading("2. Published Study Validation (Honest Gaps)", level=2)
    val_rows: list[list[str]] = []
    for item in run_all_validations():
        stay_pub = "N/A" if item.published_stay_saving is None else f"${item.published_stay_saving:,.2f}"
        val_rows.append(
            [
                item.study_name,
                f"${item.engine_stay_saving:,.2f}",
                stay_pub,
                f"${item.engine_total_saving:,.2f}",
                f"${item.published_total_saving:,.2f}",
                f"{item.total_gap_pct:.2f}%",
            ]
        )
    _add_simple_table(
        doc,
        ["Study", "Engine Stay", "Published Stay", "Engine Total", "Published Total", "Total Gap"],
        val_rows,
    )

    doc.add_heading("3. Parameter Traceability & Limits", level=2)
    n_team = sum(1 for p in PARAMETER_SPECS if p.status == STATUS_TEAM_FILE)
    n_search = sum(1 for p in PARAMETER_SPECS if p.status == STATUS_SEARCH_SUMMARY)
    n_missing = sum(1 for p in PARAMETER_SPECS if p.status == STATUS_MISSING)
    doc.add_paragraph(
        f"Of {len(PARAMETER_SPECS)} model parameters, {n_team} are seen in team files, {n_search} are seen in search summary only, and {n_missing} remain open hospital inputs "
        "(annual_eligible_patients, p_amr_usual, delta_p_amr_ref). German EUR unit costs are kept blank until supplied locally."
    )
    doc.add_paragraph(
        "Limits: linear adherence scaling k = A / A_ref may overstate savings below 84% adherence (Malley 2023); "
        "CDI savings pause when positive stay reductions are active to prevent double counting hospital days; "
        "stay-day savings are accounting capacity unless beds are re-allocated."
    )

    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()


def write_executive_docx(output_path: Path) -> Path:
    """Write the Word executive brief to disk and return the path."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(build_executive_docx_bytes())
    return output_path
